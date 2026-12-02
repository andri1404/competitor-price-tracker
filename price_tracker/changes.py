"""Query analisis perubahan: dipakai bersama oleh API dan laporan Excel.

Konsep penting: setiap run menghasilkan satu *snapshot*. "Harga terkini"
suatu produk = baris snapshot terbarunya (rn=1), "harga sebelumnya" =
snapshot kedua terbaru (rn=2). Dengan begitu deteksi penurunan/kenaikan
harga, produk baru, dan stok habis konsisten antar modul.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Select, and_, func, not_, select
from sqlalchemy.orm import Session

from price_tracker.models import PriceSnapshot, Product, Snapshot, Store


# --------------------------------------------------------------------- helpers

def _ranked_subq():
    """Subquery harga per produk dengan peringkat waktu (rn=1 terbaru)."""
    rn = func.row_number().over(
        partition_by=PriceSnapshot.product_id,
        order_by=PriceSnapshot.snapshot_id.desc(),
    ).label("rn")
    return (
        select(
            PriceSnapshot.product_id.label("product_id"),
            PriceSnapshot.snapshot_id.label("snapshot_id"),
            PriceSnapshot.price.label("price"),
            PriceSnapshot.list_price.label("list_price"),
            PriceSnapshot.currency.label("currency"),
            PriceSnapshot.in_stock.label("in_stock"),
            PriceSnapshot.raw_stock_text.label("raw_stock_text"),
            Snapshot.scraped_at.label("scraped_at"),
            rn,
        )
        .join(Snapshot, Snapshot.id == PriceSnapshot.snapshot_id)
        .subquery()
    )


def latest_snapshot_id(session: Session) -> int | None:
    return session.scalar(select(func.max(Snapshot.id)))


def previous_snapshot_id(session: Session) -> int | None:
    return session.scalar(
        select(func.max(Snapshot.id)).where(Snapshot.id != latest_snapshot_id(session))
    )


def snapshot_ids(session: Session) -> list[int]:
    return list(session.scalars(select(Snapshot.id).order_by(Snapshot.id)).all())


def _apply_filters(
    stmt: Select,
    store: str | None,
    category: str | None,
    search: str | None,
    in_stock: bool | None,
) -> Select:
    if store:
        stmt = stmt.where(Store.slug == store)
    if category:
        stmt = stmt.where(Product.category == category)
    if search:
        stmt = stmt.where(Product.name.ilike(f"%{search}%"))
    if in_stock is not None:
        stmt = stmt.where(PriceSnapshot.in_stock.is_(in_stock))
    return stmt


# ---------------------------------------------------------------- read utama

def get_current_products(
    session: Session,
    *,
    store: str | None = None,
    category: str | None = None,
    search: str | None = None,
    in_stock: bool | None = None,
    include_inactive: bool = False,
    order_by: str = "name",
    limit: int | None = None,
    offset: int | None = 0,
) -> list[dict[str, Any]]:
    """Produk + harga terbarunya (snapshot rn=1)."""
    r = _ranked_subq()
    cur = r.alias("cur")

    stmt = (
        select(
            Product.id.label("product_id"),
            Product.name,
            Product.brand,
            Product.category,
            Product.url,
            Product.image_url,
            Product.first_seen_at,
            Product.last_seen_at,
            Product.is_active,
            Store.slug.label("store_slug"),
            Store.name.label("store_name"),
            cur.c.snapshot_id.label("snapshot_id"),
            cur.c.scraped_at.label("scraped_at"),
            cur.c.price,
            cur.c.list_price,
            cur.c.currency,
            cur.c.in_stock,
            cur.c.raw_stock_text,
        )
        .join(cur, and_(cur.c.product_id == Product.id, cur.c.rn == 1))
        .join(Store, Store.id == Product.store_id)
    )
    stmt = _apply_filters(stmt, store, category, search, in_stock)
    if not include_inactive:
        stmt = stmt.where(Product.is_active.is_(True))
    if order_by == "price_asc":
        stmt = stmt.order_by(cur.c.price.asc().nullslast(), Product.name)
    elif order_by == "price_desc":
        stmt = stmt.order_by(cur.c.price.desc().nullsfirst(), Product.name)
    else:
        stmt = stmt.order_by(Store.name, Product.name)

    stmt = stmt.offset(offset or 0)
    if limit:
        stmt = stmt.limit(limit)
    return [dict(row) for row in session.execute(stmt).mappings().all()]


def count_current_products(session: Session, **filters) -> int:
    """Jumlah produk yang cocok dengan filter get_current_products (tanpa limit)."""
    r = _ranked_subq()
    cur = r.alias("cur")
    stmt = (
        select(func.count(Product.id))
        .join(cur, and_(cur.c.product_id == Product.id, cur.c.rn == 1))
        .join(Store, Store.id == Product.store_id)
    )
    stmt = _apply_filters(stmt, filters.get("store"), filters.get("category"),
                          filters.get("search"), filters.get("in_stock"))
    if not filters.get("include_inactive", False):
        stmt = stmt.where(Product.is_active.is_(True))
    return session.scalar(stmt) or 0


def get_product(session: Session, product_id: int) -> dict[str, Any] | None:
    rows = get_current_products(session, include_inactive=True)
    for row in rows:
        if row["product_id"] == product_id:
            return row
    return None


def get_product_history(session: Session, product_id: int) -> list[dict[str, Any]]:
    """Seluruh riwayat harga & stok satu produk, terurut waktu naik."""
    stmt = (
        select(
            Snapshot.id.label("snapshot_id"),
            Snapshot.scraped_at,
            PriceSnapshot.price,
            PriceSnapshot.list_price,
            PriceSnapshot.currency,
            PriceSnapshot.in_stock,
            PriceSnapshot.raw_stock_text,
        )
        .join(PriceSnapshot, PriceSnapshot.snapshot_id == Snapshot.id)
        .where(PriceSnapshot.product_id == product_id)
        .order_by(Snapshot.scraped_at.asc(), Snapshot.id.asc())
    )
    return [dict(row) for row in session.execute(stmt).mappings().all()]


# ------------------------------------------------------------- deteksi perubahan

def get_price_changes(
    session: Session,
    *,
    direction: str = "drop",
    store: str | None = None,
) -> list[dict[str, Any]]:
    """Bandingkan snapshot terbaru vs sebelumnya.

    direction: "drop" (harga turun), "rise" (harga naik), "any".
    """
    r = _ranked_subq()
    cur = r.alias("cur")
    prev = r.alias("prev")

    stmt = (
        select(
            Product.id.label("product_id"),
            Product.name,
            Product.category,
            Product.url,
            Store.slug.label("store_slug"),
            Store.name.label("store_name"),
            cur.c.currency,
            cur.c.in_stock,
            cur.c.scraped_at.label("new_at"),
            prev.c.scraped_at.label("old_at"),
            cur.c.price.label("new_price"),
            prev.c.price.label("old_price"),
            (prev.c.price - cur.c.price).label("diff"),
            func.round(((prev.c.price - cur.c.price) / prev.c.price) * 100, 2).label("diff_pct"),
        )
        .join(cur, and_(cur.c.product_id == Product.id, cur.c.rn == 1))
        .join(prev, and_(prev.c.product_id == Product.id, prev.c.rn == 2))
        .join(Store, Store.id == Product.store_id)
        .where(cur.c.price.isnot(None), prev.c.price.isnot(None))
    )
    if direction == "drop":
        stmt = stmt.where(cur.c.price < prev.c.price)
    elif direction == "rise":
        stmt = stmt.where(cur.c.price > prev.c.price)
    if store:
        stmt = stmt.where(Store.slug == store)
    stmt = stmt.order_by(((prev.c.price - cur.c.price) / prev.c.price).desc())
    return [dict(row) for row in session.execute(stmt).mappings().all()]


def get_new_products(session: Session, *, store: str | None = None) -> list[dict[str, Any]]:
    """Produk yang ada di snapshot terbaru tapi tidak ada di snapshot sebelumnya."""
    latest = latest_snapshot_id(session)
    if latest is None:
        return []
    prev = previous_snapshot_id(session)

    in_latest = select(PriceSnapshot.product_id).where(PriceSnapshot.snapshot_id == latest)
    stmt = (
        select(
            Product.id.label("product_id"),
            Product.name,
            Product.brand,
            Product.category,
            Product.url,
            Product.first_seen_at,
            Store.slug.label("store_slug"),
            Store.name.label("store_name"),
            PriceSnapshot.price,
            PriceSnapshot.list_price,
            PriceSnapshot.currency,
            PriceSnapshot.in_stock,
            PriceSnapshot.raw_stock_text,
        )
        .join(Store, Store.id == Product.store_id)
        .join(PriceSnapshot, PriceSnapshot.product_id == Product.id)
        .where(Product.id.in_(in_latest))
    )
    if prev is not None:
        in_prev = select(PriceSnapshot.product_id).where(PriceSnapshot.snapshot_id == prev)
        stmt = stmt.where(not_(Product.id.in_(in_prev)))
    if store:
        stmt = stmt.where(Store.slug == store)
    stmt = stmt.order_by(Store.name, Product.name)
    return [dict(row) for row in session.execute(stmt).mappings().all()]


def get_out_of_stock(session: Session, *, store: str | None = None) -> list[dict[str, Any]]:
    """Produk dengan stok kosong pada snapshot terbaru.

    Kolom ``just_went_out`` True bila snapshot sebelumnya masih ada stok
    (berguna untuk membedakan "baru habis" vs "sudah lama kosong").
    """
    r = _ranked_subq()
    cur = r.alias("cur")
    prev = r.alias("prev")

    stmt = (
        select(
            Product.id.label("product_id"),
            Product.name,
            Product.category,
            Product.url,
            Product.last_seen_at,
            Store.slug.label("store_slug"),
            Store.name.label("store_name"),
            cur.c.currency,
            cur.c.price,
            cur.c.raw_stock_text,
            cur.c.scraped_at.label("checked_at"),
            prev.c.in_stock.label("prev_in_stock"),
        )
        .join(cur, and_(cur.c.product_id == Product.id, cur.c.rn == 1))
        .outerjoin(prev, and_(prev.c.product_id == Product.id, prev.c.rn == 2))
        .join(Store, Store.id == Product.store_id)
        .where(cur.c.in_stock.is_(False))
    )
    if store:
        stmt = stmt.where(Store.slug == store)
    stmt = stmt.order_by(Store.name, Product.name)

    rows = [dict(row) for row in session.execute(stmt).mappings().all()]
    for row in rows:
        row["just_went_out"] = bool(row.get("prev_in_stock"))
    return rows


def get_summary(session: Session) -> dict[str, Any]:
    """Statistik ringkas untuk dashboard/laporan."""
    latest = latest_snapshot_id(session)
    last_run: datetime | None = None
    if latest is not None:
        last_run = session.scalar(select(Snapshot.scraped_at).where(Snapshot.id == latest))

    stores_cfg = []
    for slug in sorted({s.slug for s in _all_store_rows(session)}):
        row = next(s for s in _all_store_rows(session) if s.slug == slug)
        stores_cfg.append(
            {
                "slug": slug,
                "name": row.name,
                "total_products": count_current_products(session, store=slug),
                "new_products": len(get_new_products(session, store=slug)),
                "price_drops": len(get_price_changes(session, direction="drop", store=slug)),
                "price_rises": len(get_price_changes(session, direction="rise", store=slug)),
                "out_of_stock": len(get_out_of_stock(session, store=slug)),
            }
        )

    total_snapshots = session.scalar(select(func.count(Snapshot.id))) or 0
    return {
        "last_snapshot_id": latest,
        "last_run": last_run,
        "total_snapshots": total_snapshots,
        "stores": stores_cfg,
    }


def _all_store_rows(session: Session) -> list[Store]:
    return list(session.scalars(select(Store).order_by(Store.slug)).all())
