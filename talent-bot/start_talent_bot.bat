@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
where py >nul 2>nul
if %errorlevel%==0 (set PYRUN=py -3) else (set PYRUN=python)
echo ============================================================
echo  LOGIQ TALENT SCOUT BOT v1  (companion to start_logiq.bat)
echo  Finds REAL public cyber talent, scores it, and drafts intros.
echo  Drafts only. Nothing is sent. No logins. No passwords.
echo ============================================================
echo.
if not exist "growth\growth_machine.py" (
  echo PROBLEM: I can't find the growth folder. Put this file and talent_bot.py
  echo in the SAME folder as start_logiq.bat ^(C:\LOGIQ\microbuy_v1_1^) and try again.
  echo.
  pause
  exit /b 1
)
%PYRUN% talent_bot.py menu
echo.
pause
