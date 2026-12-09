# 로봇팔 1 (myCobot 280-PI) — 서버 명령 받아 실행하는 프로그램  (pi_arm1_v17.py 를 대신함, v18은 쓰지 않음)
# 통신 규약 v1.4 (cmd/arm1, res/arm1, hb/arm1, status/arm1)
#
# v19: 놓는 시점을 서버가 정함 — 앞 퍽이 전압 측정 자리에 도착(벨트 멈춤)했을 때 다음 퍽을 놓기 위해
#      pick {"cell": [행, 열], "hold": true} : 칸 확인·보정·집기 → 벨트 위 놓기 직전 자세까지 가서 멈추고 done {"holding": true}
#      place {}                              : 들고 있는 퍽을 벨트에 놓고 대기 자세로 → done
#      hold 없이 pick 하면 예전(v17)처럼 한 번에 놓음. 들고 있는 동안 새 pick 은 rejected(holding)
#      놓기 직전 자세 = 가르친 경로에서 '집게 열기' 바로 앞 이동(놓는 높이) 하나 전까지
#
# v17: 처짐 보정 빠르게 — 놓는 자세(집게 열기 직전)에서만 보정, 처진 값을 칸·단계별로 기억(~/sag_offsets.json)해
#      다음부터는 처음부터 보정된 각도로 보냄 → 첫 실행 뒤로는 추가 보정 거의 없음
#
# v16: 처짐 보정 강화 — 1.0° 넘게 모자라면 보정, 한 번에 최대 8°, 최대 3번
#
# v15: 처짐 자동 보정 — 도착 후 실제 각도를 읽어, 팔 무게 등으로 덜 간 만큼(2·3·4번 관절, 최대 5°) 목표를 더 보내서 맞춤 (최대 2번)
#      집게를 닫기 직전 자세(퍽을 감싸는 자세)는 보정 안 함 (퍽·홀더를 누를 수 있어서)
#
# v14: 가르친 경로 재생 때 '거의 도착'이면 다음 단계로 (집는 자세에서 퍽·홀더에 눌리거나 팔 무게로 몇 도 덜 가서 멈추던 문제)
#      멈춘 단계 번호·목표·현재 각도·차이를 출력
#
# v13: 칸마다 '집기부터 놓기까지 전체 경로'를 손으로 가르친 경우(cam_teach_v11.py full) 그 경로를 그대로 재생
#      (좌표 계산 없이 가르친 각도만 → 건전지·칸막이 충돌 방지). 카메라는 퍽이 있는지만 확인
#
# v12: 집기 안정화
#      - 카메라 밀림이 5mm 이하면 가르친 각도 그대로 집음 (좌표 계산 오차보다 작음)
#      - 좌표로 내려가다 몇 mm 모자라면 실패 대신 가르친 각도로 다시 내려감
#      - 좌표 도착 허용 오차 3mm → 6mm (myCobot 좌표 이동 오차 고려)
#
# v11: 컨베이어 놓는 지점을 한 번만 가르쳐 모든 칸이 같은 지점에 놓음 (~/belt.json, cam_teach_v8.py belt)
#      칸마다 가르친 경로(중간 자세) 뒤에 컨베이어 위 → 놓는 높이 → 집게 열기 → 위로 빠지기를 자동으로 붙임
#
# v10: 칸마다 '놓기 경로'를 따로 가르칠 수 있음 (cam_teach_v7.py place 행 열)
#      칸에 놓기 경로가 있으면 그것을, 없으면 공통 place 동작(~/mycobot_tasks/place.json)을 씀
#
# v9: 팔레트 한 판 = 퍽 6개 → 칸 배치 2줄 × 3칸 (v8은 2 × 4)
#     범위 밖 칸 번호가 오면 bad_cell 로 거절
#
# v8: 팔레트 한 판 = 퍽 8개 → 칸 배치 2줄 × 4칸 (예전 2 × 5)
#
# v7: --temp (임시 자세) 추가
#   팔레트·카메라 위치가 아직 안 정해져서 칸을 가르칠 수 없을 때, 서버 연동만 시험하는 용도.
#   pick 명령이 오면 가르친 칸 대신 '임시 자세'로 집는 흉내(내려가기 → 집게 닫기 → 놓는 쪽으로 돌기 → 집게 열기)
#   를 하고 done 을 보냄. 칸 번호에 따라 바닥 관절이 조금씩 다르게 돎.
#   임시 자세는 팔을 세운 자세 근처에서만 움직여서 주변에 잘 안 부딪힘. 그래도 팔 주위는 비워 둘 것.
#
# v21: 관리자 화면 팔레트 영상 (MJPEG :8080/pallet, --stream-port 0 으로 끔)
# v23: hold 대기 지점을 놓기 이동 HOLD_BACK_MOVES개 앞으로 (끝 동작을 runall과 같게 이어서 재생), --hold-back N
# v25: hb/arm1에 자기 IP(pallet_camera_ip, 예: 192.168.1.23)를 실어 보냄
#      → 서버가 server/devices의 arm1 info로 그대로 전달 → 관리자 프로그램(12/09 조시현 수정)이
#        http://<그 IP>:8080/pallet 로 팔레트 영상을 받음
#      서버가 arm1.local 이름으로 Pi IP를 찾는 방식은 서버 PC에서 이름 풀이가 안 되면 IP가 비어
#      127.0.0.1로 남았음 → Pi가 직접 알려 주면 이름 풀이와 상관없이 됨
#
# 하는 일
#   - cmd/arm1 로 오는 명령을 받아 실행하고 res/arm1 로 응답
#       pick  {"cell": [행, 열]}  : 그 칸의 퍽을 집어 벨트에 올림
#       pick  {"cell": [행, 열], "hold": true} : 집어서 놓기 직전에서 기다림 (v19)
#       place {}                 : 기다리던 퍽을 놓음 (v19)
#       estop {}                 : 즉시 정지 (다음 reset 전까지 pick 거부)
#       reset {}                 : 비상정지 해제 후 대기 자세로
#   - 받자마자 accepted, 끝나면 done / failed. 실행 중 새 명령은 rejected(busy)
#   - 1초마다 hb/arm1 하트비트, status/arm1 online/offline (LWT)
#   - 서버 하트비트(hb/server)가 3초 끊기면 하던 동작을 멈춤
#
# 실행:   python3 pi_arm1_v25.py --host <서버PC IP>                 가르친 칸으로 집기
#         python3 pi_arm1_v25.py --host <서버PC IP> --temp          임시 자세로 서버 연동 시험
#         python3 pi_arm1_v25.py --host <서버PC IP> --nocam         카메라 안 씀
# 로봇 없이 시험:  python3 pi_arm1_v25.py --host 127.0.0.1 --dry --temp
import argparse
import json
import os
import socket
import threading
import time
from datetime import datetime

import paho.mqtt.client as mqtt

NAME = "arm1"
TASK_DIR = os.path.expanduser("~/mycobot_tasks")
SPEED = 40
SAG_JOINTS = (1, 2, 3)  # 처짐 보정할 관절 (0부터: 2·3·4번 관절 = 팔 무게를 받는 관절)
SAG_OK_DEG = 1.0        # 이 안이면 보정 안 함
SAG_FIX_MAX = 8.0       # 한 번에 더 보내는 최대 각도
SAG_ROUNDS = 1          # 그 자리에서 추가 보정 횟수 (기억한 값이 있으니 1번이면 충분)
SAG_TOTAL_MAX = 12.0    # 기억하는 보정값 최대
SAG_PATH = os.path.expanduser("~/sag_offsets.json")
PLAY_NEAR_DEG = 8.0     # 재생 중 이 각도 안으로 와서 멈추면 '거의 도착' (퍽에 눌리거나 팔 무게로 덜 가는 경우)
GRIP_SPEED = 40
SERVER_TIMEOUT = 3.0
REACH_MM = 270        # myCobot 280 팔이 닿는 거리 (바닥 중심에서). 이보다 멀면 안 보냄
LIMITS = [(-168, 168), (-135, 135), (-150, 150), (-145, 145), (-165, 165), (-175, 175)]
STREAM_IP_REFRESH_SEC = 30.0   # 와이파이가 다시 붙어 IP가 바뀌어도 이 시간 안에 새 주소로 알림

# ───── 임시 자세 (--temp). 관절 6개 각도(도). 세운 자세 [0,0,0,0,0,0] 근처에서만 움직임 ─────
TEMP_HOME = [0, 0, 0, 0, 0, 0]
TEMP_PICK_DOWN = [0, -20, -30, -20, 0, 0]     # 집는 흉내 (바닥 관절은 칸마다 바뀜)
TEMP_PLACE = [70, -15, -25, -20, 0, 0]        # 벨트 쪽에 놓는 흉내
TEMP_COL_STEP = 8                             # 열이 하나 바뀔 때마다 바닥 관절을 이만큼 더 돎
TEMP_ROW_STEP = 6                             # 행이 바뀌면 어깨를 이만큼 더 숙임


def now_str():
    return datetime.now().isoformat(sep=" ", timespec="milliseconds")


def log(*a):
    print(datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def lan_ip(target_host, target_port=1883):
    """서버(브로커) 쪽으로 나가는 이 Pi의 IP. 실제로 패킷은 보내지 않는다 (UDP connect는 경로만 고름)"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((target_host, target_port))
        ip = s.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None
    finally:
        s.close()


# ───────────────────────── 로봇팔 ─────────────────────────
class Aborted(Exception):
    pass


class Arm:
    def __init__(self, dry):
        self.dry = dry
        self.abort = threading.Event()      # estop·서버 끊김 → 지금 동작 중단
        self.mc = None
        if not dry:
            try:
                from pymycobot import MyCobot280 as MyCobot, PI_PORT, PI_BAUD
            except ImportError:
                from pymycobot.mycobot import MyCobot
                from pymycobot import PI_PORT, PI_BAUD
            self.mc = MyCobot(PI_PORT, PI_BAUD)
            time.sleep(0.5)
            self.mc.power_on()
            time.sleep(1)

    def stop_now(self):
        self.abort.set()
        if self.mc:
            try:
                self.mc.stop()
            except Exception as e:
                log("stop 오류:", e)

    def _check(self):
        if self.abort.is_set():
            raise Aborted()

    def _sleep(self, sec):
        end = time.time() + sec
        while time.time() < end:
            self._check()
            time.sleep(0.05)

    def _move(self, angles, near=None, fix_sag=False, sag_key=None):
        """도착 True / 못 감 False. fix_sag: 기억한 처짐만큼 미리 더 보내고, 도착 후 남은 처짐 보정·기억"""
        a = [min(max(v, lo), hi) for v, (lo, hi) in zip(angles, LIMITS)]
        if not (fix_sag and not self.dry):
            return self._move_once(a, near)
        offs = load_sag().get(sag_key, [0.0] * 6) if sag_key else [0.0] * 6
        pre = [min(max(v + o, lo), hi) for v, o, (lo, hi) in zip(a, offs, LIMITS)]
        ok = self._move_once(pre, near if near else SAG_TOTAL_MAX)
        if ok:
            self._fix_sag(a, offs, sag_key)
        return ok

    def _fix_sag(self, a, offs, sag_key):
        offs = list(offs)
        for _ in range(SAG_ROUNDS):
            time.sleep(0.2)
            cur = self.mc.get_angles()
            if not (isinstance(cur, list) and len(cur) == 6):
                return
            short = {j: a[j] - cur[j] for j in SAG_JOINTS}          # 목표보다 덜 간 만큼
            if max(abs(d) for d in short.values()) <= SAG_OK_DEG:
                break
            for j, d in short.items():
                offs[j] = max(-SAG_TOTAL_MAX, min(SAG_TOTAL_MAX, offs[j] + max(-SAG_FIX_MAX, min(SAG_FIX_MAX, d))))
            t = [min(max(v + o, lo), hi) for v, o, (lo, hi) in zip(a, offs, LIMITS)]
            log("   (처짐 보정 " + ", ".join(f"{j + 1}번 {d:+.1f}°" for j, d in short.items() if abs(d) > SAG_OK_DEG) + ")")
            self.mc.send_angles(t, SPEED)
            self._wait_still(2.0)
        if sag_key:
            save_sag(sag_key, offs)

    def _wait_still(self, limit):
        t0, last = time.time(), None
        while time.time() - t0 < limit:
            self._check()
            time.sleep(0.2)
            cur = self.mc.get_angles()
            if isinstance(cur, list) and len(cur) == 6:
                if last and max(abs(x - y) for x, y in zip(cur, last)) < 0.3:
                    return
                last = cur

    def _move_once(self, angles, near=None):
        """도착 True / 못 감 False. near: 멈췄을 때 차이가 이 각도 이하면 '거의 도착'으로 보고 True"""
        a = [min(max(v, lo), hi) for v, (lo, hi) in zip(angles, LIMITS)]
        self.last_diff = None
        if self.dry:
            log("   (dry) 이동", a)
            self._sleep(0.5)
            return True
        self.mc.send_angles(a, SPEED)
        t0, last, still = time.time(), None, None
        time.sleep(0.3)
        while time.time() - t0 < 20:
            self._check()
            cur = self.mc.get_angles()
            if isinstance(cur, list) and len(cur) == 6:
                if max(abs(x - y) for x, y in zip(cur, a)) <= 3.0:
                    return True
                if last and max(abs(x - y) for x, y in zip(cur, last)) < 0.5:
                    still = still or time.time()
                    if time.time() - still > 1.0:
                        diff = [round(x - y, 1) for x, y in zip(cur, a)]
                        self.last_diff = (a, [round(x, 1) for x in cur], diff)
                        if near is not None and max(abs(d) for d in diff) <= near:
                            log(f"   (거의 도착: 차이 {diff} → 다음 단계)")
                            return True
                        return False          # 막혀서 못 감
                else:
                    still = None
                last = cur
            time.sleep(0.15)
        return False

    def move_coords(self, coords, tol=5.0):
        """로봇 좌표 [x,y,z,rx,ry,rz]로 이동 (카메라 집기용). 도착 True / 못 감 False"""
        if self.dry:
            log("   (dry) 좌표 이동", [round(v, 1) for v in coords])
            self._sleep(0.5)
            return True
        r = (coords[0] ** 2 + coords[1] ** 2) ** 0.5
        if r > REACH_MM:
            log(f"   ⚠ 너무 멀어요: 바닥 중심에서 {r:.0f}mm (팔 길이 약 {REACH_MM}mm) → 보정이 틀렸거나 물체가 범위 밖")
            return False
        try:
            self.mc.send_coords([float(v) for v in coords], SPEED, 0)
        except Exception as e:
            log("   ⚠ 좌표를 보낼 수 없어요:", e)
            return False
        t0, last, still = time.time(), None, None
        time.sleep(0.3)
        while time.time() - t0 < 20:
            self._check()
            cur = self.mc.get_coords()
            if isinstance(cur, list) and len(cur) == 6:
                if max(abs(cur[i] - coords[i]) for i in range(3)) <= tol:
                    return True
                if last and max(abs(cur[i] - last[i]) for i in range(3)) < 0.5:
                    still = still or time.time()
                    if time.time() - still > 1.5:
                        log("   좌표 이동 실패: 목표", [round(v, 1) for v in coords[:3]],
                            "현재", [round(v, 1) for v in cur[:3]])
                        return False
                else:
                    still = None
                last = cur
            time.sleep(0.15)
        return False

    def grip(self, close):
        self._grip(close)

    def _grip(self, close):
        if self.dry:
            log("   (dry) 집게", "닫기" if close else "열기")
        else:
            self.mc.set_gripper_state(1 if close else 0, GRIP_SPEED)
        self._sleep(1.2)

    def play(self, steps, name=None, start=1):
        """가르친 동작 재생. 성공 True / 목표에 못 감 False / 중단 Aborted. name: 처짐 보정값을 기억할 이름(칸)
        start: 경로를 나눠 재생할 때 이 부분이 원래 경로의 몇 번째 단계부터인지 (처짐 보정값 이름이 v17과 같게)"""
        for k, s in enumerate(steps):
            i = k + start
            self._check()
            if s["type"] == "move":
                nxt = steps[k + 1] if k + 1 < len(steps) else None
                before_open = bool(nxt and nxt["type"] == "grip" and not nxt["close"])   # 놓는 자세만 보정
                if not self._move(s["angles"], near=PLAY_NEAR_DEG, fix_sag=before_open,
                                  sag_key=f"{name}:{i}" if name else None):
                    if self.last_diff:
                        a, cur, diff = self.last_diff
                        log(f"   ✗ {i}단계에서 멈춤  목표 {a}")
                        log(f"                       현재 {cur}")
                        log(f"                       차이 {diff}")
                    else:
                        log(f"   ✗ {i}단계 시간 초과")
                    return False
            elif s["type"] == "grip":
                self._grip(s["close"])
            else:
                self._sleep(s["sec"])
        return True

    def home(self, temp=False):
        if temp:
            return self._move(TEMP_HOME)
        steps = load_task("home")
        target = next((s["angles"] for s in steps or [] if s["type"] == "move"), [0, 0, 0, 0, 0, 0])
        return self._move(target)


def temp_pick(arm, cell):
    """임시 자세로 집기 흉내 (서버 연동 시험용). 반환 (성공, 오류이름)"""
    r, c = int(cell[0]), int(cell[1])
    down = list(TEMP_PICK_DOWN)
    down[0] += (c - (COLS - 1) / 2) * TEMP_COL_STEP   # 가운데가 0도
    down[1] -= r * TEMP_ROW_STEP
    up = list(down)
    up[1], up[2] = up[1] / 2, up[2] / 2
    log(f"   임시 자세로 집기 흉내 (칸 {cell}, 바닥 {down[0]}도)")
    arm.grip(False)
    for target in (up, down):
        if not arm._move(target):
            return False, "move_failed"
    arm.grip(True)
    for target in (up, TEMP_PLACE):
        if not arm._move(target):
            return False, "move_failed"
    arm.grip(False)
    if not arm._move(TEMP_HOME):
        return False, "move_failed"
    return True, None


# ───────── 칸마다 가르친 집는 자세 (cam_teach_v5.py) ─────────
CELLS_PATH = os.path.expanduser("~/cells.json")
ROWS, COLS = 2, 3     # 팔레트 한 판 퍽 6개 (2줄 × 3칸)
LIFT_MM = 50          # 집기 전·후 위로 띄우는 높이
FIX_MIN_MM = 5.0      # 카메라 밀림이 이보다 작으면 가르친 각도 그대로 (좌표 이동 오차가 이 정도라 보정 효과 없음)
COORD_TOL_MM = 6.0    # 좌표 이동 도착 허용 오차


def load_cells():
    if not os.path.exists(CELLS_PATH):
        return {}
    with open(CELLS_PATH, encoding="utf-8") as f:
        return json.load(f)


def save_cells(cells):
    with open(CELLS_PATH, "w", encoding="utf-8") as f:
        json.dump(cells, f, ensure_ascii=False, indent=2)


def pick_cell(arm, cell, put_back=False, fix=(0.0, 0.0)):
    """칸 집기. fix = 카메라로 잰 퍽 밀린 거리 (x, y mm)
    밀림이 작으면(2mm 이하) 가르친 각도 그대로, 크면 가르친 좌표에서 그만큼 옮겨서 집음
    put_back=True면 다시 내려놓고 끝 (시험용). 반환 (성공, 오류이름)"""
    target = list(cell["coords"])
    target[0] += fix[0]
    target[1] += fix[1]
    up = list(target)
    up[2] += LIFT_MM
    use_angles = (fix[0] ** 2 + fix[1] ** 2) ** 0.5 <= FIX_MIN_MM

    def go_down():
        if use_angles:
            return arm._move(cell["angles"])          # 가르친 각도 그대로 → 제일 정확
        if arm.move_coords(target, tol=COORD_TOL_MM):
            return True
        log("   (좌표로 못 맞춰서 가르친 각도로 집음)")
        return arm._move(cell["angles"])

    arm.grip(False)
    if not arm.move_coords(up):
        log("   (위 5cm로 못 가서 바로 집는 자세로 감)")
    if not go_down():
        return False, "move_failed"
    arm.grip(True)
    arm.move_coords(up)
    if put_back:
        arm._sleep(1.0)
        go_down()
        arm.grip(False)
        arm.move_coords(up)
    return True, None


# ───────── 카메라: 퍽 찾기 + 밀린 거리 계산 ─────────
CAM_INDEX = 0
CAM_W, CAM_H = 640, 480
TARGET = "green"                     # "green" = 초록 퍽,  "orange" = 귤,  "dark" = 검은 물체
COLORS = {                           # HSV 색 범위 (H 0~179, S 0~255, V 0~255)
    "green":  ((35, 60, 40), (85, 255, 255)),
    "orange": ((5, 100, 80), (25, 255, 255)),
}
COLOR_PATH = os.path.expanduser("~/cam_color.json")   # cam_teach_v5.py color 로 퍽을 클릭해 만든 색 범위
if os.path.exists(COLOR_PATH):
    try:
        with open(COLOR_PATH, encoding="utf-8") as _f:
            _c = json.load(_f)
        COLORS["color"] = (tuple(_c["low"]), tuple(_c["high"]))
        TARGET = "color"
    except Exception:
        pass
MIN_AREA_RATIO, MAX_AREA_RATIO = 0.002, 0.15
SEARCH_PX = 80                       # 가르칠 때 위치에서 이 픽셀 안에 있는 물체만 그 칸 퍽으로 봄
MAX_FIX_MM = 30                      # 이보다 많이 밀렸다고 나오면 잘못 본 것 → 보정 안 함


def open_camera(index=CAM_INDEX):
    import cv2
    cap = cv2.VideoCapture(index)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAM_W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAM_H)
    if not cap.isOpened():
        raise RuntimeError(f"카메라 {index}번을 못 열었어요 (USB 확인: ls /dev/video*)")
    return cap


STREAM_FPS = 5
STREAM_QUALITY = 70


class SharedCap:

    def __init__(self, cap):
        self.cap = cap
        self.lock = threading.RLock()

    def read(self):
        with self.lock:
            return self.cap.read()

    def release(self):
        with self.lock:
            self.cap.release()


def grab(cap):
    frame = None
    lock = getattr(cap, "lock", None) or threading.RLock()
    with lock:                                       # 영상 스트림이 중간에 끼어들면 보정용 최신 화면이 밀림
        for _ in range(6):                           # 옛날 화면 버리고 최신 한 장
            ok, f = cap.read()
            if ok:
                frame = f
    if frame is None:
        raise RuntimeError("카메라 화면을 못 읽었어요")
    return frame


def detect(frame):
    """물체 중심 픽셀 [(u, v, 넓이), ...] 큰 것부터"""
    import cv2
    if TARGET in COLORS:
        lo, hi = COLORS[TARGET]
        hsv = cv2.cvtColor(cv2.GaussianBlur(frame, (7, 7), 0), cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, lo, hi)
    else:
        gray = cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (7, 7), 0)
        _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
    mask = cv2.morphologyEx(cv2.morphologyEx(mask, cv2.MORPH_OPEN, k), cv2.MORPH_CLOSE, k)
    h, w = mask.shape
    found = []
    for c in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[-2]:
        area = cv2.contourArea(c)
        if not (MIN_AREA_RATIO * w * h <= area <= MAX_AREA_RATIO * w * h):
            continue
        m = cv2.moments(c)
        found.append((m["m10"] / m["m00"], m["m01"] / m["m00"], area))
    found.sort(key=lambda p: -p[2])
    return found


def px_to_mm(cells):
    """가르친 칸들(카메라 픽셀 ↔ 로봇 좌표)로 '픽셀 1칸 = 몇 mm' 계산. 2줄 이상 가르쳐야 됨"""
    import numpy as np
    pts = [(c["px"], c["coords"][:2]) for c in cells.values() if c.get("px") and c.get("coords")]
    if len(pts) < 3:
        return None
    P = np.array([p for p, _ in pts], float)
    R = np.array([r for _, r in pts], float)
    Pc, Rc = P - P.mean(0), R - R.mean(0)
    if np.linalg.svd(Pc, compute_uv=False)[-1] < 10:     # 한 줄로만 가르침 → 방향을 알 수 없음
        return None
    A, *_ = np.linalg.lstsq(Pc, Rc, rcond=None)          # [du, dv] @ A = [dx, dy]
    return A


def camera_fix(cap, cells, key):
    """칸 key 의 퍽이 가르칠 때보다 밀린 거리 (dx, dy mm). 못 찾으면 (0, 0)"""
    cell = cells[key]
    if cap is None or not cell.get("px"):
        return (0.0, 0.0), "카메라 정보 없음 → 가르친 자세 그대로"
    A = px_to_mm(cells)
    if A is None:
        return (0.0, 0.0), "칸을 2줄 이상(3칸 이상) 가르쳐야 카메라 보정이 켜져요 → 가르친 자세 그대로"
    u0, v0 = cell["px"]
    near = [(((u - u0) ** 2 + (v - v0) ** 2) ** 0.5, u, v) for u, v, _ in detect(grab(cap))]
    near = [p for p in near if p[0] <= SEARCH_PX]
    if not near:
        return (0.0, 0.0), "퍽을 못 찾음 → 가르친 자세 그대로"
    _, u, v = min(near)
    dx, dy = (u - u0) * A[0][0] + (v - v0) * A[1][0], (u - u0) * A[0][1] + (v - v0) * A[1][1]
    if (dx ** 2 + dy ** 2) ** 0.5 > MAX_FIX_MM:
        return (0.0, 0.0), f"밀림이 너무 큼 ({dx:.0f},{dy:.0f}mm) → 잘못 본 것 같아 가르친 자세 그대로"
    return (float(dx), float(dy)), f"퍽 밀림 x {dx:+.1f}mm, y {dy:+.1f}mm → 그만큼 옮겨서 집음"


BELT_PATH = os.path.expanduser("~/belt.json")


def load_belt():
    if not os.path.exists(BELT_PATH):
        return None
    with open(BELT_PATH, encoding="utf-8") as f:
        return json.load(f)


def place_steps(cell):
    """칸을 집은 뒤 실행할 동작. 칸 경로 + 컨베이어 지점 / 옛 방식 경로 / 공통 place 순으로 찾음"""
    via = cell.get("place") or []
    if any(s["type"] == "grip" and not s["close"] for s in via):
        return via                                    # v7 방식: 놓기까지 다 가르친 경로
    belt = load_belt()
    if belt:
        return via + [{"type": "move", "angles": belt["above"]["angles"]},
                      {"type": "move", "angles": belt["drop"]["angles"]},
                      {"type": "grip", "close": False},
                      {"type": "move", "angles": belt["above"]["angles"]}]
    return load_task("place")


HOLD_BACK_MOVES = 2


def split_before_drop(steps, back=None):
    """놓기 경로를 '놓기 직전까지' / '놓기'로 나눔. 마지막 집게 열기 바로 앞의 이동(놓는 높이)부터가 놓기.
    반환 (앞부분, 뒷부분, 뒷부분 시작 번호(1부터)). 나눌 곳이 없으면 (전체, [], 0)"""
    opens = [k for k, s in enumerate(steps) if s["type"] == "grip" and not s["close"]]
    if not opens:
        return steps, [], 0
    last_open = opens[-1]
    moves = [k for k in range(last_open) if steps[k]["type"] == "move"]
    if not moves:
        return steps, [], 0
    back = HOLD_BACK_MOVES if back is None else back
    cut = moves[-min(max(back, 1), len(moves))]
    return steps[:cut], steps[cut:], cut + 1


def load_sag():
    try:
        with open(SAG_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_sag(key, offs):
    d = load_sag()
    d[key] = [round(v, 2) for v in offs]
    tmp = SAG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, SAG_PATH)


def puck_present(cap, cells, key):
    """칸 key 자리(가르칠 때 위치 근처)에 퍽이 보이는지. 카메라·위치 정보 없으면 True"""
    cell = cells.get(key, {})
    if cap is None or not cell.get("px"):
        return True
    u0, v0 = cell["px"]
    return any(((u - u0) ** 2 + (v - v0) ** 2) ** 0.5 <= SEARCH_PX for u, v, _ in detect(grab(cap)))


def draw_pallet_view(frame, cells):
    import cv2
    for k, c in cells.items():
        if c.get("px"):
            u, v = map(int, c["px"])
            cv2.circle(frame, (u, v), SEARCH_PX, (0, 200, 0), 1)
            cv2.putText(frame, k.replace("_", ","), (u - 15, v - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 0), 1)
    for u, v, _ in detect(frame):
        cv2.circle(frame, (int(u), int(v)), 8, (0, 0, 255), -1)
    return frame


class PalletStream(threading.Thread):

    def __init__(self, pi, port):
        super().__init__(daemon=True, name="mjpeg")
        self.pi, self.port = pi, port

    def run(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        pi = self.pi

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                import cv2
                if self.path.strip("/").split("?")[0] != "pallet":
                    body = b"cameras: /pallet"
                    self.send_response(404)
                    self.send_header("Content-Type", "text/plain")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                gap = 1.0 / max(STREAM_FPS, 1)
                cells, cells_at = {}, 0.0
                try:
                    while True:
                        t0 = time.monotonic()
                        if t0 - cells_at > 5.0:
                            try:
                                cells = load_cells()
                            except Exception:
                                cells = {}
                            cells_at = t0
                        ok, frame = pi.cam.read()
                        if ok and frame is not None:
                            draw_pallet_view(frame, cells)
                            if pi.busy:
                                cv2.putText(frame, "ARM BUSY", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 255), 2)
                            good, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, STREAM_QUALITY])
                            if good:
                                data = jpg.tobytes()
                                self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                                 + str(len(data)).encode() + b"\r\n\r\n" + data + b"\r\n")
                        time.sleep(max(0.0, gap - (time.monotonic() - t0)))
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    return

        try:
            srv = ThreadingHTTPServer(("0.0.0.0", self.port), Handler)
        except OSError as e:
            log(f"⚠ 영상 내보내기 포트 {self.port} 열기 실패 ({e}) — 로봇팔 동작은 계속")
            return
        srv.daemon_threads = True
        pi.stream_ok = True
        ip = lan_ip(pi.host, pi.port)
        log(f"관리자 화면 영상: http://{ip or 'arm1.local'}:{self.port}/pallet (하트비트로 주소를 알림)")
        srv.serve_forever()


def load_task(name):
    p = os.path.join(TASK_DIR, name + ".json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)["steps"]


# ───────────────────────── 명령 처리 ─────────────────────────
class Pi:
    def __init__(self, args):
        self.temp = args.temp
        self.stream_port = args.stream_port
        self.stream_ok = False               # v25: 영상 서버가 실제로 열렸을 때만 하트비트에 IP를 실음
        self._stream_ip = None
        self._stream_ip_at = 0.0
        self.arm = Arm(args.dry)
        self.cam = None
        if not args.nocam and not args.temp:
            try:
                self.cam = SharedCap(open_camera())
                log("카메라 켜짐 (퍽 위치 보정 사용)")
            except Exception as e:
                log("⚠ 카메라 못 켬 → 가르친 자세 그대로 집음:", e)
        if self.temp:
            log("임시 자세 모드 (--temp): 가르친 칸 대신 임시 자세로 집는 흉내만 함")
        self.stopped = False                 # 비상정지 상태 (reset 전까지)
        self.holding = None                  # v19: 퍽을 들고 놓기 직전에서 기다리는 중 {"cell", "steps", "name", "start"}
        self.busy = None                     # 실행 중인 cmd_id
        self.last_res = {}                   # cmd_id → 마지막 응답
        self.server_seen = time.time()
        self.server_ok = None
        self.lock = threading.Lock()

        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=NAME) \
            if hasattr(mqtt, "CallbackAPIVersion") else mqtt.Client(client_id=NAME)
        c.will_set(f"status/{NAME}", "offline", qos=1, retain=True)
        c.on_connect = self.on_connect
        c.on_message = self.on_message
        self.c = c
        self.host, self.port = args.host, args.port

    # --- MQTT ---
    def on_connect(self, client, userdata, flags, *rest):
        log(f"브로커 연결됨 ({self.host}:{self.port}), 명령 기다리는 중")
        client.publish(f"status/{NAME}", "online", qos=1, retain=True)
        client.subscribe(f"cmd/{NAME}", qos=1)
        client.subscribe("hb/server", qos=0)

    def reply(self, cmd_id, status, data=None, error=None):
        body = json.dumps({"cmd_id": cmd_id, "status": status, "data": data or {},
                           "error": error, "ts": now_str()}, ensure_ascii=False)
        if status != "accepted":
            self.last_res[cmd_id] = body
            if len(self.last_res) > 200:
                self.last_res.pop(next(iter(self.last_res)))
        self.c.publish(f"res/{NAME}", body, qos=1)

    def on_message(self, client, userdata, msg):
        if msg.topic == "hb/server":
            self.server_seen = time.time()
            return
        try:
            cmd = json.loads(msg.payload.decode("utf-8"))
            cmd_id = cmd["cmd_id"]
        except (ValueError, KeyError):
            log("형식이 틀린 명령 무시")
            return
        action, params = cmd.get("action"), cmd.get("params") or {}

        with self.lock:
            if cmd_id in self.last_res:                  # 같은 명령이 또 옴
                client.publish(f"res/{NAME}", self.last_res[cmd_id], qos=1)
                return
            if cmd_id == self.busy:
                return
            if action == "estop":                        # 언제나 즉시
                self.reply(cmd_id, "accepted")
                self.stopped = True
                self.arm.stop_now()
                log("■ 비상정지")
                self.reply(cmd_id, "done")
                return
            if self.busy:
                self.reply(cmd_id, "rejected", error="busy")
                return
            if action in ("pick", "place") and self.stopped:
                self.reply(cmd_id, "rejected", error="estopped")
                return
            if action == "pick" and self.holding:
                self.reply(cmd_id, "rejected", error="holding")
                return
            if action == "place" and not self.holding:
                self.reply(cmd_id, "rejected", error="not_holding")
                return
            if action not in ("pick", "place", "reset"):
                self.reply(cmd_id, "rejected", error=f"unknown action {action}")
                return
            self.busy = cmd_id
            self.reply(cmd_id, "accepted")
        threading.Thread(target=self.execute, args=(cmd_id, action, params), daemon=True).start()

    # --- 동작 ---
    def execute(self, cmd_id, action, params):
        status, error, data = "done", None, None
        try:
            if action == "pick":
                status, error = self.do_pick(params)
                if status == "done" and self.holding:
                    data = {"holding": True}
            elif action == "place":
                status, error = self.do_place()
            elif action == "reset":
                self.arm.abort.clear()
                self.stopped = False
                if self.holding:
                    log("   ⚠ 퍽을 든 채로 reset → 대기 자세로 감 (퍽은 손으로 빼 주세요)")
                    self.holding = None
                if not self.arm.home(self.temp):
                    status, error = "failed", "home_failed"
        except Aborted:
            status, error = "failed", "estop" if self.stopped else "server_lost"
        except Exception as e:
            status, error = "failed", repr(e)
        log(f"{action} {params or ''} → {status}" + (f" ({error})" if error else ""))
        with self.lock:
            self.busy = None
            self.reply(cmd_id, status, data, error)

    def hold_or_play(self, steps, name, cell):
        """hold면 놓기 직전까지만 재생하고 기다림, 아니면 끝까지"""
        if self.want_hold:
            pre, post, start = split_before_drop(steps)
            if post:
                if not self.arm.play(pre, name=name):
                    return False
                self.holding = {"cell": cell, "steps": post, "name": name, "start": start}
                log(f"   놓기 직전에서 기다림 (place 명령 오면 놓음)")
                return True
            log("   (경로에 놓는 동작을 못 찾아 바로 놓음)")
        if not self.arm.play(steps, name=name):
            return False
        self.arm.home()
        return True

    def do_place(self):
        h = self.holding
        self.arm.abort.clear()
        log(f"▶ place 칸 {h['cell']}")
        if not self.arm.play(h["steps"], name=h["name"], start=h["start"]):
            return "failed", "move_failed"
        self.holding = None
        self.arm.home()
        return "done", None

    def do_pick(self, params):
        self.want_hold = bool(params.get("hold"))
        cell = params.get("cell")
        if not (isinstance(cell, list) and len(cell) == 2):
            return "failed", "bad_cell"
        try:
            r, c = int(cell[0]), int(cell[1])
        except (TypeError, ValueError):
            return "failed", "bad_cell"
        if not (0 <= r < ROWS and 0 <= c < COLS):
            return "failed", "bad_cell"
        self.arm.abort.clear()
        log(f"▶ pick 칸 {cell}")
        if self.temp:
            if self.want_hold:
                return "failed", "hold_requires_taught_path"
            ok, err = temp_pick(self.arm, cell)
            return ("done", None) if ok else ("failed", err)
        cells = load_cells()
        key = f"{cell[0]}_{cell[1]}"
        if key not in cells:
            return "failed", f"no_teach_cell_{key}"
        full = cells[key].get("full")
        if full:                                       # v13: 집기~놓기 전체를 가르친 경로
            if self.want_hold and not split_before_drop(full)[1]:
                return "failed", "hold_path_missing_drop"
            if not self.arm.home():
                return "failed", "home_failed"
            if not puck_present(self.cam, cells, key):
                log("   칸에 퍽이 안 보임")
                return "failed", "no_puck"
            self.arm.grip(False)
            if not self.hold_or_play(full, key, cell):
                return "failed", "move_failed"
            return "done", None
        place = place_steps(cells[key])
        if not place:
            return "failed", "no_teach_place"
        if self.want_hold and not split_before_drop(place)[1]:
            return "failed", "hold_path_missing_drop"
        fix = (0.0, 0.0)
        if self.cam is not None:
            if not self.arm.home():                    # 팔을 카메라 화면 밖으로
                return "failed", "home_failed"
            fix, msg = camera_fix(self.cam, cells, key)
            log("  ", msg)
        ok, err = pick_cell(self.arm, cells[key], fix=fix)
        if not ok:
            return "failed", err
        if not self.hold_or_play(place, None, cell):
            return "failed", "move_failed"
        return "done", None

    # --- 주기 작업 ---
    def stream_ip(self):
        """v25: 관리자 프로그램이 팔레트 영상을 받을 Pi IP. 영상 서버가 안 열렸거나 IP를 모르면 None"""
        if not self.stream_ok:
            return None
        now = time.monotonic()
        if self._stream_ip is None or now - self._stream_ip_at > STREAM_IP_REFRESH_SEC:
            self._stream_ip = lan_ip(self.host, self.port)
            self._stream_ip_at = now
        return self._stream_ip

    def heartbeat(self):
        seq = 0
        while True:
            seq += 1
            body = {"device": NAME, "seq": seq, "ts": time.time(), "state": "run",
                    "arm": "stopped" if self.stopped else "ok", "holding": bool(self.holding),
                    "hold_supported": not self.temp}
            ip = self.stream_ip()
            if ip:
                body["pallet_camera_ip"] = ip   # 관리자 프로그램은 포트 8080 고정으로 주소를 만든다
            self.c.publish(f"hb/{NAME}", json.dumps(body), qos=0)
            ok = time.time() - self.server_seen < SERVER_TIMEOUT
            if ok != self.server_ok:
                self.server_ok = ok
                if not ok:
                    log("서버 하트비트 끊김! 하던 동작 멈춤")
                    if self.busy:
                        self.arm.stop_now()
                else:
                    log("서버 하트비트 정상")
            time.sleep(1.0)

    def run(self):
        if self.cam is not None and self.stream_port:
            PalletStream(self, self.stream_port).start()
        self.c.connect_async(self.host, self.port, keepalive=5)
        threading.Thread(target=self.heartbeat, daemon=True).start()
        try:
            self.c.loop_forever(retry_first_connection=True)
        except KeyboardInterrupt:
            log("종료")
            self.arm.stop_now()
            self.c.publish(f"status/{NAME}", "offline", qos=1, retain=True)
            self.c.disconnect()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="로봇팔 1 (cmd/arm1)")
    p.add_argument("--host", default="192.168.0.158", help="서버 PC(브로커) IP")
    p.add_argument("--port", type=int, default=1883)
    p.add_argument("--dry", action="store_true", help="로봇 없이 시험 (동작은 출력만)")
    p.add_argument("--nocam", action="store_true", help="카메라 안 씀 (가르친 자세 그대로 집기)")
    p.add_argument("--stream-port", type=int, default=8080, help="관리자 화면 영상 포트 (0 = 끔)")
    p.add_argument("--hold-back", type=int, default=HOLD_BACK_MOVES, help="hold 대기 지점: 놓기 전 몇 번째 이동에서 기다릴지 (1 = v22와 같음)")
    p.add_argument("--temp", action="store_true", help="임시 자세로 집기 흉내 (칸을 아직 못 가르쳤을 때 서버 연동 시험)")
    args = p.parse_args()
    HOLD_BACK_MOVES = args.hold_back
    Pi(args).run()
