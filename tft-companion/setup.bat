@echo off
cd /d "%~dp0"
where py >nul 2>nul || (echo Python is not installed. Get it from https://www.python.org/downloads/ and tick "Add to PATH". & pause & exit /b 1)
py -3 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if not exist comps.txt copy comps.example.txt comps.txt >nul
echo.
echo Done. Next: run calibrate.bat once (with TFT open, mid-game), then start.bat
pause
