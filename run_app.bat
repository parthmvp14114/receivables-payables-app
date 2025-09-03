@echo off
setlocal

echo ===============================================
echo   "Receivables ^& Payables Automation App Setup"
echo ===============================================

:: Step 1: Check if Python exists
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo Python not found! Downloading and installing...

    :: Download Python 3.11.9 (64-bit) installer
    powershell -Command "Invoke-WebRequest -Uri https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe -OutFile python-installer.exe"

    :: Install silently (system-wide, adds to PATH)
    start /wait python-installer.exe /quiet InstallAllUsers=1 PrependPath=1 Include_test=0

    :: Cleanup installer
    del python-installer.exe

    echo Python installed successfully. Restarting setup...
    start "" "%~f0"
    exit /b
)

:: Step 2: Ensure pip exists
python -m ensurepip --upgrade
python -m pip install --upgrade pip

:: Step 3: Install required packages
echo Installing required Python packages...
python -m pip install -r requirements.txt

:: Step 4: Run the app
echo Launching the Receivables ^& Payables App...
start "" python -m streamlit run main_app.py --server.port=8501

pause
