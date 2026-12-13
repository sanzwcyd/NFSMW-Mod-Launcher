@echo off
rem Build lokal (butuh Python 3.12 di PATH). Alternatif tanpa install apa-apa: pakai GitHub Actions (lihat README).
python -m pip install -r requirements.txt pyinstaller || exit /b 1
python tools\fetch_engine.py || exit /b 1
pyinstaller --noconfirm --onefile --windowed --uac-admin --name NFSMWModLauncher --add-data "ui;ui" --add-data "engine;engine" app.py || exit /b 1
echo.
echo Selesai: dist\NFSMWModLauncher.exe
