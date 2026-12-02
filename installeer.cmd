@echo off
setlocal
title Rozengracht Inbox installeren
cd /d "%~dp0"
echo.
echo === Rozengracht Inbox installeren ===
echo.

where py >nul 2>nul
if errorlevel 1 (
  echo Python is nog niet geinstalleerd.
  echo Installeer eerst de "Python install manager" van python.org en start dit bestand opnieuw.
  start "" "https://www.python.org/downloads/windows/"
  pause
  exit /b 1
)

echo [1/3] Python 3.12 klaarzetten...
py -3.12 -c "import sys" >nul 2>nul
if errorlevel 1 py install 3.12
py -3.12 -c "import sys" >nul 2>nul || goto fout

echo [2/3] Onderdelen installeren...
py -3.12 -m pip install --disable-pip-version-check --no-warn-script-location -q -r requirements.txt || goto fout

echo [3/3] Snelkoppeling op het bureaublad maken...
powershell -NoProfile -Command ^
  "$d=[Environment]::GetFolderPath('Desktop');" ^
  "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Rozengracht Inbox.lnk'));" ^
  "$s.TargetPath=(Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\pyw.exe');" ^
  "$s.Arguments='-3.12 \"%~dp0app\main.py\"';" ^
  "$s.WorkingDirectory='%~dp0';" ^
  "$s.IconLocation='%~dp0app\icoon.ico,0';" ^
  "$s.Description='Rozengracht Inbox';" ^
  "$s.Save()" || goto fout

echo.
echo Klaar! Start "Rozengracht Inbox" vanaf het bureaublad.
echo Bij de eerste start maak je een eigen sleutel en wachtwoord voor deze pc.
echo.
pause
exit /b 0

:fout
echo.
echo Er ging iets mis. Maak een foto van dit venster en stuur die naar Frank.
pause
exit /b 1
