@echo off
REM ============================================================
REM  stop_line_test.bat - stop everything started by start_line_test.bat
REM   1) run_all.py --stop  (same as stop_all.bat: broker, server,
REM      controller, env relay, monitor)
REM   2) close every DEPAL-WIN window (Mega bridge, YOLO, AGV, server)
REM   3) stop Mega bridge / AGV relay / YOLO even if started by hand
REM  Option:  stop_line_test.bat apps   also closes admin + order programs
REM  Tip: pause or end the run in the admin program before stopping,
REM       because the Mega keeps its belt state when the bridge is closed.
REM ============================================================
cd /d %~dp0
title DEPAL stop
echo  [1] server side (run_all.py --stop)
python run_all.py --stop
echo  [2] DEPAL-WIN windows and relays
powershell -NoProfile -Command "$w = Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'cmd.exe' -and $_.CommandLine -cmatch 'DEPAL-WIN' }; foreach($x in $w){ Write-Host ('      close window PID ' + $x.ProcessId); taskkill /F /T /PID $x.ProcessId | Out-Null }; $l = Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*.exe' -and $_.CommandLine -match 'mega_bridge_v3\.py|agv_relay\.py|yolo_vision\.py' }; foreach($x in $l){ Write-Host ('      stop python PID ' + $x.ProcessId); Stop-Process -Id $x.ProcessId -Force }"
if /i "%~1"=="apps" (
  echo  [3] admin / order programs
  taskkill /IM DepalAdmin.exe /F >nul 2>&1
  taskkill /IM BareunOrder.exe /F >nul 2>&1
)
echo  Done.
timeout /t 3 >nul
