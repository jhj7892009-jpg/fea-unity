@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 setup_engine.py
  goto end
)
where python >nul 2>nul
if %errorlevel%==0 (
  python setup_engine.py
  goto end
)
echo Python 3.10 - 3.14 (64-bit) is required: https://www.python.org/downloads/
:end
pause
