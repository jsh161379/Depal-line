# 프로젝트 개발 지침

## 기본 원칙
- 사용자가 요청한 작업 범위만 수행한다.
- 기존 정상 동작 기능을 유지한다.
- 확정되지 않은 기능이나 기술을 임의로 추가하지 않는다.
- 관련 없는 리팩토링, 파일 이동, 이름 변경을 하지 않는다.

## 토큰 및 사용량 절약
- 요청과 직접 관련된 파일부터 확인한다.
- 필요한 경우에만 분석 범위를 확장한다.
- 전체 프로젝트를 불필요하게 반복 분석하지 않는다.
- 이미 확인한 파일과 정보를 변경 사항이 없는 한 반복해서 읽지 않는다.
- 대용량 로그는 오류와 관련된 부분만 확인한다.
- 모델 가중치, 학습 데이터셋, 이미지, 빌드 결과물, 캐시 파일은 필요한 경우에만 분석한다.
- 불필요한 서브 에이전트 실행과 외부 도구 호출을 최소화한다.

## 코드 수정
- 전체 재작성보다 최소 범위 수정을 우선한다.
- 기존 코드 구조와 개발 스타일을 유지한다.
- 전체 코드를 채팅에 출력하지 않고 파일을 직접 수정한다.
- 팀원 간 통신 규격, 데이터 형식, DB 구조를 임의로 변경하지 않는다.
- 다른 팀원의 담당 영역에 영향을 주는 변경은 사용자에게 먼저 확인한다.
- 요구사항이 명확하면 불필요한 확인 질문 없이 진행한다.

## 테스트 및 검증
- 변경된 기능과 영향받는 기능을 중심으로 테스트한다.
- 공통 모듈이나 통신 규격 변경 시 필요한 통합 테스트를 수행한다.
- 동일한 조건의 테스트를 불필요하게 반복하지 않는다.
- 오류 발생 시 원인을 먼저 분석하고 최소 범위로 수정한다.
- 실제 장비 검증과 소프트웨어 검증을 구분한다.
- 검증하지 않은 기능을 정상 동작한다고 보고하지 않는다.

## 답변 방식
- 모든 답변은 한국어로 작성한다.
- 핵심 위주로 짧고 명확하게 설명한다.
- 요청하지 않은 기술 설명과 코드 출력을 생략한다.
- 작업 완료 후 변경 파일, 변경 내용, 테스트 결과, 남은 문제만 보고한다.

---

# 프로젝트 배경 컨텍스트 — 디팔레타이저 최종 프로젝트

> 2026-12-03 기준. claude.ai 프로젝트 「모블 최종 프로젝트」 문서(통신 규약 v1.5.5, 주문 통신 규약 v1.0.8, 메시지 형식 v1.4.x, 포트폴리오 기록)를 한 파일로 묶은 것.

## 0. 배경 지식 사용 규칙

- 이 파일은 **프로젝트 배경 지식**만 담는다. 작업 방식·답변 길이·수정 범위는 위의 "프로젝트 개발 지침"을 따른다.
- 이 파일과 저장소 코드·문서가 다르면 **저장소가 맞다**. 다른 점을 찾으면 한 줄로 알려 줄 것.
- 등급 기준값은 **아직 임시값**. 확정된 것처럼 말하지 말 것. 팀이 정할 일은 "팀에 제안할 안"으로.
- 확실하지 않은 사양(서보 모델, USB 위치 값 등)은 추측하지 말고 확인 요청.

### 사고가 났던 것들 (고치기 전 확인)
- 같은 작업이 다른 가지(branch)에 이미 있을 수 있음 → `git log --all --oneline -- <파일>` (㊷, Codex와 Claude를 번갈아 씀).
- 옛 사본으로 고치면 다른 사람 수정이 되돌아감 → 항상 최신본을 읽고 고칠 것 (㉟).
- Visual Studio가 열고 있는 파일은 빌드 때 예전 내용으로 덮어씀, 관리자 프로그램이 켜진 채 빌드하면 DLL이 안 바뀜 (㉑·㉚). 아두이노 IDE도 처음 연 내용을 들고 있음.
- JSON 설정에서 쉼표 하나만 빠져도 파일 전체가 무시됨 → 고친 뒤 파싱 확인 (㊳).

### Git
- 저장소 `jsh161379/Depal-line` (비공개). 각자 브랜치 → PR. 자기 폴더만 고친 PR은 본인이 합치고, 공통(Core·Comm·Shell, `server/`)이 섞인 PR만 조시현이 확인.
- 다른 팀원 폴더는 직접 고치지 말고 줄 번호까지 정리해서 요청 (F2·F3만 예외).
- 커밋은 사용자가 시킬 때만.

### 안전
- 알카라인 AA만. 불량 샘플은 외관만 바꿈. 부하 회로 MOSFET이 **켜진 채 남지 않는지** 항상 확인 (측정 실패해도 끈 뒤 알림).

### 포트폴리오 기록
- claude.ai 프로젝트의 `claude/포트폴리오_기록.md`는 Claude Code에서 못 고친다. 사용자가 "기록해 줘"라고 하면 `- YYYY-MM-DD: 한 일 — 결과` 한 줄(문제를 풀었으면 문제→원인→해결→결과, 다음 번호 ㊸)만 써 줄 것.
- 프로그램 화면 캡처는 프로그램이 다 완성된 뒤에만 권함.

---

## 1. 프로젝트와 팀

- 주제: **「디팔레타이저를 위한 영상처리와 신경망 알고리즘 개발」** (학원 최종 프로젝트, 2026.11.12~12.17, 6명)
- 내용: 팔레트의 AA 건전지를 로봇팔이 퍽째 벨트에 올림 → 카메라 3대(YOLO)로 외관·극 방향 검사 → 측정 자리에서 전압·내부저항 측정 → 등급별 분류. 검사한 건전지를 파는 "바른전지" 홈페이지·주문 관리 프로그램까지 연결.
- 사용자: **조시현 (부팀장)**, GitHub `jsh161379`

| 이름 | 담당 |
|---|---|
| 김초아 | 팀장, 하드웨어, 로봇팔 1 프로그램(myCobot 내장 라즈베리파이), 홈페이지 |
| 노원종 | 하드웨어, 주문 관리 F2 |
| 김하균 | 하드웨어(측정·Mega 중계), 주문 관리 F3 화면, 관리자 팔레트 맵, YOLO 시험 |
| 장성찬 | DB(설계·저장 프로그램 `mqtt_db_writer.py`), 주문 관리 F4 통계 |
| 유동호 | 주문 관리 F6 성적서, 관리자 프로그램 일부(인수인계·제어 패널) |
| 조시현 | 아래 |

### 조시현 담당
- 중앙 서버(`central_server.py`, 장치 감시·하트비트·이벤트)와 서버 통신, 통신 규약 작성
- 라인 컨트롤러(`line_controller.py`, 퍽 줄 관리·판정·명령)
- 서버 UI (C++17 / Qt 6 Widgets / CMake, MQTT 3.1.1을 QTcpSocket으로 직접 구현)
- 실행기 `run_all.py`, 가짜 장치들, 콘솔 모니터
- YOLO (`yolo_vision.py`, 상단 카메라 학습은 팀원 1명과 함께)
- 환경 센서 Uno(`env_uno.ino`)·환경 중계(`env_relay.py`)·부저
- 관리자 WPF 프로그램 공통 틀(Core·Comm·Shell) 관리 + 장치 상태·통계·보고서·채팅 화면
- 바른전지 주문 연동: 홈페이지 ↔ MQTT ↔ 주문 관리, 주문 관리 Core·F5 고객/문의·F7 라인 메시지, F2·F3 라인 연동
- **하지 않는 것**: DB 설계(장성찬), Mega 시리얼↔MQTT 중계(하드웨어), 로봇팔 1 프로그램(김초아)

---

## 2. 환경

| 항목 | 값 |
|---|---|
| 서버 PC | 학원 데스크톱, IP `192.168.0.158` (학원 와이파이 192.168.0.x). 노트북·별도 라즈베리파이 안 씀 |
| 프로젝트 폴더 | `C:\depal` — `admin`(관리자 WPF), `server`(Python 서버·도구), `order`(주문 관리 BareunOrder), `yolo` |
| 브로커 | Mosquitto **2.1.2, Windows 서비스 아님** → 실행기가 `-c mosquitto.conf`로 켬. 설정 `C:\depal\server\mosquitto.conf`, 계정 `server\passwd`, ACL `server\acl_web.txt`. 고친 뒤 `mosquitto -c <파일> --test-config` |
| 포트 | 1883 TCP(장치·관리자, 계정 없음) / 9001 WebSocket(홈페이지, 계정 `web`/`1234` — 홈페이지 JS에 보이는 공개 값, ACL로 주문·문의 토픽만) |
| DB | MySQL 8.2(서비스 이름 `MySQL`), DB `aa_battery_inspection`. **DB에 쓰는 건 저장 프로그램 하나뿐**, 나머지는 읽기 전용 계정 `ui_reader`(전체 SELECT, localhost·192.168.0.%). root 비밀번호는 이 파일에 적지 않음 |
| 실행 | `start_all.bat` / `stop_all.bat` / `run_all.py` (옵션: `--yolo`, `--yolo-fake`, `--env-port COMx`, `--agv`, `--no-fake-agv`, `--all-a`, `--estop-test`) |
| 언어·라이브러리 | Python(asyncio TaskGroup, aiomqtt, pydantic, pyserial, ultralytics), C# WPF(MVVM CommunityToolkit, DI, MQTTnet, MySqlConnector 2.6.1), C++17 Qt 6, Arduino, mqtt.js |
| YOLO | YOLO11n. 학습은 GPU 있는 다른 PC, 판정은 서버 PC CPU(약 39~90ms/장). 모델 `side_best.pt`(앞·뒤 공용), `top_best.pt`(위) |
| 다른 도구 | Claude 한도가 끝나면 GPT(Codex)로 작업을 이어서 하기도 함 → 커밋 이력을 먼저 확인할 것 |

### 확인 도구 (server 폴더)
`check_line_a.bat`(라인 A 수·기준), `check_slots.bat`(팔레트 칸 번호), `check_grants.bat`(ui_reader 권한), `check_order.bat`(주문·연결 회차), `check_cert.bat`(성적서), `fill_old_rule.bat`, `run_order_test.bat`(홈페이지 v13 + 가짜 주문 관리, `http://localhost:8080/bareun_site_v13.html`), `tools/clear_retained.py`, `tools/clear_test_orders.py`, `tools/chat_mention_test.py`

---

## 3. 라인 구성

```
[서버 PC] Mosquitto ← 모든 프로그램은 여기에만 접속
  central_server.py   장치 감시(하트비트·LWT), server/devices·server/events
  line_controller.py  퍽 줄 관리, plan/route 결정, 등급 판정, server/line·results·rules
  yolo_vision.py      카메라 3대(위·앞·뒤), vision/result 자동 발행, scan_pallet
  Mega 중계           cmd/mega ↔ USB 시리얼(JSON 한 줄) ↔ Arduino Mega   (하드웨어 담당)
  env_relay.py        sensor/env·event/env ↔ 시리얼 9600 ↔ 환경 Uno
  agv_relay.py        cmd/agv ↔ 블루투스 SPP ↔ AGV
  관리자 WPF          작업자 화면 (admin-<번호>)
  주문 관리 WPF       BareunOrder (order_admin)
  mqtt_db_writer.py   MySQL 저장 (db_saver)
  서버 UI (Qt)        실행기에 파일로 요청만 (꺼져도 서버 계속 동작)
[로봇팔 1] myCobot 280 Pi (장치 이름 arm1, 내장 라즈베리파이가 와이파이로 직접 접속)
[Arduino Mega] 컨베이어(PWM), 측정 헤드(전기 실린더+포고핀, ADS1115 A0−A1, IRLZ44N 부하), 재분류 서보,
               로봇팔 2(MYLOOP+전자석), TCRT5000 2개, 헤드 리밋 스위치, 비상정지 버튼·비상정지 부저
[환경 Uno] MQ-9(A0, 별도 5V), DHT11(D4), 환경 경고 부저(D8)
[AGV] 블루투스
```
- 팔레트 한 판 **6개 = 2줄 × 3칸** (행 0~1, 열 0~2, 왼쪽 위 [0,0]). DB `pallet_slot = 행×3 + 열 + 1`
- 벨트는 측정 자리에서만 멈춤. 로봇팔 2는 흐르는 벨트에서 시간 계산으로 집음.

### 기본 원칙
1. **서버(컨트롤러)만 명령한다.** 장치끼리 직접 명령하지 않는다.
2. 장치는 자기 일만: "어디로"는 서버, "언제·어떻게 움직이나"는 장치.
3. 명령엔 응답(res), 장치가 겪은 일엔 알림(vision/result, event/mega, event/env).
4. **물리 동작은 자동 재시도하지 않는다.** 실패하면 멈추고 작업자가 판단.
5. 짝이 안 맞으면(번호·순서·seq) 추측하지 않고 일시정지.

---

## 4. 통신 규약 요약 (v1.5.5)

### 공통
| 항목 | 규칙 |
|---|---|
| 형식 | UTF-8 JSON, 메시지 하나 = JSON 하나 |
| 시각 | 서버 PC 한국 시간 `YYYY-MM-DD HH:MM:SS.mmm` (하트비트 `ts`만 유닉스 초). Mega·Uno 메시지 시각은 PC 중계가 붙임 |
| QoS | 하트비트 0, 나머지 1 |
| retained | `status/*`, `server/devices`, `server/line`, `server/rules` (주문 쪽 `order/status/#`, `inquiry/answer/#`) |
| client_id | `server`, `controller`, `arm1`, `mega`, `env`, `yolo`, `agv`, `db_saver`, `admin-<2자리>`(채팅은 `-chat`), `order_admin`(+`-chat`) — **같은 client_id 두 개 금지** (서로 끊어 냄, ⑭·㉗·㊲) |
| run_id | `YYYYMMDD-HHMMSS-xxxx`, 컨트롤러가 `start`마다 생성 (회차 = 팔레트 한 판) |
| battery_id | 회차 안 번호(1부터), `pick` 때 부여. Mega 메시지의 `no`와 같음 |

### 토픽
| 토픽 | 방향 | 용도 |
|---|---|---|
| `cmd/<장치>` / `res/<장치>` | 서버 ↔ 장치 | 명령 / 응답 |
| `vision/result` | YOLO → 서버 | 검사 부스 결과 (퍽당 1건) |
| `event/mega` | Mega 중계 → 서버 | WAIT_PLAN·MEASURED·DIVERTED·AT_PICK·NO_RESPONSE·SORTED·FAULT |
| `event/env` | 환경 중계 → 서버 | ENV_ALARM |
| `event/estop` | Mega 중계·컨트롤러 | 비상정지 |
| `sensor/env` | 환경 중계 → DB·화면 | 가스·온습도 |
| `hb/<장치>` | 양쪽, 1초 | 하트비트 (`hb/server`가 3초 끊기면 Mega 벨트 정지) |
| `status/<장치>` | 각자, retained | online/offline (LWT) |
| `server/devices` `server/line` `server/events` `server/results` `server/rules` | 서버 → 화면·DB | 상태·이벤트·결과·기준값 |
| `ui/cmd` | 화면 → 서버 | 작업자 버튼 |
| `chat/messages` | 관리자 ↔ 관리자(+주문 관리) | 단톡방 채팅 |

하트비트 판정(임시): 3초 → 지연(WARN), 5초 → 끊김(ERROR), LWT → 즉시 끊김. 장치 상태값 `unknown/ok/warn/offline`. 상태 판단은 중앙 서버 한 곳에서만.

### 명령·응답
```json
// cmd/<장치>
{"cmd_id":"7f3a9c1e02b44d8e","run_id":"20261112-093015-a3f9","battery_id":17,"action":"pick","params":{"cell":[0,2]},"ts":"..."}
// res/<장치>
{"cmd_id":"7f3a9c1e02b44d8e","status":"done","data":{},"error":null,"ts":"..."}
```
- status: `accepted`(1초 안) / `done` / `failed` / `rejected`. 같은 cmd_id 재수신 → 다시 실행하지 말고 마지막 응답 재전송. `estop`은 항상 즉시.
- 서버 시간 제한(🟡): accepted 2초, 그 뒤는 명령별. 초과 시 일시정지 + ERROR.

### 장치별 명령
| 장치 | action | params | 제한(🟡) |
|---|---|---|---|
| arm1 | `pick` | `{"cell":[행,열]}` 퍽째 벨트로. 범위 밖 → rejected `bad_cell` | 20초 |
| arm1 | `estop` / `reset` | `{}` | 즉시 / 30초 |
| mega | `plan` | `{"no":17,"act":"PASS"/"MEASURE","to":"NG_VISUAL_BOX"/"RESORT_BOX"/null}` | 2초 |
| mega | `route` | `{"no":17,"to":"AGV"/"NG_VOLTAGE_BOX"/"RESORT_BOX"}` 받으면 벨트 출발 | 2초 |
| mega | `belt` | `{"run":true}` / `{"run":false}`(일시정지) / `{"run":false,"drain":true}`(벨트 비우고 종료 — **벨트 위 모든 퍽의 plan을 보낸 뒤**) | 2초 / 60초 |
| mega | `estop` / `reset` | `{}` | 즉시 / 30초 |
| yolo | `scan_pallet` | `{}` → done data `{"cells":[[0,0],...],"conf":[...]}` | 5초 |
| agv | `go` / `return` | `{"count":6}` / `{}` — A `AGV_BATCH`(🟡6)개마다 출발, 회차 끝이면 남은 A로도 출발 | |

`plan` act 정하는 법: 외관 불량 → `PASS`+`NG_VISUAL_BOX` / 외관 정상·`plus_up` → `PASS`+`RESORT_BOX` / 외관 정상·`minus_up`·`unknown` → `MEASURE`+null. Mega는 측정 자리에 퍽이 오면 계획 줄 맨 앞을 꺼냄. 계획이 없으면 멈추고 `WAIT_PLAN` → 서버는 `PASS`+`RESORT_BOX`로 답함.

### event/mega
```json
{"ev":"MEASURED","no":17,"seq":42,"data":{"polarity":"normal","v_open":1.4429,"v_load":1.18,"r_load":3.3,"r_int":0.735},"ts":"..."}
```
- `seq`: Mega 자체 일련번호(재시작 시 1). `no`: 계획에서 받은 번호 그대로 → 퍽 줄 순서와 다르면 일시정지.
- polarity: `normal`(v_open ≥ 0.1V, 부하 측정) / `reversed`(< −0.1V, v_open null) / `abnormal`(그 사이, 부하 안 함). 접촉 불량·실패는 Mega가 1회 재측정. 측정 실패 `{"polarity":null,"error":"ADC_FAILED"}`.
- `NO_RESPONSE`: 서버 응답 10초 없음 `{"waiting":"plan"/"route"}` → WARN + 일시정지.
- `SORTED` `{"to":"AGV"}` = 배출 완료. `DIVERTED` = 서보가 재분류함으로.
- FAULT error: `SENSOR_TIMEOUT`, `ARM2_FAILED`, `SERVO_FAILED`, `HEAD_FAILED`, `ADC_FAILED`.

### vision/result (명령 없이 퍽당 1건)
```json
{"seq":42,"status":"ok","result":"defect","conf":0.91,"polarity":"minus_up",
 "defects":[{"type":"scratch","conf":0.91,"cam":"front"}],
 "sides":[{"cam":"front","result":"defect","conf":0.91,"polarity":"minus_up"}],"ts":"..."}
```
- 클래스(**순서·이름 바꾸지 말 것**): 앞·뒤 `0 object, 1 scratch, 2 damage, 3 corrosion` / 위 `minus_up, plus_up`
- 외관 합치기: 한 대라도 불량이면 불량. 극 방향: 위 카메라 신뢰도 OK → 위 값, 아니면 앞·뒤 일치 → 그 값, 아니면 `unknown`(→ 측정에서 재확인)
- 기준선은 앞 카메라(모델 없으면 위). **몸통 박스(object)로만** 통과를 셈. `MIN_GAP_SEC` 안의 두 번째 통과는 버림.
- 실패 `status:"failed"`, error `camera_error` / `low_confidence`. 모델 없는 카메라는 실제 모드에서 중립(무작위 판정은 `--fake`만).
- 서버는 결과를 **퍽 줄에서 아직 결과 없는 가장 앞 퍽**에 붙임. 붙일 퍽 없으면 버리고 WARN.
- SC-200 카메라: DSHOW로 프리셋 → MSMF로 촬영. 두 방식의 번호가 다를 수 있어 **USB 위치로 역할별 번호를 따로 찾음**(`cam_identify.py`, `sc200_fixed_settings.py`). 못 찾으면 세 대 모두 기존 번호.

### 판정 (컨트롤러, 위부터) — 등급 4개, `rule_version` `temp-2026-11-25-no-b`
| 순서 | 조건 | 등급 | dest | 측정 |
|---|---|---|---|---|
| 1 | YOLO 결과 없음·검사 실패 | RESORT | RESORT_BOX | 안 함 |
| 2 | 외관 불량 (거꾸로 포함) | NG_VISUAL | NG_VISUAL_BOX | 안 함 |
| 3 | `plus_up`, 외관 정상 | RESORT | RESORT_BOX | 안 함 |
| 4 | 측정 reversed / abnormal / 실패 | RESORT | RESORT_BOX | 함 |
| 5 | 무부하 < 1.50V 🟡 (**개방전압 먼저**) | NG_VOLTAGE | NG_VOLTAGE_BOX | 함 |
| 6 | 무부하 ≥ 1.50V, 내부저항 ≤ 1.2Ω 🟡 | A | AGV | 함 |
| 7 | 내부저항 > 1.2Ω | NG_VOLTAGE | NG_VOLTAGE_BOX | 함 |
- **B 등급은 11/25 제거.** 과거 `B`·`NG`·`B_BOX`는 이력 데이터에만 있음 (통계·지난 회차는 그대로 읽혀야 함).
- 새 기준 후보(부하 1.40V·내부저항 0.8Ω)는 **팀 확정 전**. 기준값을 바꾸면 `rule_version`도 새로.
- reason은 통계용 **고정 문장**(측정값 넣지 않음): 외관 검사 실패 / 외관 불량 / +극이 위 / 측정 실패 / 측정 극성 반대 / 접촉 불량 / 전압 낮음 / 내부저항 큼. 배출 실패면 뒤에 `배출 실패(ARM2_FAILED)`.

### 실패 처리 (컨트롤러)
| 실패 | 동작 |
|---|---|
| pick 실패 | 새 퍽 멈춤, ERROR, 작업자가 재개/건너뛰기 |
| 번호(no)가 줄 순서와 다름 | 일시정지, ERROR |
| FAULT ARM2/SERVO | 그 퍽 dest=null + reason에 배출 실패, 일시정지 |
| 그 밖 FAULT, 명령 시간 초과, 배출 지연(🟡 올린 뒤 60초) | ERROR, 일시정지 |
| ENV_ALARM, env 끊김 | WARN만, **라인은 계속** |
| arm1·mega·yolo 끊김 | 일시정지 |
| 비상정지 | 벨트 위 퍽은 결과 없이 정리, WARN에 번호 기록 |

### 작업자 화면
- `ui/cmd`: `{"action":"start","ts":"...","by":"sihyun"}` — action `start`/`pause`/`resume`/`stop`(drain 종료)/`estop`/`reset`/`skip`. `by`는 선택(로그인 아이디, 기록용, 권한 검사에 쓰지 않음). 컨트롤러는 비상정지 이벤트 문장에 누른 사람을 붙임.
- `server/line` (retained):
```json
{"run_id":"...","mode":"running","step":"running","battery_id":17,
 "counts":{"A":9,"NG_VISUAL":2,"NG_VOLTAGE":5,"RESORT":1},
 "on_belt":[17,18],"stations":{"measure":[18],"sort":[17]},
 "agv":{"loaded":3,"batch":6,"state":"home"},"message":null,"ts":"..."}
```
  - mode `idle/running/paused/estop/manual`. `step`은 라인 전체 상태(scan/pick/running), 퍽별 공정은 `stations`(inspect/measure/sort, 퍽 없는 공정은 키 없음).
- `chat/messages`: `{msg_id(32 hex), from_id, from_name, station, text(≤500), ref_kind(alarm/battery/order/null), ref_text, mentions:[{id,name}], ts}` — 단톡방 하나 + @부르기. msg_id로 중복 제거. 저장은 PC별 `data/chat/날짜.jsonl`(DB 아님).

### 비상정지·환경
- 버튼(Mega) → Mega가 즉시 정지·부저 → `event/estop` `BUTTON_PRESSED` → 컨트롤러가 arm1·mega estop 후 `STOP_CONFIRMED` → `BUTTON_RELEASED` → (reset) → `RESET_CONFIRMED`. 버튼 눌린 동안 reset 거부.
- 환경 Uno 시리얼(9600): `{"t":"env","gas":182,"temp":24.1,"hum":41.0}`(5초), `{"t":"alarm","sensor":"gas_1","metric":"GAS","value":612}`(넘는 순간 한 번), `{"t":"hb"}`(1초, 3초 없으면 `hb/env` serial offline).
- 경고 기준 🟡: 가스 200raw(해제 160), 온도 35°C(33), 습도 80%(75). DHT11 범위 밖(습도 1~100, 온도 1~60)은 실패 처리, `delay()`로 오래 멈추지 않기.

---

## 5. DB로 가는 메시지 (메시지 형식 v1.4.x)

| 토픽 | 고유 키 | 저장 표 |
|---|---|---|
| `server/events` | `event_id` | equipment_events |
| `server/results` | `(run_id, battery_id)` | battery_cycles, visual_inspections, visual_defects, electrical_tests |
| `server/rules` | `rule_version` | grading_rules |
| `event/estop` | `event_id` | emergency_stop_events |
| `sensor/env` | `(device, sensor, metric, reading_id)` | environment_readings |
| `cmd/+` `res/+` `ui/cmd` | 원문 | communication_logs (`payload_text`) |
| `order/accepted` 등 | 7장 | 주문 표 7개 |

`server/events`: `{event_id, run_id, ts, device(≤64), level INFO/WARN/ERROR, message(≤255)}`. 브로커 끊김 동안 최대 1000건 보관 후 재발행.

`server/results` (배출 완료 `SORTED`/`DIVERTED` 후 1건, battery_id 순서가 아닐 수 있음):
```json
{"run_id":"...","battery_id":17,"pallet_cell":[0,2],"picked_at":"...",
 "vision":{"status":"ok","result":"normal","conf":0.94,"polarity":"minus_up","defects":[]},
 "electrical_status":"measured","polarity":"normal","v_open":1.582,"v_load":1.491,"r_int":0.603,
 "grade":"A","reason":null,"dest":"AGV","finished_at":"...","rule_version":"temp-2026-11-25-no-b","r_load":3.31}
```
- electrical_status `measured/skipped/failed`. v_load·r_int·r_load는 polarity normal일 때만, v_open은 reversed면 null.

`server/rules` (retained, 브로커 연결 때·회차 시작 때):
```json
{"rule_version":"temp-2026-11-25-no-b","effective_at":"2026-11-25 00:00:00.000",
 "thresholds":{"A":{"v_open_min":1.50,"r_int_max":1.2},"order":"v_open_first"},"ts":"..."}
```
- 같은 버전에 다른 값이 오면 저장 프로그램은 바꾸지 않고 경고만. 결과가 먼저 와서 버전만 있는 행은 나중에 채움.

`sensor/env`: `{reading_id, run_id, ts, device:"env", readings:[{sensor, metric GAS/TEMPERATURE/HUMIDITY, value, unit}]}`

---

## 6. 관리자 WPF 프로그램 구조 (`C:\depal\admin`, DepalAdmin)
- 17개 프로젝트(공통 3: Core·Comm·Shell + 기능 14), 사람별 솔루션 폴더. 공통은 조시현이 관리.
- 페이지는 `IPage`를 DI로 등록하면 탭 자동 생성(F키, 권한별 숨김, `IHasBadge`). 한 화면을 둘이 나누는 곳은 `IPanel`·`PanelSlots`. 탭 이동은 `Navigator`.
- 서버 연결 `ILineClient`·`IChatClient`(MQTTnet 실제 / Fake 전환). 명령 전송은 데코레이터로 권한 확인·작업 기록. 비상정지는 항상 통과.
- 등급·라벨은 공통 `Grades`·`Labels`·`LineStatus`에서 흡수해 다른 팀원 코드 수정을 최소화. `LineStatus.Stations`.
- 로그인 PBKDF2, 5회 실패 잠금, 임시 비밀번호 강제 변경, 자동 로그아웃. 화면은 ISA-101 고성능 HMI(회색 바탕, 이상일 때만 색). AI가 만든 티(전부 똑같은 모양)가 나지 않게.
- 설정 `settings.json` + PC 전용 `settings.local.json`(git 제외, `AdminNo`, DB 접속 정보). 못 읽으면 켤 때 경고 창.
- **가짜 데이터(FakeLineClient)는 실제 서버 출력과 같은 형식**이어야 함 (㉕).

---

## 7. 바른전지 주문 연동 (주문 통신 규약 v1.0.8)

```
고객 브라우저(홈페이지 bareun_site_v13) ──ws://192.168.0.158:9001, 계정 web── Mosquitto ──1883── 주문 관리(order_admin)·DB 저장
```
원칙: 브라우저가 보낸 건 주문 관리가 검사한 뒤에만 믿는다 → **DB에는 `order/accepted`·`inquiry/accepted`만** 저장. 홈페이지 계정은 라인 토픽 접근 불가(ACL).

| 토픽 | 방향 | retained |
|---|---|---|
| `order/new` | 홈페이지 → 주문 관리 | |
| `order/ack` | 주문 관리 → 홈페이지 (`ok`, error `BAD_FORMAT`/`PRICE_MISMATCH`/`DUPLICATE_NO`) | |
| `order/status/<주문번호>` | 주문 관리 → 홈페이지 (`received→inspect→shipping→delivered`, `canceled`) | 예 |
| `order/cancel` | 홈페이지 → 주문 관리 (연락처 일치 + `received`일 때만) | |
| `order/accepted` | 주문 관리 → DB (`ts`=주문 관리가 받은 서버 시각, 고객 시각은 `client_ts`) | |
| `order/run` | 주문 관리(F2 출고) → DB: `{no, run_id, battery_count, ts}` — 없으면 성적서 발급 불가 | |
| `order/stock` | 형식만 남김, 11/23부터 안 보냄 | |
| `inquiry/new` `inquiry/ack` `inquiry/answer/<번호>`(retained) `inquiry/accepted` | 문의 | |

- 번호: 주문 `BR-YYYYMMDD-XXXX`, 문의 `Q-...`, 성적서 `CERT-...`(주문번호의 날짜·4자 그대로). XXXX = 대문자·숫자, `0 O 1 I` 제외. 정규식 `^BR-\d{8}-[A-HJ-NP-Z2-9]{4}$`
- 상품(판매 중): `aa4`, `aa6`(6개입 4,700원 = 팔레트 한 판), `aa12`(8,900원), `aa24`. `aar2` 충전지는 판매 중지(`OnSale:false`, 지우지 않음 — 지난 주문·통계용). 가격은 `Core/Models/Products.cs` 기준으로 다시 계산.
- `order/new` 고객 정보(선택): `customer_type` personal/company, `age_group` 10s~50s+/none(기업은 none), `region` 시·도 17개/none. 틀려도 거절하지 않고 기본값.
- 상태·답변 토픽에는 이름·연락처·주소를 넣지 않음.
- 주문 관리 접속은 CleanSession=false (꺼진 동안 주문도 다시 받음).

### 라인 데이터 읽기 (Core `LineSupplyReader`, F2·F3 공용)
- **출고 가능 A = Σ 회차별(A 수 − `order_runs.battery_count`)**. A 조건:
```sql
FROM runs ru JOIN battery_cycles b ON b.run_id = ru.run_id
  AND b.final_grade = 'A' AND b.sorted_destination IS NOT NULL
WHERE ru.run_type = 'LINE'   -- BENCH_TEST 제외
```
- F2 출고 = 회차 연결(`order/run`, 오래된 회차부터 `Plan`) → 송장 → 배송 중. A 부족하면 "회차 연결 없이 출고(성적서 불가)" 확인.
- F3 재고(⑪ 안 A) = 라인 A로 자동 계산: `PacksFor`, `PendingNeed`(접수·출고 검사 주문, 판매 중인 상품만), `FreePacksFor`. 손 입고 없음, 배송 완료 재고 차감 끔.
- F6 성적서: 연결 회차 **A 평균**(무부하·부하·내부저항), 합격 기준은 `battery_cycles.rule_id → grading_rules`의 `A`. 극 방향은 전기 측정 극성으로 판정(카메라 unknown은 참고).
- 메인 창 아래 줄 "라인 A 남음 N개 · 오늘 A N개". 실제 모드인데 DB 설정 없으면 0개 + 빨간 글씨.

---

## 8. 현재 상태 (12/03 기준, 마지막 기록 11/27)

**된 것**: 통신 규약 확정·가짜 장치 시험 / 실제 Mega + 가짜 arm1·YOLO 연동(11/13) / 서버 PC 통합 시험·DB 저장 / 서버 UI / 실행기(작업 개체로 같이 꺼짐, 남은 프로그램 찾기) / 환경 센서 실물 시험(시험 보드) / 주문 전 구간(홈페이지 → 출고 → 성적서 → 배송 완료) / B등급 제거(11/25) / `ui/cmd` `by`(11/27) / YOLO SC-200 보완(11/27, 모의 검사 21개 통과) / 상단 YOLO 자동 라벨·시험 학습(확인용 32장 100%)

**남은 것**
- 실제 로봇팔 1 + 실제 YOLO + 실제 Mega 전체 라인 연동, 서버 PC에서 YOLO 실제 라인 실행
- 서버 PC에서 `cam_identify.py`로 USB 위치 값 채우기·포커스 확인·벨트 시험 (김하균과 함께)
- 환경 Uno 실물 업로드·시험 (Uno는 하드웨어 담당 보유), Mega 비상정지 부저 시험
- 등급 기준 최종값(측정 헤드 실측 후) → 새 `rule_version`
- 실측 후 정할 값: 검사 부스 → 측정 자리 시간, `MAX_ON_BELT`, 팔 1 투입 간격, 구간별 시간, 팔레트 칸 순서, AGV 적재 방식
- 시연 전 시험 주문·DB 시험 데이터 정리 (주문 대기로 남은 11/18 시험 주문 때문에 판매 가능 0팩)
- F3 화면 XAML(입고 카드 삭제·머리글) — 김하균
- 관리자 프로그램 채팅 1:1은 계정을 DB(`users`)에 둘지 정한 뒤
- 프로젝트 문서 사본 일부는 옛 버전(메시지 형식 사본에 아직 B 있음) → 저장소 최신본 기준

---

## 9. 지난 문제에서 얻은 규칙 (같은 실수 반복 금지)
| 번호 | 규칙 |
|---|---|
| ①② | 연결 살아 있음 ≠ 프로그램 정상 → 응용 하트비트 + LWT 둘 다. 정상 종료 때도 offline 직접 발행 |
| ③ | retained로 남은 옛 offline은 "서버 시작 전부터 꺼짐"(INFO)으로 구분 |
| ④ | 중복은 고유 키(event_id, run_id+battery_id)로 막음 |
| ⑩ | 창 없이 실행하면 cp949 → `PYTHONIOENCODING=utf-8`, 출력 못 하는 글자는 대체 |
| ⑭㉗㊲ | 같은 client_id 두 개 → 서로 끊어 냄. 재시작 전 남은 python 확인 |
| ⑱ | drain 전에 벨트 위 모든 퍽에 plan |
| ㉕ | 가짜 데이터는 실제 서버 출력과 같은 형식으로 |
| ㉖ | 서로 비교하는 시각은 한 시계(서버)에서만 |
| ㉝㉟ | 파일을 넘길 때는 최신본 확인, 수정 시각 검사 |
| ㉞ | 실제 모드에 시험용 무작위 값이 섞이지 않게 |
| ㊱ | 칸 수 변경은 상수뿐 아니라 `[행, 열]` 모양으로도 검색 |
| ㊳ | 설정을 못 읽으면 조용히 넘어가지 말고 경고 |
| ㊵ | 자동 라벨은 전부 그림으로 확인, 한 클래스만 낮으면 라벨부터 의심 |
| ㊶ | DSHOW·MSMF 카메라 번호는 다를 수 있음 → USB 위치로 |
| ㊷ | 여러 도구(Claude·Codex)로 나눠 일할 땐 `git log --all` 먼저 |