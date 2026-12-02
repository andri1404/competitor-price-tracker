"""Scraper Watches.com (retailer jam terkenal, Shopify) via Playwright.

Struktur katalog terverifikasi (mis. /collections/mens-watches):
- kartu produk : ``.grid-product``
- nama         : ``.grid-product__title``
- harga        : ``.grid-product__price``
- SKU          : elemen ``[data-sku]`` (snippet review) atau handle URL produk
- URL produk   : ``a[href]`` pertama di kartu
- paginasi     : ``?page=N`` (standar Shopify)
- status stok  : badge "Sold out" bila ada; jika ada harga tanpa badge → tersedia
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
    parse_stock,
)
from price_tracker.scraping.playwright_base import PlaywrightScraper

log = logging.getLogger(__name__)


class WatchesComScraper(PlaywrightScraper):
    """Adapter khusus Watches.com."""

    def page_url(self, category: CategoryConfig, page_no: int) -> str:
        if page_no == 1:
            return category.listing_url
        separator = "&" if "?" in category.listing_url else "?"
        return f"{category.listing_url}{separator}page={page_no}"

    def parse_page(self, page: Page, category: CategoryConfig) -> list:
        from price_tracker.scraping.base import ScrapedProduct

        products = []
        cards = page.query_selector_all(".grid-product")
        log.debug("[watches_com] %d kartu terdeteksi", len(cards))

        for card in cards:
            name_el = card.query_selector(".grid-product__title")
            name = normalize_name(name_el.inner_text()) if name_el else None
            if not name:
                continue

            price_el = card.query_selector(".grid-product__price")
            price = parse_price(price_el.inner_text()) if price_el else None

            # Harga coret (list price) pada item diskon, bila ditampilkan.
            strike_el = card.query_selector("[class*='compare'], del, s")
            list_price = parse_price(strike_el.inner_text()) if strike_el else None
            if list_price is not None and price is not None and list_price <= price:
                list_price = None

            link_el = card.query_selector("a[href]")
            href = link_el.get_attribute("href") if link_el else None
            url = absolute_url(href, self.store.base_url)

            # SKU: elemen snippet review membawa data-sku "handle;SKU;id"
            sku = None
            sku_el = card.query_selector("[data-sku]")
            if sku_el is not None:
                raw = (sku_el.get_attribute("data-sku") or "").split(";")
                sku = raw[0].strip() or None

            image_url = None
            img = card.query_selector("img")
            if img is not None:
                image_url = (
                    img.get_attribute("data-src")
                    or img.get_attribute("data-srcset")
                    or img.get_attribute("src")
                )
                if image_url and " " in image_url:  # srcset multi-ukuran
                    image_url = image_url.split(" ")[0].split(",")[-1].strip()

            # Status stok: teks kartu dipindai kata kunci sold out.
            card_text = card.inner_text()
            in_stock = parse_stock(card_text, default=(True if price is not None else None))

            products.append(
                ScrapedProduct(
                    store_slug=self.store.slug,
                    category=category.key,
                    product_key=make_product_key(sku=sku, url=url, name=name),
                    name=name,
                    url=url,
                    price=price,
                    list_price=list_price,
                    currency=self.store.currency,
                    in_stock=in_stock,
                    raw_stock_text=normalize_name(card_text)[:120] if card_text else None,
                    image_url=absolute_url(image_url, self.store.base_url) if image_url else None,
                )
            )
        return products
