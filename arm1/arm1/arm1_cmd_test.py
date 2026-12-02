"""
로봇팔 1 명령 시험 콘솔 — 서버 대신 cmd/arm1 을 보내고 res/arm1, hb/arm1 을 봅니다.
pi_arm1_v17.py 는 서버 하트비트(hb/server)가 3초 끊기면 동작을 멈추므로, 이 콘솔이 1초마다 hb/server 를 대신 보냅니다.

필요: pip install paho-mqtt
실행: python arm1_cmd_test.py                (브로커가 이 PC면)
      python arm1_cmd_test.py 192.168.0.10   (브로커가 다른 PC면)
명령: pick 행 열   (행 0~1, 열 0~2)
      all          (6칸 순서대로, 앞 칸이 done 이어야 다음 칸)
      estop | reset | quit
"""
import json
import sys
import threading
import time
import uuid

import paho.mqtt.client as mqtt

HOST = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
ROWS, COLS = 2, 3
DONE_WAIT_SEC = 60

results = {}                     # cmd_id → 마지막 status
result_event = threading.Event()
last_arm = None
stop_hb = threading.Event()


def now_ts():
    t = time.time()
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) + f".{int(t * 1000) % 1000:03d}"


def on_connect(client, userdata, flags, reason_code, properties):
    print(f"[브로커 접속] {HOST} ({reason_code})")
    client.subscribe([("res/arm1", 1), ("status/arm1", 1), ("hb/arm1", 0)])


def on_message(client, userdata, msg):
    global last_arm
    text = msg.payload.decode("utf-8", "replace")
    if msg.topic == "hb/arm1":
        try:
            arm = json.loads(text).get("arm")
        except ValueError:
            return
        if arm != last_arm:
            last_arm = arm
            print(f"[로봇팔 상태] {arm}")
        return
    if msg.topic == "res/arm1":
        try:
            res = json.loads(text)
            results[res.get("cmd_id")] = res.get("status")
            result_event.set()
        except ValueError:
            pass
    print(f"[{msg.topic}] {text}")


def server_heartbeat(client):
    seq = 0
    while not stop_hb.is_set():
        seq += 1
        client.publish("hb/server", json.dumps({"device": "server", "seq": seq, "ts": now_ts()}), qos=0)
        time.sleep(1.0)


def send(client, action, params=None):
    cmd_id = uuid.uuid4().hex[:16]
    cmd = {"cmd_id": cmd_id, "run_id": "test", "action": action, "params": params or {}, "ts": now_ts()}
    client.publish("cmd/arm1", json.dumps(cmd), qos=1)
    print(f"[보냄] {action} {params or ''} ({cmd_id})")
    return cmd_id


def wait_finish(cmd_id):
    end = time.time() + DONE_WAIT_SEC
    while time.time() < end:
        status = results.get(cmd_id)
        if status in ("done", "failed", "rejected"):
            return status
        result_event.wait(0.5)
        result_event.clear()
    return "timeout"


def run_all(client):
    for r in range(ROWS):
        for c in range(COLS):
            status = wait_finish(send(client, "pick", {"cell": [r, c]}))
            print(f"   칸 [{r}, {c}] → {status}")
            if status != "done":
                print("   여기서 멈춤 (다음 칸 안 보냄)")
                return


def parse_cell(parts):
    try:
        r, c = int(parts[1]), int(parts[2])
    except (IndexError, ValueError):
        return None
    if not (0 <= r < ROWS and 0 <= c < COLS):
        return None
    return [r, c]


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="arm1_tester")
client.on_connect = on_connect
client.on_message = on_message
try:
    client.connect(HOST, 1883)
except OSError as e:
    sys.exit(f"브로커 접속 실패 ({HOST}:1883): {e}")
client.loop_start()
threading.Thread(target=server_heartbeat, args=(client,), daemon=True).start()

print("명령: pick 행 열 | all | estop | reset | quit   (행 0~1, 열 0~2)")
try:
    while True:
        try:
            p = input("> ").strip().split()
        except (EOFError, KeyboardInterrupt):
            break
        if not p:
            continue
        if p[0] == "quit":
            break
        if p[0] == "pick":
            cell = parse_cell(p)
            if cell is None:
                print("형식: pick 행 열   (행 0~1, 열 0~2)")
                continue
            send(client, "pick", {"cell": cell})
        elif p[0] == "all":
            run_all(client)
        elif p[0] in ("estop", "reset"):
            send(client, p[0])
        else:
            print("모르는 명령")
finally:
    stop_hb.set()
    client.loop_stop()
    client.disconnect()
