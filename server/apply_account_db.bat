@echo off
rem 계정 DB 이전 적용 (DB 담당 2026-12-05)
rem   db\sql\accounts.sql (= db\DB_변경_2026-12-05_계정.sql 사본)
rem   depaladmin_users에 updated_at 칸 추가 + ui_reader 권한 (depaladmin_users 필요한 열, grading_rules)
rem 결과는 logs\apply_account_db.txt. 다시 실행해도 안전하다 (칸이 있으면 건너뜀).
rem 다 되면 DB 저장 프로그램을 다시 켠다 (stop_all.bat → start_all.bat). 시작 로그에 admin/accounts가 보이면 끝.
chcp 65001 >nul
cd /d "%~dp0"
if not exist logs mkdir logs
set MYSQL="C:\Program Files\MySQL\MySQL Server 8.2\bin\mysql.exe"
set OUT=logs\apply_account_db.txt
if defined AA_DB_PASSWORD set MYSQL_PWD=%AA_DB_PASSWORD%
echo === apply_account_db %date% %time% === > %OUT%
%MYSQL% -u root --force --default-character-set=utf8mb4 -t aa_battery_inspection < db\sql\accounts.sql >> %OUT% 2>&1
type %OUT%
echo.
echo DONE. GRANT errors for a missing ui_reader host are expected. Restart the server so the new DB writer starts.
pause
