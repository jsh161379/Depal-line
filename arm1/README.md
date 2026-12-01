# arm1 — 로봇팔 1 (myCobot 280-PI)

팔레트(2줄 × 3칸, 퍽 6개)에서 퍽을 하나씩 집어 컨베이어에 놓는다.
서버와는 MQTT로 통신한다 (`cmd/arm1`, `res/arm1`, `hb/arm1`, `status/arm1`).

12/1 기준: v17, 브로커 연결 후 6칸 집기 → 컨베이어 놓기 시험 통과 (칸당 약 20초).

## 파일

| 파일 | 내용 | 라즈베리파이 위치 |
|---|---|---|
| `pi_arm1_v17.py` | 서버 명령을 받아 실행하는 본 프로그램 | `~/Desktop/` |
| `cam_teach_v17.py` | 칸·컨베이어 위치 가르치기 도구 | `~/Desktop/` |
| `cells.json` | 6칸 위치와 칸별 전체 경로 (학습값) | `~/` |
| `belt.json` | 컨베이어 놓는 지점 (학습값) | `~/` |
| `sag_offsets.json` | 처짐 보정값 (v17이 자동으로 기억) | `~/` |
| `mycobot_tasks/` | 가르친 동작 (`home`, `pick`, `place`) | `~/mycobot_tasks/` |
| `arm1_backup_1201.tgz` | 위 파일 전체를 묶은 원본 백업 | — |
| `arm1_cmd_test.py` | 서버 없이 명령을 보내는 시험 콘솔 (노트북에서 실행) | — |

## 실행 (라즈베리파이)

```
cd ~/Desktop
python3 pi_arm1_v17.py --host <브로커 PC IP>
```

- 로봇팔 호스트 이름은 `arm1` → SSH는 `ssh er@arm1.local`
- 서버 하트비트(`hb/server`)가 3초 끊기면 하던 동작을 멈춘다 (안전 기능)

## 서버 없이 시험 (노트북)

1. 브로커 켜기 (설정에 `listener 1883 0.0.0.0`, `allow_anonymous true`)
2. 라즈베리파이에서 `pi_arm1_v17.py --host <노트북 IP>` 실행
3. 노트북에서 `python arm1_cmd_test.py`
   - `pick 행 열` (행 0~1, 열 0~2), `all` (6칸 순서대로), `estop`, `reset`
   - 시험 콘솔이 서버 하트비트를 대신 보내므로 로봇팔이 멈추지 않는다

## 학습값 복원

라즈베리파이를 초기화했거나 바꾼 경우, 위 표의 "라즈베리파이 위치"에 파일을 그대로 넣으면
칸을 다시 가르치지 않아도 같은 동작을 한다.

```
# 노트북에서 백업 파일을 라즈베리파이 홈으로 복사한 뒤
cd ~
tar xzf arm1_backup_1201.tgz
```

`.tgz` 안의 프로그램은 `Desktop/` 경로로 묶여 있어 그대로 풀면 원래 자리로 들어간다.

## 주의

- 라즈베리파이 시간대가 Asia/Seoul이어야 응답 시각(`ts`)이 맞다 (`sudo timedatectl set-timezone Asia/Seoul`)
- 팔레트·컨베이어 위치가 가르칠 때와 달라지면 칸을 다시 가르쳐야 한다 (`cam_teach_v17.py`)
