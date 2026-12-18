@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
start "" http://localhost:5757
python -m tftc --demo
pause
