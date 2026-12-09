@echo off
REM ============================================================
REM  START-CORE - starts ONLY the money stack, one window each:
REM    1. PMUS scout        (Polymarket calls)
REM    2. PMUS executor     (Polymarket live orders)
REM    3. Meme desk         (live, armed)
REM    4. Desk dashboard    (the chain-truth page)
REM  Nothing else starts. No watchdog. No Kalshi. No extras.
REM  Tradier is NOT here - it runs on Orion's VM, not this PC.
REM  If a window shows an error, leave it open and photo it -
REM  the error line says exactly which line to fix.
REM ============================================================

start "PMUS SCOUT" cmd /k "cd /d D:\PMUS && python vet_signal.py"
timeout /t 5 /nobreak >nul

start "PMUS EXECUTOR" cmd /k "cd /d D:\PMUS && python pmus_executor_live.py"
timeout /t 5 /nobreak >nul

start "MEME DESK" cmd /k "cd /d D:\MemeDeskV4Live && python run_live.py"
timeout /t 5 /nobreak >nul

start "DESK DASHBOARD" cmd /k "cd /d D:\MIOS_bundle\dashboard && python dashboard.py"

echo.
echo Core stack started: PMUS scout, PMUS executor, meme desk, dashboard.
echo Tradier runs on the VM - nothing to start here.
echo This window can be closed.
pause
