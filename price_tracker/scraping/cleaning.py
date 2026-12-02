"""Pembersihan & normalisasi data hasil scraping.

Semua fungsi di sini murni (tanpa I/O) sehingga mudah diuji.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

_WHITESPACE = re.compile(r"\s+")
_PRICE_CLEAN = re.compile(r"[^\d.,\-]")
_DOTS_COMMAS = re.compile(r"[.,]")

# Kata kunci status stok (kecil semua saat dicocokkan).
_OUT_OF_STOCK_WORDS = (
    "sold out",
    "out of stock",
    "unavailable",
    "not available",
    "out of stock.",
    "stok habis",
    "no longer available",
)
_IN_STOCK_WORDS = (
    "add to cart",
    "add to bag",
    "in stock",
    "available",
    "buy now",
    "order now",
)


def normalize_name(raw: str | None) -> str:
    """Rapikan nama produk: unicode normal, tanpa spasi ganda, tanpa spasi di ujung."""
    if not raw:
        return ""
    text = unicodedata.normalize("NFKC", raw)
    text = _WHITESPACE.sub(" ", text).strip()
    # Buang karakter kontrol yang tidak terlihat.
    text = "".join(ch for ch in text if ch.isprintable())
    return text


def parse_price(raw: str | float | int | None) -> float | None:
    """Ubah teks harga apa pun menjadi float; None bila tidak bisa.

    Contoh yang didukung:
      "$1,295.00"  -> 1295.00
      "1.295,00"   -> 1295.00 (format Eropa)
      "USD 899"     -> 899.0
      "1 250,-"     -> 1250.0
    """
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return None
        return value if value == value and value not in (float("inf"), float("-inf")) else None

    text = str(raw).strip()
    if not text:
        return None

    cleaned = _PRICE_CLEAN.sub("", text).strip()
    if cleaned.startswith("-") or cleaned.startswith(".-"):
        return None  # harga tidak mungkin negatif; anggap artefak parsing
    cleaned = cleaned.strip(".,-")
    if not cleaned or not _DOTS_COMMAS.search(cleaned) and not any(c.isdigit() for c in cleaned):
        return None

    # Hilankan pemisah ribuan; tangani format US (1,295.00) dan EU (1.295,00).
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            # 1.295,00 -> EU
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            # 1,295.00 -> US
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        head, tail = cleaned.rsplit(",", 1)
        if len(tail) == 2 and head and any(ch.isdigit() for ch in head):
            # "1.250,99" sudah ditangani; ini kasus "1250,99"
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")

    try:
        return round(float(cleaned), 2)
    except ValueError:
        return None


def parse_stock(raw_text: str | None, default: bool | None = None) -> bool | None:
    """Tentukan status stok dari teks tombol/label; None bila tak terdeteksi."""
    if raw_text is None:
        return default
    text = normalize_name(raw_text).lower()
    if not text:
        return default
    for word in _OUT_OF_STOCK_WORDS:
        if word in text:
            return False
    for word in _IN_STOCK_WORDS:
        if word in text:
            return True
    # "Only 3 left in stock" -> masih ada stok
    if re.search(r"\b(\d+)\s+(left|tersisa)\b", text):
        return True
    return default


def make_product_key(*, sku: str | None = None, url: str | None = None, name: str | None = None) -> str:
    """Kunci produk yang stabil antar-run.

    Prioritas: SKU > path URL (slug) > hash nama yang dinormalisasi.
    """
    if sku:
        return _WHITESPACE.sub("", sku)[:255]
    if url:
        path = url.split("?")[0].rstrip("/")
        slug = path.rsplit("/", 1)[-1]
        if slug:
            return slug[:255]
    if name:
        norm = normalize_name(name).lower()
        if norm:
            return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:32]
    raise ValueError("Tidak bisa membuat product_key: butuh salah satu dari sku/url/name")


def absolute_url(href: str | None, base_url: str) -> str | None:
    """Lengkapi URL relatif dengan base_url toko."""
    if not href:
        return None
    href = href.strip()
    if href.startswith(("http://", "https://")):
        return href
    if href.startswith("//"):
        return "https:" + href
    if href.startswith("/"):
        return base_url.rstrip("/") + href
    return base_url.rstrip("/") + "/" + href


def dedupe(products: list) -> list:
    """Buang duplikat berdasarkan product_key (yang pertama menang)."""
    seen: set[str] = set()
    out = []
    for p in products:
        if p.product_key in seen:
            continue
        seen.add(p.product_key)
        out.append(p)
    return out
