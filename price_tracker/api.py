"""REST API FastAPI untuk membaca data harga pesaing.

Jalankan:  python -m price_tracker serve   lalu buka http://localhost:8100/docs
Dokumentasi otomatis (Swagger UI) tersedia di /docs, alternatif ReDoc di /redoc.

Autentikasi (opsional): isi API_KEY di .env, lalu sertakan header
``X-API-Key: <nilai>`` pada setiap request. Jika API_KEY kosong, API terbuka.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import price_tracker.changes as changes
from price_tracker.config import settings
from price_tracker.db import session_scope

app = FastAPI(
    title="Competitor Price Tracker API",
    version="1.0.0",
    description=(
        "API untuk membaca hasil pemantauan harga toko pesaing "
        "(jam tangan mewah & barang kulit).\n\n"
        "**Cara pakai cepat:**\n"
        "1. `GET /api/summary` — ringkasan per toko.\n"
        "2. `GET /api/products` — katalog terkini dengan filter.\n"
        "3. `GET /api/changes/price-drops` — daftar penurunan harga terbaru.\n"
        "4. `GET /api/products/{id}/history` — riwayat harga satu produk.\n\n"
        "Data dikumpulkan otomatis setiap hari oleh scraper dan disimpan "
        "sebagai snapshot di PostgreSQL."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


# ------------------------------------------------------------------ dependency

def get_db():
    """Satu session SQLAlchemy per request."""
    from price_tracker.db import get_session_factory

    session = get_session_factory()()
    try:
        yield session
        session.commit()
    finally:
        session.close()


def require_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    """Validasi X-API-Key bila API_KEY dikonfigurasi di .env."""
    if not settings.api_key:
        return
    if x_api_key != settings.api_key:
        raise HTTPException(status_code=401, detail="API key tidak valid (header X-API-Key)")


# -------------------------------------------------------------- skema respons

class ProductOut(BaseModel):
    product_id: int = Field(..., description="ID internal produk")
    store_slug: str = Field(..., description="Slug toko, mis. jomashop")
    store_name: str = Field(..., description="Nama toko")
    category: str = Field(..., description="Kategori, mis. watches / leather-goods")
    name: str = Field(..., description="Nama produk")
    brand: str | None = Field(None, description="Brand jika terdeteksi")
    url: str | None = Field(None, description="Halaman produk di toko pesaing")
    image_url: str | None = None
    price: float | None = Field(None, description="Harga jual terkini")
    list_price: float | None = Field(None, description="Harga normal (coret) bila ada")
    currency: str = Field("USD", description="Mata uang")
    in_stock: bool | None = Field(None, description="True=ada stok, False=habis, None=tidak diketahui")
    raw_stock_text: str | None = Field(None, description="Teks status stok asli dari situs")
    snapshot_id: int | None = Field(None, description="ID snapshot sumber data")
    scraped_at: datetime | None = Field(None, description="Waktu data diambil")
    first_seen_at: datetime | None = Field(None, description="Pertama kali terlihat")
    last_seen_at: datetime | None = Field(None, description="Terakhir kali terlihat")
    is_active: bool = Field(True, description="False bila produk tak lagi terlihat di scrape terakhir")


class HistoryOut(BaseModel):
    snapshot_id: int
    scraped_at: datetime
    price: float | None
    list_price: float | None
    currency: str | None
    in_stock: bool | None
    raw_stock_text: str | None


class ProductDetailOut(ProductOut):
    history: list[HistoryOut] = Field(default_factory=list)


class PriceChangeOut(BaseModel):
    product_id: int
    store_slug: str
    store_name: str
    category: str | None = None
    name: str
    url: str | None = None
    currency: str | None = None
    in_stock: bool | None = None
    old_price: float
    new_price: float
    diff: float = Field(..., description="Selisih harga (positif = turun)")
    diff_pct: float = Field(..., description="Persentase perubahan")
    old_at: datetime | None = None
    new_at: datetime | None = None


class NewProductOut(BaseModel):
    product_id: int
    store_slug: str
    store_name: str
    category: str | None = None
    name: str
    brand: str | None = None
    url: str | None = None
    price: float | None = None
    list_price: float | None = None
    currency: str | None = None
    in_stock: bool | None = None
    first_seen_at: datetime | None = None


class OutOfStockOut(BaseModel):
    product_id: int
    store_slug: str
    store_name: str
    category: str | None = None
    name: str
    url: str | None = None
    price: float | None = None
    raw_stock_text: str | None = None
    just_went_out: bool = Field(False, description="True bila snapshot sebelumnya masih ada stok")
    checked_at: datetime | None = None


class StoreSummaryOut(BaseModel):
    slug: str
    name: str
    total_products: int
    new_products: int
    price_drops: int
    price_rises: int
    out_of_stock: int


class SummaryOut(BaseModel):
    last_snapshot_id: int | None
    last_run: datetime | None
    total_snapshots: int
    stores: list[StoreSummaryOut]


class ProductListOut(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[ProductOut]


class HealthOut(BaseModel):
    status: str
    database: str
    last_snapshot_id: int | None
    demo_mode: bool = Field(False, description="True bila API menyajikan snapshot demo ter-bundel")


# -------------------------------------------------------------------- endpoint

@app.get("/health", response_model=HealthOut, tags=["Umum"], summary="Cek kesehatan layanan")
def health(session: Session = Depends(get_db)) -> HealthOut:
    from sqlalchemy import text

    db_status = "ok"
    last: int | None = None
    try:
        session.execute(text("SELECT 1"))
        last = changes.latest_snapshot_id(session)
    except Exception as exc:  # noqa: BLE001
        db_status = f"error: {exc}"
    return HealthOut(
        status="ok" if db_status == "ok" else "degraded",
        database=db_status,
        last_snapshot_id=last,
        demo_mode=settings.demo_mode,
    )


@app.get("/api/stores", tags=["Katalog"], summary="Daftar toko yang dipantau")
def list_stores(session: Session = Depends(get_db),
                _: None = Depends(require_api_key)) -> list[StoreSummaryOut]:
    summary = changes.get_summary(session)
    return [StoreSummaryOut(**s) for s in summary["stores"]]


@app.get(
    "/api/products",
    response_model=ProductListOut,
    tags=["Katalog"],
    summary="Daftar produk dengan harga terkini",
)
def list_products(
    session: Session = Depends(get_db),
    _: None = Depends(require_api_key),
    store: str | None = Query(None, description="Filter slug toko, mis. jomashop"),
    category: str | None = Query(None, description="Filter kategori: watches / leather-goods"),
    search: str | None = Query(None, description="Cari nama produk (case-insensitive)"),
    in_stock: bool | None = Query(None, description="True = hanya tersedia, False = hanya habis"),
    order_by: Literal["name", "price_asc", "price_desc"] = Query("name"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
) -> ProductListOut:
    filters = dict(store=store, category=category, search=search, in_stock=in_stock,
                   include_inactive=False)
    total = changes.count_current_products(session, **filters)
    items = changes.get_current_products(
        session, order_by=order_by, limit=page_size, offset=(page - 1) * page_size, **filters
    )
    return ProductListOut(total=total, page=page, page_size=page_size, items=items)


@app.get(
    "/api/products/{product_id}",
    response_model=ProductDetailOut,
    tags=["Katalog"],
    summary="Detail satu produk + riwayat harga",
)
def product_detail(
    product_id: int,
    session: Session = Depends(get_db),
    _: None = Depends(require_api_key),
) -> ProductDetailOut:
    row = changes.get_product(session, product_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Produk {product_id} tidak ditemukan")
    history = changes.get_product_history(session, product_id)
    return ProductDetailOut(**row, history=history)


@app.get(
    "/api/products/{product_id}/history",
    response_model=list[HistoryOut],
    tags=["Katalog"],
    summary="Riwayat harga & stok satu produk (time series)",
)
def product_history(
    product_id: int,
    session: Session = Depends(get_db),
    _: None = Depends(require_api_key),
) -> list[HistoryOut]:
    if changes.get_product(session, product_id) is None:
        raise HTTPException(status_code=404, detail=f"Produk {product_id} tidak ditemukan")
    return changes.get_product_history(session, product_id)


@app.get(
    "/api/changes/price-drops",
    response_model=list[PriceChangeOut],
    tags=["Perubahan"],
    summary="Produk yang harganya turun sejak snapshot sebelumnya",
)
def price_drops(
    session: Session = Depends(get_db),
    _: None = Depends(require_api_key),
    store: str | None = Query(None, description="Filter per toko"),
    limit: int = Query(200, ge=1, le=1000),
) -> list[PriceChangeOut]:
    rows = changes.get_price_changes(session, direction="drop", store=store)
    return [PriceChangeOut(**r) for r in rows[:limit]]


@app.get(
    "/api/changes/price-rises",
    response_model=list[PriceChangeOut],
    tags=["Perubahan"],
    summary="Produk yang harganya naik sejak snapshot sebelumnya",
)
def price_rises(
    session: Session = Depends(get_db),
    _: None = Depends(require_api_key),
    store: str | None = Query(None),
    limit: int = Query(200, ge=1, le=1000),
) -> list[PriceChangeOut]:
    rows = changes.get_price_changes(session, direction="rise", store=store)
    return [PriceChangeOut(**r) for r in rows[:limit]]


@app.get(
    "/api/changes/new-products",
    response_model=list[NewProductOut],
    tags=["Perubahan"],
    summary="Produk baru yang pertama kali terlihat pada snapshot terakhir",
)
def new_products(
    session: Session = Depends(get_db),
    _: None = Depends(require_api_key),
    store: str | None = Query(None),
    limit: int = Query(200, ge=1, le=1000),
) -> list[NewProductOut]:
    rows = changes.get_new_products(session, store=store)
    return [NewProductOut(**r) for r in rows[:limit]]


@app.get(
    "/api/changes/out-of-stock",
    response_model=list[OutOfStockOut],
    tags=["Perubahan"],
    summary="Produk yang stoknya habis pada snapshot terakhir",
)
def out_of_stock(
    session: Session = Depends(get_db),
    _: None = Depends(require_api_key),
    store: str | None = Query(None),
    limit: int = Query(200, ge=1, le=1000),
) -> list[OutOfStockOut]:
    rows = changes.get_out_of_stock(session, store=store)
    return [OutOfStockOut(**r) for r in rows[:limit]]


@app.get(
    "/api/summary",
    response_model=SummaryOut,
    tags=["Perubahan"],
    summary="Ringkasan: jumlah produk, perubahan harga, stok habis per toko",
)
def summary(session: Session = Depends(get_db),
            _: None = Depends(require_api_key)) -> SummaryOut:
    return SummaryOut(**changes.get_summary(session))


# --------------------------------------------------------------- error handler

@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc: Exception):
    return JSONResponse(status_code=500, content={"detail": f"Kesalahan internal: {exc}"})


# -------------------------------------------------------------------- extras

@app.get("/api/report/download", tags=["Laporan"], summary="Unduh laporan Excel terbaru (.xlsx)")
def report_download(_: None = Depends(require_api_key)):
    """Generate laporan Excel on-the-fly lalu kirim sebagai unduhan."""
    import tempfile
    from pathlib import Path

    from fastapi.responses import FileResponse

    from price_tracker.reports import generate_daily_report

    tmp_dir = Path(tempfile.mkdtemp(prefix="report_"))
    path = generate_daily_report(out_dir=tmp_dir)
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=path.name,
    )


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Price Tracker — Pemantau Harga Pesaing</title>
<style>
  :root{--bg:#0d1220;--card:#151c2e;--line:#232c44;--text:#e8ecf5;--muted:#8b95ad;--accent:#5b8cff;--green:#34c07f;--red:#ff6b6b;--orange:#f0a04b}
  *{margin:0;padding:0;box-sizing:border-box;font-family:'Segoe UI',system-ui,-apple-system,sans-serif}
  body{background:var(--bg);color:var(--text);min-height:100vh}
  .wrap{max-width:1100px;margin:0 auto;padding:32px 20px 60px}
  h1{font-size:26px;font-weight:700;letter-spacing:-.02em}
  .sub{color:var(--muted);font-size:14px;margin-top:6px}
  .badge{display:inline-block;background:#2a2340;color:#c8b8ff;border:1px solid #4b3f80;font-size:11px;padding:3px 10px;border-radius:99px;margin-left:10px;vertical-align:middle}
  .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:14px;margin:28px 0}
  .card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px}
  .card h3{font-size:15px;margin-bottom:12px;display:flex;align-items:center;gap:8px}
  .dot{width:9px;height:9px;border-radius:50%;background:var(--accent)}
  .row{display:flex;justify-content:space-between;font-size:13px;padding:5px 0;color:var(--muted)}
  .row b{color:var(--text);font-weight:600}
  .pos{color:var(--green)}.neg{color:var(--red)}.warn{color:var(--orange)}
  section{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px;margin-bottom:18px}
  section h2{font-size:16px;margin-bottom:14px}
  table{width:100%;border-collapse:collapse;font-size:13px}
  th{color:var(--muted);text-align:left;font-weight:600;padding:8px 10px;border-bottom:1px solid var(--line);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
  td{padding:9px 10px;border-bottom:1px solid rgba(35,44,68,.5)}
  tr:last-child td{border-bottom:none}
  .pname{max-width:430px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .old{text-decoration:line-through;color:var(--muted)}
  a{color:var(--accent);text-decoration:none} a:hover{text-decoration:underline}
  .pill{font-size:11px;padding:2px 9px;border-radius:99px;background:rgba(91,140,255,.12);color:var(--accent)}
  .empty{color:var(--muted);font-size:13px;padding:8px 0}
  .foot{color:var(--muted);font-size:12px;margin-top:26px;line-height:1.7}
  .btn{display:inline-block;margin-top:14px;background:var(--accent);color:#fff;font-size:13px;font-weight:600;padding:9px 16px;border-radius:8px}
  .spin{color:var(--muted);font-size:13px}
</style>
</head>
<body>
<div class="wrap">
  <h1>Price Tracker <span id="demoBadge" class="badge" style="display:none">DATA DEMO</span></h1>
  <div class="sub">Pemantauan harga jam tangan mewah &amp; barang kulit — 3 toko pesaing, snapshot harian via PostgreSQL.</div>
  <div id="cards" class="cards"><span class="spin">Memuat data…</span></div>

  <section>
    <h2>&#9660; Penurunan Harga <span class="pill" id="nDrops"></span></h2>
    <div id="drops"><span class="spin">Memuat…</span></div>
  </section>
  <section>
    <h2>&#9679; Produk Baru <span class="pill" id="nNew"></span></h2>
    <div id="new"><span class="spin">Memuat…</span></div>
  </section>
  <section>
    <h2>&#9633; Stok Habis <span class="pill" id="nOos"></span></h2>
    <div id="oos"><span class="spin">Memuat…</span></div>
  </section>

  <a class="btn" href="/api/report/download">&#11015; Unduh Laporan Excel</a>
  <div class="foot">
    REST API lengkap + dokumentasi interaktif: <a href="/docs">/docs</a> &nbsp;·&nbsp;
    Contoh endpoint: <a href="/api/summary">/api/summary</a>,
    <a href="/api/products?page_size=5">/api/products</a>,
    <a href="/api/changes/price-drops">/api/changes/price-drops</a><br>
    Stack: Python · FastAPI · SQLAlchemy · PostgreSQL · Playwright · GitHub Actions · Vercel
  </div>
</div>
<script>
const fmt = n => n == null ? '—' : '$' + Number(n).toLocaleString('en-US', {minimumFractionDigits:2, maximumFractionDigits:2});
async function getJSON(url){ const r = await fetch(url); if(!r.ok) throw new Error(url + ' -> ' + r.status); return r.json(); }

function table(rows, cols, empty){
  if(!rows || !rows.length) return '<div class="empty">' + empty + '</div>';
  let html = '<table><tr>' + cols.map(c => '<th>' + c[0] + '</th>').join('') + '</tr>';
  for(const r of rows){ html += '<tr>' + cols.map(c => '<td>' + (c[1](r) || '—') + '</td>').join('') + '</tr>'; }
  return html + '</table>';
}

(async () => {
  const health = await getJSON('/health');
  if(health.demo_mode) document.getElementById('demoBadge').style.display = 'inline-block';

  const sum = await getJSON('/api/summary');
  document.getElementById('cards').innerHTML = sum.stores.map(s => `
    <div class="card"><h3><span class="dot"></span>${s.name}</h3>
      <div class="row"><span>Produk dipantau</span><b>${s.total_products}</b></div>
      <div class="row"><span>Penurunan harga</span><b class="pos">${s.price_drops}</b></div>
      <div class="row"><span>Kenaikan harga</span><b class="neg">${s.price_rises}</b></div>
      <div class="row"><span>Produk baru</span><b>${s.new_products}</b></div>
      <div class="row"><span>Stok habis</span><b class="warn">${s.out_of_stock}</b></div>
    </div>`).join('');

  const [drops, news, oos] = await Promise.all([
    getJSON('/api/changes/price-drops?limit=8'),
    getJSON('/api/changes/new-products?limit=8'),
    getJSON('/api/changes/out-of-stock?limit=8'),
  ]);
  document.getElementById('nDrops').textContent = drops.length;
  document.getElementById('nNew').textContent = news.length;
  document.getElementById('nOos').textContent = oos.length;

  document.getElementById('drops').innerHTML = table(drops,
    [['Toko', r => r.store_name], ['Produk', r => `<span class="pname" title="${r.name}">${r.name}</span>`],
     ['Harga lama', r => `<span class="old">${fmt(r.old_price)}</span>`], ['Harga baru', r => `<b>${fmt(r.new_price)}</b>`],
     ['Selisih', r => `<span class="pos">−${fmt(r.diff)} (${r.diff_pct}%)</span>`],
     ['Link', r => r.url ? `<a href="${r.url}" target="_blank">lihat &#8599;</a>` : '—']],
    'Tidak ada penurunan harga sejak snapshot terakhir.');

  document.getElementById('new').innerHTML = table(news,
    [['Toko', r => r.store_name], ['Produk', r => `<span class="pname" title="${r.name}">${r.name}</span>`],
     ['Harga', r => fmt(r.price)], ['Stok', r => r.in_stock === null ? '?' : (r.in_stock ? 'Ada' : 'Habis')],
     ['Link', r => r.url ? `<a href="${r.url}" target="_blank">lihat &#8599;</a>` : '—']],
    'Tidak ada produk baru sejak snapshot terakhir.');

  document.getElementById('oos').innerHTML = table(oos,
    [['Toko', r => r.store_name], ['Produk', r => `<span class="pname" title="${r.name}">${r.name}</span>`],
     ['Harga terakhir', r => fmt(r.price)], ['Baru habis?', r => r.just_went_out ? '<b class="warn">Ya</b>' : 'Sudah lama'],
     ['Link', r => r.url ? `<a href="${r.url}" target="_blank">lihat &#8599;</a>` : '—']],
    'Semua produk tersedia.');
})().catch(e => { document.querySelectorAll('.spin').forEach(el => el.textContent = 'Gagal memuat: ' + e.message); });
</script>
</body>
</html>"""


@app.get("/", include_in_schema=False, tags=["Dashboard"])
def dashboard():
    """Dashboard web ringan (tanpa build step) untuk demo publik."""
    from fastapi.responses import HTMLResponse

    return HTMLResponse(DASHBOARD_HTML)
