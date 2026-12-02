"""Dasar scraper Playwright (browser headless) untuk situs yang merender via JS.

Siklus hidup browser dibuka sekali per toko (bukan per halaman) agar hemat
sumber daya; setiap kategori membuka tab baru di context yang sama.
"""

from __future__ import annotations

import logging

from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout, sync_playwright

from price_tracker.config import CategoryConfig
from price_tracker.scraping.base import BaseScraper, ScrapeResult, ScrapedProduct

log = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

NAV_TIMEOUT_MS = 60_000
SETTLE_WAIT_MS = 4_000  # jeda tambahan agar JS selesai merender


class PlaywrightScraper(BaseScraper):
    """Kelola browser sekali; subclass menyediakan cara parsing halaman."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._pw = None
        self._browser = None
        self._context = None

    # ------------------------------------------------------- lifecycle browser

    def _ensure_browser(self) -> None:
        if self._browser is not None:
            return
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        self._context = self._browser.new_context(
            user_agent=USER_AGENT,
            viewport={"width": 1440, "height": 900},
            locale="en-US",
        )
        self._context.set_default_timeout(NAV_TIMEOUT_MS)

    def _close_browser(self) -> None:
        for closer in (self._context, self._browser):
            try:
                if closer is not None:
                    closer.close()
            except Exception as exc:  # noqa: BLE001
                log.debug("cleanup browser: %s", exc)
        if self._pw is not None:
            try:
                self._pw.stop()
            except Exception as exc:  # noqa: BLE001
                log.debug("stop playwright: %s", exc)
        self._pw = self._browser = self._context = None

    def scrape_all(self) -> ScrapeResult:
        try:
            self._ensure_browser()
            return super().scrape_all()
        finally:
            self._close_browser()

    # --------------------------------------------------------------- navigation

    def _goto(self, page: Page, url: str) -> bool:
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
        except PlaywrightTimeout:
            log.warning("[%s] timeout navigasi ke %s", self.store.slug, url)
            return False
        except Exception as exc:  # noqa: BLE001
            log.warning("[%s] gagal navigasi ke %s: %s", self.store.slug, url, exc)
            return False
        # Beri waktu untuk render JS; lebih aman daripada wait_until="networkidle".
        page.wait_for_timeout(SETTLE_WAIT_MS)
        return True

    def _scroll_page(self, page: Page, rounds: int = 8) -> None:
        """Scroll progresif untuk memicu lazy-load & infinite scroll."""
        for _ in range(rounds):
            page.mouse.wheel(0, 1400)
            page.wait_for_timeout(700)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(500)

    # ------------------------------------------------------- API untuk subclass

    def parse_page(self, page: Page, category: CategoryConfig) -> list[ScrapedProduct]:
        """Override: ekstrak daftar produk dari halaman yang sudah termuat."""
        raise NotImplementedError

    def scrape_category(self, category: CategoryConfig) -> ScrapeResult:
        result = ScrapeResult()
        self._ensure_browser()
        assert self._context is not None

        page = self._context.new_page()
        try:
            seen_keys: set[str] = set()
            products: list[ScrapedProduct] = []

            for page_no in range(1, self.max_pages + 1):
                url = self.page_url(category, page_no)
                if not self._goto(page, url):
                    result.errors.append(f"[{self.store.slug}] gagal memuat {url}")
                    break
                self._scroll_page(page)

                page_products = self.parse_page(page, category)
                new_ones = [p for p in page_products if p.product_key not in seen_keys]
                for p in new_ones:
                    seen_keys.add(p.product_key)
                products.extend(new_ones)

                log.debug(
                    "[%s] %s hal.%d: %d produk (baru %d)",
                    self.store.slug, category.key, page_no, len(page_products), len(new_ones),
                )
                if not new_ones:
                    break  # tidak ada produk baru → selesai paginasi
                if page_no < self.max_pages:
                    self.polite_wait()

            if not products and not result.errors:
                result.errors.append(
                    f"[{self.store.slug}] 0 produk terdeteksi di {category.listing_url}"
                )
            result.products = products
            return result
        finally:
            page.close()

    def page_url(self, category: CategoryConfig, page_no: int) -> str:
        """URL halaman ke-N; override bila toko punya format paginasi khusus."""
        if page_no == 1:
            return category.listing_url
        separator = "&" if "?" in category.listing_url else "?"
        return f"{category.listing_url}{separator}p={page_no}"
