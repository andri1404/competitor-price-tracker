@echo off
REM Mematikan server PostgreSQL portabel price_tracker.
cd /d "%~dp0.."
pgsql\bin\pg_ctl.exe -D pgsql-data stop -m fast
