"""Pipeline utama: jalankan scraper, bersihkan data, simpan snapshot harian."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from price_tracker.config import settings
from price_tracker.db import session_scope
from price_tracker.models import PriceSnapshot, Product, Snapshot, Store
from price_tracker.scraping.base import ScrapeResult
from price_tracker.scraping.cleaning import dedupe
from price_tracker.scraping.registry import build_scraper

log = logging.getLogger(__name__)


@dataclass
class StoreRunSummary:
    store_slug: str
    scraped: int = 0
    saved: int = 0
    new_products: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class RunSummary:
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: datetime | None = None
    stores: list[StoreRunSummary] = field(default_factory=list)
    snapshot_id: int | None = None

    @property
    def total_scraped(self) -> int:
        return sum(s.scraped for s in self.stores)

    @property
    def total_errors(self) -> int:
        return sum(len(s.errors) for s in self.stores)


def scrape_store(store_slug: str) -> ScrapeResult:
    """Jalankan scraper satu toko (tanpa menyimpan ke DB)."""
    store_cfg = settings.store(store_slug)
    if store_cfg is None:
        raise ValueError(f"Toko '{store_slug}' tidak ada di config/sites.yaml")
    scraper = build_scraper(store_cfg)
    return scraper.scrape_all()


def save_snapshot_with(session: Session, store_cfg, snapshot_id: int, products: list) -> StoreRunSummary:
    """Upsert produk + insert harga untuk snapshot tertentu."""
    summary = StoreRunSummary(store_slug=store_cfg.slug, scraped=len(products))
    now = datetime.now(timezone.utc)

    store = session.scalar(select(Store).where(Store.slug == store_cfg.slug))
    if store is None:
        store = Store(
            slug=store_cfg.slug,
            name=store_cfg.name,
            base_url=store_cfg.base_url,
            currency=store_cfg.currency,
        )
        session.add(store)
        session.flush()

    seen_keys: set[str] = set()
    for item in dedupe(products):
        product = session.scalar(
            select(Product).where(Product.store_id == store.id, Product.product_key == item.product_key)
        )
        if product is None:
            product = Product(
                store_id=store.id,
                product_key=item.product_key,
                name=item.name,
                brand=item.brand,
                category=item.category,
                url=item.url,
                image_url=item.image_url,
                first_seen_at=now,
                last_seen_at=now,
                is_active=True,
            )
            session.add(product)
            session.flush()
            summary.new_products += 1
        else:
            product.name = item.name
            product.brand = item.brand or product.brand
            product.category = item.category
            product.url = item.url or product.url
            product.image_url = item.image_url or product.image_url
            product.last_seen_at = now
            product.is_active = True

        session.add(
            PriceSnapshot(
                snapshot_id=snapshot_id,
                product_id=product.id,
                price=item.price,
                list_price=item.list_price,
                currency=item.currency,
                in_stock=item.in_stock,
                raw_stock_text=item.raw_stock_text,
            )
        )
        seen_keys.add(item.product_key)
        summary.saved += 1

    # Produk toko ini yang tidak terlihat pada run ini ditandai tidak aktif
    # (data historisnya tetap tersimpan).
    if seen_keys:
        active_products = session.scalars(
            select(Product).where(Product.store_id == store.id, Product.is_active.is_(True))
        ).all()
        for product in active_products:
            if product.product_key not in seen_keys:
                product.is_active = False

    return summary


def ensure_database_ready() -> bool:
    """Pastikan PostgreSQL bisa dihubungi; coba nyalakan otomatis bila mati.

    Dipakai sebelum scrape terjadwal agar tidak gagal hanya karena
    komputer baru dinyalakan.
    """
    from price_tracker.db import wait_for_db

    if wait_for_db(5):
        return True

    log.warning("Database tidak terjangkau; mencoba menyalakan PostgreSQL portabel...")
    try:
        from price_tracker.cli import cmd_db
        from types import SimpleNamespace

        result = cmd_db(SimpleNamespace(action="start"))
        if result == 0 and wait_for_db(15):
            log.info("PostgreSQL berhasil dinyalakan otomatis.")
            return True
    except Exception as exc:  # noqa: BLE001
        log.error("Gagal menyalakan PostgreSQL otomatis: %s", exc)
    return False


def run_scrape(store_slugs: list[str] | None = None, make_report: bool = True) -> RunSummary:
    """Pipeline lengkap: scrape semua toko → simpan → (opsional) laporan Excel.

    Args:
        store_slugs: daftar slug toko; None berarti semua toko di sites.yaml.
        make_report: buat laporan Excel otomatis setelah sukses.
    """
    from price_tracker.reports import generate_daily_report

    if not ensure_database_ready():
        log.error(
            "Database tidak siap. Jalankan 'scripts\\start_db.bat' lalu ulangi."
        )
        raise RuntimeError("Database tidak siap; scrape dibatalkan.")

    stores = settings.stores
    if store_slugs:
        wanted = set(store_slugs)
        stores = [s for s in stores if s.slug in wanted]
        missing = wanted - {s.slug for s in stores}
        if missing:
            raise ValueError(f"Toko tidak dikenal: {', '.join(sorted(missing))}")

    run = RunSummary()

    # Semua toko dalam SATU snapshot agar perbandingan antar toko konsisten.
    with session_scope() as session:
        snapshot = Snapshot()
        session.add(snapshot)
        session.flush()
        run.snapshot_id = snapshot.id

    for store_cfg in stores:
        log.info("=== Scrape toko: %s ===", store_cfg.name)
        try:
            result = scrape_store(store_cfg.slug)
        except Exception as exc:  # noqa: BLE001
            log.exception("Scraper %s gagal", store_cfg.slug)
            run.stores.append(StoreRunSummary(store_slug=store_cfg.slug, errors=[str(exc)]))
            continue

        with session_scope() as session:
            summary = save_snapshot_with(session, store_cfg, run.snapshot_id, result.products)
            summary.errors = result.errors
            run.stores.append(summary)

    run.finished_at = datetime.now(timezone.utc)

    if run.total_scraped == 0:
        log.error("Tidak ada produk yang berhasil di-scrape; laporan dilewati.")
    elif make_report:
        try:
            path = generate_daily_report()
            log.info("Laporan Excel: %s", path)
        except Exception as exc:  # noqa: BLE001
            log.exception("Gagal membuat laporan: %s", exc)

    for s in run.stores:
        for err in s.errors:
            log.warning(err)
    log.info(
        "Selesai: %d produk tersimpan dari %d toko, %d error.",
        run.total_scraped, len(run.stores), run.total_errors,
    )
    return run
