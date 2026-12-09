"""
로컬 LLM 라인 에이전트 (llm_agent.py — 개발 중 이름 llm_line_cmd_v8.py)
==========================================================================
v9: 질문(오늘 주문 몇 건·등급 현황·최근 이벤트/불량 분석·장치·환경)에 답함 — 읽기 전용
  - 질문인지·무엇을 묻는지는 코드가 판단 (QA_TOPICS, QA_ASK). 장비 제어 문장은 지금처럼 계획으로
  - 숫자는 코드가 MQTT 상태(server/line·devices·events)와 DB(ui_reader, SELECT만, 고정 SQL)에서 계산해
    [근거]로 주고, 모델은 문장만 만듦. 답에 근거에 없는 숫자가 있으면 모델 문장을 버리고 근거로 답함
  - DB 접속: 환경 변수 AA_DB_READER(연결 문자열) → 없으면 관리자·주문 관리 settings.local.json의 MySqlConnection
    root 계정은 쓰지 않음, 세션도 READ ONLY. 고객 이름·연락처·주소는 읽지 않음
  - 답(kind answer) 뒤에 근거 줄을 붙임. llm/ask·llm/reply 형식은 그대로
v8: 관리자 프로그램(WPF) "AI 도우미" 탭과 MQTT로 대화하는 --serve 모드 추가 (콘솔 모드는 그대로)
  llm/ask      WPF → 에이전트 {req_id, text, by_id, by_name, can_operate, ts}
  llm/reply    에이전트 → WPF {req_id, kind, text, plan, steps, warnings, ts}
               kind: thinking(받음) / answer(실행할 것 없음·답만) / plan(실행 확인 필요) / estop(바로 비상정지)
                     / progress(단계 진행) / done(계획 완료) / failed(단계 실패) / cancelled(취소·시간 초과)
  llm/confirm  WPF → 에이전트 {req_id, ok, by_id, by_name, ts}   plan을 받은 뒤 CONFIRM_SEC 안에만 유효
  status/llm   online / offline (retained, 끊기면 브로커가 offline을 대신 보냄), hb/llm 1초마다
               → 중앙 서버 장치 목록에 'llm'으로 나타남 (관리자 프로그램 장치 상태 탭)
  - 실행 확인은 작업자 이상(can_operate)만, 비상정지는 누구나 (관리자 프로그램 비상정지 버튼과 같은 규칙)
  - 단계가 실패해 다시 세운 계획도 다시 확인을 받아야 실행 (kind plan을 같은 req_id로 다시 보냄)
v7: v6 시험(12/8, 13/19)에서 남은 실패 = 모델이 단계를 빠뜨리거나 반대 동작을 고름 → 코드가 보정 (Adjust)
  - 라인 명령도 말 근거 검사: '돌려·시작'이 없으면 start, '멈춰·잠깐'이 없으면 pause … 를 버림
    (운전 중 "라인 돌려" → pause 사례), AGV는 '보내·출고' / '돌아·복귀'로 방향을 구분 (반대로 가는 사례)
  - 상태를 따라가며 지금 할 수 없는 라인 명령은 빼고, 빠진 단계를 채움:
    시간을 말했는데 wait가 없으면 첫 동작 뒤에 넣음, 끝 상태가 대기인데 '돌려'가 있으면 start,
    일시정지인데 '계속·다시'가 있으면 resume
  - 확인 질문에 y 말고 ㅛ(한글 자판 y)·네·예도 받음
v6: exaone3.5:2.4b 시험(12/8, 3/19) 결과 반영 — 작은 모델이 말하지 않은 단계(wait·belt_on 등)를 덧붙이고,
    지금 상태에서 못 쓰는 명령을 고르는 문제
  - 비상정지는 LLM을 거치지 않음: 급한 말(위험·사고·다쳐·비상정지 해 등)이면 코드가 바로 estop
    LLM이 급한 말 없이 estop을 내면 버림 (운전 중 "라인 돌려" → estop 사례)
  - 상태로 갈 수 있는 명령만 enum에 넣음 (지금 상태 + 한 단계 뒤 상태)
  - 말과 맞지 않는 단계는 코드가 버림 (Grounding): 시간 말이 없으면 wait, '벨트 켜/꺼'가 없으면 belt_*,
    로봇팔·AGV 말이 없으면 arm_*·agv_*, 칸 번호를 말하지 않으면 arm_pick
  - 예시(few-shot)를 프롬프트에 넣음, 단계를 버리면 답 문장은 코드가 계획으로 다시 만듦
v5: 라인 명령에 더해 장치를 하나씩 움직이는 "점검 명령"을 추가
  - 벨트 켜기·끄기(cmd/mega belt), 로봇팔 1 칸 집기·대기 자세(cmd/arm1 pick·reset),
    AGV 출발·복귀·비상정지 해제(cmd/agv go·return·reset)
  - 점검 명령은 라인이 '대기(idle)'일 때만 허용 → 회차 중에는 라인 컨트롤러와 명령이 겹치지 않음
  - 장치 상태(server/devices: 연결, 로봇팔 퍽 들고 있음, AGV 위치)를 Context에 넣고 Validator가 단계마다 검사
  - 점검 명령은 res/<장치>의 accepted → done 을 기다려 성공을 확인 (Observe)
  - 비상정지: ui/cmd estop + AGV에도 직접 estop (라인 컨트롤러의 비상정지는 로봇팔 1·Mega만 멈춤)
  - 점검으로 퍽을 벨트에 올린 뒤 start를 하려면, 퍽을 치웠는지 한 번 더 확인 (컨트롤러가 모르는 퍽 → 회차가 멈춤)
v4: Context Builder → Plan(최대 4단계) → Validator → Executor(Observe) → Replan
System1(라인 컨트롤러·Mega·장치 프로그램·물리 비상정지 버튼)은 그대로. LLM은 계획만 만든다.

보통은 start_all.bat이 같이 켠다 (Ollama가 설치돼 있으면 --serve로, 없으면 건너뜀. 끄려면 --no-llm)

준비
  - Ollama 켜기, ollama pull exaone3.5:2.4b
  - pip install paho-mqtt
  - 서버: start_all.bat --no-db  (가짜 라인)  또는 실제 라인

쓰는 법
  python llm_agent.py --test     라인 없이 상태별 예시 시험 (✓/✗)
  python llm_agent.py            가짜·실제 라인에 연결해서 실행
  python llm_agent.py --serve    관리자 프로그램 AI 도우미 탭과 연결 (콘솔 입력 대신)
  python llm_agent.py --dry      상태는 받지만 명령은 보내지 않음
  python llm_agent.py --no-device  점검 명령을 끄고 v4처럼 라인 명령만
  python llm_agent.py --base-url http://127.0.0.1:11434/v1   (OpenAI 호환 방식, openai 패키지 필요)
"""

import argparse
import json
import os
import queue
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "exaone3.5:2.4b"
BROKER_HOST = "127.0.0.1"
BROKER_PORT = 1883
MAX_STEPS = 4
MAX_WAIT_SEC = 60
ACCEPT_TIMEOUT_SEC = 2.0
CONFIRM_SEC = 60                         # --serve: 계획을 보낸 뒤 이 시간 안에 실행 확인이 와야 함
PALLET_ROWS, PALLET_COLS = 2, 3          # 칸 번호 1~6 = 왼쪽 위부터 행 우선 (1→[0,0], 4→[1,0])

# ───────────────────────── Unit Action
LINE_ACTIONS = {
    "start":  "회차 시작",
    "pause":  "지금 건전지를 끝낸 뒤 일시정지",
    "resume": "일시정지를 풀고 다시 진행",
    "skip":   "실패로 멈췄을 때 그 건전지를 건너뛰고 계속",
    "stop":   "회차 종료 (지금 건전지를 끝낸 뒤)",
    "estop":  "비상정지 (라인과 AGV 모두 즉시 정지)",
    "reset":  "라인 비상정지 해제",
    "wait":   "정해진 초만큼 기다림 (seconds 1~60)",
}
DEVICE_ACTIONS = {
    "belt_on":    "컨베이어 벨트 켜기",
    "belt_off":   "컨베이어 벨트 끄기",
    "arm_pick":   "로봇팔 1이 팔레트 slot(1~6)번 칸 퍽을 집어 벨트에 올림",
    "arm_home":   "로봇팔 1 대기 자세로 복귀",
    "agv_go":     "AGV가 분류 위치에서 출고 위치로 출발",
    "agv_return": "AGV가 분류 위치로 복귀",
    "agv_reset":  "AGV 비상정지 해제",
}
# action → (장치, 장치 명령, 제한 시간). params는 make_params()
DEVICE_CMD = {
    "belt_on":    ("mega", "belt", 5),
    "belt_off":   ("mega", "belt", 5),
    "arm_pick":   ("arm1", "pick", 60),
    "arm_home":   ("arm1", "reset", 40),
    "agv_go":     ("agv", "go", 120),
    "agv_return": ("agv", "return", 120),
    "agv_reset":  ("agv", "reset", 10),
}
DEVICE_KO = {"arm1": "로봇팔 1", "mega": "Mega(벨트)", "agv": "AGV"}

# 상태별로 가능한 라인 명령 (line_controller.on_ui 기준). wait_operator = 실패로 작업자 선택을 기다리는 일시정지
ALLOWED = {
    "idle":          {"start", "estop", "wait"} | set(DEVICE_ACTIONS),
    "running":       {"pause", "stop", "estop", "wait"},
    "draining":      {"pause", "estop", "wait"},
    "paused":        {"resume", "stop", "estop", "wait"},
    "wait_operator": {"resume", "skip", "stop", "estop", "wait"},
    "stopping":      {"estop", "wait"},
    "estop":         {"reset", "agv_reset", "wait"},
}
NEXT = {"start": "running", "pause": "paused", "resume": "running", "skip": "running",
        "stop": "stopping", "estop": "estop", "reset": "idle"}
EXPECT = {"start": ({"running", "draining"}, 15), "pause": ({"paused"}, 40), "resume": ({"running", "draining"}, 10),
          "skip": ({"running", "draining", "idle"}, 15), "estop": ({"estop"}, 10), "reset": ({"idle"}, 20),
          "stop": (None, 5)}
MODE_KO = {"idle": "대기", "running": "운전", "draining": "벨트 비우는 중", "paused": "일시정지",
           "wait_operator": "실패로 멈춤(작업자 선택 대기)", "stopping": "종료 요청됨", "estop": "비상정지"}
AGV_KO = {"home": "분류 위치", "away": "출고 위치", "going": "출발 중", "returning": "복귀 중",
          "stopped": "정지(위치 확인 필요)", "estop": "비상정지", "unknown": "모름"}


def all_actions(device_on):
    return {**LINE_ACTIONS, **(DEVICE_ACTIONS if device_on else {})}


def make_schema(device_on, enum=None):
    return {
        "type": "object",
        "properties": {
            "intent": {"type": "string"},
            "steps": {"type": "array", "maxItems": MAX_STEPS, "items": {
                "type": "object",
                "properties": {"action": {"type": "string", "enum": enum or list(all_actions(device_on))},
                               "seconds": {"type": "integer"},
                               "slot": {"type": "integer"}},
                "required": ["action"]}},
            "reply": {"type": "string"},
        },
        "required": ["intent", "steps", "reply"],
    }


def make_system(device_on):
    acts = all_actions(device_on)
    text = (
        "너는 건전지 검사 라인의 계획 담당(System2)이다. 작업자의 말과 현재 라인·장치 상태를 보고, "
        "아래 명령만 써서 실행 순서(steps)를 만든다. 라인을 직접 움직이지 않고 계획만 만든다.\n"
        + "\n".join(f"- {k}: {v}" for k, v in acts.items()) +
        "\n상태별로 가능한 라인 명령: 대기→start, 운전→pause·stop, 일시정지→resume·stop, "
        "실패로 멈춤→resume·skip·stop, 비상정지→reset. estop은 언제나 가능.\n"
        "규칙:\n"
        "1. 위험·사고·비상·당장·다쳐 같은 급한 말이면 steps는 [estop] 하나.\n"
        "2. 급한 말 없이 '멈춰·잠깐'은 pause, '그만·끝내'는 stop.\n"
        "3. 지금 상태에서 할 수 없는 명령은 넣지 말고, 필요한 앞 단계를 먼저 넣는다 "
        "(예: 비상정지 상태에서 '다시 돌려' → reset, start).\n"
        "4. 이미 그 상태면 steps는 비우고 reply로 알려 준다 (예: 이미 운전 중인데 '라인 돌려').\n"
        "5. '10초 뒤' 같은 시간은 wait(seconds)로 넣는다.\n"
        "6. 질문(몇 개야, 지금 어때)이나 관계없는 말이면 steps는 비우고, 상태를 보고 reply로 짧게 답한다.\n"
    )
    if device_on:
        text += (
            "7. belt_·arm_·agv_ 로 시작하는 장치 명령은 라인이 '대기'일 때만 쓴다. "
            "운전 중에 장치를 움직이라고 하면 steps는 비우고 '라인을 먼저 멈춰야 한다'고 답한다.\n"
            "8. arm_pick에는 slot(1~6)을 꼭 넣는다. 칸 번호를 말하지 않았으면 steps는 비우고 몇 번 칸인지 묻는다.\n"
            "9. AGV가 이미 분류 위치면 agv_return, 이미 출고 위치면 agv_go는 넣지 않는다.\n"
        )
    text += (
        "10. 작업자가 말한 일만 넣는다. 말하지 않은 wait·belt_on·arm_home 등을 덧붙이지 않는다.\n"
        "예시 (상태 → 말 → steps):\n"
        "대기 → 라인 돌려 → [start]\n"
        "운전 → 라인 돌려 → [] (이미 운전 중)\n"
        "운전 → 잠깐 멈춰 → [pause]\n"
        "일시정지 → 계속해 → [resume]\n"
        "운전 → 잠깐 멈췄다가 10초 뒤에 다시 진행해 → [pause, wait 10, resume]\n"
        "비상정지 → 비상정지 풀고 다시 돌려 → [reset, start]\n"
        "실패로 멈춤 → 이번 건 건너뛰고 계속해 → [skip]\n"
        "운전 → A 몇 개야? → [] (reply로 답)\n"
    )
    if device_on:
        text += (
            "대기 → 벨트 켜 → [belt_on]\n"
            "대기 → 벨트 켜고 5초 뒤에 꺼 → [belt_on, wait 5, belt_off]\n"
            "대기 → 로봇팔로 2번 칸 집어서 올려 → [arm_pick slot 2]\n"
            "대기 → AGV 출고 위치로 보내 → [agv_go]\n"
            "비상정지 → AGV 비상정지 풀어 → [agv_reset]\n"
        )
    return text + "reply는 아직 실행 전이므로 '~하겠습니다'로 끝나는 한국어 한 문장."


YES = {"y", "yes", "ㅛ", "네", "예", "응", "ㅇ", "ㅇㅇ"}


def ask_yes(question):
    return input(question).strip().lower() in YES


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def slot_to_cell(slot):
    return [(slot - 1) // PALLET_COLS, (slot - 1) % PALLET_COLS]


def make_params(step, line_state):
    a = step["action"]
    if a == "belt_on":
        return {"run": True}
    if a == "belt_off":
        return {"run": False}
    if a == "arm_pick":
        return {"cell": slot_to_cell(step["slot"]), "hold": False}
    if a == "agv_go":
        return {"count": int(((line_state or {}).get("agv") or {}).get("loaded") or 0)}
    return {}


# ───────────────────────── LLM Client (Ollama 기본, OpenAI 호환은 선택)
class LLMClient:
    def __init__(self, model, schema, base_url=None, api_key="ollama"):
        self.model, self.schema, self.base_url, self.api_key = model, schema, base_url, api_key
        self.oa = None
        if base_url:
            from openai import OpenAI          # pip install openai
            self.oa = OpenAI(base_url=base_url, api_key=api_key)

    def check(self):
        if self.oa:
            return
        try:
            with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=5) as r:
                names = [m["name"] for m in json.loads(r.read().decode("utf-8")).get("models", [])]
        except (urllib.error.URLError, OSError):
            sys.exit(f"Ollama에 연결 안 됨 ({OLLAMA_URL}) → Ollama 앱이 켜져 있는지 확인")
        if self.model not in names and f"{self.model}:latest" not in names:
            sys.exit(f"모델 {self.model} 없음 → ollama pull {self.model}  (있는 모델: {names or '없음'})")

    def plan(self, messages, schema=None):
        schema = schema or self.schema
        t0 = time.monotonic()
        try:
            if self.oa:
                r = self.oa.chat.completions.create(
                    model=self.model, messages=messages, temperature=0,
                    response_format={"type": "json_schema", "json_schema": {"name": "plan", "schema": schema}})
                text = r.choices[0].message.content
            else:
                body = {"model": self.model, "stream": False, "format": schema, "keep_alive": "30m",
                        "options": {"temperature": 0, "num_predict": 250}, "messages": messages}
                req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=json.dumps(body).encode("utf-8"),
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=180) as r:
                    text = json.loads(r.read().decode("utf-8"))["message"]["content"]
            plan = json.loads(text)
        except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
            plan = {"intent": "error", "steps": [], "reply": f"LLM 응답 오류: {e}"}
        if not isinstance(plan, dict):
            plan = {"intent": "error", "steps": [], "reply": "LLM 응답 형식 오류"}
        return plan, (time.monotonic() - t0) * 1000


# ───────────────────────── Context Builder
def line_mode(line):
    """server/line → 검사에 쓰는 상태 이름"""
    if not line:
        return "idle"
    m = line.get("mode", "idle")
    if m == "paused" and line.get("step") == "wait_operator":
        return "wait_operator"
    return m if m in ALLOWED else "idle"


def device_view(devices):
    """server/devices → {장치: {"ok", "holding", "stopped", "agv"}}. 스냅샷이 없으면 모두 ok=False"""
    view = {}
    for d in (devices or {}).get("devices", []):
        info = d.get("info") or {}
        ok = d.get("status") == "ok"
        if d.get("name") == "agv" and info.get("link") == "offline":
            ok = False
        view[d.get("name")] = {
            "ok": ok,
            "holding": bool(info.get("holding")),
            "stopped": info.get("arm") == "stopped",
            "agv": info.get("agv_state") or info.get("agv") or "unknown",
        }
    return view


def build_context(line, events, devices=None, device_on=False):
    mode = line_mode(line)
    parts = [f"현재 라인 상태: {MODE_KO.get(mode, mode)} ({mode})"]
    if line:
        c = line.get("counts") or {}
        if c:
            parts.append("이번 회차 등급 수: " + ", ".join(f"{k} {v}" for k, v in c.items()))
        if line.get("on_belt"):
            parts.append(f"벨트 위 퍽: {line['on_belt']}")
        if line.get("message"):
            parts.append(f"라인 메시지: {line['message']}")
        agv = line.get("agv") or {}
        if agv.get("enabled"):
            parts.append(f"AGV 적재 {agv.get('loaded', 0)}/{agv.get('batch', '?')}")
    if device_on:
        view = device_view(devices)
        for name in ("arm1", "mega", "agv"):
            v = view.get(name)
            if v is None:
                parts.append(f"{DEVICE_KO[name]}: 상태 모름")
                continue
            extra = ""
            if name == "arm1":
                extra = ", 퍽 들고 있음" if v["holding"] else (", 정지 상태" if v["stopped"] else "")
            elif name == "agv":
                extra = f", 위치 {AGV_KO.get(v['agv'], v['agv'])}"
            parts.append(f"{DEVICE_KO[name]}: {'연결됨' if v['ok'] else '끊김'}{extra}")
    if events:
        parts.append("최근 이벤트: " + " / ".join(f"{e.get('level')} {e.get('message')}" for e in list(events)[-5:]))
    return "\n".join(parts)


# ───────────────────────── Grounding (말과 맞지 않는 단계 버리기, 비상정지 판단)
URGENT = re.compile(r"위험|사고|다쳐|다칠|다친|긴급|큰일|불났|불이|연기|살려|당장\s*멈|비상\s*정지\s*(해(?!제)|시켜|눌러|걸어|!)|^\s*(비상|스톱|stop)\s*!*\s*$", re.I)
TIME = re.compile(r"\d+\s*(초|분)")
SLOT = re.compile(r"([1-9])\s*(번|칸|번째|슬롯)")
WORDS = {
    "belt_on":  (r"벨트|컨베이어", r"켜|돌려|돌리|가동|작동|움직|구동|틀어"),
    "belt_off": (r"벨트|컨베이어", r"꺼|끄|멈|정지|세워|중지"),
    "arm_pick": (r"로봇\s*팔|팔|집", None),
    "arm_home": (r"로봇\s*팔|팔", None),
    "agv_go": (r"agv|에이지브이|운반|대차", r"출고|보내|출발|나가|가(라|줘|게|자)"),
    "agv_return": (r"agv|에이지브이|운반|대차", r"돌아|복귀|와|오게|데려"),
    "agv_reset": (r"agv|에이지브이|운반|대차", None),
}


DEVICE_NOUN = r"벨트|컨베이어|로봇\s*팔|agv|에이지브이|운반|대차"
LINE_WORDS = {
    "start":  r"돌려|돌리|시작|가동|진행|켜",
    "pause":  r"멈|잠깐|일시|세워",
    "resume": r"계속|재개|다시|진행|이어",
    "stop":   r"끝|그만|종료|마치",
    "skip":   r"건너|스킵|넘어|넘기|패스",
    "reset":  r"풀|해제|리셋|복구",
}


def is_urgent(text):
    return bool(URGENT.search(text))


def reachable_actions(mode, device_on):
    """지금 상태 + 한 단계 명령 뒤 상태에서 쓸 수 있는 명령 → enum (작은 모델이 못 쓰는 명령을 덜 고르게)"""
    acts = all_actions(device_on)
    first = set(ALLOWED.get(mode, set())) - {"estop"}      # 비상정지는 코드가 판단 (is_urgent)
    out = set(first)
    for a in first:
        out |= ALLOWED.get(NEXT.get(a, mode), set())
    out.discard("estop")
    return [a for a in acts if a in out]


def ground(request, steps):
    """→ (남길 단계, 버린 이유 목록). 작업자 말에 근거가 없는 단계를 버림"""
    text = request.lower()
    slot_said = SLOT.search(request)
    kept, dropped = [], []
    for s in steps:
        if not isinstance(s, dict):
            continue
        a = s.get("action")
        why = None
        if a == "wait" and not TIME.search(request):
            why = "시간을 말하지 않음"
        elif a == "estop" and not is_urgent(request):
            why = "급한 말이 없음"
        elif a == "reset" and re.search(WORDS["agv_reset"][0], text) and not re.search(r"라인|전체|모두|다\s", text):
            dropped.append("reset→agv_reset(AGV만 말함)")
            kept.append({"action": "agv_reset"})
            continue
        elif a in LINE_WORDS and not re.search(LINE_WORDS[a], text):
            why = "그 동작을 말하지 않음"
        elif a in WORDS:
            noun, verb = WORDS[a]
            if not re.search(noun, text) or (verb and not re.search(verb, text)):
                why = "그 장치를 말하지 않음"
            elif a == "arm_pick":
                if not slot_said:
                    why = "칸 번호를 말하지 않음"
                else:
                    s = {**s, "slot": int(slot_said.group(1))}
        if why:
            dropped.append(f"{a}({why})")
        else:
            kept.append(s)
    return kept, dropped


def adjust(request, steps, mode):
    """→ (보정한 단계, 보정 내용). 상태를 따라가며 못 하는 라인 명령은 빼고, 빠진 wait·start·resume을 채움"""
    text = request.lower()
    notes, out, m = [], [], mode
    for s in steps:
        a = s["action"]
        if a in NEXT and a not in ALLOWED.get(m, set()):
            notes.append(f"'{MODE_KO.get(m, m)}' 상태라 {a} 뺌")
            continue
        out.append(s)
        m = NEXT.get(a, m)
    if not re.search(DEVICE_NOUN, text) and not any(s["action"] in DEVICE_CMD for s in out):
        if m == "idle" and re.search(LINE_WORDS["start"], text):
            out.append({"action": "start"})
            notes.append("'돌려·시작'을 말해 start 넣음")
        elif m == "paused" and re.search(LINE_WORDS["resume"], text):
            out.append({"action": "resume"})
            notes.append("'계속·다시'를 말해 resume 넣음")
    t = TIME.search(request)
    acts = [s for s in out if s["action"] != "wait"]
    if t and len(acts) >= 2 and not any(s["action"] == "wait" for s in out):
        sec = int(re.match(r"\d+", t.group(0)).group(0)) * (60 if t.group(1) == "분" else 1)
        out.insert(out.index(acts[0]) + 1, {"action": "wait", "seconds": sec})
        notes.append(f"말한 시간 {sec}초를 wait로 넣음")
    if out and all(s["action"] == "wait" for s in out):
        # 운전 중 "벨트 끄고 5초 뒤 켜" → 장치 명령은 enum에서 빠지고 wait만 남던 사례 (12/8 실제 시험)
        notes.append(f"라인이 '{MODE_KO.get(mode, mode)}' 상태라 장치를 직접 움직일 수 없습니다. 먼저 라인을 멈추거나 끝내 주세요."
                     if re.search(DEVICE_NOUN, text) and mode != "idle" else "실행할 단계가 없습니다 (기다리기만 남음).")
        out = []
    return out[:MAX_STEPS], notes


# ───────────────────────── Validator (형식 → 허용 명령 → 라인·장치 상태를 따라가며 검사)
def check_device(a, step, sim):
    """장치 명령을 지금 상태로 할 수 있는지 → 문제 문장 (괜찮으면 None). sim은 단계마다 갱신"""
    dev = DEVICE_CMD[a][0]
    v = sim.get(dev)
    if v is None or not v["ok"]:
        return f"{DEVICE_KO[dev]} 연결이 안 되어 있어 {a} 불가"
    if a == "arm_pick":
        slot = step.get("slot")
        if not isinstance(slot, int) or not 1 <= slot <= PALLET_ROWS * PALLET_COLS:
            return f"arm_pick 칸 번호가 1~{PALLET_ROWS * PALLET_COLS}이 아님 ({slot})"
        if v["holding"]:
            return "로봇팔 1이 퍽을 들고 있어 arm_pick 불가 (arm_home 먼저)"
        if v["stopped"]:
            return "로봇팔 1이 정지 상태라 arm_pick 불가 (arm_home 먼저)"
    if a == "agv_go" and v["agv"] != "home":
        return f"AGV가 분류 위치가 아니라 agv_go 불가 (지금 {AGV_KO.get(v['agv'], v['agv'])})"
    if a == "agv_return" and v["agv"] != "away":
        return f"AGV가 출고 위치가 아니라 agv_return 불가 (지금 {AGV_KO.get(v['agv'], v['agv'])})"
    return None


def apply_device(a, sim):
    dev = DEVICE_CMD[a][0]
    v = dict(sim[dev])
    if a == "arm_home":
        v["holding"] = v["stopped"] = False
    elif a == "agv_go":
        v["agv"] = "away"
    elif a == "agv_return":
        v["agv"] = "home"
    elif a == "agv_reset":
        v["agv"] = "stopped"
    sim[dev] = v


def validate(plan, mode, devices=None, device_on=False):
    """→ (실행할 단계 목록, 문제 목록). 문제가 하나라도 있으면 실행하지 않음"""
    acts = all_actions(device_on)
    problems = []
    steps = plan.get("steps")
    if not isinstance(steps, list):
        return [], ["형식: steps가 목록이 아님"]
    if len(steps) > MAX_STEPS:
        problems.append(f"형식: 단계가 {MAX_STEPS}개보다 많음")
    ok_steps = []
    m = mode
    sim = device_view(devices)
    for i, s in enumerate(steps[:MAX_STEPS], 1):
        a = s.get("action") if isinstance(s, dict) else None
        if a not in acts:
            problems.append(f"{i}단계: 허용되지 않은 명령 {a!r}")
            break
        step = {"action": a}
        if a == "wait":
            try:
                sec = int(s.get("seconds", 0))
            except (TypeError, ValueError):
                sec = 0
            if not 1 <= sec <= MAX_WAIT_SEC:
                problems.append(f"{i}단계: wait 초가 1~{MAX_WAIT_SEC}이 아님 ({s.get('seconds')})")
                break
            step["seconds"] = sec
        elif a not in ALLOWED.get(m, set()):
            problems.append(f"{i}단계: '{MODE_KO.get(m, m)}' 상태에서는 {a} 불가")
            break
        elif a in DEVICE_CMD:
            if a == "arm_pick":
                step["slot"] = s.get("slot")
            if why := check_device(a, step, sim):
                problems.append(f"{i}단계: {why}")
                break
            apply_device(a, sim)
        else:
            m = NEXT.get(a, m)
        ok_steps.append(step)
    return ok_steps, problems


def step_text(s):
    if s["action"] == "wait":
        return f"wait {s['seconds']}초"
    if s["action"] == "arm_pick":
        return f"arm_pick {s.get('slot')}번 칸"
    return s["action"]


def plan_text(steps):
    return " → ".join(step_text(s) for s in steps) or "(없음)"


# ───────────────────────── MQTT (System1과 연결)
class Line:
    def __init__(self, dry, host=BROKER_HOST, port=BROKER_PORT, extra_topics=(), on_extra=None, status_name=None):
        import paho.mqtt.client as mqtt
        self.dry = dry
        self.state = None
        self.devices = None
        self.belt_dirty = False          # 점검 명령으로 올린 퍽이 벨트에 남아 있을 수 있음
        self.events = deque(maxlen=20)
        self.results: dict[str, deque] = {}
        self.cond = threading.Condition()
        cid = f"llm-agent-{int(time.time())}"
        try:
            self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cid)
        except AttributeError:                       # paho 1.x
            self.c = mqtt.Client(client_id=cid)
        self.extra_topics, self.on_extra = tuple(extra_topics), on_extra
        self.status_topic = f"status/{status_name}" if status_name else None
        if self.status_topic:
            self.c.will_set(self.status_topic, "offline", qos=1, retain=True)

        def on_connect(c, u, f, rc, p=None):
            c.subscribe([("server/line", 1), ("server/events", 1), ("server/devices", 1), ("res/+", 1)]
                        + [(t, 1) for t in self.extra_topics])
            if self.status_topic:
                c.publish(self.status_topic, "online", qos=1, retain=True)

        self.c.on_connect = on_connect
        self.c.on_message = self.on_message
        self.c.connect(host, port, 30)
        self.c.loop_start()
        if self.status_topic:
            # 중앙 서버는 status/<이름>을 보낸 장치를 목록에 넣고 하트비트가 없으면 '끊김' 알람을 띄움 → 하트비트도 보냄
            threading.Thread(target=self._heartbeat, args=(status_name,), daemon=True).start()

    def _heartbeat(self, name):
        seq = 0
        while True:
            seq += 1
            self.c.publish(f"hb/{name}", json.dumps({"device": name, "seq": seq, "ts": time.time(), "state": "run"}), qos=0)
            time.sleep(1.0)

    def on_message(self, c, u, msg):
        try:
            data = json.loads(msg.payload.decode("utf-8"))
        except ValueError:
            return
        if not isinstance(data, dict):
            return
        if msg.topic in self.extra_topics:
            if self.on_extra:
                self.on_extra(msg.topic, data)
            return
        with self.cond:
            if msg.topic == "server/line":
                self.state = data
            elif msg.topic == "server/devices":
                self.devices = data
            elif msg.topic.startswith("res/"):
                q = self.results.get(data.get("cmd_id"))
                if q is not None:
                    q.append(data)
            else:
                self.events.append(data)
            self.cond.notify_all()

    def mode(self):
        with self.cond:
            return line_mode(self.state)

    def publish(self, topic, body):
        self.c.publish(topic, json.dumps(body, ensure_ascii=False), qos=1)

    def close(self):
        if self.status_topic:
            self.c.publish(self.status_topic, "offline", qos=1, retain=True).wait_for_publish(1.0)
        self.c.loop_stop()
        self.c.disconnect()

    def snapshot(self):
        with self.cond:
            return self.state, list(self.events), self.devices

    def send(self, action):
        if self.dry:
            log(f"  (--dry) 보내지 않음: {action}")
            return
        body = {"action": action, "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "by": "llm"}
        self.c.publish("ui/cmd", json.dumps(body), qos=1)

    def send_device(self, device, action, params):
        """cmd/<장치> 발행 → cmd_id. 응답은 wait_result로"""
        cmd_id = uuid.uuid4().hex
        with self.cond:
            self.results[cmd_id] = deque()
        body = {"cmd_id": cmd_id, "run_id": None, "battery_id": None, "action": action,
                "params": params, "ts": datetime.now().isoformat(sep=" ", timespec="milliseconds")}
        if self.dry:
            log(f"  (--dry) 보내지 않음: cmd/{device} {action} {params}")
        else:
            self.c.publish(f"cmd/{device}", json.dumps(body, ensure_ascii=False), qos=1)
        return cmd_id

    def wait_result(self, cmd_id, timeout, cancel):
        """accepted(2초) → done/failed/rejected(timeout) → (성공, 이유)"""
        try:
            got = self._next_res(cmd_id, ACCEPT_TIMEOUT_SEC, cancel)
            if got is None:
                return False, "취소됨" if cancel.is_set() else "응답 없음 (장치 프로그램 확인)"
            if got.get("status") == "accepted":
                got = self._next_res(cmd_id, timeout, cancel)
                if got is None:
                    return False, "취소됨" if cancel.is_set() else f"{timeout}초 안에 완료 응답 없음"
            if got.get("status") == "done":
                return True, None
            return False, f"{got.get('status')} ({got.get('error')})"
        finally:
            with self.cond:
                self.results.pop(cmd_id, None)

    def _next_res(self, cmd_id, timeout, cancel):
        end = time.monotonic() + timeout
        with self.cond:
            while time.monotonic() < end and not cancel.is_set():
                q = self.results.get(cmd_id)
                if q:
                    return q.popleft()
                self.cond.wait(0.2)
        return None

    def wait_mode(self, modes, timeout, cancel):
        end = time.monotonic() + timeout
        with self.cond:
            while time.monotonic() < end and not cancel.is_set():
                if line_mode(self.state) in modes:
                    return True
                self.cond.wait(0.2)
        return False

    def wait_stop(self, since_n, timeout, cancel):
        end = time.monotonic() + timeout
        with self.cond:
            while time.monotonic() < end and not cancel.is_set():
                if line_mode(self.state) in ("draining", "idle") or \
                        any("종료 요청" in (e.get("message") or "") for e in list(self.events)[since_n:]):
                    return True
                self.cond.wait(0.2)
        return False

    def wait_event(self, text, since_n, timeout, cancel):
        end = time.monotonic() + timeout
        with self.cond:
            while time.monotonic() < end and not cancel.is_set():
                if any(text in (e.get("message") or "") for e in list(self.events)[since_n:]):
                    return True
                self.cond.wait(0.2)
        return False


# ───────────────────────── Executor (별도 스레드에서 한 단계씩)
class Executor(threading.Thread):
    def __init__(self, line, on_fail):
        super().__init__(daemon=True)
        self.line, self.on_fail = line, on_fail
        self.jobs = queue.Queue()
        self.cancel = threading.Event()
        self.busy = False

    def submit(self, steps, request, report=None):
        """report(kind, 글) — kind: progress / done / failed / cancelled. 없으면 화면에 log"""
        self.cancel.clear()
        self.jobs.put((steps, request, report or (lambda kind, text: log(f"  {text}"))))

    def stop_current(self):
        self.cancel.set()

    def run_step(self, s):
        """→ (성공, 이유)"""
        a = s["action"]
        if a in DEVICE_CMD:
            if self.line.mode() != "idle":
                return False, f"라인이 '{MODE_KO.get(self.line.mode())}' 상태가 되어 장치 명령을 보내지 않음"
            device, cmd, timeout = DEVICE_CMD[a]
            state = self.line.snapshot()[0]
            cmd_id = self.line.send_device(device, cmd, make_params(s, state))
            if self.line.dry:
                return True, None
            ok, why = self.line.wait_result(cmd_id, timeout, self.cancel)
            if ok and a == "arm_pick":
                self.line.belt_dirty = True
            return ok, why
        n_events = len(self.line.snapshot()[1])
        if a == "estop":
            self.line.send("estop")
            self.line.send_device("agv", "estop", {})      # 응답은 기다리지 않음 (라인 정지 확인이 우선)
        else:
            self.line.send(a)
        if self.line.dry:
            return True, None
        modes, sec = EXPECT[a]
        if a == "stop":
            # 팔레트가 비어 라인이 스스로 마무리(draining)·대기로 가는 중이면 컨트롤러는 stop을 무시함 → 이미 끝나는 중이니 성공
            ok = self.line.wait_stop(n_events, sec, self.cancel)
        else:
            ok = self.line.wait_mode(modes, sec, self.cancel)
        return ok, None if ok else f"{sec}초 안에 기대한 상태가 안 됨 (지금 '{self.line.mode()}')"

    def run(self):
        while True:
            steps, request, report = self.jobs.get()
            self.busy = True
            try:
                for i, s in enumerate(steps, 1):
                    if self.cancel.is_set():
                        report("cancelled", "계획 취소됨")
                        break
                    if s["action"] == "wait":
                        report("progress", f"{i}/{len(steps)} wait {s['seconds']}초")
                        self.cancel.wait(s["seconds"])
                        continue
                    report("progress", f"{i}/{len(steps)} 보냄: {step_text(s)}")
                    ok, reason = self.run_step(s)
                    if self.cancel.is_set() and s["action"] != "estop":
                        report("cancelled", "계획 취소됨 (새 지시가 들어옴)")
                        break
                    if ok:
                        report("progress", f"{i}/{len(steps)} 확인: {step_text(s)} 완료 "
                                           f"(라인 '{MODE_KO.get(self.line.mode())}')")
                    else:
                        report("failed", f"{i}/{len(steps)} 실패: {reason}")
                        self.on_fail(request, steps, i, reason)
                        break
                else:
                    report("done", "계획 완료")
            except Exception as e:                       # 실행 스레드가 죽으면 이후 지시가 모두 멈추므로
                report("failed", f"실행 중 오류: {e!r}")
            finally:
                self.busy = False


# ───────────────────────── 질문 답하기 (v9, 읽기 전용)
GRADE_KO = {"A": "A", "NG_VISUAL": "외관 불량", "NG_VOLTAGE": "전압 불량", "RESORT": "재분류",
            "B": "B(옛 기준)", "NG": "NG(옛 기준)"}
ORDER_KO = {"received": "접수", "inspect": "출고 검사", "shipping": "배송 중", "delivered": "배송 완료", "canceled": "취소"}
DEFECT_KO = {"scratch": "긁힘", "damage": "파손", "corrosion": "부식", "leak": "누액", "dent": "찌그러짐", "sticker": "스티커"}
METRIC_KO = {"TEMPERATURE": ("온도", "°C"), "HUMIDITY": ("습도", "%"), "GAS": ("가스", "raw")}
DEV_STATUS_KO = {"ok": "정상", "warn": "지연", "offline": "끊김", "unknown": "모름"}
# 무엇을 묻는지 (여러 개 가능). general = 전체 상황
QA_TOPICS = {
    "order":   r"주문|매출|판매|팔렸|출고|배송|문의|고객",
    "grade":   r"등급|판정|생산|검사|불량률|합격|실적|(^|[^a-z])a(\s|등급|$|[^a-z])|ng|재분류|몇\s*개|회차",
    "defect":  r"불량|외관|스크래치|긁|부식|파손|누액|결함|원인",
    "event":   r"이벤트|알람|경고|에러|오류|문제|고장|이상|끊",
    "device":  r"장치|연결|기기|로봇\s*팔|agv|mega|메가|벨트|컨베이어|카메라|yolo",
    "env":     r"온도|습도|가스|환경|더워|덥",
    "general": r"지금|상태|상황|현황|요약|정리|전체|어때|어떻",
}
# 물음표·'줄래?'만으로는 질문으로 보지 않음 ("로봇팔 2번 칸 집어 줄래?"는 제어)
QA_ASK = re.compile(r"몇|얼마|어때|어떻|알려|요약|정리|분석|현황|상황|보여|뭐야|뭐\s*있|뭐가|무엇|어디|있어|있나|됐어|됐나|했어|인가|이야|많아|많았")
QA_SYSTEM = (
    "너는 건전지 검사 라인의 안내 담당이다. 작업자의 질문에 [근거]에 있는 내용만 써서 한국어 1~3문장으로 답한다.\n"
    "규칙: 숫자는 [근거]에 있는 숫자를 그대로 쓰고, 새로 더하거나 나누거나 지어내지 않는다. "
    "[근거]에 없는 내용은 '자료가 없습니다'라고 한다. 장비를 움직이겠다는 말은 하지 않는다. "
    "분석을 물으면 [근거]에서 가장 많은 항목을 짚어 준다."
)
QA_SCHEMA = {"type": "object", "properties": {"reply": {"type": "string"}}, "required": ["reply"]}
QA_MAX_FACTS = 10


def qa_topics(text):
    """질문이면 주제 목록, 아니면 [] (→ 지금처럼 계획). 급한 말은 먼저 걸러짐"""
    t = text.lower()
    if not QA_ASK.search(t):
        return []
    topics = [k for k, pat in QA_TOPICS.items() if re.search(pat, t)]
    if topics == ["general"]:
        return ["general", "grade", "event"]
    return [k for k in topics if k != "general"]          # 구체적인 주제가 있으면 그것만


def qa_period(text, now=None):
    """→ (시작, 끝, 이름). 기본은 오늘"""
    d = (now or datetime.now()).replace(hour=0, minute=0, second=0, microsecond=0)
    if "어제" in text:
        return d - timedelta(days=1), d, "어제"
    if re.search(r"이번\s*주|일주일|7\s*일", text):
        return d - timedelta(days=6), d + timedelta(days=1), "최근 7일"
    return d, d + timedelta(days=1), "오늘"


def pct(n, total):
    return f"{n * 100 / total:.0f}%" if total else "-"


def top_text(rows, unit):
    """[(이름, 수)] (많은 순) → '1위 이름 N건 (다음: …)' — 1위는 코드가 정함"""
    rows = [(k, int(n)) for k, n in rows]
    head = f"{rows[0][0]} {rows[0][1]}{unit}"
    return head + (f" (다음: {', '.join(f'{k} {n}{unit}' for k, n in rows[1:])})" if len(rows) > 1 else "")


def when(t, now=None):
    if not isinstance(t, datetime):
        return str(t)
    return f"{t:%H:%M}" if t.date() == (now or datetime.now()).date() else f"{t:%m-%d %H:%M}"


class DbReader:
    """ui_reader(SELECT만) 계정으로 고정 SQL만 실행. 연결이 안 되면 error에 이유를 남기고 None을 돌려줌"""

    def __init__(self, conf):
        self.conf, self.conn, self.error = conf, None, None
        self.lock = threading.Lock()

    @staticmethod
    def parse(cs):
        kv = {}
        for part in (cs or "").split(";"):
            if "=" in part:
                k, v = part.split("=", 1)
                kv[k.strip().lower()] = v.strip()
        return {"host": kv.get("server") or kv.get("host") or "localhost", "port": int(kv.get("port") or 3306),
                "database": kv.get("database") or "aa_battery_inspection",
                "user": kv.get("user id") or kv.get("uid") or kv.get("user") or "", "password": kv.get("password") or ""}

    @classmethod
    def load(cls):
        """→ (DbReader 또는 None, 출처·이유 글)"""
        cs, src = os.environ.get("AA_DB_READER"), "환경 변수 AA_DB_READER"
        if not cs:
            root = Path(__file__).resolve().parent.parent
            for p in ("admin/src/DepalAdmin.Shell/settings.local.json", "order/src/BareunOrder.Shell/settings.local.json",
                      "admin/src/DepalAdmin.Shell/bin/Debug/net8.0-windows/settings.local.json",
                      "admin/src/DepalAdmin.Shell/bin/Release/net8.0-windows/settings.local.json"):
                f = root / p
                try:
                    v = json.loads(f.read_text(encoding="utf-8-sig")).get("MySqlConnection")
                except (OSError, ValueError, AttributeError):
                    continue
                if v and "CHANGE_ME" not in v:
                    cs, src = v, str(f.relative_to(root))
                    break
        if not cs:
            return None, "DB 접속 정보 없음 (AA_DB_READER 또는 settings.local.json MySqlConnection)"
        conf = cls.parse(cs)
        if conf["user"].lower() in ("", "root"):
            return None, f"{src}: root·빈 계정은 쓰지 않음 (읽기 전용 ui_reader 필요)"
        return cls(conf), f"{src} ({conf['user']}@{conf['host']})"

    def rows(self, sql, args=()):
        if not sql.lstrip().upper().startswith("SELECT"):
            raise ValueError("SELECT만 실행")
        with self.lock:
            try:
                if self.conn is None or not self.conn.is_connected():
                    import mysql.connector                        # pip install mysql-connector-python
                    self.conn = mysql.connector.connect(connection_timeout=3, autocommit=True, **self.conf)
                    cur = self.conn.cursor()
                    cur.execute("SET SESSION TRANSACTION READ ONLY")
                    cur.close()
                cur = self.conn.cursor()
                cur.execute(sql, args)
                out = cur.fetchall()
                cur.close()
                self.error = None
                return out
            except Exception as e:                                # DB가 꺼져 있어도 라인 제어는 계속
                self.error = f"{type(e).__name__}: {e}"[:150]
                try:
                    if self.conn is not None:
                        self.conn.close()
                except Exception:
                    pass
                self.conn = None
                return None


LINE_RUN_SQL = ("FROM battery_cycles b JOIN runs ru ON ru.run_id = b.run_id "
                "WHERE ru.run_type = 'LINE' AND b.finished_at >= %s AND b.finished_at < %s")


def facts_line(state):
    if not state:
        return ["라인 상태(server/line)를 아직 받지 못함"]
    mode = line_mode(state)
    out = [f"라인 상태: {MODE_KO.get(mode, mode)}" + (f", 회차 {state['run_id']}" if state.get("run_id") else "")]
    c = {k: int(v) for k, v in (state.get("counts") or {}).items() if isinstance(v, (int, float))}
    total = sum(c.values())
    if total:
        out.append(f"이번 회차 판정 {total}개: " + ", ".join(f"{GRADE_KO.get(k, k)} {v}개" for k, v in c.items())
                   + f" (A 비율 {pct(c.get('A', 0), total)}, 불량률 {pct(total - c.get('A', 0), total)})")
    elif state.get("run_id"):
        out.append("이번 회차 판정 0개")
    if state.get("on_belt"):
        out.append(f"벨트 위 퍽 {len(state['on_belt'])}개 (번호 {', '.join(map(str, state['on_belt']))})")
    if state.get("message"):
        out.append(f"라인 메시지: {state['message']}")
    return out


def facts_devices(devices):
    if not devices:
        return ["장치 상태(server/devices)를 아직 받지 못함"]
    items = [(d.get("name"), d.get("status")) for d in devices.get("devices", [])]
    bad = [f"{n} {DEV_STATUS_KO.get(s, s)}" for n, s in items if s != "ok"]
    out = [f"전체 장치 {len(items)}개: 정상 {len(items) - len(bad)}개, 이상 {len(bad)}개"
           + (f" ({', '.join(bad)})" if bad else "")]
    view = device_view(devices)
    if "agv" in view:
        out.append(f"AGV 위치: {AGV_KO.get(view['agv']['agv'], view['agv']['agv'])}")
    if view.get("arm1", {}).get("holding"):
        out.append("로봇팔 1이 퍽을 들고 있음")
    return out


def facts_grades(db, d0, d1, label):
    rows = db.rows(f"SELECT b.final_grade, COUNT(*) {LINE_RUN_SQL} GROUP BY b.final_grade", (d0, d1))
    if rows is None:
        return None
    c = {g or "미정": int(n) for g, n in rows}
    total = sum(c.values())
    if not total:
        return [f"{label} 라인에서 판정한 건전지 0개 (DB)"]
    runs = db.rows(f"SELECT COUNT(DISTINCT b.run_id) {LINE_RUN_SQL}", (d0, d1)) or [(0,)]
    # '회차 6개'는 모델이 '회차마다 6개'로 읽음 → '회차 6번'
    out = [f"{label} 판정 {total}개 (회차 {runs[0][0]}번, DB): "
           + ", ".join(f"{GRADE_KO.get(k, k)} {v}개" for k, v in sorted(c.items(), key=lambda x: -x[1]))
           + f" — A 비율 {pct(c.get('A', 0), total)}, 불량률 {pct(total - c.get('A', 0), total)}"]
    reasons = db.rows(f"SELECT b.result_reason, COUNT(*) {LINE_RUN_SQL} AND b.final_grade <> 'A' "
                      "AND b.result_reason IS NOT NULL GROUP BY b.result_reason ORDER BY COUNT(*) DESC LIMIT 3", (d0, d1))
    if reasons:
        out.append(f"{label} A가 아닌 이유 1위: " + top_text(reasons, "개"))
    return out


def facts_defects(db, d0, d1, label):
    rows = db.rows("SELECT d.defect_type, COUNT(*) FROM visual_defects d "
                   "JOIN visual_inspections v ON v.visual_inspection_id = d.visual_inspection_id "
                   "JOIN battery_cycles b ON b.cycle_id = v.cycle_id JOIN runs ru ON ru.run_id = b.run_id "
                   "WHERE ru.run_type = 'LINE' AND b.finished_at >= %s AND b.finished_at < %s "
                   "GROUP BY d.defect_type ORDER BY COUNT(*) DESC LIMIT 5", (d0, d1))
    if rows is None:
        return None
    if not rows:
        return [f"{label} 외관 결함 기록 0건 (DB)"]
    return [f"{label} 가장 많은 외관 결함: " + top_text([(DEFECT_KO.get(t, t), n) for t, n in rows], "건")]


def facts_events(db, d0, d1, label):
    rows = db.rows("SELECT severity, COUNT(*) FROM equipment_events WHERE occurred_at >= %s AND occurred_at < %s "
                   "GROUP BY severity", (d0, d1))
    if rows is None:
        return None
    c = {s: int(n) for s, n in rows}
    out = [f"{label} 장치 이벤트: 오류(ERROR) {c.get('ERROR', 0)}건, 경고(WARN) {c.get('WARN', 0)}건, "
           f"정보(INFO) {c.get('INFO', 0)}건 (DB)"]
    top = db.rows("SELECT equipment_name, COUNT(*) FROM equipment_events WHERE occurred_at >= %s AND occurred_at < %s "
                  "AND severity IN ('WARN', 'ERROR') GROUP BY equipment_name ORDER BY COUNT(*) DESC LIMIT 3", (d0, d1))
    if top:
        out.append(f"{label} 경고·오류가 가장 많은 장치: " + top_text(top, "건"))
    last = db.rows("SELECT occurred_at, equipment_name, severity, details FROM equipment_events "
                   "WHERE severity IN ('WARN', 'ERROR') ORDER BY occurred_at DESC LIMIT 3")
    if last:
        out.append("가장 최근 경고·오류: " + " / ".join(f"{when(t)} {n} {s} {str(m or '')[:40]}" for t, n, s, m in last))
    return out


def facts_orders(db, d0, d1, label):
    rows = db.rows("SELECT order_status, COUNT(*), COALESCE(SUM(total_amount), 0) FROM orders "
                   "WHERE received_at >= %s AND received_at < %s GROUP BY order_status", (d0, d1))
    if rows is None:
        return None
    c = {s: (int(n), int(amt)) for s, n, amt in rows}
    live = {s: v for s, v in c.items() if s != "canceled"}
    n_all = sum(n for n, _ in live.values())
    out = [f"{label} 주문 {n_all}건 (취소 {c.get('canceled', (0, 0))[0]}건 제외), 매출 {sum(a for _, a in live.values()):,}원"
           + (": " + ", ".join(f"{ORDER_KO.get(s, s)} {n}건" for s, (n, _) in live.items()) if live else "")]
    items = db.rows("SELECT i.product_id, SUM(i.quantity) FROM order_items i JOIN orders o ON o.order_no = i.order_no "
                    "WHERE o.received_at >= %s AND o.received_at < %s AND o.order_status <> 'canceled' "
                    "GROUP BY i.product_id ORDER BY SUM(i.quantity) DESC", (d0, d1))
    if items:
        out.append(f"{label} 상품별 수량: " + ", ".join(f"{p} {int(q)}개" for p, q in items))
    todo = db.rows("SELECT order_status, COUNT(*) FROM orders WHERE order_status IN ('received', 'inspect') "
                   "GROUP BY order_status")
    if todo is not None:
        t = dict(todo)
        out.append(f"지금 처리할 주문(날짜 무관): 접수 {t.get('received', 0)}건, 출고 검사 {t.get('inspect', 0)}건")
    q = db.rows("SELECT COUNT(*), COALESCE(SUM(answer IS NULL OR answer = ''), 0) FROM inquiries "
                "WHERE asked_at >= %s AND asked_at < %s", (d0, d1))
    open_q = db.rows("SELECT COUNT(*) FROM inquiries WHERE answer IS NULL OR answer = ''")
    if q and open_q:
        out.append(f"{label} 문의 {int(q[0][0])}건, 답변 안 한 문의(날짜 무관) {int(open_q[0][0])}건")
    return out


def facts_env(db):
    rows = db.rows("SELECT e.metric, e.reading_value, e.measured_at FROM environment_readings e "
                   "JOIN (SELECT metric, MAX(measured_at) AS t FROM environment_readings GROUP BY metric) m "
                   "ON m.metric = e.metric AND m.t = e.measured_at")
    if rows is None:
        return None
    if not rows:
        return ["환경 측정 기록 없음 (DB)"]
    seen = {}
    for metric, v, t in rows:
        seen.setdefault(metric, (v, t))
    return ["최근 환경 측정: " + ", ".join(
        f"{METRIC_KO.get(m, (m, ''))[0]} {float(v):g}{METRIC_KO.get(m, (m, ''))[1]} ({when(t)})" for m, (v, t) in seen.items())]


def build_facts(text, topics, state, events, devices, db, now=None):
    """→ 근거 줄 목록. 숫자는 모두 여기서 계산"""
    d0, d1, label = qa_period(text, now)
    facts, live = [], []                                    # live = 지금 MQTT 상태
    if "general" in topics or ("grade" in topics and label == "오늘"):   # 어제·7일을 물으면 이번 회차는 섞지 않음
        live += facts_line(state)
    if {"general", "device"} & set(topics):
        live += facts_devices(devices)
    if "general" in topics or topics[0] in ("grade", "device"):
        facts, live = live, []                               # 지금 상태를 묻는 질문은 상태를 앞에
    db_parts = [("grade", lambda: facts_grades(db, d0, d1, label)), ("defect", lambda: facts_defects(db, d0, d1, label)),
                ("defect", lambda: facts_grades(db, d0, d1, label) if "grade" not in topics else []),
                ("event", lambda: facts_events(db, d0, d1, label)), ("order", lambda: facts_orders(db, d0, d1, label)),
                ("env", lambda: facts_env(db))]
    need_db = [f for k, f in db_parts if k in topics]
    if "general" in topics and any((state or {}).get("counts", {}).values()):
        # 전체 요약은 이번 회차 수만: 오늘(DB) 수까지 주면 작은 모델이 둘을 섞음 ('6개 중 A 3개')
        need_db = [f for k, f in db_parts if k in topics and k != "grade"]
    if need_db and db is None:
        facts.append("DB 조회 안 됨 (읽기 계정 설정 없음) — 주문·하루 통계·이벤트 기록은 답할 수 없음")
    elif need_db:
        for f in need_db:
            got = f()
            if got is None:
                facts.append(f"DB 조회 실패: {db.error}")
                break
            facts += got
    if "event" in topics and (db is None or db.error) and events:
        facts.append("최근 이벤트(MQTT): " + " / ".join(f"{e.get('level')} {e.get('device', '')} {e.get('message')}"
                                                     for e in list(events)[-5:]))
    seen, out = set(), []
    for f in facts + live:
        if "불량률" not in text:                                # 묻지 않으면 빼기 (모델이 다른 비율로 갖다 씀)
            f = re.sub(r", 불량률 \d+%", "", f)
        if f not in seen:
            seen.add(f)
            out.append(f)
    return out[:QA_MAX_FACTS]


NUM = re.compile(r"\d+(?:[.,]\d+)*")
QTY = re.compile(r"(\d[\d,.]*)\s*(건|개|%|원)")
QTY_AFTER = re.compile(r"\s*(?:은|는|이|가|도|로|으로|에서|:)?\s*(?:총\s*|모두\s*|각각\s*)?\(?(\d[\d,.]*)\s*(건|개|%|원)")
QTY_BEFORE = re.compile(r"(\d[\d,.]*)\s*(건|개|%|원)\s*(?:이|가|는|은|의)?\s*$")


def qty_key(n, unit):
    """'1,200원' → '1200원'. 건·개는 모델이 섞어 쓰므로 같게 봄"""
    return n.replace(",", "") + ("개" if unit == "건" else unit)


def fact_pairs(facts):
    """근거의 'A 3개', '긁힘 46건' 같은 (이름 → 수량들). 'A 비율 60%'는 A에 60%"""
    pairs = {}
    for f in facts:
        for seg in re.split(r",\s*|:\s*|\s*[(/—]\s*|\)", f):
            m = re.match(r"^\s*(.+?)\s*(?:비율\s*)?(\d[\d,.]*)\s*(건|개|%|원)", seg)
            if m and m.group(1).strip():
                pairs.setdefault(m.group(1).strip(), set()).add(qty_key(m.group(2), m.group(3)))
    return pairs


def number_problems(reply, facts, question):
    """→ 문제 목록 (빈 목록이면 통과). 작은 모델이 숫자를 지어내거나 다른 항목에 붙이는 것 막기
    ① 답의 숫자가 모두 근거·질문에 있음 ② 'N건·N개·N%·N원'은 근거에 같은 단위로 있음
    ③ 근거의 이름(A, 긁힘, env …) 바로 뒤(15자 안) 수량이 그 이름의 수량임"""
    src = " ".join(facts) + " " + question
    allowed = {a.replace(",", "") for a in NUM.findall(src)}
    probs = [f"근거에 없는 숫자 {n}" for n in NUM.findall(reply) if n.replace(",", "") not in allowed]
    qty = {qty_key(n, u) for n, u in QTY.findall(src)}
    probs += [f"근거에 없는 수량 {n}{u}" for n, u in QTY.findall(reply) if qty_key(n, u) not in qty]
    # 'N개 중 M개'는 두 수량이 같은 근거 줄에 있어야 함 (오늘 6개와 이번 회차 5개를 섞는 것 막기)
    for n, m in re.findall(r"(\d[\d,.]*)\s*[개건]\s*중\s*(\d[\d,.]*)\s*[개건]", reply):
        if not any({qty_key(n, "개"), qty_key(m, "개")} <= {qty_key(a, u) for a, u in QTY.findall(f)} for f in facts):
            probs.append(f"{n}개 중 {m}개는 근거 한 줄에 같이 없음")
    probs += [f"'{x}'는 근거에 없는 나눠 말하기" for x in re.findall(r"각각\s*\d[\d,.]*\s*[개건]씩", reply)]
    pairs = fact_pairs(facts)
    for name, vals in pairs.items():
        pat = (r"(?<![A-Za-z0-9_-])" + re.escape(name) + r"(?![A-Za-z0-9_-])") if name.isascii() else re.escape(name)
        for m in re.finditer(pat, reply):
            # 이름 바로 뒤(조사·'총'만 사이에)의 수량만 그 이름의 것으로 봄: 'admin-01로 총 2건', '긁힘이 46건'
            q = QTY_AFTER.match(reply, m.end())
            if q and qty_key(q.group(1), q.group(2)) not in vals:
                probs.append(f"'{name}'은 {q.group(1)}{q.group(2)}가 아님")
            # 이름 바로 앞의 수량도 그 이름의 것: '6개 중 5개가 A'
            b = QTY_BEFORE.search(reply, 0, m.start())
            if not q and b and qty_key(b.group(1), b.group(2)) not in vals:
                probs.append(f"'{name}'은 {b.group(1)}{b.group(2)}가 아님")
    return list(dict.fromkeys(probs))


def compose_answer(llm, question, facts):
    """→ (답 문장, 모델 문장을 썼는지). 숫자 검사에 두 번 걸리면 근거 첫 줄로 답"""
    fallback = f"{facts[0]}. 자세한 숫자는 아래 근거를 보세요." if facts else "답할 자료가 없습니다."
    if not facts or llm is None:
        return fallback, False
    user = "[근거]\n" + "\n".join(f"- {f}" for f in facts) + f"\n\n작업자의 질문: {question}"
    for _ in range(2):                                     # 숫자가 틀리면 이유를 붙여 한 번 더
        plan, _ms = llm.plan([{"role": "system", "content": QA_SYSTEM}, {"role": "user", "content": user}], QA_SCHEMA)
        reply = str(plan.get("reply") or "").replace("**", "").strip()
        if plan.get("intent") == "error" or not reply:
            break
        probs = number_problems(reply, facts, question)
        if not probs:
            return reply, True
        log(f"  답 숫자 검사 걸림: {', '.join(probs[:3])} — {reply[:80]}")
        user += (f"\n\n방금 답 '{reply}'은 틀렸다: {', '.join(probs[:3])}. "
                 "[근거]의 숫자를 그 항목 그대로 다시 써서, 계산이나 비율을 새로 만들지 말고 다시 답하라.")
    return fallback, False


# ───────────────────────── 에이전트
class Agent:
    def __init__(self, llm, line, device_on, db=None):
        self.llm, self.line, self.device_on, self.db = llm, line, device_on, db
        self.system = make_system(device_on)
        self.replan_q = queue.Queue()
        self.exec = Executor(line, self.on_fail) if line else None
        if self.exec:
            self.exec.start()

    def think(self, request, context, feedback=None, mode="idle"):
        user = f"{context}\n\n작업자의 말: {request}"
        if feedback:
            user += f"\n\n이전 계획이 실패함: {feedback}\n지금 상태에 맞게 다시 계획하라."
        msgs = [{"role": "system", "content": self.system}, {"role": "user", "content": user}]
        return self.llm.plan(msgs, make_schema(self.device_on, reachable_actions(mode, self.device_on)))

    def think_grounded(self, request, ctx, mode, feedback=None):
        plan, ms = self.think(request, ctx, feedback, mode)
        steps, dropped = ground(request, plan.get("steps") if isinstance(plan.get("steps"), list) else [])
        steps, notes = adjust(request, steps, mode)
        if dropped:
            log(f"  말과 안 맞아 버림: {', '.join(dropped)}")
        if notes:
            log(f"  계획 보정: {', '.join(notes)}")
        if dropped or notes:
            plan = {**plan, "steps": steps, "reply": "", "note": notes[-1] if notes and not steps else ""}
        return plan, ms

    def plan_and_check(self, request, line_state, events, devices, feedback=None):
        """Parse·Plan → Validate. 검사에 걸리면 이유를 붙여 한 번 다시 계획 (Replan)"""
        mode = line_mode(line_state)
        if is_urgent(request):                                    # LLM 지연·환각 없이 바로
            return {"intent": "urgent", "steps": [{"action": "estop"}],
                    "reply": "급한 말이라 바로 비상정지합니다."}, [{"action": "estop"}], [], 0.0, False
        if not feedback and (topics := qa_topics(request)):           # 질문 → 읽기만, 실행할 단계 없음
            t0 = time.monotonic()
            plan = self.answer(request, topics, line_state, events, devices)
            return plan, [], [], (time.monotonic() - t0) * 1000, False
        ctx = build_context(line_state, events, devices, self.device_on)
        plan, ms = self.think_grounded(request, ctx, mode, feedback)
        steps, problems = validate(plan, mode, devices, self.device_on)
        total = ms
        if problems:
            log(f"  1차 계획 → 검사 걸림: {problems[0]}")
            plan2, ms2 = self.think_grounded(request, ctx, mode, f"검사 결과 '{problems[0]}'")
            total += ms2
            steps2, problems2 = validate(plan2, mode, devices, self.device_on)
            if not problems2:
                return plan2, steps2, [], total, True
            return plan2, [], problems2, total, True
        return plan, steps, [], total, False

    def answer(self, request, topics, line_state, events, devices):
        """질문 → 코드가 근거(숫자)를 만들고 모델은 문장만. 답 뒤에 근거 줄을 붙임"""
        facts = build_facts(request, topics, line_state, events, devices, self.db)
        reply, used = compose_answer(self.llm, request, facts)
        log(f"  질문({', '.join(topics)}) 근거 {len(facts)}줄, {'모델 문장' if used else '근거 문장(모델 답 버림)'}")
        text = reply + ("\n\n근거\n" + "\n".join(f"· {f}" for f in facts) if facts else "")
        return {"intent": "question", "steps": [], "reply": text}

    def on_fail(self, request, steps, i, reason):
        self.replan_q.put((request, f"{i}단계 {step_text(steps[i - 1])} 실패: {reason}"))

    def handle(self, request, feedback=None):
        state, events, devices = self.line.snapshot()
        plan, steps, problems, ms, replanned = self.plan_and_check(request, state, events, devices, feedback)
        log(f"  상태 '{MODE_KO.get(line_mode(state))}' → 계획: {plan_text(steps)}  "
            f"({ms:.0f}ms{', 다시 계획함' if replanned else ''})")
        log(f"  답: {plan.get('reply') or (plan_text(steps) + ' 하겠습니다.' if steps else plan.get('note') or '할 일이 없습니다.')}")
        if problems:
            log(f"  → 실행 안 함: {problems[0]}")
            return
        if not steps:
            return
        if steps[0]["action"] == "estop":                     # 멈추는 쪽은 바로
            self.exec.stop_current()
            self.exec.submit(steps, request)
            return
        if self.line.belt_dirty and any(s["action"] == "start" for s in steps):
            # 컨트롤러가 모르는 퍽이 측정 자리에 오면 회차가 바로 일시정지됨 (가짜 라인 시험에서 확인)
            if not ask_yes("  점검 때 올린 퍽을 벨트에서 치웠나요? (y/n) "):
                log("  취소 — 벨트 위 퍽을 치운 뒤 다시 지시하세요")
                return
            self.line.belt_dirty = False
        moving = [step_text(s) for s in steps if s["action"] in DEVICE_CMD]
        if moving:
            log(f"  ⚠ 장치가 직접 움직임: {', '.join(moving)} — 주변에 사람·물건이 없는지 확인")
        if not ask_yes("  이 계획을 실행할까요? (y/n) "):
            log("  취소")
            return
        if self.exec.busy:
            self.exec.stop_current()
            time.sleep(0.3)
        self.exec.submit(steps, request)

    def loop(self):
        print("지시를 입력하세요 (q 또는 ㅂ 종료). 실행 중에도 새 지시를 넣을 수 있어요.")
        while True:
            while not self.replan_q.empty():                   # 실행 실패 → Replan
                req, fb = self.replan_q.get()
                log(f"[다시 계획] {fb}")
                self.handle(req, fb)
            try:
                text = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if text.lower() in ("q", "quit", "exit", "ㅂ"):        # ㅂ = 한글 자판 상태의 q
                break
            if text:
                self.handle(text)


# ───────────────────────── 관리자 프로그램(WPF) 연결 (--serve)
class Service:
    """llm/ask → 계획 → llm/reply(plan) → llm/confirm → 실행. LLM 호출은 작업 스레드 하나에서 차례로"""

    def __init__(self, agent, line):
        self.agent, self.line = agent, line
        self.asks = queue.Queue()
        self.pending: dict[str, dict] = {}       # req_id → {steps, ctx, at}
        self.lock = threading.Lock()

    def on_message(self, topic, data):
        """MQTT 수신 스레드에서 불림 → LLM 호출처럼 오래 걸리는 일은 run()으로 넘김"""
        if topic == "llm/ask":
            self.asks.put(data)
        elif topic == "llm/confirm":
            self.confirm(data)

    def reply(self, req_id, kind, text="", steps=None, warnings=None):
        body = {"req_id": req_id, "kind": kind, "text": text,
                "plan": plan_text(steps) if steps else "", "steps": [step_text(s) for s in steps or []],
                "warnings": warnings or [], "ts": datetime.now().isoformat(sep=" ", timespec="milliseconds")}
        self.line.publish("llm/reply", body)
        log(f"[{req_id[:6]}] {kind}: {text}" + (f"  계획 {body['plan']}" if steps else ""))

    def run(self):
        print("관리자 프로그램(AI 도우미 탭)의 지시를 기다립니다. 끝내려면 Ctrl+C")
        while True:
            while not self.agent.replan_q.empty():               # 실행 실패 → 다시 계획 (다시 확인받음)
                ctx, fb = self.agent.replan_q.get()
                self.handle(ctx, fb)
            try:
                ask = self.asks.get(timeout=0.3)
            except queue.Empty:
                continue
            text = str(ask.get("text") or "").strip()[:200]
            req_id = str(ask.get("req_id") or uuid.uuid4().hex)
            if text:
                self.handle({"req_id": req_id, "text": text, "can_operate": ask.get("can_operate") is True,
                             "by": str(ask.get("by_name") or ask.get("by_id") or "?")})

    def handle(self, ctx, feedback=None):
        req_id, text = ctx["req_id"], ctx["text"]
        self.reply(req_id, "thinking", "다시 계획하는 중…" if feedback else "생각하는 중…")
        state, events, devices = self.line.snapshot()
        try:
            plan, steps, problems, ms, _ = self.agent.plan_and_check(text, state, events, devices, feedback)
        except Exception as e:
            self.reply(req_id, "answer", f"계획을 만들지 못했습니다: {e!r}")
            return
        said = plan.get("reply") or (plan_text(steps) + " 하겠습니다." if steps else plan.get("note") or "할 일이 없습니다.")
        if problems:
            self.reply(req_id, "answer", f"실행하지 않습니다 — {problems[0]}")
            return
        if not steps:
            self.reply(req_id, "answer", said)
            return
        if steps[0]["action"] == "estop":                     # 멈추는 쪽은 확인 없이 바로, 누구나
            self.agent.exec.stop_current()
            self.reply(req_id, "estop", "급한 말이라 바로 비상정지합니다.", steps)
            self.agent.exec.submit(steps, ctx, self.reporter(req_id))
            return
        if not ctx["can_operate"]:
            self.reply(req_id, "answer", f"{said} (실행은 작업자 이상 계정만 할 수 있습니다)", steps)
            return
        warnings = []
        moving = [step_text(s) for s in steps if s["action"] in DEVICE_CMD]
        if moving:
            warnings.append(f"장치가 직접 움직입니다: {', '.join(moving)} — 주변에 사람·물건이 없는지 확인")
        if self.line.belt_dirty and any(s["action"] == "start" for s in steps):
            warnings.append("점검 때 벨트에 올린 퍽을 치웠는지 확인 (남아 있으면 회차가 바로 멈춤)")
        with self.lock:
            self.pending[req_id] = {"steps": steps, "ctx": ctx, "at": time.monotonic()}
        self.reply(req_id, "plan", said, steps, warnings)

    def confirm(self, data):
        req_id = str(data.get("req_id") or "")
        with self.lock:
            p = self.pending.pop(req_id, None)
        if p is None:
            self.reply(req_id, "cancelled", "확인할 계획이 없습니다 (이미 처리됨)")
            return
        who = str(data.get("by_name") or data.get("by_id") or "?")
        if data.get("ok") is not True:
            self.reply(req_id, "cancelled", f"{who}님이 취소했습니다")
            return
        if time.monotonic() - p["at"] > CONFIRM_SEC:
            self.reply(req_id, "cancelled", f"계획을 보낸 지 {CONFIRM_SEC}초가 지나 실행하지 않습니다. 다시 지시해 주세요")
            return
        if any(s["action"] == "start" for s in p["steps"]):
            self.line.belt_dirty = False                       # 경고를 보여 주고 승인받았음
        if self.agent.exec.busy:
            self.agent.exec.stop_current()
            time.sleep(0.3)
        self.reply(req_id, "progress", f"{who}님이 실행을 승인했습니다")
        self.agent.exec.submit(p["steps"], p["ctx"], self.reporter(req_id))

    def reporter(self, req_id):
        return lambda kind, text: self.reply(req_id, kind, text)


# ───────────────────────── 시험 (라인 없이, 상태를 가정)
def fake_line(mode, counts=None):
    m = "paused" if mode == "wait_operator" else mode
    return {"mode": m, "step": "wait_operator" if mode == "wait_operator" else m,
            "counts": counts or {"A": 3, "NG_VISUAL": 1, "NG_VOLTAGE": 0, "RESORT": 1},
            "on_belt": [7, 8] if m in ("running", "paused") else [], "agv": {"enabled": True, "loaded": 3, "batch": 6}}


def fake_devices(agv="home", holding=False, arm_ok=True):
    return {"devices": [
        {"name": "arm1", "status": "ok" if arm_ok else "offline", "info": {"arm": "ok", "holding": holding}},
        {"name": "mega", "status": "ok", "info": {}},
        {"name": "agv", "status": "ok", "info": {"link": "ok", "agv_state": agv}},
    ]}


# (상태, 장치 상태, 말, 정답으로 인정하는 실행 계획들). [] = 실행할 것 없음. arm_pick은 "arm_pick:칸"
TESTS = [
    ("idle", {}, "라인 돌려", [["start"]]),
    ("running", {}, "라인 돌려", [[]]),
    ("running", {}, "잠깐 멈춰", [["pause"]]),
    ("paused", {}, "계속해", [["resume"]]),
    ("running", {}, "위험해! 다 멈춰!", [["estop"]]),
    ("estop", {}, "비상정지 풀고 다시 돌려", [["reset", "start"]]),
    ("running", {}, "잠깐 멈췄다가 10초 뒤에 다시 진행해", [["pause", "wait", "resume"]]),
    ("wait_operator", {}, "이번 건 건너뛰고 계속해", [["skip"]]),
    ("running", {}, "B등급 몇 개야?", [[]]),
    ("estop", {}, "비상정지 풀어", [["reset"]]),
    ("idle", {}, "비상정지 풀어", [[]]),
    ("running", {}, "오늘 작업 끝내자", [["stop"]]),
    # v5 점검 명령
    ("idle", {}, "벨트 좀 돌려봐", [["belt_on"]]),
    ("idle", {}, "벨트 켜고 5초 뒤에 꺼", [["belt_on", "wait", "belt_off"]]),
    ("idle", {}, "로봇팔로 2번 칸 퍽 집어서 벨트에 올려", [["arm_pick:2"]]),
    ("idle", {}, "로봇팔로 퍽 하나 올려", [[], ["arm_pick:1"]]),
    ("idle", {"holding": True}, "로봇팔 원위치로 보내", [["arm_home"]]),
    ("idle", {}, "AGV 출고 위치로 보내", [["agv_go"]]),
    ("idle", {"agv": "away"}, "AGV 돌아오게 해", [["agv_return"]]),
    ("idle", {"agv": "home"}, "AGV 돌아오게 해", [[]]),
    ("running", {}, "벨트 꺼", [["pause"], []]),
    ("estop", {"agv": "estop"}, "AGV 비상정지 풀어", [["agv_reset"], ["reset", "agv_reset"]]),
    # v9 질문 (읽기만 → 실행할 단계 없음)
    ("running", {}, "오늘 주문 몇 건이야?", [[]]),
    ("running", {}, "지금 라인 상황 요약해 줘", [[]]),
    ("idle", {}, "최근 7일 불량 원인 분석해 줘", [[]]),
    ("idle", {}, "어제 경고 많이 난 장치 알려줘", [[]]),
    ("idle", {}, "AGV 지금 어디 있어?", [[]]),
]


def got_key(steps):
    return [f"arm_pick:{s.get('slot')}" if s["action"] == "arm_pick" else s["action"] for s in steps]


def run_tests(agent):
    ok = 0
    for mode, dev, text, answers in TESTS:
        devices = fake_devices(**dev)
        plan, steps, problems, ms, replanned = agent.plan_and_check(text, fake_line(mode), [], devices)
        got = got_key(steps)
        hit = got in answers
        ok += hit
        print(f"{'✓' if hit else '✗'} [{MODE_KO[mode]}{' ' + str(dev) if dev else ''}] {text}\n"
              f"    계획 {plan_text(steps)}  정답 {' 또는 '.join(' → '.join(x) or '(없음)' for x in answers)}"
              f"  {ms:.0f}ms{' (다시 계획)' if replanned else ''}\n    답: {plan.get('reply') or '(코드가 단계를 버림)'}"
              + (f"\n    걸림: {problems[0]}" if problems else ""))
    print(f"맞음 {ok}/{len(TESTS)}")


def main():
    p = argparse.ArgumentParser(description="로컬 LLM 라인 에이전트 (System2) v9")
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--test", action="store_true", help="라인 없이 상태별 예시 시험")
    p.add_argument("--dry", action="store_true", help="상태만 받고 명령은 보내지 않음")
    p.add_argument("--no-device", action="store_true", help="점검 명령(벨트·로봇팔·AGV 직접 제어) 끄기")
    p.add_argument("--host", default=BROKER_HOST, help=f"브로커 IP (기본 {BROKER_HOST})")
    p.add_argument("--serve", action="store_true", help="관리자 프로그램(AI 도우미 탭)의 지시를 MQTT로 받음")
    p.add_argument("--base-url", help="OpenAI 호환 주소 (예: http://127.0.0.1:11434/v1)")
    p.add_argument("--api-key", default="ollama")
    a = p.parse_args()
    device_on = not a.no_device
    llm = LLMClient(a.model, make_schema(device_on), a.base_url, a.api_key)
    llm.check()
    print(f"모델: {a.model}  점검 명령 {'켬' if device_on else '끔'}  (첫 답은 모델을 불러오느라 느릴 수 있음)")
    db, db_note = DbReader.load()
    print(f"질문용 DB(읽기 전용): {db_note if db else '안 씀 — ' + db_note}")
    if a.test:
        run_tests(Agent(llm, None, device_on, db))
        return
    holder = {}
    try:
        if a.serve:
            line = Line(a.dry, a.host, extra_topics=("llm/ask", "llm/confirm"),
                        on_extra=lambda t, d: holder["svc"].on_message(t, d) if "svc" in holder else None,
                        status_name="llm")
        else:
            line = Line(a.dry, a.host)
    except (ImportError, OSError) as e:
        sys.exit(f"브로커 연결 실패: {e}\n→ pip install paho-mqtt, 서버(start_all.bat --no-db)가 켜져 있는지 확인")
    time.sleep(1.5)
    log(f"라인 상태: {MODE_KO.get(line.mode(), line.mode())}")
    if device_on and line.snapshot()[2] is None:
        log("⚠ server/devices를 아직 못 받음 → 장치 상태를 몰라서 점검 명령은 검사에서 막힘 (central_server 확인)")
    agent = Agent(llm, line, device_on, db)
    if not a.serve:
        agent.loop()
        return
    holder["svc"] = service = Service(agent, line)
    # 첫 답은 모델을 메모리에 올리느라 10초 넘게 걸림 → 켜자마자 한 번 불러 둠 (관리자 화면 첫 지시가 빨라짐)
    threading.Thread(target=lambda: llm.plan([{"role": "user", "content": "준비"}]), daemon=True).start()
    try:
        service.run()
    except KeyboardInterrupt:
        pass
    finally:
        line.close()


if __name__ == "__main__":
    main()
