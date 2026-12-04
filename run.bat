@echo off
rem Starts the takeoff web app and opens it in Chrome. Close this window to stop it.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo The virtual environment is missing. Run setup.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -c "import streamlit, skimage, scipy, networkx, cv2" >nul 2>nul
if errorlevel 1 (
  echo Installing the web app packages, this takes a minute ...
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 ( echo Package install failed. & pause & exit /b 1 )
)

set "URL=http://localhost:8501"
rem Use Chrome when it is installed, otherwise the default browser.
set "OPEN=start %URL%"
reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe" >nul 2>nul && set "OPEN=start chrome %URL%"
reg query "HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe" >nul 2>nul && set "OPEN=start chrome %URL%"
rem Wait a few seconds for the app to start, then open the browser.
start "" /b cmd /c "ping -n 5 127.0.0.1 >nul & %OPEN%"

echo Takeoff is running at %URL%  -  close this window to stop it.
".venv\Scripts\python.exe" -m streamlit run app.py --server.headless true --server.port 8501
pause
