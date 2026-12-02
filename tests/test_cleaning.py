"""Test pembersihan data (fungsi murni, tanpa I/O)."""

import pytest

from price_tracker.scraping.cleaning import (
    absolute_url,
    dedupe,
    make_product_key,
    normalize_name,
    parse_price,
    parse_stock,
)


class TestParsePrice:
    def test_dolar_us(self):
        assert parse_price("$1,295.00") == 1295.00

    def test_dolar_tanpa_desimal(self):
        assert parse_price("$899") == 899.0

    def test_format_eropa(self):
        assert parse_price("1.295,00") == 1295.00

    def test_teks_bersimbol(self):
        assert parse_price("USD 1 250,-") == 1250.00

    def test_angka_langsung(self):
        assert parse_price(490) == 490.0

    def test_none_dan_kosong(self):
        assert parse_price(None) is None
        assert parse_price("") is None
        assert parse_price("N/A") is None

    def test_teks_bukan_harga(self):
        assert parse_price("Read more") is None

    def test_negatif_diabaikan(self):
        assert parse_price("$-50") is None


class TestParseStock:
    def test_in_stock(self):
        assert parse_stock("Add to cart") is True
        assert parse_stock("IN STOCK") is True

    def test_out_of_stock(self):
        assert parse_stock("Sold Out") is False
        assert parse_stock("Out of stock") is False

    def test_stok_terbatas(self):
        assert parse_stock("Only 2 left in stock") is True

    def test_tak_terdeteksi(self):
        assert parse_stock("lihat detail") is None

    def test_none_default(self):
        assert parse_stock(None, default=True) is True


class TestNormalizeName:
    def test_spasi_ganda(self):
        assert normalize_name("  Tissot   Gentleman   Automatic ") == "Tissot Gentleman Automatic"

    def test_karakter_kontrol(self):
        assert normalize_name("Jam\u200b Tangan") == "Jam Tangan"

    def test_kosong(self):
        assert normalize_name(None) == ""
        assert normalize_name("") == ""


class TestProductKey:
    def test_sku_diutamakan(self):
        assert make_product_key(sku="AB123", url="https://x.com/y", name="Z") == "AB123"

    def test_url_slug(self):
        key = make_product_key(url="https://www.jomashop.com/tissot-gentleman.html?ref=1")
        assert key == "tissot-gentleman.html"

    def test_hash_nama(self):
        key1 = make_product_key(name=" Tissot Gentleman ")
        key2 = make_product_key(name="tissot  gentleman")
        assert key1 == key2  # normalisasi membuat kunci stabil

    def test_gagal_tanpa_semua(self):
        with pytest.raises(ValueError):
            make_product_key()


class TestAbsoluteUrl:
    def test_relatif(self):
        assert absolute_url("/p/123", "https://toko.com") == "https://toko.com/p/123"

    def test_penuh(self):
        assert absolute_url("https://a.com/x", "https://b.com") == "https://a.com/x"

    def test_protokol_relatif(self):
        assert absolute_url("//cdn.com/img.jpg", "https://toko.com") == "https://cdn.com/img.jpg"


class TestDedupe:
    def test_buang_duplikat(self):
        from price_tracker.scraping.base import ScrapedProduct

        def p(key):
            return ScrapedProduct(store_slug="s", category="watches",
                                  product_key=key, name=key)

        items = [p("a"), p("b"), p("a")]
        out = dedupe(items)
        assert [o.product_key for o in out] == ["a", "b"]
