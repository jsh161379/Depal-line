"""
가짜 로봇팔 1 (myCobot 280 Pi, 장치 이름 arm1 — v1.4에서 pi → arm1) - 라인 컨트롤러 시험용 (통신 규약 v1.2, 3-1)
=======================================================================================
실제 로봇팔 1 대신 cmd/arm1 명령(pick, estop, reset)에 응답합니다.
하드웨어 담당은 "로봇팔 1이 이렇게 답하면 된다"는 예제로 보면 됩니다.
  - pick: 팔레트 칸의 퍽을 통째로 집어 벨트 시작점에 올림. 받자마자 accepted, 끝나면 done / failed
          칸은 [행, 열], 팔레트 2줄 × 3칸 (행 0~1, 열 0~2). 범위 밖이면 rejected (bad_cell)
  - 1초마다 hb/arm1 하트비트 (arm 상태 포함)
  - 측정·분류·센서·비상정지 버튼은 v1.2부터 Mega 쪽 (fake_mega.py)

필요한 것: Python 3.11 이상, pip install "aiomqtt>=2" pydantic, 같은 폴더에 line_common.py
사용법
  python fake_arm1.py                         기본 (--speed 0.3 = 3배 빠르게)
  python fake_arm1.py --speed 1               실제 속도
  python fake_arm1.py --pick-fail 0.1         집기 실패 확률 (일시정지 시험)
  python fake_arm1.py --seed 1                매번 같은 결과
"""

# ===================== 설정값 =====================
BROKER_HOST = "127.0.0.1"
BROKER_PORT = 1883
TIME_SEC = {"pick": 3.0, "place": 1.5, "reset": 2.0}   # 동작 시간(초, --speed 1 기준)
PALLET_ROWS, PALLET_COLS = 2, 3           # 팔레트 한 판 6개 = 2줄 × 3칸 (11/21 변경, 실제 로봇팔 pi_arm1_v9.py와 같게)
# =================================================

import argparse
import asyncio
import random

from line_common import run_device, run_main


def make_handler(args, rnd: random.Random):
    state = {"holding": False, "resume": None, "placed": False,
             "cell": None, "active": None, "cancel_wait": False}

    async def handler(action, params):
        if action == "pick":
            cell = params.get("cell")
            if not (isinstance(cell, list) and len(cell) == 2
                    and 0 <= cell[0] < PALLET_ROWS and 0 <= cell[1] < PALLET_COLS):
                return "rejected", {}, f"bad_cell {cell} (팔레트 {PALLET_ROWS}×{PALLET_COLS})"
            if params.get("resume"):
                if state["resume"] != "hold" or state["cell"] != cell:
                    return "rejected", {}, "no_resume_state"
            elif state["holding"] or state["resume"] in ("hold", "place"):
                return "rejected", {}, "resume_required"
            state["active"], state["cell"] = "pick", cell
            state["placed"] = False
            try:
                await asyncio.sleep(TIME_SEC["pick"] * args.speed)
            except asyncio.CancelledError:
                state["resume"] = "hold" if state["holding"] else None
                raise
            finally:
                state["active"] = None
            if rnd.random() < args.pick_fail:
                return "failed", {}, "grip_failed"
            state["holding"] = bool(params.get("hold"))
            state["resume"] = "hold" if state["holding"] else None
            return "done", {"holding": state["holding"]}, None
        if action == "place":
            if params.get("resume") and state["resume"] != "place":
                return "rejected", {}, "no_resume_state"
            if not params.get("resume") and state["resume"] == "place":
                return "rejected", {}, "resume_required"
            if not state["holding"]:
                return "rejected", {}, "no_puck"
            state["active"] = "place"
            try:
                await asyncio.sleep(TIME_SEC["place"] * args.speed)
            except asyncio.CancelledError:
                state["resume"] = "place"
                raise
            finally:
                state["active"] = None
            state["holding"], state["resume"], state["placed"] = False, None, True
            return "done", {"placed": True}, None
        if action == "estop":
            print("[arm1] 비상정지: 로봇팔 1 정지", flush=True)
            if state["holding"] and state["resume"] != "place":
                state["resume"] = "place" if state["active"] == "place" else "hold"
            return "done", {}, None
        if action == "reset":
            await asyncio.sleep(TIME_SEC["reset"] * args.speed)
            if not args.estop_resume:
                state.update(holding=False, resume=None, placed=False, cell=None, cancel_wait=False)
                return "done", {}, None
            if params.get("cancel"):
                if state["holding"] and not state["cancel_wait"]:
                    state["cancel_wait"] = True
                    state["resume"] = None
                    return "done", {"resume": "none", "holding": True, "placed": False}, None
                state.update(holding=False, resume=None, placed=False, cell=None, cancel_wait=False)
                return "done", {"resume": "none", "holding": False, "placed": False}, None
            data = {"resume": state["resume"] or "none",
                    "holding": state["holding"], "placed": state["placed"]}
            state["placed"] = False
            return "done", data, None
        return "rejected", {}, f"unknown action {action}"

    return handler


async def amain(args):
    rnd = random.Random(args.seed)
    await run_device("arm1", make_handler(args, rnd), host=BROKER_HOST, port=BROKER_PORT,
                     info_fn=lambda: {"arm": "ok"},
                     on_server_lost=lambda: print("[arm1] → (실제 로봇팔이라면 여기서 팔 정지)", flush=True),
                     log=lambda s: print(s, flush=True))


def parse(argv=None):
    p = argparse.ArgumentParser(description="가짜 로봇팔 1 (arm1)")
    p.add_argument("--speed", type=float, default=0.3, help="동작 시간 배율 (1=실제)")
    p.add_argument("--pick-fail", type=float, default=0.0, help="집기 실패 확률")
    p.add_argument("--seed", type=int, default=None, help="난수 시드 (같은 결과 반복)")
    p.add_argument("--estop-resume", action="store_true", help="로봇팔 1 v27 이어가기 응답을 흉내 냄")
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse()
    run_main(lambda: amain(a))
