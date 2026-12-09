@echo off
REM ============================================================
REM  SETUP-NEW-PC - checks this computer has everything the
REM  stack needs, installs the one small extra, and tells you
REM  in plain words what is missing. It changes NOTHING in the
REM  bot folders. Run it AFTER Python is installed.
REM ============================================================
set FAIL=0

echo.
echo === STEP 1: Is Python here? ===
python --version 2>nul
if errorlevel 1 (
  echo MISSING: Python is NOT installed on this computer.
  echo Fix: go to python.org/downloads, download Python, run it,
  echo and CHECK the box "Add python.exe to PATH" before Install.
  echo Then run this file again.
  set FAIL=1
  goto END
)
echo OK: Python is installed.
echo.

echo === STEP 2: Are the bot folders on the D drive? ===
for %%F in (D:\PMUS D:\MemeDeskV4Live D:\MIOS_bundle\dashboard D:\microbuy_v1_1) do (
  if exist %%F ( echo OK: %%F ) else ( echo MISSING FOLDER: %%F & set FAIL=1 )
)
echo.

echo === STEP 3: Are the main files in place? ===
for %%F in (D:\PMUS\vet_signal.py D:\PMUS\pmus_executor_live.py D:\MemeDeskV4Live\run_live.py D:\MIOS_bundle\dashboard\dashboard.py D:\microbuy_v1_1\start_logiq.bat) do (
  if exist %%F ( echo OK: %%F ) else ( echo MISSING FILE: %%F & set FAIL=1 )
)
echo.

echo === STEP 4: Can the Polymarket executor find its SDK? ===
cd /d D:\PMUS
python -c "import polymarket_us" 2>nul
if errorlevel 1 (
  echo MISSING: the polymarket_us SDK is not reachable from D:\PMUS.
  echo Photo this window and send it to Orion - he will send the SDK.
  set FAIL=1
) else (
  echo OK: polymarket_us SDK found.
)
echo.

echo === STEP 5: The one small extra (Word files for the LOGIQ machine) ===
python -m pip install --quiet python-docx
python -c "import docx" 2>nul
if errorlevel 1 (
  echo NOTE: python-docx did not install. The LOGIQ machine still works;
  echo only the Word-file copies of quotes are skipped. Not a blocker.
) else (
  echo OK: python-docx installed.
)
echo.

:END
echo ============================================================
if "%FAIL%"=="0" (
  echo ALL CHECKS PASSED. This computer is ready.
  echo Next: run START-CORE.bat, then start_logiq.bat.
) else (
  echo SOME CHECKS FAILED - read the MISSING lines above.
  echo Photo this window and send it to Orion.
)
echo ============================================================
pause
