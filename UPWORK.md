# 📝 Teks untuk Profil Upwork

Ringkasan proyek siap tempel (Bahasa Inggris + Indonesia).

## Versi Bahasa Inggris (untuk profile/overview)

> **Competitor Price Intelligence Platform** — full-stack data pipeline that
> monitors 3 competitor e-commerce stores (luxury watches & leather goods):
> Playwright/HTTP scrapers → data cleaning → daily snapshots in PostgreSQL →
> REST API (FastAPI + auto Swagger docs) → Excel reports highlighting price
> drops, new products, and out-of-stock items.
>
> Deployed as a modern serverless stack: **GitHub Actions** runs the daily
> scrape (cron), **Neon PostgreSQL** stores the price history, **Vercel**
> serves the public REST API + dashboard. 32 unit tests, CLI tooling,
> Windows Task Scheduler + auto-healing DB startup, config-driven store
> adapters (add a store without touching the pipeline).
>
> Tech: Python 3.12, FastAPI, SQLAlchemy, PostgreSQL, Playwright,
> BeautifulSoup, openpyxl, pytest, GitHub Actions, Vercel.

### Bullet versi singkat (untuk daftar "Employment History")

- Built a competitor price-monitoring system: daily scraping of 3 e-commerce
  stores (Playwright + HTTP), PostgreSQL snapshot history, FastAPI REST API
  with Swagger docs, and automated Excel reports flagging price drops, new
  products, and stock-outs.
- Deployed serverless: GitHub Actions (cron scrape) → Neon PostgreSQL →
  Vercel (public API + dashboard), with 32 passing unit tests and a
  config-driven architecture for adding new stores.

## Versi Bahasa Indonesia (untuk portofolio lokal)

> Membangun sistem pemantauan harga pesaing untuk ritel jam tangan mewah &
> barang kulit: scraper Python (Playwright + HTTP) untuk 3 toko, pembersihan
> data otomatis, snapshot harian di PostgreSQL, REST API FastAPI
> terdokumentasi (Swagger), serta laporan Excel harian yang menyoroti
> penurunan harga, produk baru, dan stok habis. Di-deploy serverless:
> GitHub Actions (scrape terjadwal) → Neon PostgreSQL → Vercel (API publik +
> dashboard), lengkap dengan 32 unit test.

## Link yang dicantumkan

- **Live demo:** https://competitor-price-tracker-indol.vercel.app/
- **Dashboard API:** https://competitor-price-tracker-indol.vercel.app/docs
- **Repo:** https://github.com/andri1404/competitor-price-tracker

## Tips tampil di Upwork

1. Screenshot **dashboard** (halaman `/`) — visual, mudah dipahami klien.
2. Screenshot **Swagger /docs** — menunjukkan API profesional terdokumentasi.
3. Screenshot **laporan Excel** dengan warna sorotan perubahan.
4. Sebutkan angka konkret: "446 produk dipantau", "0 error scrape",
   "32 unit test", "daily snapshot".
