@echo off
setlocal
REM ============================================================
REM  start_line_test.bat - v27 e-stop resume integration test
REM  One double-click starts the real-device test and the regular admin app.
REM
REM  Opens one titled window per program (tab title / window title):
REM    DEPAL-WIN SERVER  run_all.py --no-fake --env-port COM5 --estop-resume
REM                      (broker, central server, controller, DB writer, env Uno, monitor)
REM    DEPAL-WIN MEGA    mega_bridge_v3.py --port COM3 --show
REM    DEPAL-WIN YOLO    ..\yolo\yolo_vision.py --show
REM    DEPAL-WIN AGV     agv_relay.py --port COM7   (only with the agv option)
REM  + admin program (DepalAdmin.exe), order program optional
REM
REM  Stop everything: stop_line_test.bat
REM
REM  Options (add after the file name in cmd, or in a shortcut):
REM    agv      enable AGV and start its relay on this PC (agv_relay.py, COM7).
REM             Leave off when another PC already runs that relay.
REM    noagv    the controller does not send AGV commands (and no AGV relay)
REM    noyolo   no YOLO window
REM    nomega   no Mega bridge
REM    noapps   do not open the admin program
REM    order    also open the order program (BareunOrder.exe)
REM  Requires arm1 v27 and a Mega bridge that supports keeping the queue.
REM ============================================================

REM ===== settings: change here if a port moves =====
set ENV_PORT=COM5
set MEGA_PORT=COM3
set AGV_PORT=COM7
set USE_AGV=0
set AGV_RELAY=0
set USE_YOLO=1
set USE_MEGA=1
set OPEN_ADMIN=1
set OPEN_ORDER=0
REM ==================================================

:args
if "%~1"=="" goto argsdone
if /i "%~1"=="agv"    set USE_AGV=1
if /i "%~1"=="agv"    set AGV_RELAY=1
if /i "%~1"=="noagv"  set USE_AGV=0
if /i "%~1"=="noyolo" set USE_YOLO=0
if /i "%~1"=="nomega" set USE_MEGA=0
if /i "%~1"=="noapps" set OPEN_ADMIN=0
if /i "%~1"=="order"  set OPEN_ORDER=1
shift
goto args
:argsdone

set SRV=%~dp0
if "%SRV:~-1%"=="\" set SRV=%SRV:~0,-1%
for %%I in ("%SRV%\..") do set ROOT=%%~fI
set YOLO_DIR=%ROOT%\yolo
set ADMIN_EXE=%ROOT%\admin\src\DepalAdmin.Shell\bin\Debug\net8.0-windows\DepalAdmin.exe
set ORDER_EXE=%ROOT%\order\src\BareunOrder.Shell\bin\Debug\net8.0-windows\BareunOrder.exe

title DEPAL start
echo.
echo  DEPAL v27 resume integration test - start
echo  -------------------------------------------

if exist "%LOCALAPPDATA%\Python\bin\python.exe" set "PATH=%LOCALAPPDATA%\Python\bin;%PATH%"
where python >nul 2>&1
if errorlevel 1 (
  echo  [X] python not found in PATH.
  pause
  exit /b 1
)

REM already started? (windows opened by this file carry the DEPAL-WIN mark)
powershell -NoProfile -Command "if(Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'cmd.exe' -and $_.CommandLine -cmatch 'DEPAL-WIN' }){exit 1}else{exit 0}"
if errorlevel 1 (
  echo  [!] Already running. Run stop_line_test.bat first, then start again.
  pause
  exit /b 1
)

REM 1) server side: broker, central server, controller, env Uno relay, monitor
REM Refuse to reuse an existing broker, which may still have fake devices attached.
powershell.exe -NoProfile -Command "$ErrorActionPreference = 'Stop'; if ([System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() | Where-Object { $_.Port -eq 1883 }) { exit 1 }"
if errorlevel 1 (
  echo  [X] Port 1883 must be free. Stop the earlier test or simulator before retrying.
  pause
  exit /b 1
)
set RUNALL_OPTS=--no-fake --env-port %ENV_PORT% --estop-resume --no-llm
if "%USE_AGV%"=="1" set RUNALL_OPTS=%RUNALL_OPTS% --agv
echo  [1] SERVER : python run_all.py %RUNALL_OPTS%
start "DEPAL-WIN SERVER" /D "%SRV%" cmd /k "title DEPAL-WIN SERVER & python run_all.py %RUNALL_OPTS%"

REM wait until the MQTT broker (port 1883) answers, max 30 s
echo      waiting for broker 127.0.0.1:1883 ...
set /a WAITED=0
:waitbroker
powershell -NoProfile -Command "try{$c=New-Object Net.Sockets.TcpClient;$c.Connect('127.0.0.1',1883);$c.Close();exit 0}catch{exit 1}"
if not errorlevel 1 goto brokerok
set /a WAITED+=1
if %WAITED% geq 30 goto brokerfail
timeout /t 1 /nobreak >nul
goto waitbroker
:brokerfail
echo  [X] Broker did not start in 30 s. Look at the DEPAL-WIN SERVER window
echo      (it may be asking Y/n about programs that were left running).
echo      Fix it there, then run this file again after stop_line_test.bat.
pause
exit /b 1
:brokerok
echo      broker OK
REM give the central server and controller time to subscribe
timeout /t 4 /nobreak >nul

REM 2) Mega bridge (station conveyor)
if "%USE_MEGA%"=="1" (
  echo  [2] MEGA   : python mega_bridge_v3.py --port %MEGA_PORT% --show
  start "DEPAL-WIN MEGA" /D "%SRV%" cmd /k "title DEPAL-WIN MEGA & python mega_bridge_v3.py --port %MEGA_PORT% --show"
  timeout /t 1 /nobreak >nul
) else echo  [2] MEGA   : skipped

REM 3) YOLO with camera window
if "%USE_YOLO%"=="1" (
  echo  [3] YOLO   : python yolo_vision.py --show
  start "DEPAL-WIN YOLO" /D "%YOLO_DIR%" cmd /k "title DEPAL-WIN YOLO & python yolo_vision.py --show"
  timeout /t 1 /nobreak >nul
) else echo  [3] YOLO   : skipped

REM 4) AGV bluetooth relay (only with the agv option)
if "%USE_AGV%"=="0" set AGV_RELAY=0
if "%AGV_RELAY%"=="1" (
  echo  [4] AGV    : python agv_relay.py --port %AGV_PORT%
  start "DEPAL-WIN AGV" /D "%SRV%" cmd /k "title DEPAL-WIN AGV & python agv_relay.py --port %AGV_PORT%"
  timeout /t 1 /nobreak >nul
) else echo  [4] AGV    : skipped - relayed by another PC, add agv to start it here

REM 5) apps
if "%OPEN_ADMIN%"=="1" (
  if exist "%ADMIN_EXE%" (
    echo  [5] admin program
    for %%D in ("%ADMIN_EXE%") do start "" /D "%%~dpD" "%ADMIN_EXE%"
  ) else echo  [5] admin program not built: %ADMIN_EXE%
)
if "%OPEN_ORDER%"=="1" (
  if exist "%ORDER_EXE%" (
    echo  [6] order program
    for %%D in ("%ORDER_EXE%") do start "" /D "%%~dpD" "%ORDER_EXE%"
  ) else echo  [6] order program not built: %ORDER_EXE%
)

echo  -------------------------------------------
echo  Started. Robot arm 1 (Pi) connects to this PC by itself.
echo  Check: admin program - device status. Stop: stop_line_test.bat
echo  This window closes in 10 s.
timeout /t 10 >nul
exit /b 0
