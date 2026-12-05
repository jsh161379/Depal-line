-- 계정 DB 이전 (2026-12-05, 장성찬) — admin/accounts (통신 규약에 추가 예정)
-- DB가 이미 있는 PC(서버 PC)에서 한 번 실행합니다. 이미 있으면 건너뛰므로 다시 실행해도 됩니다.
--   1) depaladmin_users에 updated_at 칸 추가 (순서가 뒤바뀐 계정 메시지를 거르는 기준)
--   2) ui_reader: depaladmin_users는 로그인·계정 목록에 필요한 열만 SELECT (created_at 제외)
--   3) ui_reader: grading_rules SELECT (성적서 F6가 판정 기준값을 읽음, 메시지 형식 v1.4.4)
-- 계정 행은 넣지 않습니다. 계정은 관리자 프로그램이 admin/accounts로 보내고 DB 저장 프로그램이 저장합니다.
-- ui_reader 계정이 localhost / % 중 없는 쪽은 GRANT 오류가 납니다. bat은 --force로 실행해서 넘어갑니다.
-- 주의: ui_reader@'192.168.1.%'처럼 DB 전체 SELECT를 가진 계정에는 열 제한이 적용되지 않습니다.

USE `aa_battery_inspection`;

SET @s = IF((SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'depaladmin_users' AND COLUMN_NAME = 'updated_at') = 0,
  'ALTER TABLE `depaladmin_users` ADD COLUMN `updated_at` datetime(3) DEFAULT NULL COMMENT ''마지막으로 바뀐 시각 (admin/accounts의 ts, 순서가 뒤바뀐 메시지 거르기)'' AFTER `last_login_at`',
  'SELECT ''updated_at 이미 있음''');
PREPARE st FROM @s; EXECUTE st; DEALLOCATE PREPARE st;

GRANT SELECT (`id`, `display_name`, `role`, `password_hash`, `salt`, `must_change_password`, `disabled`, `last_login_at`, `updated_at`)
  ON `aa_battery_inspection`.`depaladmin_users` TO 'ui_reader'@'localhost';
GRANT SELECT (`id`, `display_name`, `role`, `password_hash`, `salt`, `must_change_password`, `disabled`, `last_login_at`, `updated_at`)
  ON `aa_battery_inspection`.`depaladmin_users` TO 'ui_reader'@'%';
GRANT SELECT ON `aa_battery_inspection`.`grading_rules` TO 'ui_reader'@'localhost';
GRANT SELECT ON `aa_battery_inspection`.`grading_rules` TO 'ui_reader'@'%';

-- 확인
SELECT COLUMN_NAME, COLUMN_TYPE FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'depaladmin_users' ORDER BY ORDINAL_POSITION;
SELECT COUNT(*) AS accounts, SUM(role = 2 AND disabled = 0) AS active_admins FROM depaladmin_users;
