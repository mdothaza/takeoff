@echo off
rem Creates the .venv virtual environment for the takeoff project and installs its packages.
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY if exist "%USERPROFILE%\anaconda3\python.exe" set "PY="%USERPROFILE%\anaconda3\python.exe""
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Could not find Python. Install it from https://www.python.org/downloads/ and run this again.
  pause
  exit /b 1
)

echo Using: %PY%
if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment in .venv ...
  %PY% -m venv .venv
  if errorlevel 1 ( echo Failed to create the virtual environment. & pause & exit /b 1 )
)

echo Installing packages ...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 ( echo Package install failed. & pause & exit /b 1 )

echo.
echo Done. Installed:
".venv\Scripts\python.exe" -m pip list
echo.
echo In VS Code: Ctrl+Shift+P, "Python: Select Interpreter", choose .venv
pause
