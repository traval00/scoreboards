@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
where py >nul 2>nul
if %errorlevel%==0 (set PYRUN=py -3) else (set PYRUN=python)
echo --- Talent bot tests ^(offline, nothing touches the internet^) ---
%PYRUN% -m unittest tests.test_talent_bot -v
echo.
echo --- Talent bot self-test ---
%PYRUN% talent_bot.py selftest
echo.
echo --- LOGIQ machine tests ^(proves the drop-in broke nothing^) ---
%PYRUN% -m unittest discover -s tests
echo.
pause
