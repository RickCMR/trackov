@echo off
title Trackov
if not exist "%~dp0setup\install.ps1" (
  echo Extract the whole ZIP to a folder first, and run Install from there.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup\install.ps1" %*
if errorlevel 1 pause
