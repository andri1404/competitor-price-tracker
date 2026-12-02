#!/usr/bin/env bash
# Setup PostgreSQL portabel: ekstrak, initdb, start, buat database.
# Aman dijalankan ulang (idempoten).
set -e
cd "$(dirname "$0")/.."

DB_PASSWORD="${DB_PASSWORD:-pr1ceTrackerDev!}"
export PGPASSWORD="$DB_PASSWORD"

echo "[1/4] Ekstrak binary PostgreSQL..."
if [ ! -f pgsql/bin/postgres.exe ]; then
  .venv/Scripts/python -m zipfile -e .work/pgsql.zip .work/pgsql_extract
  inner=$(ls .work/pgsql_extract | head -1)
  mv ".work/pgsql_extract/$inner" pgsql
fi
echo "     binary: $(ls pgsql/bin/postgres.exe)"

echo "[2/4] Init cluster database (sekali saja)..."
if [ ! -f pgsql-data/PG_VERSION ]; then
  printf '%s' "$DB_PASSWORD" > .work/pgpass.txt
  ./pgsql/bin/initdb.exe -D pgsql-data -U price_tracker -E UTF8 -A scram-sha-256 \
      --pwfile=.work/pgpass.txt > .work/initdb.log 2>&1
  rm .work/pgpass.txt
  echo "     cluster baru dibuat di pgsql-data/"
else
  echo "     cluster sudah ada, dilewati"
fi

echo "[3/4] Start server PostgreSQL di port 5433..."
./pgsql/bin/pg_ctl.exe -D pgsql-data -o "-p 5433" -l .work/postgres.log status >/dev/null 2>&1 \
  && echo "     server sudah berjalan" \
  || ./pgsql/bin/pg_ctl.exe -D pgsql-data -o "-p 5433" -l .work/postgres.log start -w

echo "[4/4] Buat database price_tracker bila belum ada..."
./pgsql/bin/psql.exe -h 127.0.0.1 -p 5433 -U price_tracker -d postgres -tAc \
  "SELECT 1 FROM pg_database WHERE datname='price_tracker'" | grep -q 1 \
  || ./pgsql/bin/createdb.exe -h 127.0.0.1 -p 5433 -U price_tracker price_tracker

echo "PG_SETUP_DONE"
