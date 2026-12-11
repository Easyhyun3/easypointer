@echo off
where python >nul 2>nul
if errorlevel 1 (
  echo Python is not installed.
  echo Install "Python 3" from the Microsoft Store or https://www.python.org , then run this file again.
  pause
  exit /b 1
)
python -c "import PySide6" >nul 2>nul
if errorlevel 1 (
  echo First run: installing PySide6. This takes 1-2 minutes...
  python -m pip install --quiet PySide6-Essentials
  if errorlevel 1 (
    echo Install failed. Check the internet connection and try again.
    pause
    exit /b 1
  )
)
start "" pythonw "%~dp0easypointer.pyw"
