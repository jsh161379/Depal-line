-- ============================================================
-- 2026-12-04  판정 기준 hw-v2.18에 부하 전압 기준(v_load_min) 채우기
--   저장 프로그램이 v_load_min 칸을 몰라서 버리던 동안 저장된 hw-v2.18 줄에만 값을 넣는다.
--   이미 v_load_min이 있으면 아무것도 바꾸지 않는다. 다른 버전·다른 표는 건드리지 않는다.
--   값은 컨트롤러(line_controller.py) RULE 설정과 같아야 한다. 아래 1.40은 요청 메시지 기준.
--   v_load_min이 A 말고 다른 등급에도 있으면 그 줄도 같이 추가해야 한다 (컨트롤러 설정 확인).
-- ============================================================
USE aa_battery_inspection;

-- 1) 실행 전 확인
SELECT rule_id, rule_version, voltage_and_resistance_thresholds, effective_at
FROM grading_rules WHERE rule_version = 'hw-v2.18';

-- 2) A 등급에 v_load_min이 없을 때만 1.40 추가 (rule_version은 고유 키라 안전 모드에서도 실행됨)
UPDATE grading_rules
SET voltage_and_resistance_thresholds =
      JSON_SET(voltage_and_resistance_thresholds, '$.A.v_load_min', CAST('1.40' AS DECIMAL(4,2)))
WHERE rule_version = 'hw-v2.18'
  AND voltage_and_resistance_thresholds IS NOT NULL
  AND JSON_EXTRACT(voltage_and_resistance_thresholds, '$.A.v_load_min') IS NULL;

-- 3) 실행 후 확인: A 안에 "v_load_min": 1.40 이 보이면 끝
SELECT rule_version, voltage_and_resistance_thresholds FROM grading_rules WHERE rule_version = 'hw-v2.18';
