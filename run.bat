@echo off
cd /d "%~dp0"
set PY=py
where py >nul 2>nul || set PY=python
%PY% -m pip install -r requirements.txt || goto fail
%PY% veil.py || goto fail
goto end
:fail
echo Something went wrong. Copy the error above.
:end
pause
