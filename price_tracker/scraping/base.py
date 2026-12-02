"""Kelas dasar scraper dan struktur data hasil scraping."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from price_tracker.config import CategoryConfig, StoreConfig

log = logging.getLogger(__name__)


@dataclass
class ScrapedProduct:
    """Satu produk hasil scraping (belum masuk database)."""

    store_slug: str
    category: str
    product_key: str
    name: str
    url: str | None = None
    brand: str | None = None
    price: float | None = None
    list_price: float | None = None
    currency: str = "USD"
    in_stock: bool | None = None
    raw_stock_text: str | None = None
    image_url: str | None = None


@dataclass
class ScrapeResult:
    """Hasil satu kategori atau satu toko, termasuk error agar run tetap lanjut."""

    products: list[ScrapedProduct] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


class BaseScraper(ABC):
    """Interface yang diimplementasikan setiap adapter toko."""

    def __init__(self, store: StoreConfig, delay_seconds: float = 2.0, max_pages: int = 3):
        self.store = store
        self.delay_seconds = delay_seconds
        self.max_pages = max_pages

    @abstractmethod
    def scrape_category(self, category: CategoryConfig) -> ScrapeResult:
        """Ambil semua produk dari satu kategori."""

    def scrape_all(self) -> ScrapeResult:
        """Ambil semua kategori toko ini; kategori yang gagal tidak menghentikan lainnya."""
        result = ScrapeResult()
        for cat in self.store.categories:
            log.info("[%s] scraping kategori '%s' -> %s", self.store.slug, cat.key, cat.listing_url)
            try:
                cat_result = self.scrape_category(cat)
                result.products.extend(cat_result.products)
                result.errors.extend(cat_result.errors)
                log.info(
                    "[%s] kategori '%s': %d produk, %d error",
                    self.store.slug,
                    cat.key,
                    len(cat_result.products),
                    len(cat_result.errors),
                )
            except Exception as exc:  # noqa: BLE001 - run harus tetap lanjut
                msg = f"[{self.store.slug}] kategori '{cat.key}' gagal total: {exc}"
                log.exception(msg)
                result.errors.append(msg)
        return result

    def polite_wait(self) -> None:
        """Jeda antar-request agar tidak membebani server pesaing."""
        import time

        if self.delay_seconds > 0:
            time.sleep(self.delay_seconds)
