"""Command-line interface price_tracker.

Perintah:
    python -m price_tracker init-db            buat tabel database
    python -m price_tracker scrape             scrape semua toko + laporan Excel
    python -m price_tracker report            buat ulang laporan Excel dari data terakhir
    python -m price_tracker serve              jalankan REST API (FastAPI + Swagger /docs)
    python -m price_tracker db start|stop|status  kendalikan PostgreSQL portabel
    python -m price_tracker inspect <toko> <kategori>  dump HTML ter-render (dev)
    python -m price_tracker schedule           pasang/copot jadwal harian Windows
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
from pathlib import Path

from price_tracker.config import settings

log = logging.getLogger("price_tracker")


def setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logs_dir = Path(__file__).resolve().parent.parent / "logs"
    logs_dir.mkdir(exist_ok=True)

    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%H:%M:%S")
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    console.setLevel(level)

    file_handler = logging.FileHandler(logs_dir / "price_tracker.log", encoding="utf-8")
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    )
    file_handler.setLevel(logging.DEBUG)

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.handlers.clear()
    root.addHandler(console)
    root.addHandler(file_handler)


# ------------------------------------------------------------------- perintah

def cmd_init_db(_args) -> int:
    from price_tracker.db import init_db, wait_for_db

    if not wait_for_db(10):
        log.error("Database tidak bisa dihubungi. Jalankan dulu: python -m price_tracker db start")
        return 1
    init_db()
    log.info("Database siap.")
    return 0


def cmd_scrape(args) -> int:
    from price_tracker.pipeline import run_scrape

    run = run_scrape(store_slugs=args.stores, make_report=not args.no_report)
    if run.total_scraped == 0:
        return 2
    return 0


def cmd_report(args) -> int:
    from price_tracker.reports import generate_daily_report

    path = generate_daily_report(out_dir=args.out)
    print(f"Laporan: {path}")
    return 0


def cmd_serve(args) -> int:
    import uvicorn

    uvicorn.run(
        "price_tracker.api:app",
        host=args.host,
        port=args.port or settings.api_port,
        reload=False,
        log_level="info",
    )
    return 0


def cmd_db(args) -> int:
    pg_bin = settings.pg_home / "bin"
    if not pg_bin.exists():
        log.error("Binary PostgreSQL tidak ada di %s. Jalankan scripts/setup_pg.sh dulu.", pg_bin)
        return 1

    pg_ctl = str(pg_bin / "pg_ctl.exe")
    data_dir = str(settings.pg_data)
    port = str(settings.pg_port)
    work_dir = Path(__file__).resolve().parent.parent / ".work"
    work_dir.mkdir(exist_ok=True)

    if args.action == "start":
        # PENTING: tanpa capture_output. pg_ctl men-spawn server postgres yang
        # hidup terus; bila stdout/stderr ditangkap, handle pipe diwarisi server
        # dan subprocess.run menunggu EOF selamanya (deadlock di Windows).
        proc = subprocess.run(
            [pg_ctl, "-D", data_dir, "-o", f"-p {port}", "-l", str(work_dir / "postgres.log"),
             "start", "-w"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        print("PostgreSQL dinyalakan." if proc.returncode == 0 else "Gagal menyalakan PostgreSQL.")
        return proc.returncode
    if args.action == "stop":
        proc = subprocess.run([pg_ctl, "-D", data_dir, "stop", "-m", "fast"], capture_output=True, text=True)
        print(proc.stdout or proc.stderr)
        return proc.returncode
    if args.action == "status":
        proc = subprocess.run([pg_ctl, "-D", data_dir, "status"], capture_output=True, text=True)
        print(proc.stdout or proc.stderr)
        return proc.returncode
    log.error("Aksi tidak dikenal: %s", args.action)
    return 1


def cmd_inspect(args) -> int:
    """Dev helper: render satu kategori via Playwright lalu simpan HTML-nya."""
    store_cfg = settings.store(args.store)
    if store_cfg is None:
        log.error("Toko '%s' tidak ada di config/sites.yaml", args.store)
        return 1
    cat = store_cfg.category(args.category)
    if cat is None:
        log.error("Kategori '%s' tidak ada untuk toko %s. Tersedia: %s",
                  args.category, args.store, [c.key for c in store_cfg.categories])
        return 1

    from playwright.sync_api import sync_playwright

    out_file = Path(args.out) if args.out else Path(f"inspect_{store_cfg.slug}_{cat.key}.html")
    log.info("Merender %s ...", cat.listing_url)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(cat.listing_url, wait_until="domcontentloaded", timeout=60_000)
        page.wait_for_timeout(5_000)
        html = page.content()
        browser.close()

    out_file.write_text(html, encoding="utf-8")
    log.info("HTML ter-render (%d KB) tersimpan di %s", len(html) // 1024, out_file)
    return 0


def cmd_schedule(args) -> int:
    """Pasang/copot Task Scheduler harian yang menjalankan scrape + laporan."""
    task_name = "PriceTrackerDailyScrape"
    if sys.platform != "win32":
        log.error("Penjadwal hanya didukung di Windows.")
        return 1

    if args.action == "uninstall":
        proc = subprocess.run(["schtasks", "/Delete", "/TN", task_name, "/F"],
                              capture_output=True, text=True)
        print((proc.stdout or proc.stderr).strip())
        return proc.returncode

    if args.action in ("install", "status"):
        if args.action == "status":
            proc = subprocess.run(["schtasks", "/Query", "/TN", task_name],
                                  capture_output=True, text=True)
            print((proc.stdout or proc.stderr).strip())
            return proc.returncode

        project_root = Path(__file__).resolve().parent.parent

        # Daftar via PowerShell agar bisa mengaktifkan StartWhenAvailable:
        # bila komputer mati/tertidur pada jam jadwal, tugas berjalan otomatis
        # begitu komputer menyala (run yang terlewat dieksekusi).
        # Task Scheduler menjalankan action via CreateProcess (bukan cmd.exe),
        # jadi yang didaftarkan adalah file .bat (urusan cd + redirect log).
        bat_file = project_root / "scripts" / "run_daily_scrape.bat"
        ps_script = (
            f"$act = New-ScheduledTaskAction -Execute '{bat_file}';"
            f"$trg = New-ScheduledTaskTrigger -Daily -At '{args.time}';"
            f"$set = New-ScheduledTaskSettingsSet -StartWhenAvailable"
            f" -ExecutionTimeLimit (New-TimeSpan -Hours 2);"
            f"Register-ScheduledTask -TaskName '{task_name}'"
            f" -Action $act -Trigger $trg -Settings $set -Force | Out-Null;"
            f"Write-Output 'OK'"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True, text=True,
        )
        print((proc.stdout or proc.stderr).strip())
        if proc.returncode == 0 and "OK" in (proc.stdout or ""):
            log.info(
                "Tugas terjadwal '%s' aktif setiap hari pukul %s "
                "(mengikuti run yang terlewat bila komputer mati).",
                task_name, args.time,
            )
            return 0
        return proc.returncode or 1

    log.error("Aksi tidak dikenal: %s", args.action)
    return 1


# ------------------------------------------------------------------------ main

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m price_tracker",
        description="Pemantau harga pesaing: scraper, PostgreSQL, REST API, laporan Excel.",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="log lebih detail")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init-db", help="buat tabel di PostgreSQL")
    p.set_defaults(func=cmd_init_db)

    p = sub.add_parser("scrape", help="scrape semua toko, simpan snapshot, buat laporan")
    p.add_argument("--stores", nargs="*", help="slug toko tertentu (default: semua)")
    p.add_argument("--no-report", action="store_true", help="jangan buat laporan Excel")
    p.set_defaults(func=cmd_scrape)

    p = sub.add_parser("report", help="buat laporan Excel dari data terakhir")
    p.add_argument("--out", help="folder output (default: dari .env REPORT_DIR)")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("serve", help="jalankan REST API")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=None)
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("db", help="start/stop/status server PostgreSQL portabel")
    p.add_argument("action", choices=["start", "stop", "status"])
    p.set_defaults(func=cmd_db)

    p = sub.add_parser("inspect", help="dump HTML ter-render (untuk tuning selector)")
    p.add_argument("store", help="slug toko")
    p.add_argument("category", help="key kategori")
    p.add_argument("--out", help="file output HTML")
    p.set_defaults(func=cmd_inspect)

    p = sub.add_parser("schedule", help="pasang jadwal scrape harian (Windows Task Scheduler)")
    p.add_argument("action", choices=["install", "uninstall", "status"])
    p.add_argument("--time", default="06:30", help="jam harian HH:MM (default 06:30)")
    p.set_defaults(func=cmd_schedule)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    setup_logging(verbose=getattr(args, "verbose", False))
    result = args.func(args)
    return int(result or 0)


if __name__ == "__main__":
    sys.exit(main())
