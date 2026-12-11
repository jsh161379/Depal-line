# 로봇팔 1 (myCobot 280-PI) — 서버 명령(cmd/arm1)을 받아 실행하고 res/arm1로 응답
# 명령: pick {"cell": [행, 열], "hold": bool}, place {}, estop {}, reset {}
#
# v27: 비상정지 후 이어가기
#   - 퍽을 쥔 채 비상정지 → reset 해도 움직이지 않고 멈춘 단계를 기억
#     reset 응답 data {"resume": "none"|"hold"|"place", "holding": bool, "placed": bool}
#   - 이어가기: pick {"cell", "hold": true, "resume": true} / place {"resume": true}
#     기억한 상태가 있는데 resume 없이 오면 rejected(resume_required), 기억이 없으면 rejected(no_resume_state)
#   - 빈손이면 reset 때 지나온 경로를 거꾸로 밟아 대기 자세로 (놓은 뒤였으면 placed true)
#   - reset {"cancel": true}: 이어가기 취소. 퍽을 쥐었으면 집게 닫은 채 대기 자세 → reset 한 번 더면 집게 열림
#   - server_lost는 이어가기 안 함 (v26과 같음)
#
# v28: 놓기 직전에서 오래 기다린 뒤 한 관절이 늦게 출발하면 1초 만에 '못 감'으로 실패하던 문제
#   - 멈춤 판정 1초 → 2초, 멈췄는데 목표와 멀면 같은 각도를 최대 2번 다시 보냄, 한 동작 제한 20초 → 30초
#
# 실행:   python3 pi_arm1_v28.py --host <서버PC IP>
#         python3 pi_arm1_v28.py --host <서버PC IP> --temp     임시 자세로 서버 연동 시험
#         python3 pi_arm1_v28.py --host <서버PC IP> --nocam    카메라 안 씀
# 로봇 없이 시험:  python3 pi_arm1_v28.py --host 127.0.0.1 --dry --temp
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
SAG_JOINTS = (1, 2, 3)  # 팔 무게를 받는 2·3·4번 관절만 처짐
SAG_OK_DEG = 1.0
SAG_FIX_MAX = 8.0
SAG_ROUNDS = 1          # 기억한 보정값을 먼저 쓰므로 1번이면 충분
SAG_TOTAL_MAX = 12.0
SAG_PATH = os.path.expanduser("~/sag_offsets.json")
PLAY_NEAR_DEG = 8.0
STALL_SEC = 2.0         # 무거운 퍽을 들고 오래 서 있던 관절은 출발이 늦음 → 1초로는 멈춤으로 잘못 봄
STALL_RESEND = 2
MOVE_TIMEOUT = 30.0
GRIP_SPEED = 40
SERVER_TIMEOUT = 3.0
REACH_MM = 270
LIMITS = [(-168, 168), (-135, 135), (-150, 150), (-145, 145), (-165, 165), (-175, 175)]
STREAM_IP_REFRESH_SEC = 30.0   # 와이파이 재접속으로 IP가 바뀌는 경우 대비

# --temp: 주변에 부딪히지 않게 세운 자세 근처에서만 움직임
TEMP_HOME = [0, 0, 0, 0, 0, 0]
TEMP_PICK_DOWN = [0, -20, -30, -20, 0, 0]
TEMP_PLACE = [70, -15, -25, -20, 0, 0]
TEMP_COL_STEP = 8
TEMP_ROW_STEP = 6


def now_str():
    return datetime.now().isoformat(sep=" ", timespec="milliseconds")


def log(*a):
    print(datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def lan_ip(target_host, target_port=1883):
    # UDP connect는 경로만 고르고 패킷은 보내지 않음
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((target_host, target_port))
        ip = s.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None
    finally:
        s.close()


class Aborted(Exception):
    pass


class Arm:
    def __init__(self, dry):
        self.dry = dry
        self.abort = threading.Event()
        self.gripper_closed = False
        self.next_step = 0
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
            short = {j: a[j] - cur[j] for j in SAG_JOINTS}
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
        a = [min(max(v, lo), hi) for v, (lo, hi) in zip(angles, LIMITS)]
        self.last_diff = None
        if self.dry:
            log("   (dry) 이동", a)
            self._sleep(0.5)
            return True
        self.mc.send_angles(a, SPEED)
        t0, last, still, resent = time.time(), None, None, 0
        time.sleep(0.3)
        while time.time() - t0 < MOVE_TIMEOUT:
            self._check()
            cur = self.mc.get_angles()
            if isinstance(cur, list) and len(cur) == 6:
                if max(abs(x - y) for x, y in zip(cur, a)) <= 3.0:
                    return True
                if last and max(abs(x - y) for x, y in zip(cur, last)) < 0.5:
                    still = still or time.time()
                    if time.time() - still > STALL_SEC:
                        diff = [round(x - y, 1) for x, y in zip(cur, a)]
                        self.last_diff = (a, [round(x, 1) for x in cur], diff)
                        if near is not None and max(abs(d) for d in diff) <= near:
                            log(f"   (거의 도착: 차이 {diff} → 다음 단계)")
                            return True
                        if resent < STALL_RESEND:
                            resent += 1
                            log(f"   (멈춤: 차이 {diff} → 같은 각도 다시 보냄 {resent}/{STALL_RESEND})")
                            self.mc.send_angles(a, SPEED)
                            last, still = None, None
                            time.sleep(0.3)
                            continue
                        return False
                else:
                    still = None
                last = cur
            time.sleep(0.15)
        return False

    def move_coords(self, coords, tol=5.0):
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
        self._send_grip(close)
        self._sleep(1.2)

    def _send_grip(self, close):
        if self.dry:
            log("   (dry) 집게", "닫기" if close else "열기")
        else:
            self.mc.set_gripper_state(1 if close else 0, GRIP_SPEED)
        self.gripper_closed = close

    def play(self, steps, name=None, start=1):
        # start: 경로를 나눠 재생해도 처짐 보정값 이름(단계 번호)이 나누기 전과 같게
        # next_step: 비상정지로 끊겼을 때 이어갈 단계 (집게 명령은 보내는 순간 끝난 것으로 봄 — 멈춰도 집게는 끝까지 움직임)
        self.next_step = 0
        for k, s in enumerate(steps):
            i = k + start
            self.next_step = k
            self._check()
            if s["type"] == "move":
                nxt = steps[k + 1] if k + 1 < len(steps) else None
                before_open = bool(nxt and nxt["type"] == "grip" and not nxt["close"])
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
                self._send_grip(s["close"])
                self.next_step = k + 1
                self._sleep(1.2)
            else:
                self._sleep(s["sec"])
        self.next_step = len(steps)
        return True

    def home(self, temp=False):
        if temp:
            return self._move(TEMP_HOME)
        steps = load_task("home")
        target = next((s["angles"] for s in steps or [] if s["type"] == "move"), [0, 0, 0, 0, 0, 0])
        return self._move(target)


def temp_pick(arm, cell):
    r, c = int(cell[0]), int(cell[1])
    down = list(TEMP_PICK_DOWN)
    down[0] += (c - (COLS - 1) / 2) * TEMP_COL_STEP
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


CELLS_PATH = os.path.expanduser("~/cells.json")
ROWS, COLS = 2, 3
LIFT_MM = 50
FIX_MIN_MM = 5.0      # 좌표 이동 오차가 이 정도라 더 작은 밀림은 보정해도 효과 없음
COORD_TOL_MM = 6.0


def load_cells():
    if not os.path.exists(CELLS_PATH):
        return {}
    with open(CELLS_PATH, encoding="utf-8") as f:
        return json.load(f)


def save_cells(cells):
    with open(CELLS_PATH, "w", encoding="utf-8") as f:
        json.dump(cells, f, ensure_ascii=False, indent=2)


def pick_cell(arm, cell, put_back=False, fix=(0.0, 0.0)):
    target = list(cell["coords"])
    target[0] += fix[0]
    target[1] += fix[1]
    up = list(target)
    up[2] += LIFT_MM
    use_angles = (fix[0] ** 2 + fix[1] ** 2) ** 0.5 <= FIX_MIN_MM

    def go_down():
        if use_angles:
            return arm._move(cell["angles"])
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


CAM_INDEX = 0
CAM_W, CAM_H = 640, 480
TARGET = "green"
COLORS = {
    "green":  ((35, 60, 40), (85, 255, 255)),
    "orange": ((5, 100, 80), (25, 255, 255)),
}
COLOR_PATH = os.path.expanduser("~/cam_color.json")   # cam_teach_v5.py color 로 만든 색 범위
if os.path.exists(COLOR_PATH):
    try:
        with open(COLOR_PATH, encoding="utf-8") as _f:
            _c = json.load(_f)
        COLORS["color"] = (tuple(_c["low"]), tuple(_c["high"]))
        TARGET = "color"
    except Exception:
        pass
MIN_AREA_RATIO, MAX_AREA_RATIO = 0.002, 0.15
SEARCH_PX = 80
MAX_FIX_MM = 30                      # 이보다 크면 잘못 본 것으로 보고 보정 안 함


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
    with lock:                                       # 영상 스트림이 끼어들면 보정용 최신 화면이 밀림
        for _ in range(6):
            ok, f = cap.read()
            if ok:
                frame = f
    if frame is None:
        raise RuntimeError("카메라 화면을 못 읽었어요")
    return frame


def detect(frame):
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
    import numpy as np
    pts = [(c["px"], c["coords"][:2]) for c in cells.values() if c.get("px") and c.get("coords")]
    if len(pts) < 3:
        return None
    P = np.array([p for p, _ in pts], float)
    R = np.array([r for _, r in pts], float)
    Pc, Rc = P - P.mean(0), R - R.mean(0)
    if np.linalg.svd(Pc, compute_uv=False)[-1] < 10:     # 한 줄로만 가르치면 방향을 알 수 없음
        return None
    A, *_ = np.linalg.lstsq(Pc, Rc, rcond=None)
    return A


def camera_fix(cap, cells, key):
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
    via = cell.get("place") or []
    if any(s["type"] == "grip" and not s["close"] for s in via):
        return via
    belt = load_belt()
    if belt:
        return via + [{"type": "move", "angles": belt["above"]["angles"]},
                      {"type": "move", "angles": belt["drop"]["angles"]},
                      {"type": "grip", "close": False},
                      {"type": "move", "angles": belt["above"]["angles"]}]
    return load_task("place")


HOLD_BACK_MOVES = 2


def split_before_drop(steps, back=None):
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


class Pi:
    def __init__(self, args):
        self.temp = args.temp
        self.stream_port = args.stream_port
        self.stream_ok = False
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
        self.stopped = False
        self.holding = None
        self.puck_stuck = False
        self.ctx = None                      # 지금 재생 중인 경로 (비상정지 때 이어갈 위치 계산용)
        self.resume = None                   # 비상정지로 멈춘 상태 {"kind": "hold"|"place"|"none", ...}
        self.busy = None
        self.last_res = {}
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
            if cmd_id in self.last_res:
                client.publish(f"res/{NAME}", self.last_res[cmd_id], qos=1)
                return
            if cmd_id == self.busy:
                return
            if action == "estop":
                self.reply(cmd_id, "accepted")
                self.stopped = True
                self.arm.stop_now()
                log("■ 비상정지")
                if self.arm.mc:
                    threading.Thread(target=self.log_sag_after_stop, daemon=True).start()
                self.reply(cmd_id, "done")
                return
            if self.busy:
                self.reply(cmd_id, "rejected", error="busy")
                return
            if action in ("pick", "place") and self.stopped:
                self.reply(cmd_id, "rejected", error="estopped")
                return
            if action == "pick" and self.puck_stuck:
                self.reply(cmd_id, "rejected", error="puck_in_gripper")
                return
            if action in ("pick", "place"):
                err = self.check_resume(action, params)
                if err:
                    self.reply(cmd_id, "rejected", error=err)
                    return
            if action == "pick" and self.holding and not params.get("resume"):
                self.reply(cmd_id, "rejected", error="holding")
                return
            if action == "place" and not self.holding and not params.get("resume"):
                self.reply(cmd_id, "rejected", error="not_holding")
                return
            if action not in ("pick", "place", "reset"):
                self.reply(cmd_id, "rejected", error=f"unknown action {action}")
                return
            self.busy = cmd_id
            self.reply(cmd_id, "accepted")
        threading.Thread(target=self.execute, args=(cmd_id, action, params), daemon=True).start()

    def execute(self, cmd_id, action, params):
        status, error, data = "done", None, None
        try:
            if action == "pick":
                if params.get("resume"):
                    status, error = self.resume_pick()
                else:
                    status, error = self.do_pick(params)
                if status == "done" and self.holding:
                    data = {"holding": True}
            elif action == "place":
                status, error = self.resume_place() if params.get("resume") else self.do_place()
            elif action == "reset":
                status, error, data = self.do_reset(bool(params.get("cancel")))
        except Aborted:
            status, error = "failed", "estop" if self.stopped else "server_lost"
            self.save_resume()
        except Exception as e:
            status, error = "failed", repr(e)
        self.ctx = None
        log(f"{action} {params or ''} → {status}" + (f" ({error})" if error else ""))
        with self.lock:
            self.busy = None
            self.reply(cmd_id, status, data, error)

    def hold_or_play(self, steps, name, cell):
        if self.want_hold:
            pre, post, start = split_before_drop(steps)
            if post:
                self.ctx = {"phase": "pre", "steps": pre, "start": 1, "name": name, "cell": cell,
                            "post": post, "post_start": start}
                if not self.arm.play(pre, name=name):
                    return False
                self.holding = {"cell": cell, "steps": post, "name": name, "start": start}
                log(f"   놓기 직전에서 기다림 (place 명령 오면 놓음)")
                return True
            log("   (경로에 놓는 동작을 못 찾아 바로 놓음)")
        self.ctx = {"phase": "oneshot", "steps": steps, "start": 1}
        if not self.arm.play(steps, name=name):
            return False
        self.arm.home()
        return True

    def do_place(self):
        h = self.holding
        self.arm.abort.clear()
        log(f"▶ place 칸 {h['cell']}")
        return self.play_place(h["steps"], h["start"])

    def play_place(self, steps, start):
        h = self.holding
        self.ctx = {"phase": "post", "steps": steps, "start": start, "name": h["name"], "cell": h["cell"]}
        if not self.arm.play(steps, name=h["name"], start=start):
            return "failed", "move_failed"
        self.holding = None
        self.ctx = None
        self.arm.home()
        return "done", None

    # --- v27: 비상정지 이어가기 ---
    def check_resume(self, action, params):
        r = self.resume
        holding_state = r is not None and r["kind"] in ("hold", "place")
        if not params.get("resume"):
            if holding_state:
                return "resume_required"
            self.resume = None
            return None
        want = "hold" if action == "pick" else "place"
        if not holding_state or r["kind"] != want:
            return "no_resume_state"
        if action == "pick" and list(params.get("cell") or []) != list(r["cell"]):
            return "no_resume_state"
        return None

    def save_resume(self):
        """비상정지로 끊긴 위치를 기억. server_lost는 기억하지 않음"""
        c, self.ctx = self.ctx, None
        if not self.stopped or c is None:
            self.resume = None
            return
        idx, closed = self.arm.next_step, self.arm.gripper_closed
        rest, start = c["steps"][idx:], c["start"] + idx
        if c["phase"] == "pre" and closed:
            self.resume = {"kind": "hold", "cell": c["cell"], "steps": rest, "start": start, "name": c["name"],
                           "post": c["post"], "post_start": c["post_start"]}
        elif c["phase"] == "post" and closed:
            self.resume = {"kind": "place", "cell": c["cell"], "steps": rest, "start": start}
        elif c["phase"] == "post":
            self.holding = None
            self.resume = {"kind": "none", "placed": True, "finish": rest}
        elif not closed:
            self.resume = {"kind": "none", "placed": False, "back": c["steps"][:idx]}
        else:
            self.resume = None              # 경로를 모름 → reset 때 v26처럼 퍽 걸림으로 막음
        if self.resume:
            log(f"   비상정지 위치 기억: {self.resume['kind']}" + (f" ({idx}단계)" if self.resume["kind"] != "none" else ""))

    def resume_pick(self):
        r, self.resume = self.resume, None
        self.arm.abort.clear()
        log(f"▶ pick 이어가기 칸 {r['cell']}")
        if not r.get("at_hold"):
            self.ctx = {"phase": "pre", "steps": r["steps"], "start": r["start"], "name": r["name"],
                        "cell": r["cell"], "post": r["post"], "post_start": r["post_start"]}
            if not self.arm.play(r["steps"], name=r["name"], start=r["start"]):
                return "failed", "move_failed"
            self.holding = {"cell": r["cell"], "steps": r["post"], "name": r["name"], "start": r["post_start"]}
        log("   놓기 직전에서 기다림 (place 명령 오면 놓음)")
        return "done", None

    def resume_place(self):
        r, self.resume = self.resume, None
        self.arm.abort.clear()
        log(f"▶ place 이어가기 칸 {r['cell']}")
        return self.play_place(r["steps"], r["start"])

    def retreat(self, r):
        """빈손일 때 대기 자세로. 놓은 뒤면 남은 빠지기 동작부터, 집으러 가던 중이면 지나온 경로를 거꾸로"""
        if r and r.get("finish"):
            self.arm.play(r["finish"])
        elif r and r.get("back"):
            back = [s for s in reversed(r["back"]) if s["type"] == "move"]
            if back:
                log(f"   지나온 경로를 거꾸로 {len(back)}단계 되돌아감")
                self.arm.play(back)
        return self.arm.home(self.temp)

    def do_reset(self, cancel):
        was_stopped = self.stopped
        self.arm.abort.clear()
        self.stopped = False
        data = {"resume": "none", "holding": False, "placed": False}
        r = self.resume
        if self.puck_stuck:
            log("   집게 열기 (퍽 걸림 풀림)")
            self.arm.grip(False)
            self.puck_stuck = False
            self.resume = self.holding = None
        elif cancel and (self.holding or self.arm.gripper_closed):
            log("   ⚠ 이어가기 취소 → 집게 닫은 채 대기 자세로. 퍽을 손으로 잡고 reset 한 번 더 하면 집게가 열림")
            self.resume = self.holding = None
            self.puck_stuck = True
            data["holding"] = True
        elif not cancel and r and r["kind"] in ("hold", "place"):
            log(f"   퍽을 쥔 채 멈춤 → 움직이지 않고 이어가기 기다림 ({r['kind']})")
            return "done", None, {**data, "resume": r["kind"], "holding": True}
        elif not cancel and was_stopped and self.holding:
            # 놓기 직전 자세에서 기다리다가 비상정지 → 그 자세 그대로
            self.resume = {"kind": "hold", "cell": self.holding["cell"], "at_hold": True}
            log("   놓기 직전 자세에서 멈춤 → 움직이지 않고 이어가기 기다림 (hold)")
            return "done", None, {**data, "resume": "hold", "holding": True}
        elif self.holding or self.arm.gripper_closed:
            # 경로를 모르거나 server_lost 뒤: 다음 pick이 대기 자세에서 집게를 열어 퍽을 떨어뜨리지 않게 막음
            log("   ⚠ 퍽을 쥔 채로 reset → 퍽을 손으로 잡고 reset 을 한 번 더 하면 집게가 열림 (그 전까지 pick 거부)")
            self.resume = self.holding = None
            self.puck_stuck = True
            data["holding"] = True
        else:
            self.resume = None
            data["placed"] = bool(r and r.get("placed"))
            if not self.retreat(r):
                return "failed", "home_failed", data
            return "done", None, data
        if not self.arm.home(self.temp):
            return "failed", "home_failed", data
        return "done", None, data

    def log_sag_after_stop(self):
        """비상정지 뒤 서보 힘이 유지되는지 확인용: 0.5초·10초 뒤 각도 비교"""
        try:
            time.sleep(0.5)
            a0 = self.arm.mc.get_angles()
            time.sleep(9.5)
            if not self.stopped:             # reset 뒤 팔이 움직이는 중에 시리얼을 같이 쓰지 않게
                log("   (10초 전에 reset 되어 비상정지 각도 확인 생략)")
                return
            a1 = self.arm.mc.get_angles()
            if isinstance(a0, list) and isinstance(a1, list) and len(a0) == len(a1) == 6:
                diff = [round(y - x, 1) for x, y in zip(a0, a1)]
                log(f"   비상정지 10초 뒤 각도 변화 {diff}" + ("  ⚠ 처짐" if max(map(abs, diff)) > 2.0 else ""))
        except Exception as e:
            log("   (비상정지 각도 확인 실패)", e)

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
        if full:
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
            if not self.arm.home():                    # 팔이 팔레트 카메라를 가리지 않게
                return "failed", "home_failed"
            fix, msg = camera_fix(self.cam, cells, key)
            log("  ", msg)
        self.ctx = {"phase": "pick_cell", "steps": [], "start": 1}
        ok, err = pick_cell(self.arm, cells[key], fix=fix)
        if not ok:
            return "failed", err
        if not self.hold_or_play(place, None, cell):
            return "failed", "move_failed"
        return "done", None

    def stream_ip(self):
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
                body["pallet_camera_ip"] = ip   # 관리자 프로그램이 포트 8080 고정으로 주소를 만듦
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
