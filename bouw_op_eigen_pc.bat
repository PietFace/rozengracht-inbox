@echo off
rem Bouwt RozengrachtInbox.exe op deze Windows-pc. Nodig: Python 3.12 van python.org (met "Add to PATH").
cd /d "%~dp0"
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller || goto fout
python -m PyInstaller --noconfirm --clean --windowed --onefile --name RozengrachtInbox --icon app\icoon.ico --add-data "app\ui;ui" --paths app app\main.py || goto fout
echo.
echo Klaar: dist\RozengrachtInbox.exe
pause
exit /b 0
:fout
echo Er ging iets mis, zie de meldingen hierboven.
pause
exit /b 1
