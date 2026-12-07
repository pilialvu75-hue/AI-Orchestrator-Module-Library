@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python -m unittest -v && python lab.py
) else (
  py -3 -m unittest -v && py -3 lab.py
)
echo.
pause
