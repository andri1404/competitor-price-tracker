@echo off
REM Menyalakan server PostgreSQL portabel price_tracker (port 5433).
cd /d "%~dp0.."
pgsql\bin\pg_ctl.exe -D pgsql-data -o "-p 5433" -l .work\postgres.log start -w
