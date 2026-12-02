@echo off
REM Dijalankan oleh Task Scheduler "PriceTrackerDailyScrape" setiap hari.
REM cd ke root proyek, jalankan scrape, catat log.
cd /d "%~dp0.."
if not exist logs mkdir logs
.venv\Scripts\python.exe -m price_tracker scrape >> logs\schedule_run.log 2>&1
