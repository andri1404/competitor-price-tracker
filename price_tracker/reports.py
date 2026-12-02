"""Generator laporan Excel harian (openpyxl).

Sheet yang dihasilkan:
- Ringkasan        : statistik per toko
- Penurunan Harga  : produk yang harga turun sejak snapshot sebelumnya (sorot merah)
- Kenaikan Harga   : produk yang harga naik (bonus; sorot kuning)
- Produk Baru      : pertama kali terlihat pada snapshot terbaru (sorot hijau)
- Stok Habis       : tidak tersedia pada snapshot terbaru (sorot oranye)
- Semua Produk     : dump snapshot terbaru lengkap dengan autofilter
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from price_tracker.changes import (
    get_current_products,
    get_new_products,
    get_out_of_stock,
    get_price_changes,
    get_summary,
)
from price_tracker.config import settings
from price_tracker.db import session_scope

log = logging.getLogger(__name__)

# ---- Palet warna ----
HEADER_BG = "1F4E79"      # biru tua
HEADER_FG = "FFFFFF"
FILL_DROP = "FCE4E4"      # merah muda (penurunan harga)
FILL_RISE = "FFF3CC"      # kuning (kenaikan harga)
FILL_NEW = "E2F0D9"       # hijau muda (produk baru)
FILL_OOS = "FDE9D9"       # oranye muda (stok habis)
FONT_DROP = "C00000"

THIN = Side(style="thin", color="D9D9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
MONEY_FMT = "#,##0.00"
PCT_FMT = "0.00\\%"


def _style_header(ws, row: int, ncols: int) -> None:
    for col in range(1, ncols + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = PatternFill("solid", fgColor=HEADER_BG)
        cell.font = Font(bold=True, color=HEADER_FG)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER


def _set_widths(ws, widths: list[int]) -> None:
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _add_title(ws, title: str, subtitle: str | None = None) -> None:
    ws["A1"] = title
    ws["A1"].font = Font(bold=True, size=14, color=HEADER_BG)
    if subtitle:
        ws["A2"] = subtitle
        ws["A2"].font = Font(size=10, color="666666")


def _fill_rows(ws, first_row: int, ncols: int, fill_color: str, nrows: int) -> None:
    for r in range(first_row, first_row + nrows):
        for c in range(1, ncols + 1):
            ws.cell(row=r, column=c).fill = PatternFill("solid", fgColor=fill_color)


def _fmt_time(value: datetime | None) -> str:
    return value.strftime("%d %b %Y %H:%M") if value else "-"


def _is_true(value) -> str:
    return "Ya" if value else "Tidak"


def generate_daily_report(out_dir: str | Path | None = None, session=None) -> Path:
    """Buat file .xlsx berisi perubahan sejak snapshot sebelumnya.

    Args:
        out_dir: folder tujuan (default: REPORT_DIR dari .env). Di lingkungan
            serverless (Vercel), gunakan folder /tmp.
        session: session SQLAlchemy opsional (dipakai endpoint unduhan).
    """
    from price_tracker.db import session_scope

    if out_dir is None:
        out_dir = settings.report_dir
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    owns_session = session is None
    ctx = None
    if owns_session:
        ctx = session_scope()
        session = ctx.__enter__()
    try:
        summary = get_summary(session)
        drops = get_price_changes(session, direction="drop")
        rises = get_price_changes(session, direction="rise")
        new_products = get_new_products(session)
        out_of_stock = get_out_of_stock(session)
        all_products = get_current_products(session, include_inactive=False)
    finally:
        if ctx is not None:
            ctx.__exit__(None, None, None)

    last_run = summary.get("last_run")
    stamp = last_run or datetime.now()
    filename = f"laporan_harga_{stamp:%Y-%m-%d_%H%M}.xlsx"
    path = out_dir / filename

    wb = Workbook()

    # ================================================== Sheet 1: Ringkasan
    ws = wb.active
    ws.title = "Ringkasan"
    _add_title(
        ws,
        "Laporan Harga Pesaing",
        f"Snapshot #{summary.get('last_snapshot_id')} - dibuat {_fmt_time(datetime.now())}"
        f" | data per {_fmt_time(last_run)}",
    )
    headers = ["Toko", "Total Produk", "Produk Baru", "Penurunan Harga", "Kenaikan Harga", "Stok Habis"]
    start = 4
    for c, h in enumerate(headers, 1):
        ws.cell(row=start, column=c, value=h)
    _style_header(ws, start, len(headers))
    row = start + 1
    for s in summary.get("stores", []):
        ws.cell(row=row, column=1, value=s["name"])
        ws.cell(row=row, column=2, value=s["total_products"])
        ws.cell(row=row, column=3, value=s["new_products"])
        ws.cell(row=row, column=4, value=s["price_drops"])
        ws.cell(row=row, column=5, value=s["price_rises"])
        ws.cell(row=row, column=6, value=s["out_of_stock"])
        for c in range(1, 7):
            ws.cell(row=row, column=c).border = BORDER
            if c > 1:
                ws.cell(row=row, column=c).alignment = Alignment(horizontal="center")
        if (s["price_drops"] or 0) > 0:
            ws.cell(row=row, column=4).font = Font(color=FONT_DROP, bold=True)
        row += 1
    _set_widths(ws, [24, 14, 14, 16, 16, 12])

    # ================================================== Sheet: Penurunan Harga
    ws = wb.create_sheet("Penurunan Harga")
    _add_title(ws, "Penurunan Harga", f"{len(drops)} produk lebih murah dibanding snapshot sebelumnya")
    headers = ["Toko", "Kategori", "Produk", "Harga Lama", "Harga Baru", "Selisih", "Selisih %",
               "Data Lama", "Data Baru", "URL Produk"]
    for c, h in enumerate(headers, 1):
        ws.cell(row=4, column=c, value=h)
    _style_header(ws, 4, len(headers))
    r = 5
    for item in drops:
        ws.cell(row=r, column=1, value=item["store_name"])
        ws.cell(row=r, column=2, value=item["category"])
        ws.cell(row=r, column=3, value=item["name"])
        ws.cell(row=r, column=4, value=float(item["old_price"]))
        ws.cell(row=r, column=5, value=float(item["new_price"]))
        ws.cell(row=r, column=6, value=float(item["diff"]))
        ws.cell(row=r, column=7, value=float(item["diff_pct"]))
        ws.cell(row=r, column=8, value=_fmt_time(item["old_at"]))
        ws.cell(row=r, column=9, value=_fmt_time(item["new_at"]))
        link = item.get("url")
        if link:
            cell = ws.cell(row=r, column=10, value=link)
            cell.hyperlink = link
            cell.font = Font(color="0563C1", underline="single")
        for c, fmt in ((4, MONEY_FMT), (5, MONEY_FMT), (6, MONEY_FMT), (7, PCT_FMT)):
            ws.cell(row=r, column=c).number_format = fmt
        r += 1
    if drops:
        _fill_rows(ws, 5, len(headers), FILL_DROP, len(drops))
        for rr in range(5, 5 + len(drops)):
            ws.cell(row=rr, column=6).font = Font(color=FONT_DROP, bold=True)
    ws.freeze_panes = "A5"
    ws.auto_filter.ref = f"A4:{get_column_letter(len(headers))}{4 + max(len(drops), 1)}"
    _set_widths(ws, [14, 14, 40, 13, 13, 12, 10, 17, 17, 30])

    # ================================================== Sheet: Kenaikan Harga
    ws = wb.create_sheet("Kenaikan Harga")
    _add_title(ws, "Kenaikan Harga", f"{len(rises)} produk lebih mahal dibanding snapshot sebelumnya")
    for c, h in enumerate(headers, 1):
        ws.cell(row=4, column=c, value=h)
    _style_header(ws, 4, len(headers))
    r = 5
    for item in rises:
        ws.cell(row=r, column=1, value=item["store_name"])
        ws.cell(row=r, column=2, value=item["category"])
        ws.cell(row=r, column=3, value=item["name"])
        ws.cell(row=r, column=4, value=float(item["old_price"]))
        ws.cell(row=r, column=5, value=float(item["new_price"]))
        ws.cell(row=r, column=6, value=float(item["diff"]))
        ws.cell(row=r, column=7, value=float(item["diff_pct"]))
        ws.cell(row=r, column=8, value=_fmt_time(item["old_at"]))
        ws.cell(row=r, column=9, value=_fmt_time(item["new_at"]))
        if item.get("url"):
            cell = ws.cell(row=r, column=10, value=item["url"])
            cell.hyperlink = item["url"]
            cell.font = Font(color="0563C1", underline="single")
        for c, fmt in ((4, MONEY_FMT), (5, MONEY_FMT), (6, MONEY_FMT), (7, PCT_FMT)):
            ws.cell(row=r, column=c).number_format = fmt
        r += 1
    if rises:
        _fill_rows(ws, 5, len(headers), FILL_RISE, len(rises))
    ws.freeze_panes = "A5"
    ws.auto_filter.ref = f"A4:{get_column_letter(len(headers))}{4 + max(len(rises), 1)}"
    _set_widths(ws, [14, 14, 40, 13, 13, 12, 10, 17, 17, 30])

    # ================================================== Sheet: Produk Baru
    ws = wb.create_sheet("Produk Baru")
    _add_title(ws, "Produk Baru", f"{len(new_products)} produk pertama kali terlihat di snapshot terbaru")
    headers = ["Toko", "Kategori", "Produk", "Harga", "Harga Coret", "Stok", "URL Produk"]
    for c, h in enumerate(headers, 1):
        ws.cell(row=4, column=c, value=h)
    _style_header(ws, 4, len(headers))
    r = 5
    for item in new_products:
        ws.cell(row=r, column=1, value=item["store_name"])
        ws.cell(row=r, column=2, value=item["category"])
        ws.cell(row=r, column=3, value=item["name"])
        ws.cell(row=r, column=4, value=float(item["price"]) if item["price"] is not None else None)
        ws.cell(row=r, column=5, value=float(item["list_price"]) if item["list_price"] is not None else None)
        stock = item.get("in_stock")
        ws.cell(row=r, column=6, value="Ada" if stock else ("Habis" if stock is False else "?"))
        if item.get("url"):
            cell = ws.cell(row=r, column=7, value=item["url"])
            cell.hyperlink = item["url"]
            cell.font = Font(color="0563C1", underline="single")
        for c in (4, 5):
            ws.cell(row=r, column=c).number_format = MONEY_FMT
        r += 1
    if new_products:
        _fill_rows(ws, 5, len(headers), FILL_NEW, len(new_products))
    ws.freeze_panes = "A5"
    ws.auto_filter.ref = f"A4:{get_column_letter(len(headers))}{4 + max(len(new_products), 1)}"
    _set_widths(ws, [14, 14, 46, 13, 13, 8, 30])

    # ================================================== Sheet: Stok Habis
    ws = wb.create_sheet("Stok Habis")
    _add_title(ws, "Stok Habis", f"{len(out_of_stock)} produk tidak tersedia pada snapshot terbaru")
    headers = ["Toko", "Kategori", "Produk", "Harga Terakhir", "Keterangan Stok",
               "Baru Saja Habis?", "Dicek", "URL Produk"]
    for c, h in enumerate(headers, 1):
        ws.cell(row=4, column=c, value=h)
    _style_header(ws, 4, len(headers))
    r = 5
    for item in out_of_stock:
        ws.cell(row=r, column=1, value=item["store_name"])
        ws.cell(row=r, column=2, value=item["category"])
        ws.cell(row=r, column=3, value=item["name"])
        ws.cell(row=r, column=4, value=float(item["price"]) if item["price"] is not None else None)
        ws.cell(row=r, column=5, value=item.get("raw_stock_text") or "out of stock")
        ws.cell(row=r, column=6, value=_is_true(item.get("just_went_out")))
        ws.cell(row=r, column=7, value=_fmt_time(item.get("checked_at")))
        if item.get("url"):
            cell = ws.cell(row=r, column=8, value=item["url"])
            cell.hyperlink = item["url"]
            cell.font = Font(color="0563C1", underline="single")
        ws.cell(row=r, column=4).number_format = MONEY_FMT
        r += 1
    if out_of_stock:
        _fill_rows(ws, 5, len(headers), FILL_OOS, len(out_of_stock))
    ws.freeze_panes = "A5"
    ws.auto_filter.ref = f"A4:{get_column_letter(len(headers))}{4 + max(len(out_of_stock), 1)}"
    _set_widths(ws, [14, 14, 46, 14, 18, 15, 17, 30])

    # ================================================== Sheet: Semua Produk
    ws = wb.create_sheet("Semua Produk")
    _add_title(ws, "Semua Produk (Snapshot Terbaru)", f"{len(all_products)} produk aktif")
    headers = ["Toko", "Kategori", "Produk", "Brand", "Harga", "Harga Coret", "Stok",
               "Mata Uang", "URL", "Terakhir Terlihat"]
    for c, h in enumerate(headers, 1):
        ws.cell(row=4, column=c, value=h)
    _style_header(ws, 4, len(headers))
    r = 5
    for item in all_products:
        ws.cell(row=r, column=1, value=item["store_name"])
        ws.cell(row=r, column=2, value=item["category"])
        ws.cell(row=r, column=3, value=item["name"])
        ws.cell(row=r, column=4, value=item.get("brand") or "-")
        ws.cell(row=r, column=5, value=float(item["price"]) if item["price"] is not None else None)
        ws.cell(row=r, column=6, value=float(item["list_price"]) if item["list_price"] is not None else None)
        stock = item.get("in_stock")
        ws.cell(row=r, column=7, value="Ada" if stock else ("Habis" if stock is False else "?"))
        ws.cell(row=r, column=8, value=item.get("currency") or "USD")
        if item.get("url"):
            cell = ws.cell(row=r, column=9, value=item["url"])
            cell.hyperlink = item["url"]
            cell.font = Font(color="0563C1", underline="single")
        ws.cell(row=r, column=10, value=_fmt_time(item.get("last_seen_at")))
        for c in (5, 6):
            ws.cell(row=r, column=c).number_format = MONEY_FMT
        r += 1
    ws.freeze_panes = "A5"
    ws.auto_filter.ref = f"A4:{get_column_letter(len(headers))}{4 + max(len(all_products), 1)}"
    _set_widths(ws, [14, 14, 46, 12, 13, 13, 8, 10, 30, 17])

    wb.save(path)
    log.info("Laporan tersimpan: %s", path)
    return path
