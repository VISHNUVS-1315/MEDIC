@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Run SETUP.bat first. & pause & exit /b 1)
if not exist medkey.db (
 echo Choose the administrator password for this new local database. Minimum 10 characters.
 set /p MEDKEY_ADMIN_PASSWORD=Admin password: 
)
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
pause
