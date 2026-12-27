@echo off
rem Builds dist\AMS-NFC-Writer.exe (one file, no console window).
rem Needs Python 3.10+ on PATH. Run from this folder: build.bat
setlocal
cd /d "%~dp0"

if not exist .venv (
    echo Creating virtual environment...
    python -m venv .venv || goto :fail
)
call .venv\Scripts\activate.bat || goto :fail

python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt -r requirements-dev.txt || goto :fail

echo Running tests...
python -m pytest -q || goto :fail

echo Building the .exe...
pyinstaller --noconfirm --clean --onefile --windowed ^
    --name AMS-NFC-Writer ^
    --hidden-import smartcard.pcsc.PCSCReader ^
    --hidden-import smartcard.pcsc.PCSCCardConnection ^
    --collect-submodules smartcard ^
    --collect-submodules ndef ^
    app.py || goto :fail

echo.
echo Done: %cd%\dist\AMS-NFC-Writer.exe
exit /b 0

:fail
echo.
echo Build failed.
exit /b 1
