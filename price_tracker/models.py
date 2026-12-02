"""Model SQLAlchemy: stores, products, snapshots, price_snapshots."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.schema import Identity

# BigInteger PK dengan fallback Integer untuk SQLite (digunakan oleh unit test).
BigIntPK = BigInteger().with_variant(Integer(), "sqlite")


class Base(DeclarativeBase):
    pass


class Store(Base):
    """Satu toko pesaing (mis. jomashop)."""

    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    products: Mapped[list["Product"]] = relationship(back_populates="store")


class Product(Base):
    """Produk unik dalam satu toko, diidentifikasi oleh product_key yang stabil."""

    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("store_id", "product_key", name="uq_product_store_key"),)

    id: Mapped[int] = mapped_column(BigIntPK, Identity(always=False), primary_key=True, autoincrement=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), nullable=False)
    product_key: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    brand: Mapped[str | None] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="uncategorized")
    url: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(Text)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    store: Mapped[Store] = relationship(back_populates="products")
    price_snapshots: Mapped[list["PriceSnapshot"]] = relationship(back_populates="product")


class Snapshot(Base):
    """Satu kali pengambilan data (run). Biasanya sekali sehari."""

    __tablename__ = "snapshots"

    id: Mapped[int] = mapped_column(BigIntPK, Identity(always=False), primary_key=True, autoincrement=True)
    scraped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    notes: Mapped[str | None] = mapped_column(Text)


class PriceSnapshot(Base):
    """Harga & stok satu produk pada satu snapshot."""

    __tablename__ = "price_snapshots"
    __table_args__ = (
        UniqueConstraint("snapshot_id", "product_id", name="uq_snapshot_product"),
        Index("ix_pricesnap_product", "product_id"),
        Index("ix_pricesnap_snapshot", "snapshot_id"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, Identity(always=False), primary_key=True, autoincrement=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("snapshots.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    list_price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    in_stock: Mapped[bool | None] = mapped_column(Boolean)
    raw_stock_text: Mapped[str | None] = mapped_column(Text)

    snapshot: Mapped[Snapshot] = relationship()
    product: Mapped[Product] = relationship(back_populates="price_snapshots")
