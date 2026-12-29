@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python demo.py --out demo-output
) else (
  py -3 demo.py --out demo-output
)
echo.
echo If demo-output already exists, use a different --out folder or rename the old demo folder.
pause
