@echo off
cd /d "%~dp0"
echo Confronto CPU isolato: chiudere AI Orchestrator e gli altri programmi pesanti.
echo Usare soltanto un llama-server locale fidato e un GGUF singolo fino a 4 GiB.
where py >nul 2>nul
if errorlevel 1 (
  python backend_ab.py --interactive
) else (
  py -3 backend_ab.py --interactive
)
echo.
pause
