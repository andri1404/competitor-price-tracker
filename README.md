# 📊 Price Tracker — Pemantau Harga Pesaing

Sistem pemantauan harga pesaing untuk toko online jam tangan mewah & barang
kulit. Mengumpulkan **nama produk, harga, dan status stok** dari 3 toko
pesaing terkenal setiap hari, menyimpannya sebagai **snapshot harian** di
**PostgreSQL**, menyajikannya lewat **REST API FastAPI**, dan menghasilkan
**laporan Excel** yang menyoroti penurunan harga, produk baru, dan barang
yang habis terjual.

> 🌐 **Demo publik:** versi cloud (Vercel + Neon + GitHub Actions) ada di
> [DEPLOY.md](DEPLOY.md) — API live, dashboard web, dan scrape terjadwal
> tanpa server sendiri. Teks ringkasan untuk portofolio/Upwork di
> [UPWORK.md](UPWORK.md).

## Toko yang dipantau

| Slug | Toko | Kategori | Metode |
|---|---|---|---|
| `tissot` | Tissot (tissotwatches.com) | Jam tangan | Playwright (halaman JS) |
| `montblanc` | Montblanc (montblanc.com) | Jam tangan + barang kulit | HTTP (data JSON tertanam) |
| `watches_com` | Watches.com | Jam tangan pria & wanita | Playwright (halaman JS) |

> **Catatan:** Jomashop sempat diuji namun situsnya memasang proteksi bot
> aktif (Cloudflare/Forter) yang memblokir akses data. Pilih toko di atas
> karena stabil dan dapat diandalkan untuk pemantauan harian.

---

## Arsitektur

```
config/sites.yaml            daftar toko & kategori (tanpa perlu ubah kode)
      │
      ▼
price_tracker scrape         pipeline: scraper → pembersihan → snapshot
      │                                     │
      ├──► PostgreSQL (pgsql/ portabel)     │
      │      stores / products /            │
      │      snapshots / price_snapshots    │
      ▼                                     ▼
price_tracker serve          price_tracker report
REST API (FastAPI)           laporan Excel (.xlsx)
:8100/api/...                output/laporan_harga_*.xlsx
```

- **Snapshot**: setiap run scrape membuat satu snapshot berisi harga & stok
  SEMUA produk. Membandingkan snapshot terbaru vs sebelumnya menghasilkan
  daftar penurunan/kenaikan harga, produk baru, dan stok habis.
- **PostgreSQL portabel** terpasang di folder `pgsql/` (tanpa installer,
  tanpa hak admin), berjalan di port **5433**.

---

## Setup awal (sekali saja)

Prasyarat: Python 3.12+ terpasang.

```bash
cd D:\project\scraper

# 1. Virtual environment + dependencies
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt -r requirements-scrape.txt
.venv\Scripts\python -m playwright install chromium

# 2. Unduh & siapkan PostgreSQL portabel (lihat catatan di bawah)
bash scripts/setup_pg.sh

# 3. Salin konfigurasi lalu sesuaikan (password dsb.)
copy .env.example .env

# 4. Buat tabel di database
.venv\Scripts\python -m price_tracker init-db
```

Catatan langkah 2: `scripts/setup_pg.sh` mengunduh binary PostgreSQL 17
(~350 MB) ke `.work/pgsql.zip`, mengekstraknya ke `pgsql/`, membuat cluster
data di `pgsql-data/`, menyalakan server di port **5433**, dan membuat
database `price_tracker`. Skrip ini aman dijalankan berulang.

## Penggunaan harian

```bash
# Nyalakan database (kalau belum nyala)
scripts\start_db.bat            # atau: .venv\Scripts\python -m price_tracker db start

# Scrape semua toko + buat laporan Excel otomatis
.venv\Scripts\python -m price_tracker scrape

# Scrape toko tertentu saja
.venv\Scripts\python -m price_tracker scrape --stores tissot montblanc

# Buat ulang laporan Excel dari data terakhir (tanpa scraping)
.venv\Scripts\python -m price_tracker report

# Matikan database
scripts\stop_db.bat
```

### Penjadwalan otomatis (Windows Task Scheduler)

```bash
# Pasang jadwal scrape setiap hari pukul 06:30
.venv\Scripts\python -m price_tracker schedule install --time 06:30

# Cek status jadwal
.venv\Scripts\python -m price_tracker schedule status

# Hapus jadwal
.venv\Scripts\python -m price_tracker schedule uninstall
```

Cara kerja: tugas `PriceTrackerDailyScrape` menjalankan
`scripts\run_daily_scrape.bat` setiap hari. Fitur **StartWhenAvailable**
aktif — bila komputer mati/tertidur pada jam jadwal, scrape berjalan
otomatis begitu komputer menyala. Bila database sedang mati, pipeline
menyalakannya sendiri sebelum scraping. Output tercatat di
`logs/schedule_run.log`, laporan Excel tersimpan di `output/`.

Jalankan manual kapan saja (tanpa menunggu jadwal):

```bash
schtasks /Run /TN PriceTrackerDailyScrape
```

---

## REST API

```bash
.venv\Scripts\python -m price_tracker serve        # default port dari .env (8100)
```

Dokumentasi interaktif otomatis:
- **Swagger UI**: http://localhost:8100/docs
- **ReDoc**: http://localhost:8100/redoc

### Endpoint utama

| Endpoint | Keterangan |
|---|---|
| `GET /health` | Status layanan & koneksi database |
| `GET /api/summary` | Ringkasan per toko: jumlah produk, penurunan/kenaikan harga, stok habis |
| `GET /api/stores` | Daftar toko yang dipantau |
| `GET /api/products` | Katalog terkini; filter `?store=&category=&search=&in_stock=&order_by=price_asc&page=&page_size=` |
| `GET /api/products/{id}` | Detail satu produk |
| `GET /api/products/{id}/history` | Riwayat harga & stok (time series) |
| `GET /api/changes/price-drops` | Produk yang **harga turun** sejak snapshot sebelumnya |
| `GET /api/changes/price-rises` | Produk yang harga naik |
| `GET /api/changes/new-products` | **Produk baru** pertama kali terlihat |
| `GET /api/changes/out-of-stock` | Produk **stok habis** (`just_went_out` = baru saja habis) |

### Contoh

```bash
# 10 penurunan harga terbesar
curl "http://localhost:8100/api/changes/price-drops?limit=10"

# Cari "Gentleman" di katalog
curl "http://localhost:8100/api/products?search=gentleman"

# Riwayat harga produk #42
curl "http://localhost:8100/api/products/42/history"
```

Contoh respons `price-drops`:

```json
{
  "product_id": 42,
  "store_name": "Montblanc",
  "name": "Montblanc Star Legacy Small Second 36 mm",
  "old_price": 2900.00,
  "new_price": 2320.00,
  "diff": 580.00,
  "diff_pct": 20.0,
  "old_at": "2025-01-01T06:30:00+00:00",
  "new_at": "2025-01-02T06:30:00+00:00"
}
```

### Autentikasi (opsional)

Isi `API_KEY=rahasia-anda` di `.env`, lalu setiap request harus menyertakan
header `X-API-Key: rahasia-anda`. Kosongkan untuk API terbuka jaringan lokal.

---

## Laporan Excel

Setiap scrape menghasilkan `output/laporan_harga_YYYY-MM-DD_HHMM.xlsx`
dengan sheet:

| Sheet | Isi | Sorotan |
|---|---|---|
| **Ringkasan** | Statistik per toko | angka penurunan harga merah |
| **Penurunan Harga** | Harga lama → baru, selisih Rp/%, tanggal | baris merah muda |
| **Kenaikan Harga** | Harga lama → baru | baris kuning |
| **Produk Baru** | Produk pertama kali terlihat | baris hijau muda |
| **Stok Habis** | Produk tidak tersedia, penanda "baru saja habis" | baris oranye |
| **Semua Produk** | Snapshot terbaru lengkap | autofilter |

---

## Menambah / mengganti toko pesaing

1. Tambahkan entri di `config/sites.yaml`:

```yaml
  - slug: toko_baru
    name: Toko Baru
    base_url: https://www.tokobaru.com
    engine: playwright          # atau http bila halamannya dirender server
    currency: USD
    categories:
      - key: watches
        name: Jam Tangan
        listing_url: https://www.tokobaru.com/watches
```

2. Buat adapter `price_tracker/scraping/toko_baru.py` dengan selector
   halaman tersebut, lalu daftarkan di
   `price_tracker/scraping/registry.py`.
   Gunakan perintah bantu untuk melihat HTML ter-render:

   ```bash
   .venv\Scripts\python -m price_tracker inspect toko_baru watches
   ```

---

## Struktur proyek

```
scraper/
├── .env                       kredensial & pengaturan (jangan di-commit)
├── .env.example               contoh konfigurasi
├── config/sites.yaml          daftar toko & kategori
├── price_tracker/
│   ├── cli.py                 perintah: scrape/report/serve/db/schedule/inspect
│   ├── pipeline.py            orkestrasi scrape → bersihkan → snapshot
│   ├── changes.py             query analisis (dipakai API & laporan)
│   ├── reports.py             generator laporan Excel
│   ├── api.py                 REST API FastAPI
│   ├── models.py              skema tabel PostgreSQL
│   └── scraping/
│       ├── montblanc.py       adapter HTTP (data JSON tertanam)
│       ├── tissot.py          adapter Playwright
│       ├── watches_com.py     adapter Playwright (Shopify)
│       ├── cleaning.py        normalisasi nama/parse harga/stok
│       └── registry.py        pemetaan slug toko → adapter
├── scripts/                   setup_pg.sh, start/stop_db.bat
├── tests/                     unit test (pytest)
├── output/                    laporan Excel
└── logs/                       log harian
```

## Pengujian

```bash
.venv\Scripts\python -m pytest tests/ -q
```

## Catatan etika & legalitas

- Scraper hanya membaca **halaman katalog publik**, dengan jeda antar-request
  (default 2 detik, atur via `SCRAPE_DELAY_SECONDS`) agar tidak membebani
  server toko pesaing.
- Hormaki `robots.txt` dan syarat layanan masing-masing situs; data hanya
  untuk **analisis harga internal** tim Anda, bukan untuk dipublikasikan
  ulang.
- Jangan menambahkan toko yang secara eksplisit melarang pengambilan data
  otomatis. Bila sebuah situs memasang proteksi bot, itu sinyal kuat untuk
  tidak di-scrape (contoh: Jomashop).

## Troubleshooting

| Gejala | Solusi |
|---|---|
| `Database tidak bisa dihubungi` | Jalankan `scripts\start_db.bat` atau `python -m price_tracker db start` |
| `0 produk terdeteksi` untuk satu toko | Situs mungkin mengubah struktur HTML; jalankan `python -m price_tracker inspect <slug> <kategori>` dan sesuaikan selector adapter |
| Scrape lambat | Turunkan `MAX_PAGES_PER_CATEGORY` atau naikkan jeda; Playwright memang lebih lambat dari HTTP |
| Playwright error browser not found | Jalankan `.venv\Scripts\python -m playwright install chromium` |
