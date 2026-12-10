"""
Mega 중계 (하드웨어팀 v2.18 글자 명령용, B안) — 서버 PC에서 실행  (mega_bridge_v2.py 를 대신함)
v3: Mega v2.18(12-02) 맞춤 — 부하 저항 10Ω → 20Ω (r_load 값), 로그 문구는 v2.16과 같음을 확인
    Mega v2.18의 yolo_bridge.py(하드웨어 시험용)와 같이 켜지 말 것 (같은 COM 포트를 씀)
v2: 퍽이 측정 자리에 도착(벨트 멈춤)하거나 통과하는 순간 AT_STATION 알림을 보냄
    → 컨트롤러(line_controller_v2)가 이때 로봇팔 1에 place를 보내, 앞 퍽 측정 중에 다음 퍽을 놓게 함
=====================================================================
하드웨어팀 최종 Mega 코드(station_conveyor_v2.ino v2.16)는 사람이 시리얼에 치는 글자 명령
(p / 0 / 1 / x / yok / yng / yre / reset)과 사람이 읽는 로그로 동작한다.
이 프로그램이 서버 규약 3-1-1(cmd/mega, res/mega, event/mega, hb/mega)과 그 글자 명령·로그를 바꿔 준다.
Mega 코드는 고치지 않는다.

  서버 ──cmd/mega──▶ [중계] ──"yok" / "p" / "0" …──▶ Mega(v2.16)
  서버 ◀─event/mega─ [중계] ◀─"결과: 정상", "■ 로봇팔2 끝" … 로그

명령 바꾸기 (서버 → Mega)
  belt run:true      처음이면 "rqclear" + "p"(자동 라인 시작), 일시정지 뒤면 "1"
  belt run:false     "0" (그 자리 정지. 측정 중이면 측정이 끝난 뒤 멈춤)
  belt drain:true    벨트 위 퍽이 모두 분류될 때까지 기다린 뒤 "x"
  plan               MEASURE → "yok" / PASS·NG_VISUAL_BOX → "yng" / PASS·RESORT_BOX → "yre"
                     (Mega는 다음에 측정 자리에 오는 퍽 하나에만 적용하므로, 앞 퍽이 측정 자리를 지난 뒤에 보냄)
  route              Mega가 이미 스스로 판정·분류하므로 바로 done. 서버 판정과 Mega 판정이 다르면 경고
  estop              "x" (v2.16에는 소프트웨어 비상정지가 없어 모두 정지로 대신함)
  reset              "reset" → "비상정지 해제"면 done, "버튼이 아직 눌려 있음"이면 failed

로그 읽기 (Mega → 서버)
  "--- 퍽 #N 도착, 벨트 멈춤 ---" / "--- 퍽 #N 통과 …"   측정 자리 도착 → 계획 줄 맨 앞 퍽, AT_STATION 알림
  "개방전압 / 부하전압 … 내부저항" + "결과: …"            MEASURED (측정값 + mega_grade)
  "로봇팔2 대기열 + 정상 박스" 등                          그 퍽이 로봇팔 2로 감 (보낼 곳 기억)
  "재분류 게이트: …초 뒤 50도"                             그 퍽이 재분류로 감
  "--- 로봇팔2: 건전지 #k 도착 … → 정상 박스 ---"          AT_PICK
  "■ 로봇팔2 끝"                                           SORTED (실제로 넣은 곳)
  "재분류 게이트 g0" (열린 뒤)                              DIVERTED
  "비상정지!" / "버튼 풀림"                                 event/estop BUTTON_PRESSED / RELEASED

알아 둘 것
  - 등급은 Mega가 스스로 정해 분류함으로 보낸다. 서버 판정 기준(line_controller.py GRADE_A)이 Mega 기준
    (개방 1.50V↑, 부하 1.40V↑, 내부저항 0.9Ω↓)과 다르면 기록 등급과 실제 분류함이 달라질 수 있다 → 경고로 알림
  - v2.16은 평소 하트비트를 보내지 않으므로, 조용하면 "i"(상태 보기)를 보내 살아 있는지 확인한다
  - Mega는 측정하는 동안(약 5초) 시리얼 명령을 읽지 않는다. 그동안 보낸 명령은 측정이 끝난 뒤 처리된다

필요한 것: Python 3.11 이상, pip install "aiomqtt>=2" pyserial, 같은 폴더에 line_common.py (server 폴더에 둘 것)
사용법
  python mega_bridge_v1.py --port COM5           Mega 포트 (아두이노 IDE 시리얼 모니터는 닫을 것)
  python mega_bridge_v1.py --port COM5 --show    오가는 줄을 모두 표시
  python mega_bridge_v1.py --list                포트 목록
실행 순서: start_all.bat --no-fake --agv --no-db  →  (가짜 Mega는 켜지 말 것)  →  이 프로그램  →  line_cmd.py start
"""

# ===================== 설정값 =====================
BROKER_HOST = "127.0.0.1"
BROKER_PORT = 1883
NAME = "mega"
SERIAL_PORT = "COM5"
BAUD = 115200
RELEASE_DEBOUNCE_SEC = 0.1                  # 비상정지 버튼 뗄 때 접점 떨림 걸러내는 시간
BOOT_WAIT_SEC = 7.0           # 포트를 열면 Mega가 리셋됨 → setup(실린더 올림 4초 등)이 끝날 때까지
POLL_SILENT_SEC = 2.0         # 이만큼 아무 줄도 없으면 "i"를 보내 살아 있는지 확인
SERIAL_ALIVE_SEC = 8.0        # 이만큼 아무 줄도 없으면 serial offline
SERVER_TIMEOUT_SEC = 3.0      # 서버 하트비트가 이만큼 없으면 벨트 정지("0")
RESET_REPLY_SEC = 8.0         # reset 응답 기다림 (측정 중이면 늦게 읽음)
DRAIN_TIMEOUT_SEC = 90.0
RECONNECT_SEC = 2.0
LOAD_OHMS = 20.0              # v2.18 LOAD_OHMS (12-02 10Ω → 20Ω)
BOX_DEST = {"정상 박스": "AGV", "전압불량 칸": "NG_VOLTAGE_BOX", "외관불량 칸": "NG_VISUAL_BOX"}
# =================================================

import argparse
import asyncio
import contextlib
import json
import re
import threading
import time
from collections import deque

from line_common import estop_body, event_body, heartbeat_loop, now_str, run_main, to_text

RE_ARRIVE = re.compile(r"^--- 퍽 #(\d+) 도착, 벨트 멈춤 ---")
RE_PASS = re.compile(r"^--- 퍽 #(\d+) 통과 — YOLO (재분류|외관불량)")
RE_VOC = re.compile(r"^개방전압 (-?[\d.]+) V")
RE_VOC2 = re.compile(r"^예열 후 개방전압 (-?[\d.]+) V")
RE_LOAD = re.compile(r"^부하전압 (-?[\d.]+) V\s+전류 (-?[\d.]+) mA.*내부저항 (-?[\d.]+|inf|nan)")
RE_LOAD_ONLY = re.compile(r"^부하전압 (-?[\d.]+) V")
RE_RESULT = re.compile(r"^결과: (.+?)(?:\s+\(걸린 시간.*)?$")
RE_ABORT = re.compile(r"^헤드가 떠 있는데 전압이 잡힘")
RE_ARM_Q = re.compile(r"^로봇팔2 대기열 \+ (정상 박스|전압불량 칸|외관불량 칸)")
RE_GATE_SCHED = re.compile(r"^재분류 게이트: [\d.]+초 뒤 50도")
RE_GATE = re.compile(r"^재분류 게이트 g(\d+)")
RE_ARM_ARRIVE = re.compile(r"^--- 로봇팔2: 건전지 #(\d+) 도착 .*→ (?:결과 없음 → )?(정상 박스|전압불량 칸|외관불량 칸) ---")
RE_ARM_SKIP = re.compile(r"^--- 로봇팔2: 건전지 #(\d+) 도착 .*안 집음")
RE_ARM_DONE = re.compile(r"^■ 로봇팔2 끝")
RE_ARM_STOP = re.compile(r"^■ 로봇팔2 멈춤")
RE_STATUS = re.compile(r"^자동 (ON|OFF)\s+벨트 (ON|OFF)")
RE_BOOT = re.compile(r"^측정 스테이션 \+ 컨베이어 \+ 로봇팔2")


def log(s):
    print(f"[{now_str()[11:23]}] [mega중계] {s}", flush=True)


def measured_data(grade: str, m: dict) -> dict:
    """Mega 결과 문장 + 측정값 → 규약 MEASURED data. 재분류류는 서버도 RESORT가 되도록 극성을 맞춤"""
    voc, vl, ri = m.get("voc"), m.get("vl"), m.get("ri")
    d = {"polarity": None, "v_open": None, "v_load": None, "r_int": None, "r_load": None, "mega_grade": grade}
    if grade in ("정상", "전압불량"):
        d.update(polarity="normal", v_open=voc, v_load=vl, r_int=ri, r_load=LOAD_OHMS if ri is not None else None)
    elif grade.startswith("재분류(거꾸로)"):
        d.update(polarity="reversed", v_open=voc)
    elif grade.startswith("재분류(접촉 실패)") or grade in ("중단",):
        pass                                        # 측정 실패 → 서버 RESORT
    elif grade.startswith("재분류"):                # 접촉 불량·부하 안 걸림·접촉 의심
        d.update(polarity="abnormal", v_open=voc)
    return d


def mega_dest(grade: str) -> str:
    if grade.startswith("재분류"):
        return "RESORT_BOX"
    return "AGV" if grade == "정상" else "NG_VOLTAGE_BOX"


class SerialLink:
    def __init__(self, port, baud):
        self.port, self.baud, self.ser = port, baud, None

    def open(self):
        import serial
        self.ser = serial.Serial(self.port, self.baud, timeout=0.2)
        self.ser.reset_input_buffer()

    def readline(self):
        raw = self.ser.readline()
        return raw.decode("utf-8", errors="replace").strip() if raw else None

    def write(self, text):
        self.ser.write((text + "\n").encode("utf-8"))

    def close(self):
        with contextlib.suppress(Exception):
            self.ser.close()


class Bridge:
    """로그 해석·상태 관리 (MQTT 없이도 시험할 수 있게 발행은 pub 함수로 받음)"""

    def __init__(self, write, pub):
        self.write = write            # write(text) → bool
        self.pub = pub                # async pub(topic, body)
        self.seq = 0
        self.run_id = None
        self.reset_state()

    def reset_state(self):
        self.auto = False
        self.stopping = False
        self.plans: deque[dict] = deque()      # 측정 자리에 아직 안 온 퍽 {no, act, to}
        self.flag_for = None                   # 글자 명령(yok/yng/yre)을 보낸 퍽 번호
        self.at_station = None                 # 지금 측정 자리를 지난 퍽 {no, act}
        self.meas: dict = {}
        self.mega_result: dict[int, str] = {}  # 번호 → Mega가 정한 보낼 곳
        self.arm_fifo: deque[tuple] = deque()  # (번호, 보낼 곳) 로봇팔 2로 가는 순서
        self.arm_now = None
        self.resort: list = []                 # 재분류 게이트로 가는 번호
        self.gate_opened = False
        self.belt = "stop"
        self.keep_queue = False                # 비상정지 뒤 이어가기: 다음 벨트 시작 때 Mega 대기열을 비우지 않음

    # ---------- 발행 ----------
    async def notify(self, ev, no=None, data=None):
        self.seq += 1
        await self.pub("event/mega", json.dumps({"ev": ev, "no": no, "seq": self.seq, "data": data or {},
                                                 "ts": now_str()}, ensure_ascii=False))
        log(f"알림 {ev}" + (f" #{no}" if no is not None else "") + (f" {data}" if data else ""))

    async def warn(self, msg, level="WARN"):
        log(f"{level} {msg}")
        await self.pub("server/events", event_body(self.run_id, NAME, level, msg))

    def busy(self):
        return bool(self.plans or self.at_station or self.arm_fifo or self.arm_now or self.resort)

    def resume_blocker(self):
        """현재 펌웨어가 x 뒤에 이어갈 수 없는 공정이면 이유를 돌려준다.

        측정 자리 이후 상태와 로봇팔 2 동작은 Mega의 x가 내부 단계를 버리므로,
        중계 메모리만 보존해서는 안전하게 재개할 수 없다.
        """
        if self.arm_now:
            return "arm2_active"
        if self.arm_fifo:
            return "arm2_queue"
        if self.at_station:
            return "measurement_active"
        if self.resort or self.gate_opened:
            return "diverter_active"
        return None

    # ---------- 계획 → 글자 명령 ----------
    def send_flag(self):
        if self.flag_for is not None or not self.plans:
            return
        p = self.plans[0]
        if p["act"] == "MEASURE":
            cmd = "yok"
        elif p["to"] == "NG_VISUAL_BOX":
            cmd = "yng"
        else:
            cmd = "yre"
        if self.write(cmd):
            self.flag_for = p["no"]
            log(f"#{p['no']} 계획 {p['act']}/{p['to']} → Mega '{cmd}'")

    async def _release_later(self):
        """버튼 복귀는 0.1초 안 눌림이 없을 때만 알림 (누름은 지연 없이 바로)"""
        await asyncio.sleep(RELEASE_DEBOUNCE_SEC)
        await self.pub("event/estop", estop_body(self.run_id, NAME, "estop_1", "PHYSICAL_BUTTON", "BUTTON_RELEASED"))
        log("비상정지 버튼 복귀")

    # ---------- Mega 로그 한 줄 ----------
    async def on_line(self, line: str):
        if RE_BOOT.match(line):
            log("Mega 재시작됨 → 중계 상태 초기화")
            self.reset_state()
            return
        if m := RE_STATUS.match(line):
            self.belt = "run" if m.group(2) == "ON" else "stop"
            return
        if line.startswith("비상정지!"):
            self.stopping = True
            pend = getattr(self, "release_task", None)
            if pend and not pend.done():           # 뗄 때 접점 떨림: 복귀를 알리기 전에 다시 눌림 → 계속 눌린 것으로 봄
                pend.cancel()
                self.release_task = None
                log("비상정지 버튼 접점 떨림 무시")
                return
            await self.pub("event/estop", estop_body(self.run_id, NAME, "estop_1", "PHYSICAL_BUTTON", "BUTTON_PRESSED"))
            log("비상정지 버튼 눌림")
            return
        if line.startswith("버튼 풀림"):
            old = getattr(self, "release_task", None)
            if old and not old.done():
                old.cancel()
            self.release_task = asyncio.get_running_loop().create_task(self._release_later())
            return
        if self.stopping:
            return

        if m := (RE_ARRIVE.match(line) or RE_PASS.match(line)):
            if self.plans:
                p = self.plans.popleft()
                if self.flag_for != p["no"] and p["act"] != "MEASURE":
                    await self.warn(f"#{p['no']} 계획({p['to']})을 Mega에 보내기 전에 측정 자리에 도착 — Mega는 측정함")
            else:
                p = {"no": None, "act": None, "to": None}
                await self.notify("WAIT_PLAN")
            self.flag_for = None
            self.at_station = p
            self.meas = {}
            self.send_flag()
            if p["no"] is not None:
                await self.notify("AT_STATION", p["no"], {"stop": bool(RE_ARRIVE.match(line))})
            return
        if m := RE_VOC.match(line):
            self.meas["voc"] = float(m.group(1)); return
        if m := RE_VOC2.match(line):
            self.meas["voc2"] = float(m.group(1)); return
        if m := RE_LOAD.match(line):
            self.meas["vl"] = float(m.group(1))
            self.meas["ma"] = float(m.group(2))
            with contextlib.suppress(ValueError):
                self.meas["ri"] = float(m.group(3))
            return
        if m := RE_LOAD_ONLY.match(line):
            self.meas["vl"] = float(m.group(1)); return
        if RE_ABORT.match(line):
            await self.measured("중단"); return
        if m := RE_RESULT.match(line):
            grade = m.group(1).strip()
            if grade != "외관불량(YOLO)":
                await self.measured(grade)
            return
        if m := RE_ARM_Q.match(line):
            dest = BOX_DEST[m.group(1)]
            no = self.at_station["no"] if self.at_station else None
            self.arm_fifo.append((no, dest))
            if no is not None:
                self.mega_result[no] = dest
            self.at_station = None
            return
        if RE_GATE_SCHED.match(line):
            no = self.at_station["no"] if self.at_station else None
            self.resort.append(no)
            if no is not None:
                self.mega_result[no] = "RESORT_BOX"
            self.at_station = None
            return
        if m := RE_GATE.match(line):
            angle = int(m.group(1))
            if angle > 0:
                self.gate_opened = True
            elif self.gate_opened and self.resort:
                self.gate_opened = False
                for no in self.resort:
                    if no is not None:
                        await self.notify("DIVERTED", no)
                self.resort = []
            return
        if m := RE_ARM_SKIP.match(line):
            await self.warn(f"로봇팔 2 센서가 건전지를 봤지만 대기열이 비어 안 집음 (Mega #{m.group(1)})")
            return
        if m := RE_ARM_ARRIVE.match(line):
            actual = BOX_DEST[m.group(2)]
            if self.arm_fifo:
                no, dest = self.arm_fifo.popleft()
                if dest != actual:
                    await self.warn(f"#{no} 로봇팔 2 대기열 순서 불일치 (기억 {dest}, Mega {actual})")
            else:
                no = None
            self.arm_now = (no, actual)
            if no is not None:
                await self.notify("AT_PICK", no)
            return
        if RE_ARM_DONE.match(line):
            if self.arm_now:
                no, dest = self.arm_now
                self.arm_now = None
                if no is not None:
                    await self.notify("SORTED", no, {"to": dest})
            return
        if RE_ARM_STOP.match(line):
            if self.arm_now and not self.stopping:
                no, _ = self.arm_now
                self.arm_now = None
                await self.notify("FAULT", no, {"error": "ARM2_FAILED"})
            return

    async def measured(self, grade):
        p = self.at_station or {"no": None, "act": None}
        no = p["no"]
        data = measured_data(grade, self.meas)
        if no is None:
            await self.warn(f"계획 없는 퍽 측정 결과 ({grade}) — 서버에 보낼 번호가 없음")
            return
        if p["act"] != "MEASURE":
            await self.warn(f"#{no} 계획은 {p['act']}인데 Mega가 측정함 ({grade}) — 측정값은 보내지 않음")
            return
        self.mega_result[no] = mega_dest(grade) if grade != "중단" else "NG_VOLTAGE_BOX"
        await self.notify("MEASURED", no, data)

    # ---------- 서버 명령 ----------
    async def on_route(self, prm):
        no, to = prm.get("no"), prm.get("to")
        actual = self.mega_result.get(no)
        if actual and to != actual:
            await self.warn(f"#{no} 판정 불일치: 서버 {to} / Mega {actual} → 실제 분류는 Mega 기준 (판정 기준 통일 필요)")

    def on_plan(self, prm):
        self.plans.append({"no": prm.get("no"), "act": prm.get("act"), "to": prm.get("to")})
        self.send_flag()

    def on_belt_run(self):
        self.stopping = False
        if not self.auto:
            resuming = self.keep_queue
            if not resuming:
                self.write("rqclear")
            self.keep_queue = False
            ok = self.write("p")
            self.auto = ok
            if ok and resuming:
                # Mega의 x/p가 YOLO 플래그를 지우므로, 아직 측정 자리에 오지 않은
                # 첫 퍽의 계획 글자를 p 다음에 다시 보낸다.
                self.flag_for = None
                self.send_flag()
            return ok
        return self.write("1")

    def stop_all(self, keep=False):
        self.stopping = True
        self.auto = False
        ok = self.write("x")
        if keep:                                # 이어가기: 계획·로봇팔 2 순서를 그대로 둠 (reset 뒤 이어서)
            self.keep_queue = True
            return ok
        self.plans.clear(); self.flag_for = None; self.at_station = None
        self.arm_fifo.clear(); self.arm_now = None; self.resort = []
        return ok


class Relay:
    def __init__(self, link, host, port, show=False):
        self.link, self.host, self.port, self.show = link, host, port, show
        self.client = None
        self.loop = None
        self.lines: asyncio.Queue = asyncio.Queue()
        self.serial_open = False
        self.seen = 0.0
        self.server_seen = time.monotonic()
        self.server_ok = True
        self.last_poll = 0.0
        self.reset_waiter: asyncio.Future | None = None
        self.last_res: dict[str, str] = {}
        self.bridge = Bridge(self.write, self.pub)

    # ---------- 시리얼 ----------
    def write(self, text) -> bool:
        if not self.serial_open:
            return False
        try:
            self.link.write(text)
        except Exception as e:
            log(f"시리얼 쓰기 실패: {e}")
            return False
        if self.show:
            log(f"PC → Mega  {text}")
        return True

    def reader(self):
        while True:
            if not self.serial_open:
                try:
                    self.link.open()
                    self.loop.call_soon_threadsafe(log, f"시리얼 열림 {self.link.port} — Mega 재시작 기다림 {BOOT_WAIT_SEC:g}초")
                    time.sleep(BOOT_WAIT_SEC)
                    self.serial_open = True
                    self.seen = time.monotonic()
                except Exception as e:
                    self.loop.call_soon_threadsafe(log, f"시리얼 열기 실패 ({self.link.port}): {e}")
                    time.sleep(RECONNECT_SEC)
                    continue
            try:
                line = self.link.readline()
            except Exception as e:
                self.serial_open = False
                self.link.close()
                self.loop.call_soon_threadsafe(log, f"시리얼 끊김: {e}")
                continue
            if line:
                self.loop.call_soon_threadsafe(self.lines.put_nowait, line)

    def serial_ok(self):
        return self.serial_open and time.monotonic() - self.seen < SERIAL_ALIVE_SEC

    # ---------- MQTT ----------
    async def pub(self, topic, body, qos=1):
        if self.client is not None:
            with contextlib.suppress(Exception):
                await self.client.publish(topic, body, qos=qos)

    async def reply(self, cmd_id, status, error=None):
        body = json.dumps({"cmd_id": cmd_id, "status": status, "data": {}, "error": error, "ts": now_str()},
                          ensure_ascii=False)
        if status != "accepted":
            self.last_res[cmd_id] = body
            if len(self.last_res) > 200:
                self.last_res.pop(next(iter(self.last_res)))
        await self.pub(f"res/{NAME}", body)

    def info(self):
        ok = self.serial_ok()
        return {"serial": "ok" if ok else "offline", "belt": self.bridge.belt if ok else "stop",
                "queue": len(self.bridge.plans)}

    async def on_cmd(self, cmd):
        cmd_id, action, prm = cmd.get("cmd_id"), cmd.get("action"), cmd.get("params") or {}
        if not cmd_id:
            return
        if cmd_id in self.last_res:
            await self.pub(f"res/{NAME}", self.last_res[cmd_id])
            return
        b = self.bridge
        if cmd.get("run_id"):
            b.run_id = cmd["run_id"]
        if action not in ("plan", "route", "belt", "estop", "reset"):
            await self.reply(cmd_id, "rejected", f"unknown action {action}")
            return
        if not self.serial_ok():
            await self.reply(cmd_id, "rejected", "serial_offline")
            return
        await self.reply(cmd_id, "accepted")
        if action == "plan":
            b.on_plan(prm)
            await self.reply(cmd_id, "done")
        elif action == "route":
            await b.on_route(prm)
            await self.reply(cmd_id, "done")
        elif action == "belt" and prm.get("drain"):
            t0 = time.monotonic()
            while b.busy() and time.monotonic() - t0 < DRAIN_TIMEOUT_SEC:
                await asyncio.sleep(0.3)
            leftover = b.busy()
            b.stop_all()
            await self.reply(cmd_id, "failed" if leftover else "done", "drain_timeout" if leftover else None)
        elif action == "belt":
            ok = b.on_belt_run() if prm.get("run") else self.write("0")
            await self.reply(cmd_id, "done" if ok else "failed", None if ok else "serial_write")
        elif action == "estop":
            ok = b.stop_all(keep=bool(prm.get("keep")))
            await self.reply(cmd_id, "done" if ok else "failed", None if ok else "serial_write")
        elif action == "reset":
            if prm.get("keep") and (why := b.resume_blocker()):
                # station_conveyor_v2_19의 x는 위 단계들을 중단하고 재개 지점을 저장하지 않는다.
                # 자동 원점/벨트 재가동보다 비상정지 상태를 유지하는 편이 안전하다.
                await self.reply(cmd_id, "failed", f"resume_unsafe_{why}")
                return
            self.reset_waiter = self.loop.create_future()
            self.write("reset")
            try:
                ok = await asyncio.wait_for(self.reset_waiter, RESET_REPLY_SEC)
            except asyncio.TimeoutError:
                ok = None
            self.reset_waiter = None
            if ok and prm.get("keep"):
                b.stopping = False              # 계획·대기열을 그대로 두고 비상정지만 풂 (이어가기)
                await self.reply(cmd_id, "done")
            elif ok:
                b.reset_state()
                self.write("rqclear")
                await self.reply(cmd_id, "done")
            else:
                await self.reply(cmd_id, "failed", "button_pressed" if ok is False else "no_reply")

    async def handle_lines(self):
        while True:
            line = await self.lines.get()
            self.seen = time.monotonic()
            if self.show:
                log(f"Mega → PC  {line}")
            if self.reset_waiter and not self.reset_waiter.done():
                if line.startswith("비상정지 해제"):
                    self.reset_waiter.set_result(True)
                elif line.startswith("버튼이 아직 눌려 있음"):
                    self.reset_waiter.set_result(False)
            try:
                await self.bridge.on_line(line)
            except Exception as e:
                log(f"줄 처리 오류: {e!r} ({line[:80]})")

    async def watch(self):
        last = None
        while True:
            await asyncio.sleep(0.5)
            ok = self.serial_ok()
            if ok != last:
                last = ok
                log("Mega 응답 중 (serial ok)" if ok else "Mega 응답 없음 (serial offline)")
            now = time.monotonic()
            if self.serial_open and now - self.seen > POLL_SILENT_SEC and now - self.last_poll > POLL_SILENT_SEC:
                self.last_poll = now          # 측정 중에는 Mega가 늦게 읽으므로 2초에 한 번만 보냄
                self.write("i")
            server_ok = time.monotonic() - self.server_seen < SERVER_TIMEOUT_SEC
            if server_ok != self.server_ok:
                self.server_ok = server_ok
                if not server_ok:
                    log("서버 하트비트 끊김 → Mega 벨트 정지")
                    self.write("0")

    async def receive(self):
        async for m in self.client.messages:
            topic = m.topic.value
            if topic == "hb/server":
                self.server_seen = time.monotonic()
                continue
            try:
                cmd = json.loads(to_text(m.payload))
            except ValueError:
                continue
            if topic == f"cmd/{NAME}" and isinstance(cmd, dict):
                asyncio.create_task(self.on_cmd(cmd))

    async def run(self):
        import aiomqtt
        self.loop = asyncio.get_running_loop()
        threading.Thread(target=self.reader, daemon=True).start()
        status_topic = f"status/{NAME}"
        while True:
            will = aiomqtt.Will(status_topic, payload="offline", qos=1, retain=True)
            try:
                async with aiomqtt.Client(self.host, self.port, identifier=NAME, keepalive=5, will=will) as c:
                    self.client = c
                    await c.publish(status_topic, "online", qos=1, retain=True)
                    await c.subscribe(f"cmd/{NAME}", qos=1)
                    await c.subscribe("hb/server", qos=0)
                    log(f"브로커 연결됨 ({self.host}:{self.port})")
                    self.server_seen = time.monotonic()
                    try:
                        async with asyncio.TaskGroup() as tg:
                            tg.create_task(self.receive())
                            tg.create_task(self.handle_lines())
                            tg.create_task(self.watch())
                            tg.create_task(heartbeat_loop(c, NAME, 1.0, self.info))
                    finally:
                        with contextlib.suppress(Exception):
                            await asyncio.wait_for(c.publish(status_topic, "offline", qos=1, retain=True), 1.0)
            except* aiomqtt.MqttError as eg:
                log(f"브로커 연결 실패/끊김: {eg.exceptions[0]} → 3초 뒤 다시")
            self.client = None
            await asyncio.sleep(3)


def list_ports():
    try:
        from serial.tools import list_ports as lp
    except ImportError:
        print("pyserial이 없습니다 → python -m pip install pyserial")
        return
    for p in lp.comports():
        print(f"  {p.device:<8} {p.description}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Mega 중계 (v2.16 글자 명령용)")
    ap.add_argument("--port", default=SERIAL_PORT)
    ap.add_argument("--baud", type=int, default=BAUD)
    ap.add_argument("--host", default=BROKER_HOST)
    ap.add_argument("--show", action="store_true", help="오가는 줄을 모두 표시")
    ap.add_argument("--list", action="store_true", help="포트 목록만 보고 끝냄")
    a = ap.parse_args()
    if a.list:
        list_ports()
    else:
        try:
            import serial  # noqa: F401
        except ImportError:
            raise SystemExit("pyserial이 없습니다 → python -m pip install pyserial")
        log(f"Mega 중계 시작 (포트 {a.port}, {a.baud}, 브로커 {a.host}:{BROKER_PORT})")
        run_main(lambda: Relay(SerialLink(a.port, a.baud), a.host, BROKER_PORT, show=a.show).run())
