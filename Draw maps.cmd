@echo off
title Trackov - drawing the maps
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run Install first.
  pause
  exit /b 1
)
echo Drawing the maps from your installed game. It takes 20 minutes or more, better with the game closed.
echo If you close this window, run it again and it goes on where it was.
echo.
".venv\Scripts\python.exe" -E -m trackov.cartography %*
if not errorlevel 1 if defined TRACKOV_OPEN exit /b 0
echo.
pause
