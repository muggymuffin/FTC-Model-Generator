@echo off
setlocal
cd /d "%~dp0"
set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"

if not exist "%PYTHON_EXE%" (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Python was not found. Install Python 3.9 or newer, then run this file again.
    pause
    exit /b 1
  )
  echo Preparing the private Python environment...
  python -m venv "%~dp0.venv"
  if errorlevel 1 (
    echo Could not create the Python environment.
    pause
    exit /b 1
  )
)

"%PYTHON_EXE%" -c "import cadquery" >nul 2>nul
if errorlevel 1 (
  echo Downloading and installing the CAD tools. This may take a few minutes...
  "%PYTHON_EXE%" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Installation failed. Check your internet connection and try again.
    pause
    exit /b 1
  )
)

"%PYTHON_EXE%" shaft_insert_app.py
if errorlevel 1 pause
