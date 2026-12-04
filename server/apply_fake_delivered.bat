@echo off
rem 2026-12-03 시연 전 정리: 가짜 대기 주문 6건을 배송 완료로 (가짜 데이터는 지우지 않음).
rem 1) DB 전체를 data\backup_before_fake_delivered_날짜.sql 로 백업 (data\ 는 git 제외)
rem 2) db\sql\fake_pending_to_delivered_2026-12-03.sql 실행. 결과는 logs\fake_delivered.txt
rem root 비밀번호를 두 번 물어봅니다 (백업 한 번, 변경 한 번). AA_DB_PASSWORD 가 있으면 묻지 않습니다.
rem 끝나면 주문 관리 프로그램을 다시 켜야 F3 숫자가 바뀝니다.
chcp 65001 >nul
cd /d "%~dp0"
set BIN=C:\Program Files\MySQL\MySQL Server 8.2\bin
set STAMP=%date:~0,4%%date:~5,2%%date:~8,2%
set BACKUP=data\backup_before_fake_delivered_%STAMP%.sql
set PW=-p
if defined AA_DB_PASSWORD (
  set MYSQL_PWD=%AA_DB_PASSWORD%
  set PW=
)
echo [1/2] 백업 중: %BACKUP%
"%BIN%\mysqldump.exe" -u root %PW% --default-character-set=utf8mb4 --single-transaction --routines --triggers --databases aa_battery_inspection > "%BACKUP%"
if errorlevel 1 goto fail_backup
for %%F in ("%BACKUP%") do if %%~zF LSS 1000 goto fail_backup
echo 백업 완료.
echo [2/2] 가짜 대기 주문 6건 → 배송 완료
"%BIN%\mysql.exe" -u root %PW% --default-character-set=utf8mb4 -t < db\sql\fake_pending_to_delivered_2026-12-03.sql > logs\fake_delivered.txt
if errorlevel 1 goto fail
type logs\fake_delivered.txt
echo.
echo DONE. 주문 관리 프로그램을 다시 켜서 F3 재고를 확인하세요.
pause
exit /b 0
:fail_backup
echo 백업 실패 - 변경하지 않았습니다.
pause
exit /b 1
:fail
type logs\fake_delivered.txt
echo FAILED - logs\fake_delivered.txt
pause
exit /b 1
