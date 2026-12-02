"""Test logika snapshot & analisis perubahan memakai SQLite in-memory.

Pipeline produksi memakai PostgreSQL; untuk test cepat cukup SQLite karena
query analisis ditulis dalam SQLAlchemy standar.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from price_tracker.config import CategoryConfig, StoreConfig
from price_tracker.models import Base, PriceSnapshot, Product, Snapshot, Store
import price_tracker.changes as changes
from price_tracker.pipeline import save_snapshot_with

NOW = datetime.now(timezone.utc)


@pytest.fixture()
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as s:
        yield s


@pytest.fixture()
def store_cfg():
    return StoreConfig(
        slug="tokotest",
        name="Toko Test",
        base_url="https://tokotest.example",
        engine="http",
        categories=[CategoryConfig(key="watches", name="Jam", listing_url="https://tokotest.example/w")],
    )


def _make_snapshot(session: sessionmaker, snapshot_id: int):
    session.add(Snapshot(id=snapshot_id, scraped_at=NOW))
    session.flush()


def _scraped(store_cfg, key, name, price, in_stock=True, category="watches"):
    from price_tracker.scraping.base import ScrapedProduct

    return ScrapedProduct(
        store_slug=store_cfg.slug,
        category=category,
        product_key=key,
        name=name,
        price=price,
        in_stock=in_stock,
        url=f"https://tokotest.example/p/{key}",
    )


def test_snapshot_pertama_semua_produk_baru(session, store_cfg):
    _make_snapshot(session, 1)
    summary = save_snapshot_with(session, store_cfg, 1, [
        _scraped(store_cfg, "a", "Jam A", 100.0),
        _scraped(store_cfg, "b", "Jam B", 200.0),
    ])
    session.commit()

    assert summary.saved == 2
    assert summary.new_products == 2
    new_products = changes.get_new_products(session)
    # Snapshot pertama: semua produk dianggap baru
    assert len(new_products) == 2


def test_penurunan_harga_terdeteksi(session, store_cfg):
    _make_snapshot(session, 1)
    save_snapshot_with(session, store_cfg, 1, [
        _scraped(store_cfg, "a", "Jam A", 200.0),
        _scraped(store_cfg, "b", "Jam B", 300.0),  # tidak berubah
    ])
    session.commit()

    _make_snapshot(session, 2)
    save_snapshot_with(session, store_cfg, 2, [
        _scraped(store_cfg, "a", "Jam A", 150.0),  # turun
        _scraped(store_cfg, "b", "Jam B", 300.0),
    ])
    session.commit()

    drops = changes.get_price_changes(session, direction="drop")
    rises = changes.get_price_changes(session, direction="rise")
    assert len(drops) == 1
    assert drops[0]["old_price"] == 200.0
    assert drops[0]["new_price"] == 150.0
    assert drops[0]["diff"] == pytest.approx(50.0)
    assert drops[0]["diff_pct"] == pytest.approx(25.0)
    assert rises == []


def test_produk_baru_snapshot_kedua(session, store_cfg):
    _make_snapshot(session, 1)
    save_snapshot_with(session, store_cfg, 1, [_scraped(store_cfg, "a", "Jam A", 100.0)])
    session.commit()

    _make_snapshot(session, 2)
    save_snapshot_with(session, store_cfg, 2, [
        _scraped(store_cfg, "a", "Jam A", 100.0),
        _scraped(store_cfg, "c", "Jam C Baru", 250.0),
    ])
    session.commit()

    new_products = changes.get_new_products(session)
    assert [p["name"] for p in new_products] == ["Jam C Baru"]


def test_stok_habis_dan_just_went_out(session, store_cfg):
    _make_snapshot(session, 1)
    save_snapshot_with(session, store_cfg, 1, [
        _scraped(store_cfg, "a", "Jam A", 100.0, in_stock=True),
        _scraped(store_cfg, "b", "Jam B", 200.0, in_stock=False),  # sudah lama kosong
    ])
    session.commit()

    _make_snapshot(session, 2)
    save_snapshot_with(session, store_cfg, 2, [
        _scraped(store_cfg, "a", "Jam A", 100.0, in_stock=False),  # baru habis
        _scraped(store_cfg, "b", "Jam B", 200.0, in_stock=False),
    ])
    session.commit()

    oos = changes.get_out_of_stock(session)
    by_key = {p["name"]: p for p in oos}
    assert set(by_key) == {"Jam A", "Jam B"}
    assert by_key["Jam A"]["just_went_out"] is True
    assert by_key["Jam B"]["just_went_out"] is False


def test_riwayat_produk(session, store_cfg):
    _make_snapshot(session, 1)
    save_snapshot_with(session, store_cfg, 1, [_scraped(store_cfg, "a", "Jam A", 100.0)])
    session.commit()
    _make_snapshot(session, 2)
    save_snapshot_with(session, store_cfg, 2, [_scraped(store_cfg, "a", "Jam A", 90.0)])
    session.commit()

    product_id = session.query(Product.id).filter(Product.product_key == "a").scalar()
    history = changes.get_product_history(session, product_id)
    assert [h["price"] for h in history] == [100.0, 90.0]
    assert history[0]["snapshot_id"] < history[1]["snapshot_id"]


def test_produk_hilang_ditandai_tidak_aktif(session, store_cfg):
    _make_snapshot(session, 1)
    save_snapshot_with(session, store_cfg, 1, [
        _scraped(store_cfg, "a", "Jam A", 100.0),
        _scraped(store_cfg, "b", "Jam B", 200.0),
    ])
    session.commit()

    _make_snapshot(session, 2)
    save_snapshot_with(session, store_cfg, 2, [_scraped(store_cfg, "a", "Jam A", 100.0)])
    session.commit()

    active = session.query(Product).filter(Product.is_active.is_(True)).count()
    total = session.query(Product).count()
    assert active == 1
    assert total == 2


def test_current_products_dan_filter(session, store_cfg):
    _make_snapshot(session, 1)
    save_snapshot_with(session, store_cfg, 1, [
        _scraped(store_cfg, "a", "Jam A", 100.0, category="watches"),
        _scraped(store_cfg, "z", "Dompet Z", 50.0, category="leather-goods"),
    ])
    session.commit()

    all_rows = changes.get_current_products(session)
    assert len(all_rows) == 2
    watches = changes.get_current_products(session, category="watches")
    assert [r["name"] for r in watches] == ["Jam A"]
    assert changes.count_current_products(session, category="watches") == 1


def test_summary(session, store_cfg):
    _make_snapshot(session, 1)
    save_snapshot_with(session, store_cfg, 1, [_scraped(store_cfg, "a", "Jam A", 100.0)])
    session.commit()

    summary = changes.get_summary(session)
    assert summary["last_snapshot_id"] == 1
    assert summary["total_snapshots"] == 1
    assert summary["stores"][0]["total_products"] == 1
    assert summary["stores"][0]["new_products"] == 1
