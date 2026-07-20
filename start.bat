@echo off
cd /d "%~dp0"
start "" pythonw.exe run.py
if errorlevel 1 (
  echo Could not launch pythonw. Make sure Python 3 is installed, then run: py run.py
  py -3 run.py
)
