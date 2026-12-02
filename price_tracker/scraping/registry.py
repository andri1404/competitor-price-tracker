"""Registry: bangun scraper sesuai konfigurasi sites.yaml."""

from __future__ import annotations

from price_tracker.config import Settings, StoreConfig, settings as global_settings
from price_tracker.scraping.base import BaseScraper
from price_tracker.scraping.montblanc import MontblancScraper
from price_tracker.scraping.tissot import TissotScraper
from price_tracker.scraping.watches_com import WatchesComScraper

# Adapter khusus per slug toko (lihat config/sites.yaml).
_BY_SLUG: dict[str, type[BaseScraper]] = {
    "montblanc": MontblancScraper,
    "tissot": TissotScraper,
    "watches_com": WatchesComScraper,
}


def build_scraper(store: StoreConfig, cfg: Settings | None = None) -> BaseScraper:
    """Kembalikan instance scraper untuk satu toko."""
    cfg = cfg or global_settings
    cls = _BY_SLUG.get(store.slug)
    if cls is None:
        raise ValueError(
            f"Tidak ada adapter untuk toko '{store.slug}'. "
            f"Yang tersedia: {', '.join(sorted(_BY_SLUG))}"
        )
    return cls(
        store=store,
        delay_seconds=cfg.scrape_delay_seconds,
        max_pages=cfg.max_pages_per_category,
    )
