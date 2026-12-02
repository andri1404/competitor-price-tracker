"""Scraper Tissot (tissotwatches.com) via Playwright.

Struktur katalog terverifikasi (halaman /en-us/collection.html):
- kartu produk : ``a.product-tile``
- SKU stabil   : atribut ``data-product-tile-link`` (mis. T1254171703100)
- nama         : ``.ti-product-name``
- harga        : ``.ti-price-sales``
- URL produk   : ``href`` kartu, mis. ``/en-us/T1254171703100.html``
- status stok  : tidak ditampilkan di listing → ``in_stock=None`` (jujur)

Harga di katalog Tissot dimuat lazy saat scroll, sehingga scraper melakukan
scroll progresif sebelum membaca DOM.
"""

from __future__ import annotations

import logging

from playwright.sync_api import Page

from price_tracker.config import CategoryConfig
from price_tracker.scraping.cleaning import (
    absolute_url,
    make_product_key,
    normalize_name,
    parse_price,
)
from price_tracker.scraping.playwright_base import PlaywrightScraper

log = logging.getLogger(__name__)


class TissotScraper(PlaywrightScraper):
    """Adapter khusus Tissot."""

    def page_url(self, category: CategoryConfig, page_no: int) -> str:
        # Katalog Tissot adalah infinite-scroll; satu halaman per kategori.
        return category.listing_url

    def parse_page(self, page: Page, category: CategoryConfig) -> list:
        from price_tracker.scraping.base import ScrapedProduct

        products = []
        tiles = page.query_selector_all("a.product-tile")
        log.debug("[tissot] %d tile terdeteksi", len(tiles))

        for tile in tiles:
            sku = tile.get_attribute("data-product-tile-link")
            href = tile.get_attribute("href")

            name_el = tile.query_selector(".ti-product-name")
            name = normalize_name(name_el.inner_text()) if name_el else None
            if not name:
                continue

            price_el = tile.query_selector(".ti-price-sales") or tile.query_selector(
                ".ti-product-price-inner"
            )
            price = parse_price(price_el.inner_text()) if price_el else None

            strike_el = tile.query_selector("[class*='strike'], del, s")
            list_price = parse_price(strike_el.inner_text()) if strike_el else None
            if list_price is not None and price is not None and list_price <= price:
                list_price = None

            img = tile.query_selector("img")
            image_url = None
            if img is not None:
                image_url = img.get_attribute("data-src") or img.get_attribute("src")

            products.append(
                ScrapedProduct(
                    store_slug=self.store.slug,
                    category=category.key,
                    product_key=make_product_key(sku=sku, url=absolute_url(href, self.store.base_url), name=name),
                    name=name,
                    url=absolute_url(href, self.store.base_url),
                    price=price,
                    list_price=list_price,
                    currency=self.store.currency,
                    in_stock=None,  # listing Tissot tidak menampilkan status stok
                    image_url=absolute_url(image_url, self.store.base_url) if image_url else None,
                )
            )
        return products
