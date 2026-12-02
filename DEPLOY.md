# 🚀 Deploy Cloud (Vercel + Neon + GitHub Actions)

Arsitektur serverless untuk demo publik / portofolio:

```
┌─────────────────────┐     ┌──────────────────────┐     ┌────────────────────┐
│  GitHub Actions     │     │  Neon PostgreSQL     │     │  Vercel            │
│  scrape harian      ├────►│  (cloud, free tier)  │◄────┤  REST API FastAPI  │
│  (cron 23:30 UTC)   │     │  DATABASE_URL        │     │  + Dashboard web  │
│  Playwright + HTTP  │     │                      │     │  + Swagger /docs  │
└─────────────────────┘     └──────────────────────┘     └────────────────────┘
```

- **Vercel** menjalankan REST API + dashboard (serverless, publik). Tanpa
  `DATABASE_URL`, API otomatis menyajikan **mode demo**: snapshot hasil
  scrape nyata yang di-bundle di `demo/demo.db` (badge "DATA DEMO" tampil).
- **Neon PostgreSQL** (gratis) menyimpan snapshot live begitu
  `DATABASE_URL` di-set.
- **GitHub Actions** menjalankan scrape harian di cloud (Playwright tidak
  bisa berjalan di serverless Vercel — batas durasi; Actions gratis & stabil),
  lalu mengunggah laporan Excel sebagai artifact.

## Langkah 1 — Neon PostgreSQL (5 menit, gratis)

1. Daftar di [neon.tech](https://neon.tech) → **Create project** (region: Singapore).
2. Copy **connection string** dari dashboard, bentuknya:
   `postgresql://user:pass@ep-xxx.region.aws.neon.tech/neondb?sslmode=require`
3. Jalankan skema ke database cloud (dari folder proyek):
   ```bash
   # Windows PowerShell / Git Bash
   DATABASE_URL="postgresql://..." .venv/Scripts/python -m price_tracker init-db
   ```

## Langkah 2 — Secret GitHub Actions

> ⚠️ **Catatan (status akun):** GitHub Actions di akun pengguna ini sedang
> terkunci masalah billing ("account is locked due to a billing issue").
> Buka [github.com/settings/billing](https://github.com/settings/billing),
> selesaikan pembayaran/metode pembayarannya, lalu aktifkan kembali
> trigger `schedule`/`push` di `.github/workflows/` (komentar di file
> menunjukkan caranya). Sebelum itu, workflow hanya bisa dipicu manual.

Repo → **Settings → Secrets and variables → Actions → New repository secret**:
- Name: `DATABASE_URL`
- Value: connection string Neon dari langkah 1.

Setelah ini, workflow **"Scrape harian"** otomatis berjalan tiap 06:30 WIB.
Bisa juga dipicu manual: tab **Actions → Scrape harian → Run workflow**.

## Langkah 3 — Vercel

A. **Cara cepat (CLI, dari folder proyek):**
```bash
vercel link          # hubungkan folder ke project Vercel
vercel env add DATABASE_URL production   # tempel connection string Neon
vercel --prod        # deploy
```

B. **Cara GUI:** [vercel.com/new](https://vercel.com/new) → import repo GitHub →
tambah Environment Variable `DATABASE_URL` → Deploy.

Tanpa env var apa pun, deploy tetap hidup dalam **mode demo** — cocok untuk
memamerkan API tanpa biaya. `DATABASE_URL` bisa ditambahkan kapan saja.

### Variabel environment Vercel

| Nama | Wajib | Isi |
|---|---|---|
| `DATABASE_URL` | tidak | Connection string Neon; kosongkan = mode demo |
| `API_KEY` | tidak | Bila diisi, semua request butuh header `X-API-Key` |

## Verifikasi setelah deploy

```
https://<proyek>.vercel.app/                  dashboard web
https://<proyek>.vercel.app/health           {"status":"ok",...}
https://<proyek>.vercel.app/docs             Swagger UI
https://<proyek>.vercel.app/api/report/download   laporan Excel on-the-fly
```

## Menggunakan DB cloud di komputer lokal

Cukup set `DATABASE_URL` di `.env` lokal — semua perintah CLI (scrape, report,
serve) otomatis memakainya, dan scraper lokal akan menulis ke DB yang sama
dengan yang dibaca Vercel.
