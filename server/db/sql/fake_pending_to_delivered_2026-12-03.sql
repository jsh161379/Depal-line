-- ============================================================
-- 2026-12-03  시연 전 정리: 가짜 대기 주문 6건 → 배송 완료
--   가짜 데이터(test_fake_data.sql, 11/18)는 지우지 않는다 (조시현 결정).
--   접수·출고 검사로 남은 가짜 주문 6건만 delivered로 바꿔 F3 "판매 가능"이 라인 A를 다시 쓰게 한다.
--   바뀌는 것: orders 6행의 order_status·updated_at, order_status_log 6행 추가.
--   안 바뀌는 것: order_items, order_runs, runs, battery_cycles, stock, stock_log, inquiries.
--   received/inspect인 행만 바꾸므로 여러 번 실행해도 두 번째부터는 바뀌는 게 없다.
--   되돌리기: 백업(data\backup_*.sql)으로 복원하거나, order_status_log의
--             changed_by='db:demo fake delivered' 줄의 from_status로 되돌림.
-- ============================================================
USE aa_battery_inspection;

SET @nos = 'BR-20261117-HJDH,BR-20261117-LSMS,BR-20261118-HW7T,BR-20261118-V25C,BR-20261118-RBF6,BR-20261118-U2AF';
SET @at = NOW(3);

-- 1) 실행 전 확인
SELECT order_no, order_status, updated_at FROM orders WHERE FIND_IN_SET(order_no, @nos) ORDER BY order_no;

START TRANSACTION;

-- 2) 기록 먼저 (현재 상태 → delivered)
INSERT INTO order_status_log (order_no, from_status, to_status, changed_at, changed_by)
SELECT order_no, order_status, 'delivered', @at, 'db:demo fake delivered'
FROM orders
WHERE FIND_IN_SET(order_no, @nos) AND order_status IN ('received', 'inspect');

-- 3) 상태 바꾸기
SET @old_safe = @@SQL_SAFE_UPDATES;
SET SQL_SAFE_UPDATES = 0;
UPDATE orders SET order_status = 'delivered', updated_at = @at
WHERE FIND_IN_SET(order_no, @nos) AND order_status IN ('received', 'inspect');
SET SQL_SAFE_UPDATES = @old_safe;

COMMIT;

-- 4) 실행 후 확인: 6건 모두 delivered, 남은 대기 주문 목록
SELECT order_no, order_status, updated_at FROM orders WHERE FIND_IN_SET(order_no, @nos) ORDER BY order_no;
SELECT order_no, order_status, received_at FROM orders WHERE order_status IN ('received', 'inspect') ORDER BY received_at;
