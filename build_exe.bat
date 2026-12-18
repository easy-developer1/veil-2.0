@echo off
cd /d "%~dp0"
set PY=py
where py >nul 2>nul || set PY=python
%PY% -m pip install -r requirements.txt || goto fail
%PY% -m pip install pyinstaller || goto fail
%PY% -m PyInstaller --noconfirm --clean --windowed --name Veil --icon assets\veil.ico --add-data "assets;assets" veil.py || goto fail
echo Done. Your app is dist\Veil\Veil.exe
goto end
:fail
echo Something went wrong. Copy the error above.
:end
pause
