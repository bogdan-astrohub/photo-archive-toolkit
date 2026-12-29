@echo off
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 "%~dp0PhotoBackup.pyw"
) else (
  python "%~dp0PhotoBackup.pyw"
)
if errorlevel 1 (
  echo.
  echo Could not start the app. Install Python 3 for Windows and try again.
  pause
)
