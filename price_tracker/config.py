"""Pemuatan konfigurasi: .env + config/sites.yaml."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
SITES_FILE = CONFIG_DIR / "sites.yaml"
DEMO_DB = PROJECT_ROOT / "demo" / "demo.db"

# Mode demo: aktif bila DATABASE_URL tidak di-set dan tidak ada .env
# (mis. di Vercel) tetapi ada database contoh ter-bundel (demo/demo.db).
DEMO_MODE = False

# Muat .env dari root proyek (tidak menimpa variabel yang sudah ada di OS).
load_dotenv(PROJECT_ROOT / ".env")


@dataclass
class CategoryConfig:
    key: str
    name: str
    listing_url: str


@dataclass
class StoreConfig:
    slug: str
    name: str
    base_url: str
    engine: str  # "http" | "playwright"
    currency: str = "USD"
    categories: list[CategoryConfig] = field(default_factory=list)

    def category(self, key: str) -> CategoryConfig | None:
        return next((c for c in self.categories if c.key == key), None)


@dataclass
class Settings:
    # Database
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    database_url: str

    # API
    api_port: int
    api_key: str

    # Lokasi PostgreSQL portabel (untuk skrip start/stop)
    pg_home: Path
    pg_data: Path
    pg_port: int

    # Scraping
    scrape_delay_seconds: float
    max_pages_per_category: int

    # Laporan
    report_dir: Path

    # Mode demo (database contoh ter-bundel, tanpa Postgres).
    demo_mode: bool = False

    stores: list[StoreConfig] = field(default_factory=list)

    def store(self, slug: str) -> StoreConfig | None:
        return next((s for s in self.stores if s.slug == slug), None)


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def load_settings() -> Settings:
    """Baca semua konfigurasi dari environment (.env) dan sites.yaml."""

    global DEMO_MODE

    db_host = _env("DB_HOST", "127.0.0.1")
    db_port = int(_env("DB_PORT", "5433"))
    db_name = _env("DB_NAME", "price_tracker")
    db_user = _env("DB_USER", "price_tracker")
    db_password = _env("DB_PASSWORD", "price_tracker")

    database_url = _env("DATABASE_URL")
    if database_url and "://" in database_url and "+" not in database_url.split("://", 1)[0]:
        # Connection string standar (mis. dari Neon/Supabase) memakai skema
        # "postgresql://"; SQLAlchemy perlu driver eksplisit.
        database_url = database_url.replace("postgresql://", "postgresql+psycopg2://", 1)
    demo_mode = False
    if not database_url:
        if (PROJECT_ROOT / ".env").exists():
            # Pengembangan lokal: PostgreSQL portabel di mesin ini.
            database_url = (
                f"postgresql+psycopg2://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}"
            )
        elif DEMO_DB.exists():
            # Deployment tanpa database (mis. Vercel demo): pakai snapshot
            # contoh hanya-baca yang di-bundle bersama aplikasi.
            database_url = f"sqlite:///{DEMO_DB.as_posix()}"
            demo_mode = True
            db_name = "demo"
        else:
            database_url = (
                f"postgresql+psycopg2://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}"
            )
    DEMO_MODE = demo_mode

    stores: list[StoreConfig] = []
    if SITES_FILE.exists():
        raw = yaml.safe_load(SITES_FILE.read_text(encoding="utf-8")) or {}
        for entry in raw.get("stores", []):
            cats = [
                CategoryConfig(
                    key=str(c["key"]),
                    name=str(c.get("name", c["key"])),
                    listing_url=str(c["listing_url"]),
                )
                for c in entry.get("categories", [])
            ]
            stores.append(
                StoreConfig(
                    slug=str(entry["slug"]),
                    name=str(entry.get("name", entry["slug"])),
                    base_url=str(entry["base_url"]).rstrip("/"),
                    engine=str(entry.get("engine", "http")).lower(),
                    currency=str(entry.get("currency", "USD")),
                    categories=cats,
                )
            )

    return Settings(
        db_host=db_host,
        db_port=db_port,
        db_name=db_name,
        db_user=db_user,
        db_password=db_password,
        database_url=database_url,
        api_port=int(_env("API_PORT", "8100")),
        api_key=_env("API_KEY"),
        pg_home=Path(_env("PG_HOME", str(PROJECT_ROOT / "pgsql"))),
        pg_data=Path(_env("PG_DATA", str(PROJECT_ROOT / "pgsql-data"))),
        pg_port=int(_env("PG_PORT", str(db_port))),
        scrape_delay_seconds=float(_env("SCRAPE_DELAY_SECONDS", "2")),
        max_pages_per_category=int(_env("MAX_PAGES_PER_CATEGORY", "3")),
        report_dir=PROJECT_ROOT / _env("REPORT_DIR", "output"),
        demo_mode=demo_mode,
        stores=stores,
    )


# Instance global sederhana; diimpor modul lain.
settings = load_settings()
