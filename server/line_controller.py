"""
라인 컨트롤러 - 퍽 줄 관리 방식 (통신 규약 v1.2, 4장 / 판정 기준 발행 server/rules v1.5.2)
=====================================================
벨트 위에 퍽이 여러 개 동시에 있다. 컨트롤러는 퍽을 올린 순서(battery_id)대로 줄을 만들고,
장치들이 보내는 알림을 받을 때마다 그 퍽의 다음 단계를 정한다.

  로봇팔 1(cmd/arm1 pick done) ──▶ 퍽 줄 맨 뒤에 추가
  YOLO(vision/result)       ──▶ 줄에서 YOLO 결과가 없는 첫 퍽에 붙임 → Mega에 plan (PASS/MEASURE + 보낼 곳)
  Mega(event/mega)
    WAIT_PLAN   계획 없이 측정 자리 도착 → 결과 없는 첫 퍽을 "외관 검사 실패" → plan PASS 재분류
    MEASURED    측정값 → 등급 판정 → route (A·B·전압불량·재분류)
    DIVERTED / SORTED  배출 완료 → server/results 발행, 줄에서 뺌
    AT_PICK     기록만 (Mega가 시간으로 계산한 값)
    NO_RESPONSE / FAULT → 이벤트, 필요하면 일시정지
  환경 Uno(event/env, 규약 v1.5)
    ENV_ALARM   가스·온습도 기준 초과 → WARN 이벤트 (라인은 계속). v1.4까지는 event/mega로 왔음 (지금도 받음)

  새 퍽 올리기(feeder, v2): 로봇팔 1이 미리 집어 놓기 직전에서 기다리다가(pick hold), 벨트 위 모든 퍽이
    측정 자리에 도착(또는 지남)했고 MAX_ON_BELT보다 적을 때 place → 앞 퍽이 측정하느라 벨트가 멈춘 동안 놓게 됨
    측정 자리 도착은 Mega 중계의 AT_STATION 알림 (없으면 MEASURED·DIVERTED·SORTED로 대신 앎)
    hold를 모르는 로봇팔(가짜 장치, v17)은 pick 한 번에 놓으므로 예전처럼 동작
  일시정지: 새 퍽을 올리지 않고 belt run:false (그 자리 정지)
  회차 종료: 새 퍽을 올리지 않고 belt run:false, drain:true (벨트 위 퍽을 모두 분류한 뒤 정지)
  비상정지: 실제 버튼(event/estop) 또는 작업자 화면 → arm1·mega에 estop, STOP_CONFIRMED

필요한 것: Python 3.11 이상, pip install "aiomqtt>=2" pydantic, 같은 폴더에 line_common.py
실행: python line_controller.py      (명령은 관리자 프로그램 버튼, 또는 python line_cmd.py start / pause / resume / skip / stop / estop / reset)
"""

# ===================== 설정값 (여기만 바꾸면 됨) =====================
BROKER_HOST = "127.0.0.1"
BROKER_PORT = 1883
NAME = "controller"

# 벨트 운용 (🟡 실제 구동 후 하드웨어 실측값으로 바꿀 것)
MAX_ON_BELT = 3                 # 벨트 위에 동시에 둘 퍽 수 (v2: 분류 중 1 + 측정 중 1 + 새 퍽 1)
FEED_INTERVAL_SEC = 3.0         # 로봇팔 1이 퍽을 올리는 최소 간격
PLACE_GAP_SEC = 15.0            # 앞 퍽이 측정 자리를 지난 뒤 이만큼 지나야 다음 퍽을 놓음 (12/5: 앞 퍽이 로봇팔 2에서 벨트를 세울 때 측정 자리에 있던 퍽이 10~20초 늦어짐)
PUCK_TIMEOUT_SEC = 120.0        # v4(12-02): 60→120 (실측 #1 YOLO 21초·측정 끝 34초). 퍽을 올린 뒤 배출 완료까지 이 시간이 넘으면 ERROR + 일시정지

ACCEPT_TIMEOUT_SEC = 2.0        # accepted 응답까지
TIMEOUT_SEC = {                 # done/failed 응답까지
    "arm1": {"pick": 40, "place": 20, "estop": 3, "reset": 30},   # pick 실측 23초 (12/1)
    "mega": {"plan": 2, "route": 2, "belt": 2, "belt_drain": 120, "estop": 3, "reset": 30},
    "yolo": {"scan_pallet": 5},
    "agv":  {"go": 120, "return": 120},
}

# 등급 판정 기준 (🟡 임시값, 하드웨어 측정 확정 후 최종) — 바꾸면 RULE_VERSION도 바꿀 것
#   A 기준을 충족하지 못한 정상 측정은 NG_VOLTAGE로 분류한다. 무부하 전압을 먼저 본다.
#   이 값은 회차 시작·브로커 연결 때 server/rules(retained)로 발행 → DB 저장 프로그램이 grading_rules에 저장
#   → 검사 성적서(F6)가 결과의 rule_version으로 그 회차 기준값을 읽음 (성적서 합격 기준 = 라인 A 기준)
# v3 (12-02): 하드웨어팀이 실물로 시험한 Mega v2.18 기준에 맞춤 (부하 20Ω)
#   정상(A) = 개방 1.50V↑ + 부하 1.40V↑ + 내부저항 0.9Ω↓ / 내부저항 3Ω 초과 = 접촉 의심 → 재분류
#   실제 분류는 Mega가 하므로, 중계가 보낸 mega_grade가 있으면 그것을 그대로 등급으로 씀 (기록 = 실제 분류함)
RULE_VERSION = "hw-v2.18-2026-12-02"
RULE_EFFECTIVE_AT = "2026-12-02 00:00:00.000"
GRADE_A = {"v_open_min": 1.50, "r_int_max": 0.9, "v_load_min": 1.40}
R_INT_CONTACT = 3.0             # 이보다 크면 접촉 의심 → 재분류 (Mega RI_CONTACT)

RESUME_ESTOP = False             # True면 비상정지 뒤 이어서 진행 (--estop-resume). 꺼져 있으면 기존 방식(회차 종료)
USE_AGV = False                 # AGV가 준비되면 True (False면 출발 조건만 이벤트로 알림). 실행할 때 --agv를 붙여도 True
AGV_BATCH = 6                   # A 몇 개마다 출발 (🟡 11/21 팀 결정: 팔레트 한 판 6개 = 6개입 한 팩)

WATCH_DEVICES = ["arm1", "mega", "yolo"]   # 끊기면 일시정지할 장치
DEVICE_KO = {"arm1": "로봇팔 1", "mega": "Mega", "yolo": "YOLO"}   # 시작 거부 안내 문장용
STATE_KO = {"warn": "지연", "offline": "끊김", "unknown": "확인 전"}
# ====================================================================

import asyncio
import contextlib
import json
import time
from dataclasses import dataclass, field

import aiomqtt

from line_common import event_body, estop_body, make_run_id, new_id, now_str, run_main, heartbeat_loop, to_text

GRADES = ["A", "NG_VISUAL", "NG_VOLTAGE", "RESORT"]
DEST = {"A": "AGV", "NG_VISUAL": "NG_VISUAL_BOX", "NG_VOLTAGE": "NG_VOLTAGE_BOX", "RESORT": "RESORT_BOX"}
GRADE_KR = {"A": "A", "NG_VISUAL": "외관이상", "NG_VOLTAGE": "전압이상", "RESORT": "재분류"}
FAILED_VISION = {"status": "failed", "result": None, "conf": None, "polarity": None, "defects": []}


class CmdError(Exception):
    def __init__(self, kind: str, detail: str):
        super().__init__(f"{kind}: {detail}")
        self.kind, self.detail = kind, detail


class SkipBattery(Exception):
    """작업자가 이 건전지를 건너뛰기로 함"""


class StopRun(Exception):
    """회차를 끝냄"""


@dataclass
class Puck:
    """벨트 위 퍽 1개 (건전지 1개)의 기록"""
    bid: int
    cell: list
    picked_at: str
    placed: float = field(default_factory=time.monotonic)   # 벨트에 놓인 시각 (시간 초과 감시용)
    vision: dict | None = None        # YOLO 결과 (없으면 아직 부스를 안 지남)
    plan: dict | None = None          # Mega에 보낸 계획 {"act", "to"} (없으면 아직 안 보냄)
    measure: dict | None = None       # 측정값 (MEASURED의 data)
    electrical: str = "skipped"       # measured / skipped / failed
    grade: str | None = None
    reason: str | None = None
    timed_out: bool = False
    at_station: bool = False          # 측정 자리에 도착했거나 지났음 (다음 퍽을 놓아도 됨)


# ---------- 판정 (규약 v1.2 4장 표, 위에서부터) ----------

def judge_before_measure(vision: dict):
    """측정 전에 정해지는 경우 → (등급, 이유). 측정해야 하면 None"""
    if vision.get("status") != "ok":
        return "RESORT", "외관 검사 실패"
    if vision.get("result") != "normal":
        return "NG_VISUAL", "외관 불량"          # 거꾸로 + 외관 불량도 여기 (하드웨어 확정 11/10)
    if vision.get("polarity") == "plus_up":
        return "RESORT", "+극이 위"
    return None                                  # minus_up, unknown → 측정 (2중 확인)


def judge_mega_grade(g: str, m: dict):
    """Mega가 정한 결과 문장 → (등급, 이유). Mega가 실제로 그 함에 넣으므로 이것을 따름"""
    if g == "정상":
        return "A", None
    if g == "전압불량":
        v, vl, r = m.get("v_open"), m.get("v_load"), m.get("r_int")
        if v is not None and v < GRADE_A["v_open_min"]:
            return "NG_VOLTAGE", "전압 낮음"
        if vl is not None and vl < GRADE_A["v_load_min"]:
            return "NG_VOLTAGE", "부하전압 낮음"
        return "NG_VOLTAGE", "내부저항 큼"
    if g == "중단":
        return "NG_VOLTAGE", "측정 중단"
    if g.startswith("재분류(거꾸로)"):
        return "RESORT", "측정 극성 반대"
    if g.startswith("재분류(접촉 실패)"):
        return "RESORT", "측정 실패"
    if g.startswith("재분류(접촉 의심)"):
        return "RESORT", "접촉 의심"
    if g.startswith("재분류"):
        return "RESORT", "접촉 불량"
    return None


def judge_measure(m: dict | None):
    """측정값으로 정함 → (등급, 이유). 사유는 통계에서 묶이도록 고정 문장만 씀"""
    if m and m.get("mega_grade"):
        got = judge_mega_grade(m["mega_grade"], m)
        if got:
            return got
    pol = (m or {}).get("polarity")
    if pol is None:
        return "RESORT", "측정 실패"
    if pol == "reversed":
        return "RESORT", "측정 극성 반대"
    if pol != "normal":
        return "RESORT", "접촉 불량"
    v, r = m.get("v_open"), m.get("r_int")
    if v is None or r is None:
        return "RESORT", "측정 실패"
    vl = m.get("v_load")
    if v < GRADE_A["v_open_min"]:
        return "NG_VOLTAGE", "전압 낮음"
    if r > R_INT_CONTACT:
        return "RESORT", "접촉 의심"
    if vl is not None and vl < GRADE_A["v_load_min"]:
        return "NG_VOLTAGE", "부하전압 낮음"
    if r > GRADE_A["r_int_max"]:
        return "NG_VOLTAGE", "내부저항 큼"
    return "A", None


def rule_body() -> dict:
    """server/rules 메시지 (통신 규약 v1.5.2 4장). 값이 바뀌면 RULE_VERSION도 바꾼다"""
    return {
        "rule_version": RULE_VERSION,
        "effective_at": RULE_EFFECTIVE_AT,
        "thresholds": {"A": dict(GRADE_A), "order": "v_open_first"},
        "ts": now_str(),
    }


def normalize_vision(msg: dict) -> dict:
    """vision/result → server/results의 vision 형식 (메시지_형식 v1.4)"""
    if msg.get("status") != "ok":
        return dict(FAILED_VISION)
    defects = [{k: d.get(k) for k in ("type", "conf", "cam") if d.get(k) is not None}
               for d in (msg.get("defects") or []) if d.get("type")]
    result = "normal" if msg.get("result") == "normal" else "defect"
    return {"status": "ok", "result": result, "conf": msg.get("conf"),
            "polarity": msg.get("polarity"), "defects": defects if result == "defect" else []}


class LineController:
    def __init__(self):
        self.client: aiomqtt.Client | None = None
        self.waiters: dict[str, asyncio.Queue] = {}
        self.cycle: asyncio.Task | None = None
        self.mode = "idle"            # idle / running / paused / draining / estop
        self.step = "idle"
        self.message = None
        self.run_id = None
        self.boot_id = make_run_id()  # 회차 전 이벤트용 번호
        self.battery_id = 0           # 마지막으로 올린 퍽 번호
        self.belt: list[Puck] = []    # 벨트 위 퍽 줄 (올린 순서)
        self.counts = {g: 0 for g in GRADES}
        self.agv_loaded = 0
        self.agv_state = "home"
        self.agv_lock = asyncio.Lock()
        self.stop_requested = False
        self.last_station_at = 0.0       # 마지막으로 퍽이 측정 자리에 온 시각 (monotonic, PLACE_GAP_SEC용)
        self.resume_event = asyncio.Event()
        self.operator: asyncio.Future | None = None
        self.devices: dict[str, str] = {}
        self.estop_pressed: set[str] = set()
        self.estop_source = None
        self.estop_button = None
        self.arm_active = None                 # 로봇팔 1이 하는 중인 동작 (동작, 퍽 번호) — 비상정지 때 퍽을 든 채인지 알기 위함
        self.arm_holding = None                # 로봇팔 1이 들고 있는 퍽 번호
        self.estop_note = None                 # 비상정지 때 남긴 주의 (해제 뒤 화면 message에 보여 줌)
        self.inflight = None                   # 로봇팔 1이 다루는 중인 퍽 {bid, cell, picked_at} (비상정지 뒤 이어가기용)
        self.resume_ctx = None                 # 비상정지 때 저장한 회차 상태 (RESUME_ESTOP일 때만)
        self.resume_ready = False              # reset 뒤 작업자의 재개를 기다리는 중
        self.resume_info = {}                  # 로봇팔 1 reset 응답 {resume, holding, placed}
        self.resume_draining = False
        self.arm_stuck = False                 # 로봇팔 1이 퍽을 쥔 채라 pick을 거부 중 (사람이 빼고 reset 해야 풀림)
        self.last_seq = {"yolo": None, "mega": None}

    # ---------- 발행 ----------
    async def publish(self, topic, body, retain=False):
        if self.client is not None:
            with contextlib.suppress(aiomqtt.MqttError):
                await self.client.publish(topic, body, qos=1, retain=retain)

    async def event(self, level, message, device=NAME):
        """server/events 발행. device: 이벤트가 어느 장치 일인지 (기본 controller, AGV 일은 "agv")"""
        print(f"[{now_str()}] {level:<5} {message}", flush=True)
        await self.publish("server/events", event_body(self.run_id or self.boot_id, device, level, message))

    def stations(self) -> dict:
        """벨트 위 퍽이 지금 있는 공정 → 퍽 번호 목록 (퍽이 없는 공정은 넣지 않음)
           inspect: YOLO 결과 아직 없음 (부스로 가는 중·촬영 중)
           measure: 측정할 퍽인데 측정값이 아직 없음 (측정 자리로 가는 중·측정 중)
           sort:    그 밖 (통과 계획, 또는 측정 끝나고 보낼 곳을 받음 → 분류로 가는 중)"""
        out: dict[str, list[int]] = {}
        for p in self.belt:
            if p.vision is None:
                key = "inspect"
            elif p.plan is None or (p.plan["act"] == "MEASURE" and p.measure is None):
                key = "measure"
            else:
                key = "sort"
            out.setdefault(key, []).append(p.bid)
        return out

    async def publish_rules(self):
        """판정 기준값을 server/rules로 (retained). DB 쓰기는 저장 프로그램만 (11/20 ⑤⑩)"""
        await self.publish("server/rules", json.dumps(rule_body(), ensure_ascii=False), retain=True)

    async def publish_line(self):
        body = {"run_id": self.run_id, "mode": self.mode, "step": self.step,
                "battery_id": self.battery_id or None, "counts": self.counts,
                "on_belt": [p.bid for p in self.belt], "stations": self.stations(),
                "agv": {"enabled": USE_AGV, "loaded": self.agv_loaded, "batch": AGV_BATCH, "state": self.agv_state},
                "resume_ready": self.resume_ready, "arm_recovery_required": self.arm_stuck,
                "message": self.message, "ts": now_str()}
        await self.publish("server/line", json.dumps(body, ensure_ascii=False), retain=True)

    async def set_step(self, step, message=None):
        self.step, self.message = step, message
        await self.publish_line()

    # ---------- 명령 보내고 응답 기다리기 (규약 2장) ----------
    async def send(self, device, action, params=None, battery_id=None, timeout_key=None):
        cmd_id = new_id()
        q: asyncio.Queue = asyncio.Queue()
        self.waiters[cmd_id] = q
        body = {"cmd_id": cmd_id, "run_id": self.run_id, "battery_id": battery_id,
                "action": action, "params": params or {}, "ts": now_str()}
        try:
            await self.client.publish(f"cmd/{device}", json.dumps(body, ensure_ascii=False), qos=1)
            try:
                res = await asyncio.wait_for(q.get(), ACCEPT_TIMEOUT_SEC)
                if res["status"] == "accepted":
                    res = await asyncio.wait_for(q.get(), TIMEOUT_SEC[device][timeout_key or action])
            except asyncio.TimeoutError:
                raise CmdError("timeout", f"{device} {action} 응답 없음") from None
            if res["status"] == "done":
                return res.get("data") or {}
            raise CmdError(res["status"], f"{device} {action}: {res.get('error')}")
        finally:
            self.waiters.pop(cmd_id, None)

    async def send_quiet(self, device, action, params=None, battery_id=None, timeout_key=None):
        """실패해도 예외 대신 ERROR 이벤트만 남김 (알림 처리 중에 쓰는 명령)"""
        try:
            return await self.send(device, action, params, battery_id, timeout_key)
        except CmdError as e:
            await self.event("ERROR", f"{device} {action} 실패 ({e.kind}: {e.detail})",
                             device="agv" if device == "agv" else NAME)
            await self.pause(f"{device} {action} 실패 — 확인 후 resume")
            return None

    # ---------- 일시정지·작업자 선택 ----------
    async def pause(self, reason):
        """새 퍽을 올리지 않고 벨트를 그 자리에 멈춤. resume으로 재개"""
        if self.mode not in ("running", "draining"):
            return
        self.mode = "paused"
        self.resume_event.clear()
        await self.set_step("paused", reason)
        await self.event("WARN", f"일시정지: {reason}")
        await self.send_belt(False)

    async def send_belt(self, run: bool, drain: bool = False):
        params = {"run": run} | ({"drain": True} if drain else {})
        try:
            await self.send("mega", "belt", params, timeout_key="belt_drain" if drain else "belt")
            return True
        except CmdError as e:
            await self.event("ERROR", f"벨트 {'켜기' if run else '끄기'} 실패 ({e.kind}: {e.detail})")
            return False

    async def resume(self):
        if self.mode != "paused":
            return
        self.mode = "running"
        await self.set_step("running")
        await self.send_belt(True)
        await self.event("INFO", "재개")
        self.resume_event.set()

    async def wait_operator(self, message):
        """작업자가 resume / skip / stop 중 하나를 고를 때까지 기다림"""
        self.mode = "paused"
        self.resume_event.clear()
        await self.set_step("wait_operator", message)
        self.operator = asyncio.get_running_loop().create_future()
        try:
            choice = await self.operator
        finally:
            self.operator = None
        if choice == "stop":
            raise StopRun()
        self.mode = "running"
        await self.set_step("running")
        return choice

    # ---------- 퍽 올리기 (회차) ----------
    def place_ready(self) -> bool:
        """벨트 위 퍽이 모두 측정 자리에 도착했거나 지났고, 자리가 남았을 때 놓음"""
        return (len(self.belt) < MAX_ON_BELT and all(p.at_station for p in self.belt)
                and time.monotonic() - self.last_station_at >= PLACE_GAP_SEC)

    def mark_at_station(self, puck: Puck):
        """이 퍽과 그 앞 퍽은 모두 측정 자리를 지난 것 (벨트 순서대로 가므로)"""
        self.last_station_at = time.monotonic()
        for p in self.belt:
            if p.bid <= puck.bid:
                p.at_station = True

    async def pick(self, cell, resume=None):
        """로봇팔 1이 퍽을 집어 놓기 직전에서 기다리다(hold), 앞 퍽이 측정 자리에 오면 놓음(place).
        실패하면 작업자 선택 (다시 시도 / 건너뛰기)
        resume: 비상정지 뒤 이어가기 — None / "hold"(집던 퍽을 이어서) / "place"(놓던 퍽을 이어서) /
                "placed"(이미 놓았음) / "repick"(빈손이라 같은 칸을 같은 번호로 다시 집기)"""
        if resume and self.inflight:
            bid, picked_at = self.inflight["bid"], self.inflight["picked_at"]
        else:
            self.battery_id += 1
            bid = self.battery_id
            picked_at = now_str()
        self.inflight = {"bid": bid, "cell": cell, "picked_at": picked_at}
        data = {"holding": True} if resume in ("place", "placed") else {}
        while resume not in ("place", "placed"):
            await self.set_step("pick")
            self.arm_active = ("pick", bid)
            try:
                params = {"cell": cell, "hold": True} | ({"resume": True} if resume == "hold" else {})
                data = await self.send("arm1", "pick", params, battery_id=bid)
                self.arm_active = None
                break
            except CmdError as e:
                self.arm_active = None
                await self.event("ERROR", f"#{bid} pick 실패 ({e.kind}: {e.detail})")
                if "puck_in_gripper" in str(e.detail) or "resume_required" in str(e.detail):
                    # 로봇팔 1: 퍽을 쥔 채라 거부 → 칸을 쓰지 말고 사람이 풀게 함
                    self.arm_stuck = True
                    msg = "로봇팔 1에 이전 상태가 남아 있습니다. [회차 종료] 후 [로봇팔 복구]를 선택하세요."
                elif "no_resume_state" in str(e.detail):
                    resume = None
                    msg = "로봇팔 1이 이어가기 상태를 잃음 — 퍽을 치우고 resume: 처음부터 다시 집기 / skip: 이 건전지 포기"
                else:
                    msg = "pick 실패 — resume: 다시 시도 / skip: 이 건전지 포기"
                choice = await self.wait_operator(msg)
                if choice == "skip":
                    await self.event("WARN", f"#{bid} 집기를 건너뜀 (칸 {cell}, 결과 기록 안 함)")
                    self.inflight = None
                    return
                await self.event("INFO", f"#{bid} pick 다시 시도")
        if data.get("holding") and resume != "placed":
            self.arm_holding = bid
            if resume != "place":
                await self.set_step("hold", f"#{bid} 들고 대기 — 앞 퍽이 측정 자리에 오면 놓음")
                waited = time.monotonic()
                while not self.place_ready() and not self.stop_requested:
                    if self.mode == "paused":
                        await self.resume_event.wait()
                        continue
                    await asyncio.sleep(0.1)
                if time.monotonic() - waited > 0.5:
                    await self.event("INFO", f"#{bid} {time.monotonic() - waited:.1f}초 기다린 뒤 놓음")
            place_params = {"resume": True} if resume == "place" else None
            while True:
                await self.set_step("place")
                self.arm_active = ("place", bid)
                try:
                    await self.send("arm1", "place", place_params, battery_id=bid)
                    self.arm_active = self.arm_holding = None
                    break
                except CmdError as e:
                    self.arm_active = None
                    place_params = None
                    await self.event("ERROR", f"#{bid} place 실패 ({e.kind}: {e.detail})")
                    choice = await self.wait_operator("place 실패 — resume: 다시 놓기 / skip: 이 건전지 포기(손으로 빼기)")
                    if choice == "skip":
                        await self.event("WARN", f"#{bid} 놓기를 건너뜀 (칸 {cell}, 결과 기록 안 함)")
                        self.arm_holding = None
                        self.inflight = None
                        return
        self.inflight = None
        self.belt.append(Puck(bid, cell, picked_at))
        await self.set_step("running")

    async def run_cycle(self, resume=False):
        if resume:                       # 비상정지 뒤 이어가기: 회차 번호·벨트 위 퍽·개수는 그대로
            self.mode = "running"
            await self.event("INFO", "비상정지 뒤 이어서 진행")
        else:
            self.run_id = make_run_id()
            self.battery_id = 0
            self.belt.clear()
            self.inflight = None
            self.counts = {g: 0 for g in GRADES}
            self.stop_requested = False
            self.last_seq = {"yolo": None, "mega": None}
            self.mode = "running"
            await self.publish_rules()   # 이 회차 결과의 rule_version이 가리킬 기준값 (DB grading_rules)
            await self.event("INFO", f"회차 시작 (run_id {self.run_id}, 판정 기준 {RULE_VERSION}, 벨트 위 최대 {MAX_ON_BELT}개)")
        await self.set_step("running")
        if not await self.send_belt(True):
            self.mode = "idle"
            await self.set_step("idle", "벨트를 켜지 못해 시작하지 않음")
            return
        cells: list = []
        scanned_empty = False
        last_feed = 0.0
        drain_only = resume and self.resume_draining
        try:
            if resume and self.inflight and not drain_only:
                r = self.resume_info or {}
                how = "placed" if r.get("placed") else r.get("resume") if r.get("resume") in ("hold", "place") else "repick"
                await self.pick(self.inflight["cell"], resume=how)
                last_feed = time.monotonic()
            while not self.stop_requested and not drain_only:
                if self.mode == "paused":
                    await self.resume_event.wait()
                    continue
                # v2: 벨트가 차 있어도 미리 집어 둠 (놓는 시점은 pick 안에서 기다림)
                if time.monotonic() - last_feed < FEED_INTERVAL_SEC:
                    await asyncio.sleep(0.2)
                    continue
                if not cells:
                    await self.set_step("scan")
                    try:
                        cells = [list(c) for c in (await self.send("yolo", "scan_pallet")).get("cells") or []]
                    except CmdError as e:
                        await self.event("ERROR", f"팔레트 인식 실패 ({e.kind})")
                        await self.wait_operator("팔레트 인식 실패 — resume: 다시 시도 / stop: 회차 종료")
                        continue
                    await self.set_step("running")
                    if not cells:
                        scanned_empty = True
                        break
                await self.pick(cells.pop(0))
                last_feed = time.monotonic()
        except StopRun:
            self.stop_requested = True
        if not drain_only:
            await self.event("INFO", "팔레트가 비었음 → 벨트 위 퍽을 모두 분류한 뒤 종료" if scanned_empty
                             else "회차 종료 요청 → 벨트 위 퍽을 모두 분류한 뒤 종료")
        self.resume_draining = False
        await self.finish_run()

    async def finish_run(self):
        """새 퍽을 올리지 않고, 벨트 위 퍽을 모두 분류한 뒤 회차를 끝냄"""
        self.mode = "draining"
        await self.set_step("draining", "벨트 위 퍽 분류 중")
        # Mega는 계획을 받은 퍽만 안다 → 벨트 위 모든 퍽의 계획을 보낸 뒤 drain (규약 3-1-1)
        # 일시정지 중에 종료했으면 벨트가 서 있으므로 먼저 켬 (안 켜면 퍽이 측정 자리에 못 감)
        if any(p.plan is None for p in self.belt):
            await self.send_belt(True)
        deadline = time.monotonic() + PUCK_TIMEOUT_SEC
        while any(p.plan is None for p in self.belt) and time.monotonic() < deadline:
            await asyncio.sleep(0.2)
        await self.send_belt(False, drain=True)
        deadline = time.monotonic() + PUCK_TIMEOUT_SEC
        while self.belt and time.monotonic() < deadline:
            await asyncio.sleep(0.2)
        if self.belt:
            await self.event("ERROR", f"배출 완료 알림을 받지 못한 퍽 {[p.bid for p in self.belt]} — 벨트를 확인하세요")
            self.belt.clear()
        if self.agv_loaded > 0:
            await self.dispatch_agv("회차 종료")
        c = self.counts
        await self.event("INFO", f"회차 종료 — {sum(c.values())}개 ("
                         + ", ".join(f"{GRADE_KR[g]} {c[g]}" for g in GRADES) + ")")
        self.mode = "idle"
        await self.set_step("idle", "회차 종료 — 현장 확인 후 [로봇팔 복구]를 선택하세요." if self.arm_stuck else None)

    # ---------- YOLO 결과 ----------
    def check_seq(self, device, seq):
        """일련번호가 1씩 늘지 않으면 빠진 알림이 있다는 뜻 → 경고 문장 반환"""
        prev = self.last_seq.get(device)
        self.last_seq[device] = seq if isinstance(seq, int) else prev
        if isinstance(seq, int) and isinstance(prev, int) and seq != prev + 1 and seq != 1:
            return f"{device} 알림 번호가 건너뜀 ({prev} → {seq})"
        return None

    async def on_vision(self, msg):
        if self.mode in ("idle", "estop"):
            return
        if warn := self.check_seq("yolo", msg.get("seq")):
            await self.event("WARN", warn)
        puck = next((p for p in self.belt if p.vision is None), None)
        if puck is None:
            await self.event("WARN", f"YOLO 결과 짝이 없음 (seq {msg.get('seq')}) — 중복 결과로 보고 버림")
            return
        puck.vision = normalize_vision(msg)
        await self.send_plan(puck)

    async def send_plan(self, puck: Puck):
        pre = judge_before_measure(puck.vision)
        if pre:
            puck.grade, puck.reason = pre
            puck.plan = {"act": "PASS", "to": DEST[puck.grade]}
        else:
            puck.plan = {"act": "MEASURE", "to": None}
        await self.publish_line()               # 공정 표시: 검사 → 측정(측정할 퍽) 또는 분류(통과)
        await self.send_quiet("mega", "plan", {"no": puck.bid, **puck.plan}, battery_id=puck.bid)

    # ---------- Mega 알림 ----------
    def find(self, no) -> Puck | None:
        return next((p for p in self.belt if p.bid == no), None)

    async def on_env(self, msg):
        """환경 Uno 알림 (규약 v1.5 3-4). 지금은 ENV_ALARM 하나 — 라인은 멈추지 않고 경고만"""
        if warn := self.check_seq("env", msg.get("seq")):
            await self.event("WARN", warn)
        if msg.get("ev") == "ENV_ALARM":
            await self.env_alarm(msg.get("data") or {})

    async def env_alarm(self, data):
        metric = {"GAS": "가스", "TEMPERATURE": "온도", "HUMIDITY": "습도"}.get(data.get("metric"), data.get("metric") or "")
        await self.event("WARN", f"환경 경고: {data.get('sensor')} {metric} = {data.get('value')}".replace("  ", " "))

    async def on_mega(self, msg):
        ev, no, data = msg.get("ev"), msg.get("no"), msg.get("data") or {}
        if warn := self.check_seq("mega", msg.get("seq")):
            await self.event("WARN", warn)
        if ev == "ENV_ALARM":           # v1.4까지 (센서가 Mega에 있던 때). v1.5부터는 event/env → on_env
            await self.env_alarm(data)
            return
        if self.mode in ("idle", "estop"):
            return

        if ev == "WAIT_PLAN":
            # 계획 없이 측정 자리에 도착 = 줄에서 계획이 없는 첫 퍽
            puck = next((p for p in self.belt if p.plan is None), None)
            if puck is None:
                await self.event("ERROR", "퍽 줄에 없는 퍽이 측정 자리에 도착 (WAIT_PLAN)")
                await self.pause("알 수 없는 퍽 도착 — 벨트 확인 후 resume")
                return
            self.mark_at_station(puck)
            if puck.vision is not None:
                return            # YOLO 결과는 왔고 계획을 보내는 중 → 곧 도착
            puck.vision = dict(FAILED_VISION)
            await self.event("WARN", f"#{puck.bid} YOLO 결과 없이 측정 자리 도착 → 재분류")
            await self.send_plan(puck)
            return

        if ev == "AT_STATION":
            puck = self.find(no) if no is not None else next((p for p in self.belt if not p.at_station), None)
            if puck is not None:
                self.mark_at_station(puck)
            return

        puck = self.find(no)
        if puck is not None and ev in ("MEASURED", "DIVERTED", "AT_PICK", "SORTED"):
            self.mark_at_station(puck)
        if ev in ("MEASURED", "DIVERTED", "AT_PICK", "SORTED") and puck is None:
            await self.event("ERROR", f"{ev} 알림의 번호 #{no}가 퍽 줄에 없음")
            await self.pause("퍽 순서 불일치 — 벨트 확인 후 resume")
            return

        if ev == "MEASURED":
            earlier = [p.bid for p in self.belt if p.bid < puck.bid and p.plan is None]
            if puck.plan is None or puck.plan["act"] != "MEASURE" or earlier:
                await self.event("ERROR", f"#{puck.bid} 측정 알림이 계획과 맞지 않음 (계획 {puck.plan}, 앞 퍽 {earlier})")
                await self.pause("퍽 순서 불일치 — 벨트 확인 후 resume")
                return
            puck.measure = data
            puck.electrical = "measured" if data.get("polarity") else "failed"
            puck.grade, puck.reason = judge_measure(data)
            await self.publish_line()           # 공정 표시: 측정 → 분류
            await self.send_quiet("mega", "route", {"no": puck.bid, "to": DEST[puck.grade]}, battery_id=puck.bid)
        elif ev == "DIVERTED":
            await self.finish_puck(puck, "RESORT_BOX")
        elif ev == "SORTED":
            await self.finish_puck(puck, data.get("to"))
        elif ev == "AT_PICK":
            pass
        elif ev == "NO_RESPONSE":
            await self.event("WARN", f"Mega가 서버 응답({data.get('waiting')})을 10초 넘게 기다리는 중"
                             + (f" (#{no})" if no else ""))
            await self.pause("Mega 응답 대기 경고 — 원인 확인 후 resume")
        elif ev == "FAULT":
            err = data.get("error") or "?"
            await self.event("ERROR", f"Mega 이상: {err}" + (f" (#{no})" if no else ""))
            if puck is not None and err in ("ARM2_FAILED", "SERVO_FAILED"):
                if puck.grade is None:
                    puck.grade, puck.reason = "RESORT", None
                puck.reason = (puck.reason + ", " if puck.reason else "") + f"배출 실패({err})"
                await self.finish_puck(puck, None)
            await self.pause(f"장치 이상 {err} — 확인 후 resume")

    async def finish_puck(self, puck: Puck, dest_actual):
        """배출 완료(또는 실패) → server/results 발행, 줄에서 뺌"""
        if puck not in self.belt:
            return
        self.belt.remove(puck)
        if puck.grade is None:              # 판정 전에 끝난 경우 (있으면 안 되지만 대비)
            puck.grade, puck.reason = "RESORT", "판정 정보 없음"
        m = puck.measure if puck.electrical == "measured" else None
        normal = bool(m) and m.get("polarity") == "normal"
        result = {
            "run_id": self.run_id, "battery_id": puck.bid, "pallet_cell": puck.cell, "picked_at": puck.picked_at,
            "vision": puck.vision or dict(FAILED_VISION),
            "electrical_status": puck.electrical,
            "polarity": m.get("polarity") if m else None,
            "v_open": m.get("v_open") if m and m.get("polarity") != "reversed" else None,
            "v_load": m.get("v_load") if normal else None,
            "r_int": m.get("r_int") if normal else None,
            "r_load": m.get("r_load") if normal else None,
            "grade": puck.grade, "reason": puck.reason, "dest": dest_actual, "finished_at": now_str(),
            "rule_version": RULE_VERSION,
        }
        await self.publish("server/results", json.dumps(result, ensure_ascii=False))
        self.counts[puck.grade] += 1
        if dest_actual == "AGV":
            self.agv_loaded += 1
        await self.publish_line()
        if dest_actual == "AGV" and self.agv_loaded >= AGV_BATCH:
            asyncio.create_task(self.dispatch_agv("적재 개수 도달"))

    async def dispatch_agv(self, why):
        async with self.agv_lock:
            n = self.agv_loaded
            if n == 0:
                return
            if not USE_AGV:
                await self.event("INFO", f"AGV 출발 조건 ({why}, A {n}개) — USE_AGV=False라 명령은 보내지 않음", device="agv")
                self.agv_loaded = 0
                await self.publish_line()
                return
            await self.event("INFO", f"AGV 출발 ({why}, A {n}개)", device="agv")
            self.agv_state = "going"
            await self.publish_line()
            if await self.send_quiet("agv", "go", {"count": n}) is not None:
                self.agv_loaded = 0
                self.agv_state = "away"          # 목적지 도착·하역 (화면에 한 번 보이도록 발행)
                await self.publish_line()
                await self.event("INFO", f"AGV 목적지 도착, 하역 (A {n}개)", device="agv")
                self.agv_state = "returning"
                await self.publish_line()
                if await self.send_quiet("agv", "return") is not None:
                    await self.event("INFO", "AGV 복귀 완료", device="agv")
            self.agv_state = "home"
            await self.publish_line()

    # ---------- 감시 ----------
    async def watchdog(self):
        """퍽을 올린 뒤 PUCK_TIMEOUT_SEC 안에 배출 완료가 안 오면 ERROR + 일시정지"""
        last = time.monotonic()
        while True:
            await asyncio.sleep(1.0)
            now = time.monotonic()
            gap = now - last
            last = now
            if self.mode not in ("running", "draining"):
                for p in self.belt:          # 일시정지 동안은 배출 시간에 넣지 않음 (재개 직후 가짜 배출 지연 방지)
                    p.placed += gap
                continue
            for p in list(self.belt):
                if not p.timed_out and time.monotonic() - p.placed > PUCK_TIMEOUT_SEC:
                    p.timed_out = True
                    await self.event("ERROR", f"#{p.bid} 올린 지 {PUCK_TIMEOUT_SEC:g}초가 지나도 배출 완료 알림이 없음")
                    await self.pause(f"#{p.bid} 배출 지연 — 벨트 확인 후 resume")

    # ---------- 작업자 명령 ----------
    async def on_ui(self, cmd):
        a = cmd.get("action")
        if a == "start":
            if self.mode != "idle":
                await self.event("WARN", f"start 무시 (지금 {self.mode})")
                return
            if self.arm_stuck:
                await self.event("WARN", "start 거부: 현장 확인 후 [로봇팔 복구]를 완료하세요.")
                return
            down = [d for d in WATCH_DEVICES if self.devices.get(d) not in (None, "ok")]
            if down:
                # 관리자 패널이 "start 거부" 글자로 찾으므로 앞부분은 바꾸지 않는다
                what = ", ".join(f"{DEVICE_KO.get(d, d)} {STATE_KO.get(self.devices.get(d), self.devices.get(d))}"
                                 for d in down)
                await self.event("WARN", f"start 거부: 장치 상태 이상 — {what} (장치·서버 프로그램 확인 후 다시 시작)")
                return
            self.cycle = asyncio.create_task(self.run_cycle())
        elif a == "pause":
            if self.mode in ("running", "draining"):
                await self.pause("작업자 일시정지")
        elif a == "stop" and self.mode == "estop" and self.step == "resume_blocked":
            if self.estop_pressed:
                await self.event("WARN", "회차 취소 거부 — 물리 비상정지 버튼이 아직 눌려 있음")
                return
            await self.abort_resume("회차 종료")
        elif a in ("resume", "skip", "stop") and self.resume_ready and self.mode == "paused":
            if self.step == "reset":
                return
            if a == "resume":                        # 비상정지 해제 뒤 작업자가 재개를 누름 → 이어서
                await self.start_resumed()
            elif a == "stop":
                await self.abort_resume("회차 종료")
        elif a in ("resume", "skip") and self.arm_stuck:
            await self.event("WARN", "로봇팔 복구 필요 — 먼저 [회차 종료]를 선택하세요.")
        elif a in ("resume", "skip", "stop"):
            if self.operator and not self.operator.done():
                self.operator.set_result(a)
            elif a == "resume":
                await self.resume()
            elif a == "stop" and self.mode in ("running", "paused"):
                self.stop_requested = True
                if self.mode == "paused":
                    self.mode = "running"
                    self.resume_event.set()
                await self.event("INFO", "회차 종료 요청")
        elif a == "estop":
            who = cmd.get("by")                      # 로그인 아이디 (규약 v1.5.4, 로그인 전이면 없음)
            who = who.strip()[:32] if isinstance(who, str) and who.strip() else None
            await self.emergency_stop("WPF", None,
                                      f"비상정지 (작업자 화면{', ' + who if who else ''})")
        elif a == "reset":
            await self.reset_estop()

    async def emergency_stop(self, source, button_id, message):
        """비상정지: 회차 중단 → arm1·mega 정지 → STOP_CONFIRMED
        RESUME_ESTOP이면 벨트 위 퍽 기록과 다루던 퍽을 남겨 두고, reset 뒤 작업자가 재개하면 이어서 진행"""
        active = bool(self.cycle and not self.cycle.done()) and self.run_id is not None
        prev_mode = self.mode
        if self.cycle and not self.cycle.done():
            self.cycle.cancel()
        keep = RESUME_ESTOP and (self.resume_ready or (active and prev_mode in ("running", "paused", "draining")))
        self.resume_ready = False
        already = self.mode == "estop"
        self.mode = "estop"
        self.estop_source = self.estop_source or source
        self.estop_button = self.estop_button or button_id
        if self.resume_ctx and self.resume_ctx.get("cancel_pending"):
            await self.set_step("resume_blocked", "재개 취소 중 비상정지 — 현장 확인 후 [회차 종료]로 취소를 마치세요")
        elif not (already and self.step == "resume_blocked"):
            await self.set_step("estop", "비상정지 — 버튼 복귀 후 reset으로 해제")
        await self.event("ERROR", message)
        if already:
            return
        if self.arm_active or self.arm_holding:
            act, bid = self.arm_active or ("hold", self.arm_holding)
            ko = {"pick": "집는 중", "place": "놓는 중", "hold": "들고 대기 중"}[act]
            self.estop_note = (f"로봇팔 1이 #{bid} 퍽을 {ko}에 멈춤 — 재개하면 이어서 진행" if keep
                               else f"로봇팔 1이 #{bid} 퍽을 {ko}에 멈춤 — 손에 쥔 퍽을 빼 주세요")
            await self.event("WARN", self.estop_note)
        self.arm_active = self.arm_holding = None
        if keep:
            if self.resume_ctx is None:          # 두 번째 비상정지면 처음 저장한 상태를 그대로 둠
                self.resume_ctx = {"mode": prev_mode}
                self.resume_draining = prev_mode == "draining"
            if self.belt:
                await self.event("WARN", f"벨트 위 퍽 {[p.bid for p in self.belt]}의 기록을 남김 (재개하면 이어서 진행)")
        else:
            self.resume_ctx = None
            self.inflight = None
            if self.belt:
                await self.event("WARN", f"벨트 위에 있던 퍽 {[p.bid for p in self.belt]}은 결과 없이 정리됨 (작업자가 회수)")
                self.belt.clear()
        details = []
        for dev in ("arm1", "mega"):
            try:
                await self.send(dev, "estop", {"keep": True} if keep and dev == "mega" else None)
                details.append(f"{dev} 정지 확인")
            except CmdError as e:
                details.append(f"{dev} 정지 응답 없음 ({e.kind})")
                await self.event("ERROR", f"{dev} 정지 응답 없음 ({e.kind})")
        await self.publish("event/estop", estop_body(self.run_id, NAME, button_id, source, "STOP_CONFIRMED",
                                                     ", ".join(details)))

    async def start_resumed(self):
        """reset 뒤 작업자가 재개를 누름 → 저장한 회차 상태에서 이어서 진행"""
        self.resume_ready = False
        self.resume_ctx = None
        self.mode = "running"
        self.cycle = asyncio.create_task(self.run_cycle(resume=True))

    async def abort_resume(self, reason):
        """이어가기를 그만둠: 로봇팔 1·Mega의 저장 상태를 버리고 벨트 위 퍽은 결과 없이 정리"""
        if self.resume_ctx is not None:
            self.resume_ctx["cancel_pending"] = True
        self.resume_ready = False
        self.mode = "estop"
        await self.set_step("reset", "이어가기 취소 중")
        holding = False
        # Mega가 실패하면 집게 동작을 보내지 않아 같은 취소를 안전하게 다시 시도할 수 있다.
        for dev in ("mega", "arm1"):
            try:
                if self.estop_pressed or self.step != "reset":
                    return
                res = await self.send(dev, "reset", {"cancel": True})
                if dev == "arm1" and isinstance(res, dict) and res.get("holding"):
                    holding = True
            except CmdError as e:
                await self.event("ERROR", f"이어가기 취소 실패: {dev} ({e.kind}) — 장치 확인 후 다시")
                if self.step == "reset":
                    await self.set_step("resume_blocked",
                                        "이어가기 취소 실패 — 장치 확인 후 [회차 종료]를 다시 선택하세요")
                return
        if self.estop_pressed or self.step != "reset":
            return
        self.resume_ready = False
        self.resume_ctx = None
        self.resume_draining = False
        if self.belt:
            await self.event("WARN", f"벨트 위에 있던 퍽 {[p.bid for p in self.belt]}은 결과 없이 정리됨 (작업자가 회수)")
            self.belt.clear()
        self.inflight = None
        self.arm_stuck = holding
        self.mode = "idle"
        self.estop_source = self.estop_button = None
        self.estop_note = None
        await self.event("INFO", f"이어가기 취소 ({reason}) — 회차 종료")
        await self.set_step("idle", "로봇팔 1 집게 열기 대기 — 현장 확인 후 [로봇팔 복구]를 선택하세요." if holding
                            else "이어가기 취소 — 로봇팔·벨트의 퍽을 치우고 팔레트를 확인한 뒤 시작")

    async def reset_estop(self):
        if self.step in ("reset", "resume_blocked"):
            return
        if self.resume_ready and self.mode == "paused":      # 재개 대기 중 reset = 이어가기 취소
            await self.abort_resume("reset")
            return
        if self.mode != "estop":
            if self.mode == "idle" and self.arm_stuck:
                if self.estop_pressed:
                    await self.event("WARN", "로봇팔 복구 거부 — 물리 비상정지 버튼이 아직 눌려 있습니다.")
                    return
                await self.set_step("reset", "로봇팔 1 복구 중")
                if self.mode != "idle" or self.step != "reset" or self.estop_pressed:
                    return
                try:
                    res = await self.send("arm1", "reset", {"cancel": True})
                    if not isinstance(res, dict) or ("holding" in res and not isinstance(res["holding"], bool)):
                        raise CmdError("failed", "로봇팔 1 복구 응답 형식 오류")
                except CmdError as e:
                    await self.event("ERROR", f"로봇팔 1 복구 실패 ({e.kind}: {e.detail})")
                    if self.mode == "idle" and self.step == "reset":
                        await self.set_step("idle", "로봇팔 1 복구 실패 — 장비 상태를 확인하세요.")
                    return
                if self.mode == "idle" and self.step == "reset" and not self.estop_pressed:
                    self.arm_stuck = res.get("holding") is True
                    message = ("로봇팔 1 집게 열기 대기 — 실제 퍽 유무는 현장에서 확인해야 합니다. "
                               "집게 주변이 비었는지 확인한 뒤 [로봇팔 복구]를 한 번 더 선택하세요."
                               if self.arm_stuck else "로봇팔 1 복구 완료 — 현장 상태를 확인한 뒤 시작하세요.")
                    await self.set_step("idle", message)
            return
        if self.estop_pressed:
            await self.event("WARN", f"해제 거부: 비상정지 버튼이 아직 눌려 있음 {sorted(self.estop_pressed)}")
            return
        await self.set_step("reset", "비상정지 해제 중")
        ctx = self.resume_ctx if RESUME_ESTOP else None
        try:
            if ctx is not None and "arm_reset" in ctx:
                arm_res = ctx["arm_reset"]
            else:
                res = await self.send("arm1", "reset")
                arm_res = res if isinstance(res, dict) else {}
                if ctx is not None:
                    # v27은 placed를 한 번만 반환한다. Mega 실패 시 이 응답을 그대로 사용한다.
                    ctx["arm_reset"] = arm_res
        except CmdError as e:
            await self.set_step("estop", f"로봇팔 1 해제 실패 — 상태 확인 후 다시 reset ({e.detail})")
            return
        if self.estop_pressed or self.step != "reset":
            return
        resume_value = arm_res.get("resume")
        resume_shape_ok = (
            resume_value in ("none", "hold", "place")
            and isinstance(arm_res.get("holding"), bool)
            and isinstance(arm_res.get("placed"), bool)
            and not (arm_res.get("placed") and (arm_res.get("holding") or resume_value != "none"))
            and not (resume_value in ("hold", "place") and not arm_res.get("holding"))
        )
        if ctx is not None and "resume" in arm_res and not resume_shape_ok:
            ctx.pop("arm_reset", None)
            await self.event("ERROR", f"로봇팔 1 reset 응답이 v27 형식과 맞지 않음: {arm_res}")
            await self.set_step("estop", "이어가기 상태 확인 실패 — 자동 재개 금지, 로봇팔 상태를 수동 확인하세요")
            return
        if ctx is not None and resume_shape_ok and resume_value == "none" and arm_res["holding"]:
            await self.set_step("resume_blocked",
                                "로봇팔 1이 퍽을 쥐고 있으나 이어갈 경로가 없습니다. "
                                "현장에서 퍽과 집게 상태를 확인한 뒤 [회차 종료]로 취소하세요.")
            return
        try:
            await self.send("mega", "reset", {"keep": True} if ctx is not None and resume_shape_ok else None)
        except CmdError as e:
            await self.event("ERROR", f"비상정지 해제 실패: mega ({e.kind}: {e.detail})")
            if self.step != "reset":
                return
            if ctx is not None and resume_shape_ok and e.detail.startswith("mega reset: resume_unsafe_"):
                await self.set_step("resume_blocked",
                                    "Mega에 이어갈 수 없는 공정 상태가 남아 있습니다. "
                                    "퍽과 장비 상태를 현장에서 확인한 뒤 [회차 종료]로 취소하세요.")
            else:
                await self.set_step("estop", f"해제 실패 — Mega 상태 확인 후 다시 reset ({e.detail})")
            return
        if self.estop_pressed or self.step != "reset":
            return
        if ctx is not None and resume_shape_ok:                # 이어가기: reset만으로 움직이지 않고 작업자의 재개를 기다림
            self.resume_info = arm_res
            # watchdog가 estop/paused 동안 p.placed를 계속 미뤄 정지 시간을 제외한다.
            # 여기서 다시 보정하면 같은 정지 시간이 두 번 빠진다.
            await self.event("INFO", "비상정지 해제 — 재개 대기 (로봇팔 응답: "
                             f"resume={arm_res.get('resume')}, holding={arm_res.get('holding')})")
            await self.publish("event/estop", estop_body(self.run_id, NAME, self.estop_button, self.estop_source or "OTHER",
                                                         "RESET_CONFIRMED", "이어가기 대기"))
            if self.estop_pressed or self.step != "reset":
                return
            self.resume_ready = True
            self.estop_source = self.estop_button = None
            self.mode = "paused"
            self.resume_event.clear()
            note = "비상정지 해제 — 장비와 퍽을 확인하고 resume: 이어서 / stop 또는 reset: 취소"
            if self.estop_note:
                note = f"{self.estop_note}. {note}"
                self.estop_note = None
            await self.set_step("resume_ready", note)
            return
        if ctx is not None:                                    # 로봇팔 1이 이어가기를 모름(v26) → 기존 방식으로
            await self.event("WARN", "로봇팔 1이 이어가기를 지원하지 않음 → 기존 방식 (회차 종료, 벨트 위 퍽은 결과 없이 정리)")
            if self.belt:
                await self.event("WARN", f"벨트 위에 있던 퍽 {[p.bid for p in self.belt]}은 결과 없이 정리됨 (작업자가 회수)")
                self.belt.clear()
            self.inflight = None
        self.resume_ctx = None
        self.arm_stuck = arm_res.get("holding") is True
        await self.event("INFO", "비상정지 해제, 원점 복귀 완료 (회차 종료)")
        await self.publish("event/estop", estop_body(self.run_id, NAME, self.estop_button, self.estop_source or "OTHER",
                                                     "RESET_CONFIRMED", "원점 복귀 완료"))
        self.estop_source = self.estop_button = None
        self.mode = "idle"
        note = "비상정지 해제 — 로봇팔·벨트의 퍽을 치우고 팔레트를 확인한 뒤 시작"
        if self.arm_stuck:
            note = "로봇팔 1 집게 상태 확인 필요 — 현장 확인 후 [로봇팔 복구]를 선택하세요."
        if self.estop_note:
            note = f"{self.estop_note}. {note}"
            self.estop_note = None
        await self.set_step("idle", note)

    async def on_estop(self, ev):
        """event/estop: 실제 버튼 (Mega 중계가 발행)"""
        if ev.get("device") == NAME:          # 내가 보낸 확인 메시지
            return
        kind, button = ev.get("kind"), ev.get("button_id") or "?"
        if kind == "BUTTON_PRESSED":
            self.estop_pressed.add(button)
            await self.emergency_stop("PHYSICAL_BUTTON", button, f"비상정지 버튼 눌림 ({button})")
        elif kind == "BUTTON_RELEASED":
            self.estop_pressed.discard(button)
            await self.event("INFO", f"비상정지 버튼 복귀 ({button}) — reset으로 해제 가능")

    async def on_devices(self, snap):
        new = {d["name"]: d["status"] for d in snap.get("devices", [])}
        for d in WATCH_DEVICES:
            # 규약: 끊김(offline)일 때만 일시정지. 지연(warn)은 짧게 흔들리다 복구되는 경우가 많아 이벤트만 남김
            if self.mode in ("running", "draining") and self.devices.get(d) in ("ok", "warn") and new.get(d) == "offline":
                await self.pause(f"{d} 상태 이상({new.get(d)}) — 확인 후 resume")
        self.devices = new

    async def receive(self):
        async for m in self.client.messages:
            topic = m.topic.value
            try:
                data = json.loads(to_text(m.payload))
            except ValueError:
                continue
            if not isinstance(data, dict):
                continue
            if topic.startswith("res/"):
                q = self.waiters.get(data.get("cmd_id"))
                if q:
                    q.put_nowait(data)
            elif topic == "vision/result":
                asyncio.create_task(self.on_vision(data))
            elif topic == "event/mega":
                asyncio.create_task(self.on_mega(data))
            elif topic == "event/env":
                asyncio.create_task(self.on_env(data))
            elif topic == "ui/cmd":
                asyncio.create_task(self.on_ui(data))
            elif topic == "server/devices":
                await self.on_devices(data)
            elif topic == "event/estop":
                asyncio.create_task(self.on_estop(data))

    async def run_forever(self):
        print(f"[{now_str()}] 라인 컨트롤러 시작 (규약 v1.2, 판정 기준 {RULE_VERSION}, "
              f"벨트 위 최대 {MAX_ON_BELT}개, AGV {'사용' if USE_AGV else '미사용'})", flush=True)
        status_topic = f"status/{NAME}"
        while True:
            will = aiomqtt.Will(status_topic, payload="offline", qos=1, retain=True)
            try:
                async with aiomqtt.Client(BROKER_HOST, BROKER_PORT, identifier=NAME, keepalive=5, will=will) as c:
                    self.client = c
                    await c.publish(status_topic, "online", qos=1, retain=True)
                    for t in ("res/+", "ui/cmd", "server/devices", "event/estop", "vision/result", "event/mega", "event/env"):
                        await c.subscribe(t, qos=1)
                    self.mode, self.step = "idle", "idle"
                    await self.publish_rules()
                    await self.publish_line()
                    print(f"[{now_str()}] 브로커 연결됨 ({BROKER_HOST}:{BROKER_PORT}) — 관리자 프로그램 시작 버튼 또는 line_cmd.py start", flush=True)
                    try:
                        async with asyncio.TaskGroup() as tg:
                            tg.create_task(self.receive())
                            tg.create_task(heartbeat_loop(c, NAME))
                            tg.create_task(self.watchdog())
                    finally:
                        if self.cycle and not self.cycle.done():
                            self.cycle.cancel()
                        with contextlib.suppress(Exception):
                            await asyncio.wait_for(c.publish(status_topic, "offline", qos=1, retain=True), 1.0)
            except* aiomqtt.MqttError as eg:
                print(f"[{now_str()}] 브로커 연결 실패/끊김: {eg.exceptions[0]} → 3초 뒤 재시도", flush=True)
            self.client = None
            self.mode = "idle"
            self.belt.clear()
            await asyncio.sleep(3)


if __name__ == "__main__":
    import sys
    if "--agv" in sys.argv[1:]:          # run_all.py가 가짜 AGV를 켤 때 붙임
        USE_AGV = True
    if "--estop-resume" in sys.argv[1:]:  # 비상정지 뒤 이어서 진행 (로봇팔 1 v27, Mega 중계 keep 필요)
        RESUME_ESTOP = True
    run_main(lambda: LineController().run_forever())
