-- 주문 관리 프로그램 조회용 읽기 전용 계정(ui_reader)에 주문 테이블 SELECT 권한 (2026-11-17)
-- 계정이 localhost / % 중 있는 쪽만 적용된다. 없는 쪽은 오류가 나지만 --force로 실행해서 넘어간다.
GRANT SELECT ON `aa_battery_inspection`.`orders`           TO 'ui_reader'@'localhost';
GRANT SELECT ON `aa_battery_inspection`.`order_items`      TO 'ui_reader'@'localhost';
GRANT SELECT ON `aa_battery_inspection`.`order_status_log` TO 'ui_reader'@'localhost';
GRANT SELECT ON `aa_battery_inspection`.`order_runs`       TO 'ui_reader'@'localhost';
GRANT SELECT ON `aa_battery_inspection`.`stock`            TO 'ui_reader'@'localhost';
GRANT SELECT ON `aa_battery_inspection`.`stock_log`        TO 'ui_reader'@'localhost';
GRANT SELECT ON `aa_battery_inspection`.`inquiries`        TO 'ui_reader'@'localhost';
GRANT SELECT ON `aa_battery_inspection`.`orders`           TO 'ui_reader'@'%';
GRANT SELECT ON `aa_battery_inspection`.`order_items`      TO 'ui_reader'@'%';
GRANT SELECT ON `aa_battery_inspection`.`order_status_log` TO 'ui_reader'@'%';
GRANT SELECT ON `aa_battery_inspection`.`order_runs`       TO 'ui_reader'@'%';
GRANT SELECT ON `aa_battery_inspection`.`stock`            TO 'ui_reader'@'%';
GRANT SELECT ON `aa_battery_inspection`.`stock_log`        TO 'ui_reader'@'%';
GRANT SELECT ON `aa_battery_inspection`.`inquiries`        TO 'ui_reader'@'%';
-- 11-18: 검사 성적서 탭이 외관·극 방향 결과를 읽음 (DB 담당 수정본)
GRANT SELECT ON `aa_battery_inspection`.`visual_inspections` TO 'ui_reader'@'localhost';
GRANT SELECT ON `aa_battery_inspection`.`visual_inspections` TO 'ui_reader'@'%';
-- 12-05: 계정 DB 이전 — depaladmin_users는 로그인·계정 목록에 필요한 열만, 성적서(F6) 판정 기준값
GRANT SELECT (`id`, `display_name`, `role`, `password_hash`, `salt`, `must_change_password`, `disabled`, `last_login_at`, `updated_at`) ON `aa_battery_inspection`.`depaladmin_users` TO 'ui_reader'@'localhost';
GRANT SELECT (`id`, `display_name`, `role`, `password_hash`, `salt`, `must_change_password`, `disabled`, `last_login_at`, `updated_at`) ON `aa_battery_inspection`.`depaladmin_users` TO 'ui_reader'@'%';
GRANT SELECT ON `aa_battery_inspection`.`grading_rules` TO 'ui_reader'@'localhost';
GRANT SELECT ON `aa_battery_inspection`.`grading_rules` TO 'ui_reader'@'%';
