"""Scraper Montblanc (montblanc.com) — HTTP biasa, tanpa browser.

Situs Montblanc (Salesforce Commerce Cloud) menyematkan data produk dalam
atribut ``data-tracking-event-payload`` pada setiap kartu produk dalam format
JSON (ter-escape HTML). Karena halaman dirender di server, cukup pakai
requests + BeautifulSoup — cepat dan hemat dibanding browser.

Setiap payload produk berbentuk::

    {"ecommerce": {"currency": "USD", "items": [{
        "item_id": "MB224689VG",
        "item_name": "Small Travel Pouch in Sartorial Leather",
        "item_brand": "mtb",
        "item_available": "available",
        "price": 490,
        "product_image_url": "https://..."
    }]}}
"""

from __future__ import annotations

import html as html_lib
import json
import logging

import requests
from bs4 import BeautifulSoup

from price_tracker.scraping.base import BaseScraper, ScrapeResult, ScrapedProduct
from price_tracker.scraping.cleaning import (
    absolute_url,
    make_product_key,
    normalize_name,
    parse_price,
)

log = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Jumlah produk per halaman kategori Montblanc (terverifikasi: 24/halaman).
PAGE_SIZE = 24


class MontblancScraper(BaseScraper):
    """Ambil produk dari listing kategori Montblanc."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
        )

    # ---------------------------------------------------------------- helpers

    def _fetch(self, url: str) -> str | None:
        """GET satu halaman dengan retry sederhana."""
        for attempt in range(3):
            try:
                resp = self._session.get(url, timeout=30)
                if resp.status_code == 200:
                    return resp.text
                log.warning("[montblanc] HTTP %s untuk %s (percobaan %d)", resp.status_code, url, attempt + 1)
            except requests.RequestException as exc:
                log.warning("[montblanc] gagal fetch %s: %s", url, exc)
            self.polite_wait()
        return None

    def _parse_products(self, html: str, category_key: str) -> list[ScrapedProduct]:
        soup = BeautifulSoup(html, "lxml")
        products: list[ScrapedProduct] = []
        seen: set[str] = set()

        for tile in soup.select("[data-tracking-event-payload]"):
            raw_payload = tile.get("data-tracking-event-payload", "")
            if '"ecommerce"' not in raw_payload or '"items"' not in raw_payload:
                continue  # payload non-produk (menu, header, dsb.)

            try:
                payload = json.loads(html_lib.unescape(raw_payload))
            except json.JSONDecodeError:
                log.debug("[montblanc] payload JSON tidak valid, dilewati")
                continue

            items = (payload.get("ecommerce") or {}).get("items") or []
            if not items:
                continue
            item = items[0]

            name = normalize_name(item.get("item_name"))
            if not name:
                continue

            key = make_product_key(
                sku=item.get("item_id") or item.get("item_reference"),
                url=None,
                name=name,
            )
            # Payload yang sama menempel di beberapa elemen dalam satu kartu
            # (tile + link); cukup sekali per produk.
            if key in seen:
                continue
            seen.add(key)

            # URL & gambar: dari JSON, atau dari link di dalam tile.
            url = absolute_url(tile.select_one("a[href]")["href"] if tile.select_one("a[href]") else None,
                               self.store.base_url)
            image_url = item.get("product_image_url")
            if image_url and image_url.startswith("/"):
                image_url = absolute_url(image_url, self.store.base_url)

            available_raw = (item.get("item_available") or "").strip().lower()
            in_stock: bool | None
            if available_raw in ("available", "in_stock", "in stock"):
                in_stock = True
            elif available_raw in ("not_available", "unavailable", "not available", "sold_out", "out_of_stock"):
                in_stock = False
            else:
                in_stock = None

            # Harga coret (list price) jika ada di dalam tile.
            list_price = None
            strike = tile.select_one(".strike-through, s, del")
            if strike:
                list_price = parse_price(strike.get_text(" ", strip=True))
                # Harga coret harus lebih tinggi dari harga jual agar masuk akal.
                if list_price is not None and item.get("price") and list_price <= float(item["price"]):
                    list_price = None

            products.append(
                ScrapedProduct(
                    store_slug=self.store.slug,
                    category=category_key,
                    product_key=key,
                    name=name,
                    brand=(item.get("item_brand") or None),
                    url=url,
                    price=parse_price(item.get("price")),
                    list_price=list_price,
                    currency=(payload["ecommerce"].get("currency") or self.store.currency),
                    in_stock=in_stock,
                    raw_stock_text=available_raw or None,
                    image_url=image_url,
                )
            )
        return products

    # ------------------------------------------------------------------ main

    def scrape_category(self, category) -> ScrapeResult:
        result = ScrapeResult()
        all_keys: set[str] = set()
        products: list[ScrapedProduct] = []

        for page in range(1, self.max_pages + 1):
            url = category.listing_url
            if page > 1:
                separator = "&" if "?" in url else "?"
                url = f"{url}{separator}start={(page - 1) * PAGE_SIZE}"

            html = self._fetch(url)
            if html is None:
                result.errors.append(f"[montblanc] tidak bisa memuat {url}")
                break

            page_products = self._parse_products(html, category.key)
            new_products = [p for p in page_products if p.product_key not in all_keys]
            for p in new_products:
                all_keys.add(p.product_key)
            products.extend(new_products)

            log.debug("[montblanc] %s halaman %d: %d produk baru", category.key, page, len(new_products))
            if not new_products:
                break  # tidak ada lagi data → selesai
            if page < self.max_pages:
                self.polite_wait()

        if not products and not result.errors:
            result.errors.append(f"[montblanc] 0 produk terdeteksi di {category.listing_url}")
        result.products = products
        return result
