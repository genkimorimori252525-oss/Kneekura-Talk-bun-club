@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -m venv .venv
  if errorlevel 1 goto error
  .venv\Scripts\python.exe -m pip install -r requirements.txt
  if errorlevel 1 goto error
)
.venv\Scripts\python.exe talkbun.py
if errorlevel 1 goto error
exit /b 0
:error
echo Setup or launch failed. Check Python and requirements.
pause
exit /b 1
