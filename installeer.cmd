@echo off
title Rozengracht Inbox
cd /d "%~dp0"
where pyw >nul 2>nul
if errorlevel 1 (
  echo Python is nog niet geinstalleerd.
  echo Installeer eerst de "Python install manager" van python.org en start dit bestand opnieuw.
  start "" "https://www.python.org/downloads/windows/"
  pause
  exit /b 1
)
start "" pyw "%~dp0app\main.py"
