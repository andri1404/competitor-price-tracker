# 📝 Teks Siap Tempel untuk Upwork

## 1. Judul Portofolio (pilih salah satu)

- **Competitor Price Intelligence Platform — Real-Time Price & Stock Monitoring API** *(rekomendasi)*
- Price Monitoring System for Luxury E-Commerce (Python, FastAPI, PostgreSQL)
- Web Scraping + Serverless API: Competitor Price Tracker with Daily Snapshots

## 2. Deskripsi Portofolio — English (untuk kolom "Description")

> I built a complete price-intelligence platform that helps a small luxury-watches & leather-goods retailer stay competitive. Every day it automatically scrapes **3 major e-commerce stores (Tissot, Montblanc, Watches.com)** — collecting product names, prices, discounts, and stock status for **440+ products** — then stores everything as dated snapshots in **PostgreSQL** so the team can track price changes over time.
>
> The data powers a **public REST API (FastAPI)** with interactive Swagger docs, a live web dashboard, and auto-generated **Excel reports** that highlight price drops, price increases, new products, and items that just went out of stock — all color-coded for quick scanning.
>
> **How it works:** Playwright (headless Chromium) and HTTP scrapers handle JavaScript-rendered storefronts behind a config-driven adapter pattern — new stores can be added without touching the pipeline. A daily scheduled job runs the scrape, writes to a serverless **Neon PostgreSQL** database (Singapore region), and the API on **Vercel** reads it in real time. Everything self-heals: if the database is down when the job fires, the pipeline starts it automatically.
>
> **Engineering details that matter:** robust price parsing (multi-format currencies), HTML entity/JSON payload extraction, polite scraping (rate limiting, retries, per-site timeouts), out-of-stock detection with a "just went out" flag, pagination and lazy-load handling, and **32 unit tests** covering the change-detection logic end to end.
>
> **Live demo:** dashboard + API docs + downloadable Excel report — all publicly deployed.

**Stack:** Python 3.12 · FastAPI · SQLAlchemy 2 · PostgreSQL (Neon) · Playwright · BeautifulSoup · openpyxl · pytest · GitHub Actions · Vercel · Windows Task Scheduler

### Versi ringkas (untuk profile overview / proposal, ±60 kata)

> Built a competitor price-monitoring platform: daily Playwright scrapers for 3 e-commerce stores → PostgreSQL snapshot history → FastAPI REST API + live dashboard on Vercel → automated Excel reports flagging price drops, new products, and stock-outs. 440+ products tracked, 32 unit tests, fully automated daily pipeline with self-healing infrastructure.

## 3. Angka konkret yang menambah kredibilitas (sebut di proposal)

| Metrik | Nilai |
|---|---|
| Toko dipantau | 3 (Tissot, Montblanc, Watches.com) |
| Produk unik dipantau | 440+ (≈470 item per run) |
| Kategori | Jam tangan + barang kulit |
| Snapshot tersimpan | Harian, dengan riwayat harga per produk |
| Endpoint API | 12 (produk, riwayat harga, penurunan/kenaikan harga, produk baru, stok habis, ringkasan, unduh laporan Excel) |
| Unit test | 32, semuanya lulus |
| Error rate scraping | 0 error pada run produksi |
| Latensi API | Serverless, serverless Postgres region Singapore |
| Biaya operasional | $0 (free tier: Neon, Vercel, GitHub) |

## 4. Link untuk dicantumkan

- **Live dashboard:** https://competitor-price-tracker-indol.vercel.app/
- **API docs (Swagger):** https://competitor-price-tracker-indol.vercel.app/docs
- **Contoh endpoint:** `/api/summary`, `/api/products?search=gentleman`, `/api/changes/price-drops`
- **Laporan Excel on-demand:** https://competitor-price-tracker-indol.vercel.app/api/report/download
- **Source code:** https://github.com/andri1404/competitor-price-tracker

## 5. Versi Bahasa Indonesia (portofolio lokal)

> Membangun platform pemantauan harga pesaing untuk ritel jam tangan mewah & barang kulit: scraper Python (Playwright + HTTP) memantau 3 toko besar (Tissot, Montblanc, Watches.com) setiap hari — 440+ produk dengan nama, harga, diskon, dan status stok — lalu disimpan sebagai snapshot harian di PostgreSQL untuk melihat perubahan harga seiring waktu. Data disajikan lewat REST API FastAPI terdokumentasi (Swagger), dashboard web live, dan laporan Excel otomatis dengan sorotan warna untuk penurunan harga, kenaikan harga, produk baru, dan stok yang baru habis. Di-deploy serverless: GitHub Actions (scrape terjadwal) → Neon PostgreSQL (Singapura) → Vercel (API + dashboard publik), dengan infrastruktur self-healing dan 32 unit test.

## 6. Tips menampilkan di Upwork

1. **Buat Project Catalog / Portfolio item** dengan judul dari bagian 1, tempel deskripsi bagian 2.
2. **Screenshot yang bagus untuk lampiran:**
   - Dashboard live (halaman `/`) — kartu per toko + tabel perubahan
   - Swagger UI (`/docs`) — menunjukkan API terdokumentasi profesional
   - Laporan Excel dibuka — sheet "Penurunan Harga" dengan sorotan merah
   - Diagram arsitektur (buat dari DEPLOY.md, atau screenshot repo GitHub Actions)
3. **Skills yang di-tag:** Web Scraping, Python, FastAPI, PostgreSQL, Playwright, REST API, Data Extraction, Automation.
4. Kalau klien bertanya "kenapa bukan Selenium?" — jawab: **Playwright adalah generasi lanjut dari Selenium** (API lebih modern, auto-wait, headless Chromium lebih cepat & stabil); prinsipnya sama, keduanya headless browser automation.
5. Jujur soal etika scraping bila ditanya: hanya halaman katalog publik, rate-limit 2 detik antar halaman, situs yang memasang proteksi bot aktif (Jomashop) sengaja tidak di-scrape — ini menunjukkan profesionalisme.
