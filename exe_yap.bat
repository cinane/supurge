@echo off
cd /d "%~dp0"
set PY=py -3
py -3 --version >nul 2>&1 || set PY=python
%PY% -m pip install PySide6 pyinstaller || (pause & exit /b 1)
%PY% -m PyInstaller --noconfirm --onefile --windowed --name Supurge main.py
echo.
echo Bittiyse program: dist\Supurge.exe
pause
