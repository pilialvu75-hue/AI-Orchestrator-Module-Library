@echo off
cd /d "%~dp0"
echo Chiudere AI Orchestrator prima del test.
echo 1 = CPU (primo test consigliato)
echo 2 = CUDA NVIDIA (se supportato)
echo 3 = Vulkan NVIDIA (se supportato)
choice /C 123 /N /M "Scegli 1, 2 o 3: "
if errorlevel 3 goto vulkan
if errorlevel 2 goto cuda
set "backend=cpu"
goto strategy
:cuda
set "backend=cuda"
goto strategy
:vulkan
set "backend=vulkan"
:strategy
choice /C 12 /N /M "1 = test base, 2 = tutte le strategie supportate: "
if errorlevel 2 goto extended
set "extra="
goto run
:extended
set "extra=--all-strategies"
:run
where py >nul 2>nul
if errorlevel 1 (
  python -m unittest -v && python rd3.py --backend %backend% %extra%
) else (
  py -3 -m unittest -v && py -3 rd3.py --backend %backend% %extra%
)
pause
