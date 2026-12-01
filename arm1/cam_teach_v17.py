# 카메라 + 손으로 칸 가르치기  (cam_teach_v16.py 를 대신함, pi_arm1_v18.py 와 같은 폴더에)
# v5: 팔레트 2줄 × 3칸 (퍽 6개)
# v6: ① 단계에서 실시간 화면을 보며 빨간 점이 퍽에 찍혔을 때 스페이스로 저장
#     --nohome : 칸마다 대기 자세로 가지 않음 (팔이 카메라를 가리거나 그림자가 질 때)
# v17: 6칸 연속 시험
#   python3 cam_teach_v17.py runall           팔레트 6칸을 [0,0]→[1,2] 순서로 한 번에 (한 판)
#   python3 cam_teach_v17.py runall 3         3판 반복 (판마다 퍽 6개 다시 채우고 엔터)
#   실패한 칸은 건너뛰고 계속, 끝에 칸별 성공·실패 표 출력. Ctrl+C 로 멈춤
# v16: pi_arm1_v18 사용 (각도 자동 보정 끔, 가르친 각도 그대로)
# v15: pi_arm1_v17 사용 (놓는 자세만 처짐 보정 + 보정값 기억 → 빠름). edit 로 단계를 고치면 그 단계 기억값 초기화
# v14: 전체 경로 중 한 단계만 다시 가르치기
#   python3 cam_teach_v17.py edit 1 2 12     칸 [1,2] 경로의 12단계 자세만 새로 (1~11단계를 재생해 그 자리까지 간 뒤 손으로 맞춤)
#   pi_arm1_v16 사용 (처짐 보정 강화)
# v13: pi_arm1_v15 사용 (재생 중 처짐 자동 보정)
# v12: pi_arm1_v14 사용 (재생 중 거의 도착하면 다음 단계, 멈춘 단계·각도 차이 출력)
# v11: 칸마다 집기부터 컨베이어에 놓기까지 '전체 경로'를 손으로 가르치기 (좌표 계산 없음 → 건전지 충돌 방지)
#   python3 cam_teach_v17.py full 0 0        칸 [0,0] 전체 경로 가르치기 (다가가기 → 집기 → 들기 → 컨베이어 → 놓기 → 빠지기)
#   python3 cam_teach_v17.py run 0 0         전체 경로가 있으면 그대로 재생 (카메라는 퍽이 있는지만 확인)
# v10: 카메라 창을 크게 (기본 960×720, 마우스로 창 크기 조절 가능). 시작할 때 실제 카메라 해상도 출력
# v9: pi_arm1_v12 사용 (밀림 5mm 이하면 가르친 각도로 집기, 좌표 실패 시 각도로 다시)
# v8: 컨베이어 놓는 지점 좌표 가르치기 (모든 칸이 같은 지점에 놓음)
#   python3 cam_teach_v17.py belt             컨베이어 위·놓는 높이 2자세 저장 + 좌표(cm) 출력 → ~/belt.json
#   place 는 이제 '들어 올리기·중간 자세'까지만 가르침. 컨베이어 쪽은 belt 지점으로 자동 연결
# v7: 칸마다 컨베이어까지 '놓기 경로' 가르치기 + 집기~놓기 한 번에 시험
#   python3 cam_teach_v17.py place 0 0        칸 [0,0] 을 집은 뒤 컨베이어에 놓기까지 경로 가르치기
#   python3 cam_teach_v17.py run 0 0          칸 [0,0] 집기 → 놓기 경로 → 대기 자세 (서버 없이 전체 시험)
#   teach 로 집는 자세를 다시 가르쳐도 놓기 경로는 남음 (집는 자세가 많이 바뀌었으면 place 도 다시)
#
#   python3 cam_teach_v17.py view             카메라 화면 보기 (물체에 빨간 점이 찍히는지 확인)
#   python3 cam_teach_v17.py teach            칸 6개 차례로 가르치기
#   python3 cam_teach_v17.py teach 1 2        칸 [1,2] 하나만 다시
#   python3 cam_teach_v17.py test 0 0         칸 [0,0] 집어 보기 (카메라 보정 → 집기 → 제자리에 놓기)
#   python3 cam_teach_v17.py list             가르친 칸 목록
#   python3 cam_teach_v17.py color          퍽 색 맞추기: 화면에서 퍽을 클릭 → 그 색만 찾게 저장
#   python3 cam_teach_v17.py color reset    색 맞춘 것 지우기 (기본 초록색으로)
#   기본은 초록 퍽. 귤로 시험할 때는 뒤에 --orange
#
# 칸 하나 가르치는 순서
#   1) 로봇이 대기 자세(home)로 감 (카메라 화면에서 비켜 줌)
#   2) 물체를 그 칸에 놓고 엔터 → 카메라가 사진 찍어 위치 기억
#   3) 엔터 → 힘 빠짐 → 손으로 팔을 집는 자세에 맞추고 엔터 → 저장
# 3칸 이상(2줄 모두) 가르치면 카메라 보정이 자동으로 켜짐. 따로 보정 단계 없음
import json
import sys
import time

import cv2

import pi_arm1_v18 as P

ARGS = [a for a in sys.argv[1:] if a not in ("--orange", "--green", "--nohome")]
NO_HOME = "--nohome" in sys.argv
if "--orange" in sys.argv:
    P.TARGET = "orange"
if "--green" in sys.argv:
    P.TARGET = "green"


WIN_W, WIN_H = 960, 720       # 카메라 창 크기 (화면 표시만 키움, 좌표 계산은 원래 해상도 그대로)
_opened = set()


def open_window(name):
    if name in _opened:
        return
    cv2.namedWindow(name, cv2.WINDOW_NORMAL)      # 창 크기를 바꿔도 클릭 좌표는 원래 영상 기준으로 맞춰짐
    cv2.resizeWindow(name, WIN_W, WIN_H)
    _opened.add(name)


def show(frame, cells=None, wait=1):
    out = frame.copy()
    for u, v, _ in P.detect(frame):
        cv2.circle(out, (int(u), int(v)), 8, (0, 0, 255), -1)
    for k, c in (cells or {}).items():
        if c.get("px"):
            u, v = map(int, c["px"])
            cv2.circle(out, (u, v), P.SEARCH_PX, (0, 200, 0), 1)
            cv2.putText(out, k, (u - 15, v - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 0), 1)
    try:
        open_window("camera (q = close)")
        cv2.imshow("camera (q = close)", out)
        return cv2.waitKey(wait) & 0xFF
    except cv2.error:
        cv2.imwrite("/tmp/cam_view.jpg", out)           # 화면이 없으면 사진 파일로
        return -1


def read_pose(mc):
    for _ in range(8):
        a, c = mc.get_angles(), mc.get_coords()
        if isinstance(a, list) and len(a) == 6 and isinstance(c, list) and len(c) == 6:
            return [round(v, 2) for v in a], [round(v, 2) for v in c]
        time.sleep(0.3)
    return None, None


def print_resolution(frame):
    h, w = frame.shape[:2]
    print(f"카메라 해상도 {w}×{h}" + ("" if (w, h) == (P.CAM_W, P.CAM_H) else f"  ⚠ 원래 {P.CAM_W}×{P.CAM_H} 이어야 해요 (USB 다시 꽂아 보기)"))


def view():
    cap = P.open_camera()
    cells = P.load_cells()
    print_resolution(P.grab(cap))
    print("빨간 점 = 찾은 물체, 초록 원 = 가르친 칸.  창을 누르고 q 로 끝")
    while show(P.grab(cap), cells, 30) != ord("q"):
        pass


def color(reset=False):
    """화면에서 퍽을 클릭하면 그 색 범위를 ~/cam_color.json 에 저장"""
    import json
    import os
    import numpy as np
    if reset:
        if os.path.exists(P.COLOR_PATH):
            os.remove(P.COLOR_PATH)
        print("색 맞춘 것을 지웠어요 (기본 초록색으로 찾음)")
        return
    cap = P.open_camera()
    state = {"frame": None, "saved": False}

    def on_click(event, x, y, flags, param):
        if event != cv2.EVENT_LBUTTONDOWN or state["frame"] is None:
            return
        hsv = cv2.cvtColor(cv2.GaussianBlur(state["frame"], (7, 7), 0), cv2.COLOR_BGR2HSV)
        patch = hsv[max(0, y - 4):y + 5, max(0, x - 4):x + 5].reshape(-1, 3)
        h, sat, val = [int(v) for v in np.median(patch, axis=0)]
        low = [max(0, h - 12), max(40, sat - 70), max(30, val - 90)]
        high = [min(179, h + 12), 255, 255]
        with open(P.COLOR_PATH, "w", encoding="utf-8") as f:
            json.dump({"low": low, "high": high}, f)
        P.COLORS["color"] = (tuple(low), tuple(high))
        P.TARGET = "color"
        state["saved"] = True
        print(f"저장: 색(H) {h}, 진하기(S) {sat}, 밝기(V) {val} → 범위 {low} ~ {high}")

    win = "color: click the puck (q = done)"
    print("화면에서 퍽을 클릭하세요. 빨간 점이 퍽에만 찍히면 q")
    open_window(win)
    cv2.setMouseCallback(win, on_click)
    while True:
        frame = P.grab(cap)
        state["frame"] = frame
        out = frame.copy()
        for u, v, _ in P.detect(frame):
            cv2.circle(out, (int(u), int(v)), 8, (0, 0, 255), -1)
        cv2.imshow(win, out)
        if cv2.waitKey(30) & 0xFF == ord("q"):
            break
    print("색 저장됨" if state["saved"] else "클릭 안 함 → 그대로")


def capture_live(cap, cells):
    """실시간 화면에서 스페이스를 누른 순간의 물체 위치. ('found', 'ok'|'s'|'q')"""
    for _ in range(5):                                  # 쌓인 옛날 화면 버리기
        cap.read()
    while True:
        ok, frame = cap.read()
        if not ok:
            continue
        found = P.detect(frame)
        key = show(frame, cells, 30)
        if key == -1:                                   # 화면이 없을 때는 터미널 입력으로
            k = input("      (창 없음) 엔터 = 찍기, s/q > ").strip().lower()
            key = ord(k) if k in ("s", "q") else ord(" ")
        if key in (ord(" "), 13):
            if found:
                return found, "ok"
            print("      ⚠ 빨간 점이 없어요. 퍽 위치·조명을 확인하고 다시 스페이스")
        elif key == ord("s"):
            return None, "s"
        elif key == ord("q"):
            return None, "q"


def teach(only=None):
    arm = P.Arm(False)
    mc = arm.mc
    cap = P.open_camera()
    cells = P.load_cells()
    order = [only] if only else [(r, c) for r in range(P.ROWS) for c in range(P.COLS)]
    print("⚠ 힘을 풀면 팔이 처져요. 한 손으로 받치세요.")
    print("   엔터 = 진행 / s = 이 칸 건너뛰기 / q = 끝\n")
    for r, c in order:
        key = f"{r}_{c}"
        if input(f"칸 [{r},{c}] 시작? > ").strip().lower() in ("q",):
            break
        if not NO_HOME:
            arm.home()                                  # 카메라에서 비켜 주기
        print("   ① 물체를 이 칸에 '하나만' 놓으세요.")
        print("      카메라 창에서 빨간 점이 물체에 찍히면 창을 누르고 스페이스")
        print("      (s = 이 칸 건너뛰기, q = 끝)")
        found, choice = capture_live(cap, cells)
        if choice == "q":
            break
        if choice == "s":
            continue
        u, v, _ = found[0]
        print(f"   카메라 위치 기억 ({u:.0f}, {v:.0f})")

        mc.set_gripper_state(0, 40)
        time.sleep(1.0)
        mc.release_all_servos()
        input("   ② 손으로 팔을 옮겨 집게가 물체를 집는 위치에 맞추고, 잡은 채로 엔터 ")
        mc.power_on()
        time.sleep(0.8)
        angles, coords = read_pose(mc)
        if angles is None:
            print("   ⚠ 팔 위치를 못 읽었어요. 이 칸 다시")
            continue
        if any(not (lo <= a <= hi) for a, (lo, hi) in zip(angles, P.LIMITS)):
            angles = [round(min(max(a, lo), hi), 2) for a, (lo, hi) in zip(angles, P.LIMITS)]
            arm._move(angles)                           # 한계 넘은 채로 두면 잠김 → 살짝 되돌림
            a2, c2 = read_pose(mc)
            if a2:
                coords = c2
            print("   (한계를 살짝 넘어서 한계 값으로 맞춰 저장)")
        cells[key] = {**cells.get(key, {}), "angles": angles, "coords": coords, "px": [round(u, 1), round(v, 1)]}
        if cells[key].get("place"):
            print("   (이 칸의 놓기 경로는 그대로 둠. 집는 자세가 많이 바뀌었으면 place 로 다시 가르치세요)")
        P.save_cells(cells)
        print("   ✓ 저장\n")
    arm.home()
    print("가르친 칸:", " ".join(sorted(cells)) or "없음")
    print("카메라 보정:", "켜짐" if P.px_to_mm(cells) is not None else "꺼짐 (2줄 모두 해서 3칸 이상 필요)")


def test(r, c):
    arm = P.Arm(False)
    cap = P.open_camera()
    cells = P.load_cells()
    key = f"{r}_{c}"
    if key not in cells:
        print(f"칸 [{r},{c}] 은(는) 아직 안 가르쳤어요")
        return
    arm.home()
    input(f"칸 [{r},{c}] 에 물체를 놓고 엔터 (조금 비뚤게 놔 봐도 돼요) ")
    fix, msg = P.camera_fix(cap, cells, key)
    print("  ", msg)
    ok, err = P.pick_cell(arm, cells[key], put_back=True, fix=fix)
    print("→ 성공" if ok else f"→ 실패 ({err})")
    arm.home()


JOINTS = range(1, 7)          # 관절 1~6 (집게는 빼고 힘을 풀어야 잡은 퍽이 안 떨어짐)


def release_joints(mc):
    for j in JOINTS:
        mc.release_servo(j)
        time.sleep(0.05)


def lock_joints(mc):
    for j in JOINTS:
        mc.focus_servo(j)
        time.sleep(0.05)


def show_steps(steps):
    for i, s in enumerate(steps, 1):
        if s["type"] == "move":
            print(f"  {i}. 이동 {s['angles']}")
        elif s["type"] == "grip":
            print(f"  {i}. 집게 {'닫기' if s['close'] else '열기'}")
        else:
            print(f"  {i}. 대기 {s['sec']}초")


def cm(coords):
    x, y, z = coords[:3]
    r = (x ** 2 + y ** 2) ** 0.5
    return f"x {x / 10:.1f}cm, y {y / 10:.1f}cm, 높이 {z / 10:.1f}cm (바닥 중심에서 {r / 10:.1f}cm)"


def hand_pose(arm, mc, msg):
    """관절 힘만 풀고 손으로 옮긴 자세의 (각도, 좌표)"""
    while True:
        release_joints(mc)
        input(msg)
        lock_joints(mc)
        time.sleep(0.8)
        angles, coords = read_pose(mc)
        if angles is None:
            print("  ⚠ 위치를 못 읽었어요. 다시 해 주세요.")
            continue
        clamped = [round(min(max(a, lo), hi), 2) for a, (lo, hi) in zip(angles, P.LIMITS)]
        if clamped != angles:
            arm._move(clamped)
            a2, c2 = read_pose(mc)
            if c2:
                coords = c2
            print("  (한계를 살짝 넘어서 한계 값으로 맞춤)")
        return clamped, coords


def teach_belt():
    """컨베이어에 놓는 지점: ① 컨베이어 위(빠지는 자세 겸용) ② 놓는 높이"""
    arm = P.Arm(False)
    mc = arm.mc
    old = P.load_belt()
    if old:
        print("지금 저장된 컨베이어 지점")
        print("  위   :", cm(old["above"]["coords"]))
        print("  놓기 :", cm(old["drop"]["coords"]))
        if input("새로 가르칠까요? (y=새로 / 그 외=끝) ").strip().lower() != "y":
            return
    mc.set_gripper_state(1, P.GRIP_SPEED)
    time.sleep(1.2)
    print("⚠ 한 손으로 팔을 받치세요. 집게에 퍽을 물린 상태로 하면 높이를 맞추기 쉬워요.")
    above_a, above_c = hand_pose(arm, mc, "① 집게가 컨베이어 '놓을 자리 바로 위'(퍽 바닥이 벨트에서 3~5cm 위)에 오게 옮기고 엔터 ")
    print("   저장:", cm(above_c))
    drop_a, drop_c = hand_pose(arm, mc, "② 그대로 내려서 퍽 바닥이 벨트에 닿기 직전 높이로 맞추고 엔터 ")
    print("   저장:", cm(drop_c))
    gap = abs(above_c[2] - drop_c[2]) / 10
    side = ((above_c[0] - drop_c[0]) ** 2 + (above_c[1] - drop_c[1]) ** 2) ** 0.5 / 10
    if side > 2:
        print(f"  ⚠ 위·놓기 자세가 옆으로 {side:.1f}cm 어긋나요. 똑바로 위아래가 되게 다시 하는 걸 권장해요.")
    print(f"  위·놓기 높이 차이 {gap:.1f}cm")
    with open(P.BELT_PATH, "w", encoding="utf-8") as f:
        json.dump({"above": {"angles": above_a, "coords": above_c},
                   "drop": {"angles": drop_a, "coords": drop_c}}, f, ensure_ascii=False, indent=2)
    mc.set_gripper_state(0, P.GRIP_SPEED)
    arm._move(above_a)
    print(f"✓ 컨베이어 지점 저장 ({P.BELT_PATH})")


def teach_place(r, c):
    """칸 [r,c] 를 집은 자세에서 시작해 컨베이어에 놓고 빠지기까지 경로 가르치기"""
    cells = P.load_cells()
    key = f"{r}_{c}"
    if "angles" not in cells.get(key, {}):
        print(f"칸 [{r},{c}] 의 집는 자세가 없어요. 먼저 teach {r} {c}")
        return
    arm = P.Arm(False)
    mc = arm.mc
    steps = []
    if cells[key].get("place"):
        if input("이미 놓기 경로가 있어요. 새로 가르칠까요? (y=새로 / 그 외=끝) ").strip().lower() != "y":
            return
    print(f"칸 [{r},{c}] 집는 자세로 갑니다. 팔 주위를 비우세요.")
    mc.set_gripper_state(0, P.GRIP_SPEED)
    time.sleep(1.0)
    if not arm._move(cells[key]["angles"]):
        print("⚠ 집는 자세로 못 갔어요. 팔 위치를 확인하세요.")
        return
    input("칸에 퍽을 놓았으면 엔터 (집게가 닫힘) ")
    mc.set_gripper_state(1, P.GRIP_SPEED)
    time.sleep(1.2)
    print()
    print("⚠ 관절 힘만 풀고 집게는 닫힌 채로 둬요. 한 손으로 팔을 받치세요.")
    print("첫 단계는 퍽을 칸에서 '위로 똑바로' 들어 올린 자세로 저장하는 것을 권장해요 (칸막이에 안 걸리게).")
    if P.load_belt():
        print("컨베이어 지점이 저장돼 있어요 → 컨베이어 근처까지 가는 '중간 자세'까지만 저장하고 q.")
        print("   (컨베이어 위 → 놓기 → 집게 열기 → 빠지기는 자동으로 붙음. o 를 넣으면 옛 방식처럼 직접 가르친 경로를 씀)")
    print("명령:  엔터 = 위치 저장   o = 집게 열기   c = 집게 닫기   w = 대기")
    print("       u = 마지막 단계 지우기   l = 목록   q = 저장하고 끝")
    while True:
        cmd = input(f"\n[{len(steps) + 1}단계] 명령: ").strip().lower()
        if cmd == "":
            release_joints(mc)
            input("  팔을 옮기고, 잡은 채로 엔터 ")
            lock_joints(mc)
            time.sleep(0.8)
            angles, _ = read_pose(mc)
            if angles is None:
                print("  ⚠ 각도를 못 읽었어요. 다시 해 주세요.")
                continue
            clamped = [round(min(max(a, lo), hi), 2) for a, (lo, hi) in zip(angles, P.LIMITS)]
            if clamped != angles:
                arm._move(clamped)
                print("  (한계를 살짝 넘어서 한계 값으로 맞춤)")
            steps.append({"type": "move", "angles": clamped})
            print("  저장:", clamped)
        elif cmd in ("o", "c"):
            close = cmd == "c"
            mc.set_gripper_state(1 if close else 0, P.GRIP_SPEED)
            steps.append({"type": "grip", "close": close})
            print("  집게", "닫기" if close else "열기", "추가")
        elif cmd == "w":
            try:
                sec = float(input("  몇 초? ") or "1")
            except ValueError:
                sec = 1.0
            steps.append({"type": "wait", "sec": sec})
        elif cmd == "u":
            if steps:
                print("  지움:", steps.pop())
        elif cmd == "l":
            show_steps(steps)
        elif cmd == "q":
            break
        else:
            print("  모르는 명령이에요.")
    mc.power_on()
    opens = any(s["type"] == "grip" and not s["close"] for s in steps)
    if not opens and not P.load_belt():
        print("⚠ 집게 열기(o)도 없고 컨베이어 지점(belt)도 없어요. 퍽을 놓을 수 없어 저장하지 않았어요.")
        print("   먼저 python3 cam_teach_v17.py belt")
        return
    cells = P.load_cells()
    cells[key]["place"] = steps
    P.save_cells(cells)
    print(f"\n✓ 칸 [{r},{c}] 놓기 경로 저장 ({len(steps)}단계)")
    show_steps(steps)
    print(f"전체 시험: python3 cam_teach_v17.py run {r} {c}")


def teach_steps(arm, mc, steps):
    """손으로 옮기며 단계 저장. 엔터=위치, o/c=집게, w=대기, u=지우기, l=목록, q=끝"""
    print("명령:  엔터 = 위치 저장   o = 집게 열기   c = 집게 닫기   w = 대기")
    print("       u = 마지막 단계 지우기   l = 목록   q = 저장하고 끝")
    while True:
        cmd = input(f"\n[{len(steps) + 1}단계] 명령: ").strip().lower()
        if cmd == "":
            release_joints(mc)
            input("  팔을 옮기고, 잡은 채로 엔터 ")
            lock_joints(mc)
            time.sleep(0.8)
            angles, _ = read_pose(mc)
            if angles is None:
                print("  ⚠ 각도를 못 읽었어요. 다시 해 주세요.")
                continue
            clamped = [round(min(max(a, lo), hi), 2) for a, (lo, hi) in zip(angles, P.LIMITS)]
            if clamped != angles:
                arm._move(clamped)
                print("  (한계를 살짝 넘어서 한계 값으로 맞춤)")
            steps.append({"type": "move", "angles": clamped})
            print("  저장:", clamped)
        elif cmd in ("o", "c"):
            close = cmd == "c"
            mc.set_gripper_state(1 if close else 0, P.GRIP_SPEED)
            time.sleep(1.0)
            steps.append({"type": "grip", "close": close})
            print("  집게", "닫기" if close else "열기", "추가")
        elif cmd == "w":
            try:
                sec = float(input("  몇 초? ") or "1")
            except ValueError:
                sec = 1.0
            steps.append({"type": "wait", "sec": sec})
        elif cmd == "u":
            if steps:
                s = steps.pop()
                print("  지움:", s)
                if s["type"] == "grip":                # 집게 상태도 되돌림
                    mc.set_gripper_state(0 if s["close"] else 1, P.GRIP_SPEED)
        elif cmd == "l":
            show_steps(steps)
        elif cmd == "q":
            return steps
        else:
            print("  모르는 명령이에요.")


def teach_full(r, c):
    """칸 [r,c]: 대기 자세에서 시작해 집고, 컨베이어에 놓고, 빠지기까지 전부 손으로 가르치기"""
    if not (0 <= r < P.ROWS and 0 <= c < P.COLS):
        print(f"칸 번호는 행 0~{P.ROWS - 1}, 열 0~{P.COLS - 1}")
        return
    key = f"{r}_{c}"
    cells = P.load_cells()
    if cells.get(key, {}).get("full"):
        if input("이미 전체 경로가 있어요. 새로 가르칠까요? (y=새로 / 그 외=끝) ").strip().lower() != "y":
            return
    arm = P.Arm(False)
    mc = arm.mc
    print("대기 자세로 갑니다. 팔 주위를 비우세요.")
    if not NO_HOME:
        arm.home()
    mc.set_gripper_state(0, P.GRIP_SPEED)
    time.sleep(1.0)
    input(f"칸 [{r},{c}] 에 퍽을 '하나만' 놓고 엔터 (카메라가 위치를 기억해 둠) ")
    px = None
    try:
        cap = P.open_camera()
        found = P.detect(P.grab(cap))
        cap.release()
        if found:
            px = [round(found[0][0], 1), round(found[0][1], 1)]
            print(f"  카메라 위치 기억 {px}")
        else:
            print("  (카메라가 퍽을 못 찾음 → 재생할 때 퍽 확인 없이 진행)")
    except Exception as e:
        print("  (카메라 없이 진행:", e, ")")
    print()
    print("⚠ 관절 힘만 풀어요 (집게는 그대로). 한 손으로 팔을 받치세요.")
    print("권장 순서 (건전지·칸막이에 안 부딪히게 '위에서 똑바로' 내려가고 올라오기):")
    print("  ① 홀더 바로 위 (집게 벌린 채, 홀더보다 3~5cm 위)")
    print("  ② 천천히 내려 집게가 홀더를 감싸는 높이  → c (집게 닫기)")
    print("  ③ 똑바로 위로 들어 올리기 (칸막이·건전지보다 높게)")
    print("  ④ 컨베이어 쪽 중간 자세 (필요한 만큼)")
    print("  ⑤ 컨베이어 바로 위 → ⑥ 놓는 높이 → o (집게 열기) → ⑦ 위로 빠지기 → q")
    steps = teach_steps(arm, mc, [])
    mc.power_on()
    closes = [i for i, s in enumerate(steps) if s["type"] == "grip" and s["close"]]
    opens = [i for i, s in enumerate(steps) if s["type"] == "grip" and not s["close"]]
    if not closes or not opens or opens[-1] < closes[0]:
        print("⚠ '집게 닫기(c) → 집게 열기(o)' 순서가 없어요. 집고 놓는 경로가 아니라 저장하지 않았어요.")
        return
    cells = P.load_cells()
    cell = cells.get(key, {})
    cell["full"] = steps
    for k in [k for k in P.load_sag() if k.startswith(key + ":")]:   # 새 경로 → 처짐 기억값 초기화
        P.save_sag(k, [0.0] * 6)
    if px:
        cell["px"] = px
    cells[key] = cell
    P.save_cells(cells)
    print(f"\n✓ 칸 [{r},{c}] 전체 경로 저장 ({len(steps)}단계)")
    show_steps(steps)
    if not NO_HOME:
        arm.home()
    print(f"재생 시험: python3 cam_teach_v17.py run {r} {c}")


def edit_step(r, c, n):
    """칸 [r,c] 전체 경로의 n단계(이동) 자세만 다시 가르치기"""
    key = f"{r}_{c}"
    cells = P.load_cells()
    steps = cells.get(key, {}).get("full")
    if not steps:
        print(f"칸 [{r},{c}] 전체 경로가 없어요. 먼저 full {r} {c}")
        return
    if not (1 <= n <= len(steps)) or steps[n - 1]["type"] != "move":
        print(f"{n}단계는 '이동' 단계가 아니에요. 목록:")
        show_steps(steps)
        return
    arm = P.Arm(False)
    mc = arm.mc
    if not NO_HOME:
        arm.home()
    arm.grip(False)
    input(f"칸 [{r},{c}] 에 퍽을 놓고 엔터 → 1~{n - 1}단계를 재생해서 {n}단계 직전 자세까지 갑니다 ")
    if not arm.play(steps[:n - 1]):
        print("→ 앞 단계 재생 중 멈춤. 팔 위치를 확인하세요.")
        return
    old = steps[n - 1]["angles"]
    print(f"\n지금 {n}단계 저장 값: {old}")
    print("⚠ 관절 힘만 풀어요 (집게는 그대로). 한 손으로 받치세요.")
    print("   처지는 자세라면, 원하는 위치보다 '살짝 높게' 맞추면 재생할 때 원하는 높이에 와요.")
    while True:
        release_joints(mc)
        input(f"  {n}단계 자세로 옮기고, 잡은 채로 엔터 ")
        lock_joints(mc)
        time.sleep(0.8)
        angles, _ = read_pose(mc)
        if angles is not None:
            break
        print("  ⚠ 각도를 못 읽었어요. 다시 해 주세요.")
    new = [round(min(max(a, lo), hi), 2) for a, (lo, hi) in zip(angles, P.LIMITS)]
    print(f"  이전 {old}")
    print(f"  새값 {new}")
    print(f"  차이 {[round(x - y, 1) for x, y in zip(new, old)]}")
    if input("저장할까요? (y=저장 / 그 외=취소) ").strip().lower() != "y":
        mc.power_on()
        print("취소했어요.")
        return
    cells = P.load_cells()
    cells[key]["full"][n - 1]["angles"] = new
    P.save_cells(cells)
    for k in (f"{key}:{n}",):                       # 고친 단계의 처짐 기억값은 새로
        if k in P.load_sag():
            P.save_sag(k, [0.0] * 6)
    print(f"✓ 칸 [{r},{c}] {n}단계 저장")
    if input("나머지 단계도 재생해서 퍽을 놓을까요? (y / 그 외=그대로 끝) ").strip().lower() == "y":
        arm.play(cells[key]["full"][n - 1:])
        if not NO_HOME:
            arm.home()


def run_all(rounds=1):
    """팔레트 6칸을 순서대로 연속 재생, rounds 판 반복. 끝에 칸별 결과 표"""
    cells = P.load_cells()
    keys = [f"{r}_{c}" for r in range(P.ROWS) for c in range(P.COLS)]
    missing = [k for k in keys if not cells.get(k, {}).get("full")]
    if missing:
        print("전체 경로가 없는 칸:", ", ".join(f"[{k.replace('_', ',')}]" for k in missing), "→ 건너뜀")
    keys = [k for k in keys if k not in missing]
    if not keys:
        return
    arm = P.Arm(False)
    cap = None
    try:
        cap = P.open_camera()
    except Exception as e:
        print("  (카메라 없이 진행 — 퍽 확인 안 함:", e, ")")
    result = {k: {"ok": 0, "fail": 0, "skip": 0} for k in keys}
    t_all = time.time()
    try:
        for rnd in range(1, rounds + 1):
            if not NO_HOME:
                arm.home()
            input(f"\n[{rnd}/{rounds}판] 팔레트 {len(keys)}칸에 퍽을 채우고 엔터 (팔·컨베이어 주위를 비우세요) ")
            for k in keys:
                label = f"[{k.replace('_', ',')}]"
                if not P.puck_present(cap, cells, k):
                    print(f"  {label} 퍽 없음 → 건너뜀")
                    result[k]["skip"] += 1
                    continue
                t0 = time.time()
                arm.grip(False)
                ok = arm.play(cells[k]["full"], name=k)
                if ok:
                    result[k]["ok"] += 1
                    print(f"  {label} 성공 ({time.time() - t0:.1f}초)")
                else:
                    result[k]["fail"] += 1
                    print(f"  {label} 실패 → 다음 칸으로")
                    arm.grip(False)
                if not NO_HOME:
                    arm.home()
    except KeyboardInterrupt:
        print("\n(Ctrl+C 로 멈춤)")
    finally:
        if cap is not None:
            cap.release()
    total_ok = sum(v["ok"] for v in result.values())
    total = sum(v["ok"] + v["fail"] for v in result.values())
    print("\n칸      성공  실패  퍽없음")
    for k, v in result.items():
        print(f"[{k.replace('_', ',')}]   {v['ok']:4d}  {v['fail']:4d}  {v['skip']:5d}")
    if total:
        print(f"전체 {total_ok}/{total} 성공 ({total_ok / total * 100:.0f}%), 걸린 시간 {time.time() - t_all:.0f}초")


def run(r, c):
    """서버 없이 칸 [r,c] 집기 → 놓기 경로 → 대기 자세"""
    cells = P.load_cells()
    key = f"{r}_{c}"
    if key not in cells:
        print(f"칸 [{r},{c}] 은(는) 아직 안 가르쳤어요")
        return
    if cells[key].get("full"):                      # v11: 전체 경로 재생
        arm = P.Arm(False)
        cap = None
        try:
            cap = P.open_camera()
        except Exception as e:
            print("  (카메라 없이 진행:", e, ")")
        if not NO_HOME:
            arm.home()
        input(f"칸 [{r},{c}] 에 퍽을 놓고 엔터 (팔 주위를 비우세요) ")
        if not P.puck_present(cap, cells, key):
            print("→ 칸에 퍽이 안 보여요 (view 로 확인)")
            return
        arm.grip(False)
        if not arm.play(cells[key]["full"], name=key):
            print("→ 이동 실패 (가르친 자세로 못 감)")
            return
        arm.home()
        print("→ 성공")
        return
    place = P.place_steps(cells[key])
    if not place:
        print(f"놓기 경로가 없어요. 먼저 place {r} {c}")
        return
    arm = P.Arm(False)
    cap = P.open_camera()
    if not NO_HOME:
        arm.home()
    input(f"칸 [{r},{c}] 에 퍽을 놓고 엔터 (팔 주위를 비우세요) ")
    fix, msg = P.camera_fix(cap, cells, key)
    print("  ", msg)
    ok, err = P.pick_cell(arm, cells[key], fix=fix)
    if not ok:
        print(f"→ 집기 실패 ({err})")
        arm.home()
        return
    print("  집기 완료 → 놓기 경로 시작")
    if not arm.play(place):
        print("→ 놓기 경로 중 이동 실패")
        return
    arm.home()
    print("→ 성공")


if __name__ == "__main__":
    a = ARGS
    try:
        if a[:1] == ["view"]:
            view()
        elif a[:1] == ["color"]:
            color(reset=a[1:2] == ["reset"])
        elif a[:1] == ["teach"]:
            teach((int(a[1]), int(a[2])) if len(a) >= 3 else None)
        elif a[:1] == ["test"] and len(a) >= 3:
            test(int(a[1]), int(a[2]))
        elif a[:1] == ["runall"]:
            run_all(int(a[1]) if len(a) >= 2 else 1)
        elif a[:1] == ["edit"] and len(a) >= 4:
            edit_step(int(a[1]), int(a[2]), int(a[3]))
        elif a[:1] == ["full"] and len(a) >= 3:
            teach_full(int(a[1]), int(a[2]))
        elif a[:1] == ["belt"]:
            teach_belt()
        elif a[:1] == ["place"] and len(a) >= 3:
            teach_place(int(a[1]), int(a[2]))
        elif a[:1] == ["run"] and len(a) >= 3:
            run(int(a[1]), int(a[2]))
        elif a[:1] == ["list"]:
            cells = P.load_cells()
            for k in sorted(cells):
                print(f"  칸 [{k.replace('_', ',')}]  카메라 {'O' if cells[k].get('px') else 'X'}"
                      f"  놓기 경로 {'O' if cells[k].get('place') else 'X'}"
                      f"  전체 경로 {'O (' + str(len(cells[k]['full'])) + '단계)' if cells[k].get('full') else 'X'}")
            print(f"  ({len(cells)}/{P.ROWS * P.COLS}칸)  카메라 보정:",
                  "켜짐" if P.px_to_mm(cells) is not None else "꺼짐")
            b = P.load_belt()
            print("  컨베이어 지점:", ("위 " + cm(b["above"]["coords"]) + " / 놓기 " + cm(b["drop"]["coords"])) if b else "없음")
            for k in sorted(cells):
                if cells[k].get("coords"):
                    print(f"  칸 [{k.replace('_', ',')}] 집는 위치: {cm(cells[k]['coords'])}")
        else:
            print("사용법: python3 cam_teach_v17.py view | color | teach | teach 행 열 | test 행 열 | full 행 열 | edit 행 열 단계 | run 행 열 | runall [판 수] | belt | place 행 열 | list   (귤: --orange)")
    except KeyboardInterrupt:
        print("\n중단")
    finally:
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass
