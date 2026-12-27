@echo off
cd /d "%~dp0"
set PY=py -3
py -3 --version >nul 2>&1 || set PY=python
%PY% -c "import PySide6" >nul 2>&1 || %PY% -m pip install PySide6
%PY% main.py
if errorlevel 1 pause
