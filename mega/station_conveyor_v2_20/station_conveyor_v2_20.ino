// v2.20 (12-05): ① 로봇팔2 들어올리기를 천천히·관절 같이 (어깨·팔꿈치·손목이 동시에 도착 → 건전지가 덜 기울어 퍽에서 안 놓침, rlift80) ② 측정기 IR 이 퍽 하나를 두 번 감지하던 것 — 빈 벨트 확인 0.1 → 0.5초 ③ 들어올리기 전에 x / 비상정지면 전자석도 끔 ④ 집는 자리에서 전자석 켠 뒤 손목을 앞뒤로 5도씩 천천히 1번 흔들어 건전지에 잘 붙인 다음 들어올림 (rwig5, rwig0 = 안 흔듦)
// v2.19 (12-05 확정, 실물 시험 OK): 로봇팔2 가 집을 때 벨트를 잠깐 멈춤 — IR 이 건전지 잡으면 전자석 밑까지 더 보내고 멈춤 → 집어 올림 → 벨트 다시 출발. rstop0 = 예전처럼 안 멈춤, rgap800 = 멈추는 위치
// 측정 스테이션 + 컨베이어 + 로봇팔2 (Mega) v2.18 : YOLO 재분류 퍽은 로봇팔2 가 앞 퍽 분류 끝낸 뒤 50 (그동안 속도 그대로, 게이트 열어 둠) / v2.17 : 측정 끝난 퍽이 로봇팔2 로 가는 동안 200 유지 (뒤 퍽 YOLO 판정은 로봇팔2 가 잡은 뒤 50) / v2.16 : 로봇팔2(servo_center90 v8, 11-25 실물 테스트 OK)를 합침 — 벨트는 안 멈추고 도착 IR(A5)이 건전지 잡으면 결과대로 박스에 넣음
//   결과 대기열: 측정 끝난 퍽(정상 → 정상 박스, 전압불량 → 전압불량 칸), YOLO 외관불량 → 외관불량 칸, 재분류는 게이트로 빠져서 안 넣음
//   컨베이어 펄스 Timer3 → Timer2 (Servo 라이브러리가 Timer1·3·4·5 인터럽트를 잡아서) / 로봇팔 명령은 앞에 r (r0, r1, rt ng ...)
// v2.15 : 등급 정상 / 전압불량 / 재분류 (B 없앰) — 정상 = 개방 1.50V↑ + 부하 1.40V↑ + 내부저항 0.9Ω↓ (11-25 0.8 → 0.9), 내부저항 3Ω 넘으면 접촉 의심 재분류, 접촉 불량·부하 안 걸림도 재분류(게이트) / v2.14 : 재분류면 벨트 50 을 13초, 게이트 50도 9초 유지 (11-25 실물 테스트 값) — YOLO 재분류·측정 재분류 둘 다 같은 시간, x 누르면 게이트도 0도로 / v2.13 : 게이트 서보를 Timer4 하드웨어 PWM(D7=OC4B)으로 — 벨트가 빠를 때 50도가 90도 가까이 가던 것 / v2.12 : 재분류 게이트 2초 뒤 작동 / v2.11 : 조명 LED 링(D8, 흰색) 추가 — 시작하면 켜짐, l100 / lon / loff / 측정 뒤 로봇팔2 쪽 속도 150 → 200 / v2.10 : 재분류 게이트를 늦게 작동 (YOLO 재분류 = 측정기 IR 지난 뒤, 측정 재분류 = 측정 끝나고 벨트 출발 뒤) / v2.9 : 게이트 평소 0도 / 구간별 속도 (기본 200 → YOLO 끝 yok 50 → 측정 → 로봇팔2 쪽 / 재분류 50) + YOLO 외관불량(yng)은 측정 건너뛰고 바로 불량으로, YOLO 재분류(yre)는 측정 건너뛰고 게이트 / v2.8 : 결과가 재분류면 게이트 서보(D7) 50도 → 일정 시간 뒤 0도로 / 부하 걸어도 전압이 안 떨어지면 "부하 안 걸림" (내부저항 0 → A 로 잘못 판정 방지) / v2.7 : INA219(0x40)로 전류 직접 측정 (없으면 v2.6 계산 방식) / v2.6 : 전류를 A0-GND ÷ 부하저항으로 계산 (GND 선 저항 오차 제거) / v2.5 : 예열 부하(0.3초 걸고 0.3초 쉼) 후 측정 — 새 건전지 첫 측정만 내부저항 높게 나오던 것 / v2.4 : 부하 10Ω 1개 (전류 약 150mA) / v2.3 : 진단 gnd(A0·A1 GND 기준 따로) 추가 / v2.2 : 진단 명령 L(실린더로 눌러 부하 10초)·LL(부하만 10초) 추가 / v2.1 : 센서 오감지 수정, cal/calp, 부하전압 0 처리, 접촉 오차 감안 판정
// 컨베이어: TB6600 PUL- 52, DIR- 50 / 릴레이 S 48 / 비상정지 NC 46
// 측정: 실린더 L298N IN1 23, IN2 22 / 부하 MOSFET 9 / ADS1115 SDA 20, SCL 21 / INA219 0x40 (SDA·SCL 같이) / TCRT5000 AO A2
// 재분류 게이트 서보 D7 / 조명 LED 링 D8
// 로봇팔2: 바닥 D4, 어깨 D5, 팔꿈치 D6, 손목 D12 (서보 전원 외부 5V 3A↑, GND 공통) / 전자석 L298N IN3 D10, IN4 D11 / 도착 IR TCRT5000 AO A5 (기본, < 950 = 건전지), DO D27 (rirdo 로 바꿀 수 있음)
#include <Wire.h>
#include <Adafruit_NeoPixel.h>
#include <Servo.h>
#include <EEPROM.h>

// ===== 조명 (v2.11) — SZH-LD088 LED 링 24구, DIN D8, 흰색만 =====
const byte LED_PIN = 8;
const uint16_t LED_COUNT = 24;
uint8_t lightLevel = 100;          // 밝기 0~255 (켜질 때 기본)
bool lightOn = true;               // 시작하면 켜짐 (YOLO 카메라용)
Adafruit_NeoPixel ring(LED_COUNT, LED_PIN, NEO_GRB + NEO_KHZ800);

void applyLight() {                // 바꿀 때만 부름 (보내는 0.7ms 동안 벨트 펄스가 잠깐 멈춤)
  ring.setBrightness(lightOn ? lightLevel : 0);
  ring.fill(ring.Color(255, 255, 255));
  ring.show();
}

// ===== 재분류 게이트 서보 — D7, Timer4 하드웨어 PWM 으로 펄스 =====
const byte GATE_PIN = 7;
const int GATE_HOME = 0;                       // 평소 각도 (11-25: 5도 → 0도)
const int GATE_RESORT = 50;                    // 재분류일 때 각도
const unsigned long GATE_DELAY_MS = 2000;      // 2초 — 퍽이 측정기 IR 을 지나거나(YOLO 재분류) 측정 끝나고 벨트 출발한 뒤(측정 재분류) 이만큼 있다가 게이트 작동
const unsigned long GATE_OPEN_MS = 9000;       // 9초 — 게이트가 50도에 도착(+0.4초 잡아 줌)한 뒤 이만큼 열어 뒀다가 0도로 (11-25 테스트 값)
const int GATE_DEG_PER_PULSE = 2;              // 펄스(20ms) 한 번에 움직이는 각도 (클수록 빠름) → 0→50도 약 0.5초
const int GATE_HOLD_PULSES = 20;               // 도착 뒤 20번(0.4초) 더 잡아 주고 신호 끊기 (떨림 방지)
int gateAngle = GATE_HOME;
unsigned long gateOpenUntil = 0;
unsigned long gateOpenAt = 0;                  // 0 이 아니면 이 시각에 게이트 50도로 (GATE_DELAY_MS 뒤 작동 예약)

// ===== 컨베이어 =====
const byte STEP_PIN = 52;     // TB6600 PUL-
const byte DIR_PIN = 50;      // TB6600 DIR-
const byte RELAY_PIN = 48;    // 릴레이 S
const byte BUTTON_PIN = 46;   // 비상정지 NC (평소 LOW, 누르면 HIGH)
const bool DEFAULT_REVERSE = true;           // 기본 역방향 (원래 설정). true/false 둘 다 같은 쪽으로 돌면 TB6600 DIR 배선 확인
// ===== 구간별 벨트 속도 (숫자 작을수록 빠름) =====
const unsigned long SPD_BASE = 200;          // 로봇팔1이 퍽 놓을 때 · YOLO 박스 (기본)
const unsigned long SPD_TO_STATION = 50;     // YOLO 검사 끝 → 전압측정기까지
const unsigned long SPD_AFTER_OK = 200;      // 정상·불량·외관불량 → 로봇팔2 쪽 (11-25: 150 → 200)
const unsigned long SPD_RESORT = 50;         // 재분류 → 게이트로 빠르게
const unsigned long RESORT_SPEED_MS = 13000; // 13초 — 재분류일 때 50 으로 도는 시간 (IR 통과 / 측정 후 벨트 출발부터, 11-25 테스트 값)
const unsigned long AFTER_OK_MS = 4000;      // (v2.17 부터 안 씀 — 아래 HOLD 로 바뀜)
// v2.17 (12-01): 측정 끝난 퍽(정상·전압불량)·YOLO 외관불량 퍽이 로봇팔2 로 가는 동안은 200 유지.
//   그사이 다음 퍽의 YOLO 판정(yok/yng/yre)이 와도 50 으로 안 바꾸고 미뤄 둠 → 로봇팔2 IR 이 건전지 잡거나 HOLD_MAX_MS 지나면 50 으로
//   (전에는 측정 끝나고 출발한 퍽이 뒤 퍽의 yok 때문에 갑자기 빨라졌음)
// v2.18 (12-02): YOLO 재분류(극성 반대) 퍽 — 로봇팔2 쪽으로 가는 퍽이 남아 있으면 벨트 200 그대로,
//   로봇팔2 가 그 퍽 분류 끝내면(동작 끝) 그때 50. 게이트는 측정기 IR 지나고 2초 뒤 열어서 그동안 계속 열어 둠
bool resortWait = false;
unsigned long resortWaitUntil = 0;
const unsigned long RESORT_WAIT_MAX_MS = 60000;   // 60초 — 로봇팔2 가 못 잡아도 이만큼 지나면 50
bool holdForArm2 = false;                    // 12-02: 기본 끔 — 다음 퍽 YOLO 판정이 나오면 바로 50 (앞 퍽은 다음 퍽 측정 때 같이 멈췄다가 200 으로 로봇팔2 로). hold1 / hold0 으로 켜고 끔
const unsigned long HOLD_MAX_MS = 60000;     // 60초 — 로봇팔2 가 못 잡아도 이만큼 지나면 미뤄 둔 50 적용 (12-01: 15초는 측정기→로봇팔2 보다 짧아서 중간에 빨라졌음)
bool holdSlow = false, pendingFast = false;
unsigned long holdUntil = 0;
const char* pendingWhy = "";
unsigned long speedBackAt = 0;
bool yoloResort = false;                     // YOLO 가 재분류라고 한 퍽 → 측정 건너뜀, 게이트로
bool yoloNg = false;                         // YOLO 외관불량 → 측정 건너뜀, 바로 불량(로봇팔2)으로
unsigned long stepUs = SPD_BASE;             // 벨트 속도 (클수록 느림)
const unsigned long START_US = 2000, RAMP_MS = 800, DRIVER_STARTUP_MS = 300;
const unsigned long MIN_US = 30, MAX_US = 5000;

// ===== 측정 =====
constexpr uint8_t ADS_ADDR = 0x48;
constexpr uint16_t ADS_CFG = 0x8583;   // A0−A1 차동, ±2.048V, 단발
constexpr float LSB = 2.048 / 32768.0;
constexpr uint8_t LOAD_PIN = 9;
constexpr float LOAD_OHMS = 20.0;      // 12-02: 10Ω → 20Ω (10Ω 에선 새 건전지가 접촉 저항 때문에 1.5~1.9Ω 으로 나와 전압불량, 20Ω 에선 새 0.5Ω / 쓴 0.36Ω). 11/24: 3.4Ω 은 A1 이 -0.3V 넘게 내려가 안 됨
constexpr int LOAD_MS = 400;
constexpr int PRE_MS = 300;        // v2.5 예열 부하 시간
constexpr int PRE_REST_MS = 300;   // 예열 뒤 쉬는 시간

// ===== INA219 (전류, v2.7) : Vin+ = force 브러시 선, Vin− = 10Ω, SDA/SCL 은 ADS 와 같이 =====
constexpr uint8_t INA_ADDR = 0x40;
constexpr float INA_SHUNT = 0.1;       // 모듈 션트 저항 R100 = 0.1Ω
constexpr uint16_t INA_CFG = 0x09E7;   // 16V, ±80mV(최대 800mA), 16번 평균, 연속
bool inaOk = false;

// ===== 실린더 =====
constexpr uint8_t IN1 = 23, IN2 = 22;
constexpr unsigned long HOME_MS = 4000, MAX_DOWN_MS = 3500, UP_EXTRA_MS = 300, SETTLE_MS = 200;
unsigned long overMs = 400;   // 닿은 뒤 더 누르는 시간 (클수록 세게 누름, over400 처럼 바꿀 수 있음. 원래 300)

// ===== 판단 기준 =====
constexpr float CONTACT_V = 0.3;
constexpr float REV_V = -0.08;
constexpr int HITS = 5;
// v2.15 등급: 정상 / 전압불량 / 재분류 (B 등급 없앰, 11-25)
//   새 건전지 실측 (10Ω 부하, 약 125mA): 개방 1.60V · 부하 1.54V · 내부저항 0.30~0.43Ω
//   다 쓴 건전지 실측: 개방 1.28V · 부하 1.15V · 내부저항 1.15~1.18Ω
constexpr float V_OK = 1.50;        // 개방전압(부하 없을 때) 이 이상이어야 정상
constexpr float VL_OK = 1.40;       // 10Ω 부하 걸었을 때 전압 이 이상이어야 정상 (1.50V 건전지가 0.8Ω 이면 약 1.39V)
constexpr float RI_OK = 0.9;        // 내부저항 이 이하여야 정상 (11-25: 0.8 → 0.9, 새 건전지가 접촉 따라 0.63~0.86Ω 나와서)
constexpr float RI_CONTACT = 3.0;   // 전압은 좋은데 내부저항이 이보다 크면 접촉 의심 → 재분류(다시 재기)

// ===== 퍽 센서 =====
constexpr uint8_t IR_AO = A2;
int irOn = 600;    // 이보다 작으면 퍽 있음 (12-02 실측: 퍽 가운데 520, 다가올 때 570 → 600)
int irOff = 800;   // 이보다 크면 퍽 없음 (12-02 실측: 빈 벨트 900 → 800)
int calEmptyMin = -1;   // cal 로 잰 빈 벨트 최솟값
constexpr unsigned long IR_STABLE_MS = 30;     // 12-02: 퍽 있음 확인 100 → 30ms (로봇팔2 IR 처럼) — 벨트 50 에서 확인하는 동안 퍽이 움직여 멈추는 위치가 들쭉날쭉했음
constexpr unsigned long IR_CLEAR_MS = 500;     // 12-05 v2.20: 100 → 500ms — 퍽이 지나가는 중에 0.1초만 비어 보여도 지나간 걸로 보고, 같은 퍽을 새 퍽으로 한 번 더 감지했음
unsigned long posMs = 0;                       // 감지 후 벨트를 더 보내는 시간 (헤드 밑 중앙 맞추기)
constexpr unsigned long STOP_WAIT_MS = 500;    // 벨트 멈춘 뒤 측정 전 대기

// ===== 상태 =====
volatile bool stepping = false;
bool beltRun = false, motorOn = false, estop = false, lastButton = false;
bool reverse = DEFAULT_REVERSE;
unsigned long relayAt = 0;
bool autoMode = false, waitLeave = false;
int puckCount = 0;
String inLine = "";

void armService();   // 로봇팔2 (아래) — service() 에서 계속 부름

// ───────── 컨베이어 (v2.16: Timer3 → Timer2) ─────────
// Servo 라이브러리(로봇팔2)가 Timer1·3·4·5 인터럽트를 다 잡아서 Timer2(8비트)로 펄스. 속도에 맞는 분주비를 골라 씀
// v2.19: travelLeft = 로봇팔2 IR 이 건전지를 잡은 뒤 더 보낼 펄스 수 (시간이 아니라 거리라서 벨트 속도가 50 이든 200 이든 같은 자리에 멈춤)
volatile uint16_t travelLeft = 0;
volatile bool beltHold = false;              // true = 로봇팔2 가 집는 중이라 펄스만 멈춤 (릴레이는 켜 둠 → 벨트가 안 밀림)
unsigned long beltHoldAt = 0;
ISR(TIMER2_COMPA_vect) {
  if (!stepping || beltHold) return;
  digitalWrite(STEP_PIN, !digitalRead(STEP_PIN));
  if (travelLeft && --travelLeft == 0) beltHold = true;
}

void setStepInterval(unsigned long us) {
  static const uint16_t PS[] = {8, 32, 64, 128, 256, 1024};
  for (uint8_t k = 0; k < 6; k++) {
    unsigned long t = us * 16UL / PS[k];
    if (t <= 256) {
      noInterrupts();
      TCCR2A = _BV(WGM21);                         // CTC
      TCCR2B = k + 2;                              // CS22..CS20: 2=8, 3=32, 4=64, 5=128, 6=256, 7=1024
      OCR2A = t - 1;
      if (TCNT2 > OCR2A) TCNT2 = 0;
      interrupts();
      return;
    }
  }
}

void timerInit() { setStepInterval(START_US); TIMSK2 |= _BV(OCIE2A); }

void setDir(bool rev) { reverse = rev; digitalWrite(DIR_PIN, rev ? LOW : HIGH); }

void motorStop() {
  stepping = false; motorOn = false;
  digitalWrite(STEP_PIN, HIGH);
  digitalWrite(RELAY_PIN, LOW);
  digitalWrite(LED_BUILTIN, LOW);
}

void driveBelt() {
  if (!beltRun || estop) { if (motorOn) motorStop(); return; }
  unsigned long now = millis();
  if (!motorOn) {
    digitalWrite(RELAY_PIN, HIGH);
    digitalWrite(LED_BUILTIN, HIGH);
    relayAt = now; motorOn = true;
    setStepInterval(START_US);
  }
  unsigned long t = now - relayAt;
  if (t < DRIVER_STARTUP_MS) return;
  t -= DRIVER_STARTUP_MS;
  if (beltHold) { relayAt = now - DRIVER_STARTUP_MS; return; }   // v2.19: 로봇팔2 가 집는 중 (다시 출발할 때 천천히 빨라지게)
  stepping = true;
  unsigned long us = (t >= RAMP_MS || stepUs >= START_US) ? stepUs
                   : START_US - (START_US - stepUs) * t / RAMP_MS;
  static unsigned long lastUs = 0;
  if (us != lastUs) { lastUs = us; setStepInterval(us); }
}

// v2.19: 로봇팔2 가 들어올린 뒤(또는 중단) 벨트 다시 출발. 멈춰 있던 시간만큼 게이트·속도 시간도 미룸
void beltResume() {
  noInterrupts(); travelLeft = 0; bool was = beltHold; interrupts();
  if (!was) return;
  unsigned long d = beltHoldAt ? millis() - beltHoldAt : 0;
  if (speedBackAt) speedBackAt += d;
  if (gateOpenAt) gateOpenAt += d;
  if (gateOpenUntil) gateOpenUntil += d;
  beltHoldAt = 0;
  setStepInterval(START_US);
  relayAt = millis() - DRIVER_STARTUP_MS;
  beltHold = false;
}

// ───────── 실린더 ─────────
void stopCyl() { digitalWrite(IN1, LOW);  digitalWrite(IN2, LOW); }
void upCyl()   { digitalWrite(IN1, HIGH); digitalWrite(IN2, LOW); }
void downCyl() { digitalWrite(IN1, LOW);  digitalWrite(IN2, HIGH); }

// ───────── 비상정지 + 벨트 + 로봇팔2 (무엇을 하든 계속 부름) ─────────
void service() {
  bool pressed = digitalRead(BUTTON_PIN) == HIGH;
  if (pressed != lastButton) {
    lastButton = pressed;
    if (pressed) {
      estop = true;
      stopCyl(); digitalWrite(LOAD_PIN, LOW);
      Serial.println(F("비상정지!"));
    } else Serial.println(F("버튼 풀림 (reset 으로 해제)"));
  }
  driveBelt();
  armService();   // v2.16: 측정·게이트 동작 중에도 로봇팔2 계속 움직임
}

// 기다리는 동안에도 비상정지·벨트 처리. 비상정지면 false
bool waitMs(unsigned long ms) {
  unsigned long t0 = millis();
  while (millis() - t0 < ms) { service(); if (estop) return false; }
  return true;
}

// ───────── 구간별 속도 ─────────
void setSpeed(unsigned long us, unsigned long backMs, const char* why) {   // backMs 뒤 기본 속도로 (0 이면 그대로)
  stepUs = us;
  speedBackAt = backMs ? millis() + backMs : 0;
  if (backMs && speedBackAt == 0) speedBackAt = 1;
  Serial.print(F("벨트 속도 ")); Serial.print(us); Serial.print(F("us (")); Serial.print(why); Serial.println(F(")"));
}

// YOLO 판정으로 50 으로 바꿀 때: 로봇팔2 쪽으로 가는 퍽이 있으면 미룸
void requestFast(unsigned long us, const char* why) {
  if (holdForArm2 && holdSlow) {
    pendingFast = true; pendingWhy = why;
    Serial.print(F("벨트 200 유지 (로봇팔2 쪽 퍽 지나는 중) — ")); Serial.print(why); Serial.println(F(" 은 그다음에 50"));
    return;
  }
  setSpeed(us, 0, why);
}

void startHold(const char* why) {         // 측정 끝난 퍽 출발 / YOLO 외관불량 퍽 통과 → 200 유지 시작
  setSpeed(SPD_AFTER_OK, 0, why);
  holdSlow = true; holdUntil = millis() + HOLD_MAX_MS;
}

void releaseHold(const __FlashStringHelper* why) {   // 로봇팔2 가 건전지 잡음 / 시간 다 됨 → 미뤄 둔 50 적용
  if (!holdSlow) return;
  holdSlow = false;
  Serial.print(F("200 유지 끝 (")); Serial.print(why); Serial.println(F(")"));
  if (pendingFast) { pendingFast = false; setSpeed(SPD_TO_STATION, 0, pendingWhy); }
}

void releaseResortWait(const __FlashStringHelper* why) {   // 로봇팔2 분류 끝 / 60초 → 재분류 퍽 50 으로
  if (!resortWait) return;
  resortWait = false;
  Serial.print(F("재분류 대기 끝 (")); Serial.print(why); Serial.println(F(")"));
  if (yoloResort) setSpeed(SPD_RESORT, 0, "YOLO 재분류 → 측정기 지나 게이트까지");   // 아직 측정기 IR 전
  else {
    setSpeed(SPD_RESORT, RESORT_SPEED_MS, "재분류 → 게이트");
    if (gateOpenUntil) { gateOpenUntil = millis() + GATE_OPEN_MS; if (gateOpenUntil == 0) gateOpenUntil = 1; }   // 열려 있으면 지금부터 9초
  }
}

void speedService() {
  if (beltHold) return;              // v2.19: 벨트가 멈춰 있는 동안은 시간 안 셈
  if (resortWait && (long)(millis() - resortWaitUntil) >= 0) releaseResortWait(F("60초 지남"));
  if (holdSlow && (long)(millis() - holdUntil) >= 0) releaseHold(F("60초 지남"));
  if (speedBackAt && (long)(millis() - speedBackAt) >= 0) {
    speedBackAt = 0;
    stepUs = SPD_BASE;
    Serial.print(F("벨트 속도 ")); Serial.print(SPD_BASE); Serial.println(F("us (기본 — 로봇팔1·YOLO)"));
  }
}

bool isResort(const char* g) { return strncmp(g, "재분류", strlen("재분류")) == 0; }

// ───────── 측정 ─────────
float readCfg(uint16_t cfg) {          // ADS1115 한 번 읽기 (cfg = 채널 설정)
  Wire.beginTransmission(ADS_ADDR);
  Wire.write(0x01); Wire.write(cfg >> 8); Wire.write(cfg & 0xFF);
  Wire.endTransmission();
  delay(9);
  Wire.beginTransmission(ADS_ADDR); Wire.write(0x00); Wire.endTransmission();
  Wire.requestFrom(ADS_ADDR, (uint8_t)2);
  int16_t raw = (Wire.read() << 8) | Wire.read();
  service();
  return raw * LSB;
}

float readV() { return readCfg(ADS_CFG); }   // A0−A1 (건전지 전압)

// 진단용: 각 입력을 GND 기준으로 따로 읽기 (±2.048V, 단발)
constexpr uint16_t CFG_A0_GND = 0xC583;   // A0 − GND
constexpr uint16_t CFG_A1_GND = 0xD583;   // A1 − GND
float avgCfg(uint16_t cfg, int n) { float s = 0; for (int i = 0; i < n; i++) s += readCfg(cfg); return s / n; }

float avgV(int n) {
  float s = 0;
  for (int i = 0; i < n; i++) s += readV();
  return s / n;
}

void groundCheck() {   // gnd: 부하 끈 상태 / 켠 상태에서 A0·A1 을 GND 기준으로 따로 봄
  Serial.println(F("GND 점검: A1 이 부하 켰을 때 -0.2V 아래로 내려가면 GND 쪽 선 저항 문제"));
  for (int on = 0; on <= 1; on++) {
    digitalWrite(LOAD_PIN, on ? HIGH : LOW);
    if (!waitMs(on ? LOAD_MS : 50)) { digitalWrite(LOAD_PIN, LOW); return; }
    float a0 = avgCfg(CFG_A0_GND, 3), a1 = avgCfg(CFG_A1_GND, 3), d = avgV(3);
    Serial.print(on ? F("  부하 켬 : ") : F("  부하 끔 : "));
    Serial.print(F("A0-GND ")); Serial.print(a0, 4);
    Serial.print(F(" V   A1-GND ")); Serial.print(a1, 4);
    Serial.print(F(" V   A0-A1 ")); Serial.print(d, 4); Serial.println(F(" V"));
  }
  digitalWrite(LOAD_PIN, LOW);
}

bool i2cFound(uint8_t a) { Wire.beginTransmission(a); return Wire.endTransmission() == 0; }

void inaInit() {
  inaOk = i2cFound(INA_ADDR);
  if (!inaOk) return;
  Wire.beginTransmission(INA_ADDR);
  Wire.write(0x00); Wire.write(INA_CFG >> 8); Wire.write(INA_CFG & 0xFF);
  Wire.endTransmission();
}

float inaAmps() {   // 션트 전압 레지스터 (1 = 10uV) ÷ 0.1Ω
  Wire.beginTransmission(INA_ADDR); Wire.write(0x01); Wire.endTransmission();
  Wire.requestFrom(INA_ADDR, (uint8_t)2);
  int16_t raw = (Wire.read() << 8) | Wire.read();
  service();
  return raw * 0.00001 / INA_SHUNT;
}

float avgInaAmps(int n) {
  float s = 0;
  for (int k = 0; k < n; k++) { delay(9); s += inaAmps(); }   // 9ms 마다 새 값
  return s / n;
}

// ───────── 재분류 게이트 서보 (v2.13: Timer4 하드웨어 PWM) ─────────
// D7 = Mega 의 OC4B 핀 → Timer4 가 20ms 마다 정확한 펄스를 만듦 (인터럽트 안 씀 → Servo 라이브러리와 안 부딪힘)
void gateHwInit() {
  pinMode(GATE_PIN, OUTPUT); digitalWrite(GATE_PIN, LOW);
  TCCR4A = _BV(WGM41);                         // 모드 14 (Fast PWM, TOP = ICR4), 처음엔 핀 연결 안 함
  TCCR4B = _BV(WGM43) | _BV(WGM42) | _BV(CS41);  // 8분주 → 1틱 0.5us
  ICR4 = 39999;                                // 40000틱 = 20ms
  OCR4B = 0;
}

void gateWrite(int angle) {        // 0도 544us ~ 180도 2400us (Servo 라이브러리와 같은 범위)
  unsigned int us = 544 + (unsigned long)angle * (2400 - 544) / 180;
  OCR4B = us * 2;
  TCCR4A |= _BV(COM4B1);                       // 핀에 펄스 내보내기
}

void gateRelease() {               // 신호 끊기 (떨림 방지)
  TCCR4A &= ~_BV(COM4B1);
  digitalWrite(GATE_PIN, LOW);
}

void gatePulse(int angle) {        // 각도 맞추고 20ms (펄스 한 번) 기다림
  gateWrite(angle);
  waitMs(20);
}

void gateTo(int target) {          // 천천히 이동 → 0.4초 잡아 주고 → 신호 끊기
  target = constrain(target, 0, 180);
  while (gateAngle != target && !estop) {
    int d = target - gateAngle;
    gateAngle += constrain(d, -GATE_DEG_PER_PULSE, GATE_DEG_PER_PULSE);
    gatePulse(gateAngle);
  }
  for (int k = 0; k < GATE_HOLD_PULSES && !estop; k++) gatePulse(gateAngle);
  gateRelease();
  Serial.print(F("재분류 게이트 g")); Serial.println(gateAngle);
}

void gateScheduleOpen() {          // 2초 뒤 50도 → 9초 열어 둠 → 0도
  gateOpenUntil = 0;
  gateOpenAt = millis() + GATE_DELAY_MS;
  if (gateOpenAt == 0) gateOpenAt = 1;
  Serial.print(F("재분류 게이트: ")); Serial.print(GATE_DELAY_MS / 1000.0, 1); Serial.print(F("초 뒤 50도, "));
  Serial.print(GATE_OPEN_MS / 1000.0, 1); Serial.println(F("초 유지"));
}

void gateService() {               // 예약 시각 되면 50도, 열린 뒤 시간 지나면 0도로
  if (beltHold) return;              // v2.19: 벨트가 멈춰 있는 동안은 시간 안 셈
  if (gateOpenAt && (long)(millis() - gateOpenAt) >= 0) {
    gateOpenAt = 0;
    gateTo(GATE_RESORT);
    gateOpenUntil = millis() + GATE_OPEN_MS;
    if (gateOpenUntil == 0) gateOpenUntil = 1;
  }
  if (gateOpenUntil && !resortWait && (long)(millis() - gateOpenUntil) >= 0) { gateOpenUntil = 0; gateTo(GATE_HOME); }   // v2.18: 재분류 대기 중엔 계속 열어 둠
}

// 센서 4번 읽어 평균 (모터·릴레이 잡음 줄이기)
int readIR() {
  long s = 0;
  for (int k = 0; k < 4; k++) s += analogRead(IR_AO);
  return s / 4;
}

bool irStable(bool wantPuck) {
  unsigned long t0 = millis();
  while (millis() - t0 < (wantPuck ? IR_STABLE_MS : IR_CLEAR_MS)) {
    int a = readIR();
    if (wantPuck ? (a >= irOn) : (a <= irOff)) return false;
    if (!waitMs(wantPuck ? 2 : 5)) return false;
  }
  return true;
}

void home() {
  Serial.println(F("초기화: 실린더 끝까지 올림"));
  upCyl(); waitMs(HOME_MS); stopCyl();
}

unsigned long lowerUntilContact() {
  downCyl();
  unsigned long t0 = millis();
  int hits = 0;
  float v = 0;
  while (millis() - t0 < MAX_DOWN_MS && !estop) {
    v = readV();
    if (v > CONTACT_V || v < REV_V) { if (++hits >= HITS) break; }
    else hits = 0;
  }
  if (estop) { stopCyl(); return 0; }
  if (hits < HITS) {
    stopCyl();
    unsigned long t = millis() - t0;
    upCyl(); waitMs(t + UP_EXTRA_MS); stopCyl();
    return 0;
  }
  unsigned long tc = millis() - t0;
  waitMs(overMs);
  stopCyl();
  Serial.print(F("접촉 ")); Serial.print(tc); Serial.print(F(" ms  (감지 전압 "));
  Serial.print(v, 3); Serial.println(F(" V)"));
  return tc + overMs;
}

void raise(unsigned long downMs) { upCyl(); waitMs(downMs + UP_EXTRA_MS); stopCyl(); }

const char* measure() {
  float voc = avgV(10);
  Serial.print(F("개방전압 ")); Serial.print(voc, 4); Serial.println(F(" V"));
  if (voc < REV_V)     return "재분류(거꾸로)";
  if (voc < CONTACT_V) return "재분류(접촉 불량)";

  // 예열 부하: 새 건전지는 처음 부하 때만 전압이 크게 떨어짐 → 한 번 걸었다 빼고 다시 잼
  digitalWrite(LOAD_PIN, HIGH);
  bool ok = waitMs(PRE_MS);
  digitalWrite(LOAD_PIN, LOW);
  if (!ok || !waitMs(PRE_REST_MS) || estop) return "비상정지";
  float voc2 = avgV(10);
  Serial.print(F("예열 후 개방전압 ")); Serial.print(voc2, 4); Serial.println(F(" V"));

  digitalWrite(LOAD_PIN, HIGH);
  ok = waitMs(LOAD_MS);
  float vl = ok ? avgV(5) : 0;
  float va0 = ok ? avgCfg(CFG_A0_GND, 5) : 0;   // v2.6 부하 저항 쪽 전압 (+단자 ~ GND) → 전류 계산용
  float ina = (ok && inaOk) ? avgInaAmps(5) : 0; // v2.7 INA219 로 잰 전류
  digitalWrite(LOAD_PIN, LOW);
  if (!ok || estop) return "비상정지";

  if (vl < 0.05) {   // 부하를 걸었더니 전압이 0 → 내부저항 계산 불가 (inf 방지)
    Serial.print(F("부하전압 ")); Serial.print(vl, 4);
    Serial.println(F(" V → 부하 걸면 전압이 0 (+쪽 브러시/측정선 접촉 또는 완전 방전 의심)"));
    return voc < V_OK ? "전압불량" : "재분류(접촉 불량, 부하전압 0)";
  }
  // 전류 = A0-GND ÷ 부하저항 (GND 쪽 선·판 저항이 빠져서 더 정확). 값이 이상하면 예전 방식
  float iCalc = (va0 > 0.05 && va0 < 2.0) ? va0 / LOAD_OHMS : vl / LOAD_OHMS;
  float i = iCalc;
  bool useIna = false;
  if (inaOk) {
    if (ina < -0.005) Serial.println(F("INA219 전류가 마이너스 → Vin+ / Vin− 반대로 꽂힘 (값은 그대로 씀)"));
    ina = fabs(ina);
    if (ina > 0.005) { i = ina; useIna = true; }
    else Serial.println(F("INA219 전류 0 → Vin+/Vin− 배선 확인, 계산 전류 사용"));
  }
  if (voc2 - vl < 0.003) {   // v2.8 부하를 켰는데 전압이 안 떨어짐 = 부하 길이 끊김 (내부저항 0 → A 로 잘못 나오는 것 방지)
    Serial.print(F("부하전압 ")); Serial.print(vl, 4);
    Serial.println(F(" V → 부하를 켰는데 전압이 안 떨어짐 (INA·10Ω·MOSFET 길 끊김 의심)"));
    return "재분류(부하 안 걸림)";
  }
  float ri = (voc2 - vl) / i;
  Serial.print(F("부하전압 ")); Serial.print(vl, 4);
  Serial.print(F(" V  전류 ")); Serial.print(i * 1000, 1);
  Serial.print(useIna ? F(" mA(INA219)") : F(" mA(계산)"));
  if (useIna) { Serial.print(F(" [계산 ")); Serial.print(iCalc * 1000, 1); Serial.print(F("]")); }
  Serial.print(F("  내부저항 ")); Serial.print(ri, 3); Serial.println(F(" Ω"));

  // v2.15: 개방전압 1.50V 이상 + 부하전압 1.40V 이상 + 내부저항 0.9Ω 이하 = 정상 (11-25 0.8 → 0.9)
  if (voc < V_OK) return "전압불량";                          // 부하 없을 때 1.50V 미만
  if (ri > RI_CONTACT) return "재분류(접촉 의심)";            // 전압은 좋은데 내부저항이 너무 큼 → 다시 재기
  if (vl < VL_OK || ri > RI_OK) return "전압불량";            // 부하 걸면 전압이 많이 떨어짐 (힘 없는 건전지)
  return "정상";
}

const char* autoCycle() {
  unsigned long t = millis();
  float before = avgV(5);
  Serial.print(F("시작 전 전압 (헤드 떠 있음) ")); Serial.print(before, 3); Serial.println(F(" V"));
  if (before > CONTACT_V || before < REV_V) {
    Serial.println(F("헤드가 떠 있는데 전압이 잡힘 → 배선 확인. 중단"));
    return "중단";
  }
  unsigned long down = lowerUntilContact();
  if (down == 0 && !estop) {
    Serial.println(F("접촉 실패 → 한 번 더"));
    down = lowerUntilContact();
  }
  if (estop) { Serial.println(F("결과: 비상정지로 중단")); return "비상정지"; }
  if (down == 0) { Serial.println(F("결과: 재분류(접촉 실패)")); return "재분류(접촉 실패)"; }

  waitMs(SETTLE_MS);
  const char* grade = measure();
  raise(down);
  Serial.print(F("결과: ")); Serial.print(grade);
  Serial.print(F("   (걸린 시간 ")); Serial.print((millis() - t) / 1000.0, 1); Serial.println(F(" 초)"));
  return grade;
}

// 결과가 "재분류…" 면 2초 뒤 게이트 50도(9초 유지), 아니면 0도 (벨트 출발 직전에 부름)
void routeGate(const char* grade) {
  if (isResort(grade)) {
    gateScheduleOpen();
  } else {
    gateOpenAt = 0;
    if (gateAngle != GATE_HOME) { gateOpenUntil = 0; gateTo(GATE_HOME); }
  }
}

void watch() {
  for (int k = 0; k < 30; k++) {
    Serial.print(F("전압 ")); Serial.print(readV(), 3);
    Serial.print(F(" V   센서 ")); Serial.println(readIR());
    if (!waitMs(90)) return;
  }
}

// ═══════════════════════ 로봇팔2 (v2.16 — servo_center90 v8 에서 가져옴, 11-25 실물 테스트 값) ═══════════════════════
// 벨트는 안 멈춤. 팔은 초기 자세(0)에서 대기 → 도착 IR(A5)이 건전지 잡으면 전자석 켜고 집기 위치(1)로 → 빠르게 들어올리기
// → (불량) 바닥 70 → 어깨 60 꽉 붙이기 → 바닥 박스 쪽 → 손목 먼저 → 어깨·팔꿈치 → 전자석 끔 → 0
// 측정 중(blocking)에도 service() 에서 armService() 를 불러서 팔이 계속 움직임 (상태 머신, 기다리는 코드 없음)
const uint8_t AN = 4;
const uint8_t APIN[AN]  = {4, 5, 6, 12};
const char    AKEY[AN]  = {'b', 's', 'e', 'w'};
const char*   ANAME[AN] = {"바닥", "어깨", "팔꿈치", "손목"};
const int     ASTART[AN] = {180, 70, 130, 100};   // 11/23 초기 자세 (0)
const int     APICK[AN]  = {180, 68, 148, 90};    // 11-25 집기 위치 (1) (11/23 150 97 → 148 94 → 148 90, 어깨 70 → 68: 살짝 떠서 안 붙을 때가 있어서 조금 더 숙임)
const int     ALIFT[AN]  = {180, 73, 130, 100};   // 11-25 퍽에서 들어올리는 자세 (어깨 70 이면 퍽에 걸려서 73)
const int     AVIA[AN]   = {70, 60, 130, 100};    // 11-25 불량 칸: 바닥 70 (컨베이어 벗어나기) → 어깨 60 (꽉 붙이기)
const int     AVB_MID[AN] = {0, 45, 0, 0};        // 12-01 전압불량 칸: 어깨 45 까지 먼저 낮춤 → 손목 → 어깨 마지막 (어깨 값만 씀)
const int SH_BAN_LO = 90, SH_BAN_HI = 119;        // 11/23 어깨 90~119 지터 → 안 씀 (지나갈 때 건너뜀)
bool ahold[AN] = {false, true, true, false};      // true = 도착해도 계속 힘 줌 (바닥·손목은 0.4초 뒤 신호 끊음)

const unsigned long A_RELEASE_MS = 400;           // 도착하고 이만큼 지나면 신호 끊음 (hold 아닌 것만)
const unsigned long A_STEP_MS = 10;               // 평소 1도당 ms
const unsigned long LIFT_FAST_STEP_MS = 30;       // (v2.20 부터 안 씀) 들어올릴 때 1도당 ms (11-25: 20, 11-26: 30)
unsigned long armLiftMs = 80;                     // 12-05 v2.20: 들어올릴 때 가장 많이 움직이는 관절(팔꿈치 18도)의 1도당 ms → 약 1.4초 (50 → 80, 사용자: 빠르기보다 제대로 분류가 먼저). 어깨·손목은 같이 도착하게 느리게 (rlift)
const unsigned long CARRY_STEP_MS = 50;           // 들고 옆으로·박스로 갈 때 1도당 ms (11-25, 천천히)
const unsigned long GRAB_MS = 600;                // rt (손 테스트) 때 전자석 켜고 기다리는 시간
const unsigned long FIRM_MS = 800;                // 어깨 60 으로 꽉 붙이고 잠깐
const unsigned long DROP_MS = 600;                // 전자석 끄고 건전지가 떨어질 때까지
const unsigned long A_SETTLE_MS = 200;            // 자세 도착 뒤 흔들림 멈출 때까지
unsigned long armDownDelayMs = 500;               // 11-26: 도착 IR 이 잡고 이만큼 기다렸다 집기 위치(1)로 내려감 (rdown)
unsigned long armPosMs = 500;                     // 집기 위치(1)에 내려간 뒤 이만큼 기다렸다 들어올림 (rapos, 11-25: 0 → 300ms, 11-26: 300 → 500ms — 전자석 붙는 시간 여유)

// 도착 IR (TCRT5000) — AO → A5, 로봇팔 맞은편, 건전지 높이, 집기 위치보다 오는 쪽 1cm
const uint8_t ARM_IR = A5;
int armIrOn = 950;                                // AO 모드: 이보다 작으면 건전지 있음, 이상이면 빈 자리 (11-26: 1000 → 950, 센서 옮긴 뒤 건전지 ≈630 / 빈 자리 1023)
// 11-26: DO 모드 — 센서 DO → D27. 초록 LED 가 켜질 때(DO = LOW) 건전지 있음 → LED 와 로봇팔 타이밍이 똑같음, 파란 가변저항으로 맞춤
//   (AO 1000 기준은 너무 예민해서 LED 켜지기 전에 팔이 먼저 움직였음)
const uint8_t ARM_DO = 27;                        // 11-26 실제 배선 D27
bool armIrUseDo = false;                          // 11-26: AO(A5) < 950 기준 (사용자). true = DO(D27, 초록 LED) — rirdo / rirao 로 바꿈
const unsigned long ARM_IR_STABLE_MS = 30;        // 건전지 있음이 이만큼 계속 (벨트 안 멈춰서 짧게)
const unsigned long ARM_CLEAR_MS = 100;           // 빈 자리가 이만큼 계속

// 전자석 — L298N B 채널 (D10 PWM 은 Timer2 라서 벨트와 같이 못 씀 → 항상 최대)
const uint8_t MAG_IN3 = 10, MAG_IN4 = 11;
const unsigned long MAG_RELEASE_MS = 30;          // 끌 때 반대 전류 시간 (남은 자력 빼기)
bool magOn = false;

// v2.19: 집을 때 벨트 멈추기
bool armStopBelt = true;                          // rstop1 = 멈춤, rstop0 = 예전처럼 안 멈추고 집기
unsigned long armGapMs = 800;                     // IR 이 잡은 뒤 건전지가 전자석 밑까지 가는 거리 (벨트 200 일 때 ms). 건전지가 덜 오면 늘리고, 지나치면 줄임 (rgap)

// 박스 자세 — EEPROM 에 저장 (전원 꺼도 남음), 저장 안 했으면 11-25 기본값
const uint8_t NPOSE = 3;                          // 0 정상, 1 전압불량, 2 외관불량
const char*   POSE_KEY[NPOSE]  = {"ok", "vb", "ng"};
const char*   POSE_NAME[NPOSE] = {"정상 박스", "전압불량 칸", "외관불량 칸"};
const int     DEF_POSE[NPOSE][AN] = {{100, 40, 130, 100},    // 정상 박스 ✅ 12-01 고정
                                     {10, 30, 130, 70},      // 전압불량 칸 ✅ 12-01 고정 (바닥 10 → 팔꿈치 → 어깨 45 → 손목 70 → 어깨 30)
                                     {50, 60, 130, 100}};    // 외관불량 칸 ✅ 12-01 고정
const uint16_t EE_MAGIC_ADDR = 0, EE_POSE_ADDR = 2;
const uint16_t EE_MAGIC = 0xA25A;
int pose[NPOSE][AN];
bool poseFromEe[NPOSE];

Servo asv[AN];
int acur[AN], atarget[AN];
bool aattached[AN];
unsigned long alastStep[AN], aarrivedAt[AN];
unsigned long aStepMs = A_STEP_MS;
unsigned long aJointStep[AN] = {0, 0, 0, 0};       // 0 이 아니면 그 관절만 이 간격 (같이 도착하게 맞출 때)

// 결과 대기열 — 측정·YOLO 결과를 퍽 순서대로 쌓아 두고 로봇팔2 IR 이 건전지 잡을 때마다 하나씩 꺼냄
const uint8_t Q_MAX = 8;
uint8_t armQ[Q_MAX], qHead = 0, qCount = 0;
int8_t armDefaultBox = -1;                        // 대기열이 비었을 때: -1 = 안 집음 (11-25: 결과 없는 감지는 오감지라 전압불량으로 잘못 넣던 것), rbox vb 처럼 바꿀 수 있음
bool armOn = true;                                // 로봇팔2 자동 집기 켜기/끄기 (ron / roff)
bool armSolo = false;                             // 11-26 rsolo vb: 측정 없이 벨트(200) + 로봇팔만 — 로봇팔2 IR 이 건전지 잡으면 그 칸으로 (x 로 끝)
bool aWaitClear = true;
unsigned long aIrSince = 0, aIrLast = 0, aClearMsgAt = 0;
int armCount = 0;

void armQueuePush(uint8_t box) {
  if (qCount >= Q_MAX) { Serial.println(F("⚠ 로봇팔2 대기열 가득 참 — 가장 오래된 것 버림")); qHead = (qHead + 1) % Q_MAX; qCount--; }
  armQ[(qHead + qCount) % Q_MAX] = box; qCount++;
  Serial.print(F("로봇팔2 대기열 + ")); Serial.print(POSE_NAME[box]);
  Serial.print(F(" (대기 ")); Serial.print(qCount); Serial.println(F("개)"));
}

int armQueuePop() {
  if (!qCount) return -1;
  uint8_t b = armQ[qHead]; qHead = (qHead + 1) % Q_MAX; qCount--;
  return b;
}

void armQueuePrint() {
  Serial.print(F("로봇팔2 대기열 ")); Serial.print(qCount); Serial.print(F("개: "));
  for (uint8_t k = 0; k < qCount; k++) { Serial.print(POSE_NAME[armQ[(qHead + k) % Q_MAX]]); if (k + 1 < qCount) Serial.print(F(" → ")); }
  Serial.println();
}

bool armBatterySeen(int a) { return armIrUseDo ? (digitalRead(ARM_DO) == LOW) : (a < armIrOn); }

int readArmIR() {
  long s = 0;
  for (uint8_t k = 0; k < 4; k++) s += analogRead(ARM_IR);
  return s / 4;
}

void magnetOn()  { digitalWrite(MAG_IN4, LOW); digitalWrite(MAG_IN3, HIGH); magOn = true; Serial.println(F("전자석 켬")); }
void magnetOff() {
  digitalWrite(MAG_IN3, LOW);
  if (magOn) { digitalWrite(MAG_IN4, HIGH); delay(MAG_RELEASE_MS); }   // 반대 전류 짧게 → 건전지 안 붙어 남게
  digitalWrite(MAG_IN4, LOW);
  magOn = false;
  Serial.println(F("전자석 끔"));
}

bool inBan(uint8_t i, int a) { return i == 1 && a >= SH_BAN_LO && a <= SH_BAN_HI; }

void aAttach(uint8_t i) {
  if (aattached[i]) return;
  asv[i].write(acur[i]);       // attach 전에 지금 각도를 먼저 넣어 둠 → 붙일 때 안 튐
  asv[i].attach(APIN[i]);
  aattached[i] = true;
}

void aMoveTo(uint8_t i, int a, bool quiet = false) {
  a = constrain(a, 0, 180);
  if (inBan(i, a)) { Serial.println(F("어깨 90~119도는 지터가 심해서 안 씀 — 다른 각도로")); return; }
  atarget[i] = a;
  aAttach(i);
  aarrivedAt[i] = (a == acur[i]) ? millis() : 0;
  if (!quiet) { Serial.print(ANAME[i]); Serial.print(F(" → ")); Serial.println(a); }
}

void updateArmServos() {
  unsigned long now = millis();
  for (uint8_t i = 0; i < AN; i++) {
    if (acur[i] != atarget[i]) {
      if (now - alastStep[i] < (aJointStep[i] ? aJointStep[i] : aStepMs)) continue;
      alastStep[i] = now;
      acur[i] += (atarget[i] > acur[i]) ? 1 : -1;
      if (inBan(i, acur[i])) acur[i] = (atarget[i] > acur[i]) ? SH_BAN_HI + 1 : SH_BAN_LO - 1;   // 금지 구간 건너뜀
      asv[i].write(acur[i]);
      if (acur[i] == atarget[i]) aarrivedAt[i] = now;
    } else if (aattached[i] && !ahold[i] && aarrivedAt[i] && now - aarrivedAt[i] > A_RELEASE_MS) {
      asv[i].detach();
      aattached[i] = false;
    }
  }
}

bool armArrived() { for (uint8_t i = 0; i < AN; i++) if (acur[i] != atarget[i]) return false; return true; }

void armPrintNow() {
  Serial.print(F("로봇팔2 현재 "));
  for (uint8_t i = 0; i < AN; i++) { Serial.print(AKEY[i]); Serial.print(atarget[i]); Serial.print(' '); }
  Serial.println(magOn ? F(" [전자석 ON]") : F(""));
}

void loadPoses() {
  uint16_t m; EEPROM.get(EE_MAGIC_ADDR, m);
  for (uint8_t k = 0; k < NPOSE; k++) {
    bool ok = (m == EE_MAGIC);
    if (ok) for (uint8_t i = 0; i < AN; i++) { pose[k][i] = EEPROM.read(EE_POSE_ADDR + k * 4 + i); if (pose[k][i] > 180) ok = false; }
    poseFromEe[k] = ok;
    if (!ok) for (uint8_t i = 0; i < AN; i++) pose[k][i] = DEF_POSE[k][i];
  }
}

void savePose(uint8_t k) {
  for (uint8_t i = 0; i < AN; i++) { pose[k][i] = atarget[i]; EEPROM.update(EE_POSE_ADDR + k * 4 + i, (uint8_t)atarget[i]); }
  uint16_t m; EEPROM.get(EE_MAGIC_ADDR, m);
  if (m != EE_MAGIC) {   // 처음 저장: 다른 칸은 "없음"(255) → 기본값 씀
    for (uint8_t j = 0; j < NPOSE; j++) if (j != k) { for (uint8_t i = 0; i < AN; i++) EEPROM.update(EE_POSE_ADDR + j * 4 + i, 255); poseFromEe[j] = false; }
    EEPROM.put(EE_MAGIC_ADDR, EE_MAGIC);
  }
  poseFromEe[k] = true;
  Serial.print(F("저장: ")); Serial.print(POSE_NAME[k]); Serial.print(F(" = "));
  for (uint8_t i = 0; i < AN; i++) { Serial.print(pose[k][i]); Serial.print(' '); }
  Serial.println();
}

void printPoses() {
  Serial.println(F("── 로봇팔2 자세 (바닥 어깨 팔꿈치 손목) ──"));
  Serial.print(F("  초기 자세(0) : ")); for (uint8_t i = 0; i < AN; i++) { Serial.print(ASTART[i]); Serial.print(' '); } Serial.println();
  Serial.print(F("  집기 위치(1) : ")); for (uint8_t i = 0; i < AN; i++) { Serial.print(APICK[i]); Serial.print(' '); } Serial.println();
  for (uint8_t k = 0; k < NPOSE; k++) {
    Serial.print(F("  ")); Serial.print(POSE_NAME[k]); Serial.print(F(" (")); Serial.print(POSE_KEY[k]); Serial.print(F(") : "));
    for (uint8_t i = 0; i < AN; i++) { Serial.print(pose[k][i]); Serial.print(' '); }
    Serial.println(poseFromEe[k] ? F(" (저장한 값)") : F(" (기본값)"));
  }
}

int poseIndex(String key) {
  key.trim();
  for (uint8_t k = 0; k < NPOSE; k++) if (key == POSE_KEY[k]) return k;
  return -1;
}

// ── 동작 순서 (상태 머신) ──
const uint8_t S_MOVE = 0, S_WAIT = 1, S_MAG_ON = 2, S_MAG_OFF = 3, S_HOLD_ALL = 4, S_HOLD_BACK = 5, S_MOVE_SYNC = 6, S_BELT_STOP = 7, S_BELT_GO = 8;   // 단계 종류
// S_MOVE_SYNC: 여러 관절이 동시에 출발해서 동시에 도착 (가장 많이 움직이는 관절이 spd, 나머지는 그만큼 느리게)
struct AStep { uint8_t type; const int* pos; uint8_t mask; uint16_t spd; uint16_t ms; const char* what; };
const uint8_t A_MAX_STEPS = 30;
AStep aSeq[A_MAX_STEPS];
uint8_t aSeqLen = 0, aSeqPos = 0, aPhase = 0;      // aPhase: 0 = 단계 시작 전, 1 = 움직이는 중, 2 = 기다리는 중
unsigned long aUntil = 0, aSeqStart = 0;
bool aKeepHold[AN];
uint8_t aBox = 0;
int armWiggle = 5;                                // v2.20: 집는 자리에서 손목 흔드는 각도 (0 = 안 흔듦, rwig). 12-05: 5 → 3 → 5 → 10 → 5도 (사용자)
unsigned long armWiggleMs = 167;                  // 12-05: 흔들 때 1도당 ms — 20 은 3도에 0.06초라 너무 빨라서 100 → 사용자: 3도에 0.5초로 → 167. rwigt
uint8_t armWiggleN = 1;                           // 12-05: 앞뒤로 몇 번 흔들지 (rwign, 1~3). 2 → 1번 (사용자)
int awigA[AN], awigB[AN];                         // 손목 +각도 / −각도 자세 (armStart 에서 채움)
uint8_t aLiftPos = 255;                           // v2.20: 들어올리기 단계 번호 (그 전에 멈추면 전자석도 끔)

void aAdd(uint8_t t, const int* p, uint8_t mask, uint16_t spd, uint16_t ms, const char* what) {
  if (aSeqLen < A_MAX_STEPS) aSeq[aSeqLen++] = {t, p, mask, spd, ms, what};
}

// line = true: 라인 자동 (도착 IR 이 잡음, 벨트 계속 돎) — 0 → 전자석 켬 → 1 → 바로 들어올리기
// line = false: rt 손 테스트 — 0 → 1 → 전자석 켬 → 0.6초 → 들어올리기
void armStart(uint8_t box, bool line) {
  aSeqLen = 0; aSeqPos = 0; aPhase = 0; aBox = box; aSeqStart = millis();
  if (line) {
    if (armStopBelt) {
      uint16_t n = armGapMs * 1000UL / SPD_BASE;
      noInterrupts(); travelLeft = n ? n : 1; interrupts();
      aAdd(S_BELT_STOP, nullptr, 0, 0, 0, "전자석 밑까지 보내고 벨트 멈춤");
    } else if (armDownDelayMs) aAdd(S_WAIT, nullptr, 0, 0, armDownDelayMs, "인식 후 기다렸다 내려가기");
    aAdd(S_MAG_ON, nullptr, 0, 0, 0, "전자석 켬");
    aAdd(S_MOVE, APICK, 15, A_STEP_MS, 0, "1/7 집기 위치(1)로");
    if (armPosMs) aAdd(S_WAIT, nullptr, 0, 0, armPosMs, "건전지가 전자석 밑에 올 때까지");
  } else {
    aAdd(S_MOVE, ASTART, 15, A_STEP_MS, 0, "1/7 초기 자세(0)");
    aAdd(S_MOVE, APICK, 15, A_STEP_MS, 0, "2/7 집기 위치(1)");
    aAdd(S_MAG_ON, nullptr, 0, 0, 0, "전자석 켬");
    aAdd(S_WAIT, nullptr, 0, 0, GRAB_MS, "붙을 때까지");
  }
  if (armWiggle > 0) {                                              // v2.20: 손목 앞뒤로 흔들어 전자석을 건전지에 붙임 (손목만 움직임)
    for (uint8_t i = 0; i < AN; i++) { awigA[i] = APICK[i]; awigB[i] = APICK[i]; }
    awigA[3] = constrain(APICK[3] + armWiggle, 0, 180);
    awigB[3] = constrain(APICK[3] - armWiggle, 0, 180);
    for (uint8_t k = 0; k < armWiggleN; k++) {
      aAdd(S_MOVE, awigA, 8, armWiggleMs, 0, "손목 흔들기 +");
      aAdd(S_MOVE, awigB, 8, armWiggleMs, 0, "손목 흔들기 -");
    }
    aAdd(S_MOVE, APICK, 8, armWiggleMs, 0, "손목 원래대로");
  }
  aAdd(S_HOLD_ALL, nullptr, 0, 0, 0, "서보 4개 계속 힘 줌");
  aLiftPos = aSeqLen;
  aAdd(S_MOVE_SYNC, ALIFT, 14, armLiftMs, 0, "3/7 천천히 들어올리기 (어깨·팔꿈치·손목 같이)");
  if (line && armStopBelt) aAdd(S_BELT_GO, nullptr, 0, 0, 0, "집어 올림 → 벨트 다시 출발");
  if (box != 0) {                                                   // 불량 칸 (전압불량, 외관불량)
    aAdd(S_MOVE, AVIA, 1, CARRY_STEP_MS, 0, "4/7 바닥 70 (컨베이어 벗어나기)");
    aAdd(S_MOVE, AVIA, 2, CARRY_STEP_MS, 0, "5/7 어깨 60 (꽉 붙이기)");
    aAdd(S_WAIT, nullptr, 0, 0, FIRM_MS, "꽉 붙이기");
  }
  aAdd(S_MOVE, pose[box], 1, CARRY_STEP_MS, 0, "6/7 바닥 박스 쪽으로");
  // 11-26: 손목을 먼저 펴면 외관불량 칸 위(바닥 60·어깨 60)에서 건전지가 기울어 미끄러져 외관불량 칸으로 떨어졌음
  //   → 어깨·팔꿈치·손목을 같이 움직여서 동시에 도착 (다 기울어질 때쯤 전압불량 칸 위)
  // 11-26 (A): 어깨·팔꿈치 먼저 박스 위로 → 손목은 마지막에 (꺾다가 떨어져도 그 칸 위)
  aAdd(S_MOVE, pose[box], 4, CARRY_STEP_MS, 0, "6/7 팔꿈치 먼저 펴기");          // 11-26: 펴고 → 낮추기
  if (box == 1) aAdd(S_MOVE, AVB_MID, 2, CARRY_STEP_MS, 0, "6/7 어깨 45 까지 먼저 낮추기");   // 12-01 전압불량만: 어깨 45 → 손목 → 어깨 30
  aAdd(S_MOVE, pose[box], 8, CARRY_STEP_MS, 0, "6/7 손목 최종 각도로");      // 11-26: 팔꿈치 → 손목 → 어깨 순서 (사용자)
  aAdd(S_MOVE, pose[box], 2, CARRY_STEP_MS, 0, "6/7 어깨 마지막에 낮추기");
  aAdd(S_MAG_OFF, nullptr, 0, 0, 0, "전자석 끔");
  aAdd(S_WAIT, nullptr, 0, 0, DROP_MS, "떨어질 때까지");
  aAdd(S_HOLD_BACK, nullptr, 0, 0, 0, "서보 원래대로");
  aAdd(S_MOVE, ASTART, 14, A_STEP_MS, 0, "7/7 팔 올리기 (어깨·팔꿈치·손목 먼저)");
  aAdd(S_MOVE, ASTART, 1, A_STEP_MS, 0, "7/7 바닥 돌아오기 (0)");
  Serial.print(F("▶ 로봇팔2: 집기 → ")); Serial.println(POSE_NAME[box]);
}

bool armBusy() { return aSeqLen > 0; }

void armAbort(const __FlashStringHelper* why) {
  if (!armBusy()) return;
  for (uint8_t i = 0; i < AN; i++) atarget[i] = acur[i];
  for (uint8_t i = 0; i < AN; i++) ahold[i] = aKeepHold[i];
  bool beforeLift = aSeqPos < aLiftPos;
  aSeqLen = 0; aStepMs = A_STEP_MS; aLiftPos = 255;
  beltResume();
  if (magOn && beforeLift) magnetOff();      // v2.20: 아직 안 들었으면 전자석 끔 (들고 있으면 떨어지지 않게 그대로)
  for (uint8_t i = 0; i < AN; i++) aJointStep[i] = 0;
  Serial.print(F("■ 로봇팔2 멈춤 (")); Serial.print(why); Serial.println(F(") — 들고 있던 중이면 전자석은 그대로 (필요하면 rm0)"));
}

void armTickSeq() {
  if (estop) { armAbort(F("비상정지")); return; }
  AStep& st = aSeq[aSeqPos];
  unsigned long now = millis();
  if (aPhase == 0) {                       // 단계 시작
    Serial.print(F("  · ")); Serial.println(st.what);
    switch (st.type) {
      case S_MOVE:
        aStepMs = st.spd;
        for (uint8_t i = 0; i < AN; i++) aJointStep[i] = 0;
        for (uint8_t i = 0; i < AN; i++) if (st.mask & (1 << i)) aMoveTo(i, st.pos[i], true);
        aPhase = 1; return;
      case S_MOVE_SYNC: {
        int dmax = 0;
        for (uint8_t i = 0; i < AN; i++) if (st.mask & (1 << i)) dmax = max(dmax, abs(st.pos[i] - acur[i]));
        aStepMs = st.spd;
        for (uint8_t i = 0; i < AN; i++) {
          int d = abs(st.pos[i] - acur[i]);
          aJointStep[i] = ((st.mask & (1 << i)) && d > 0) ? (unsigned long)st.spd * dmax / d : 0;
          if (st.mask & (1 << i)) aMoveTo(i, st.pos[i], true);
        }
        aPhase = 1; return;
      }
      case S_WAIT:   aUntil = now + st.ms; aPhase = 2; return;
      case S_BELT_STOP: aPhase = 3; return;
      case S_BELT_GO: beltResume(); break;
      case S_MAG_ON:  magnetOn(); break;
      case S_MAG_OFF: magnetOff(); break;
      case S_HOLD_ALL:  for (uint8_t i = 0; i < AN; i++) { aKeepHold[i] = ahold[i]; ahold[i] = true; aAttach(i); } break;
      case S_HOLD_BACK: for (uint8_t i = 0; i < AN; i++) { ahold[i] = aKeepHold[i]; if (!ahold[i]) aarrivedAt[i] = now; } break;
    }
  } else if (aPhase == 1) {                // 움직이는 중 → 도착하면 0.2초 흔들림 멈춤
    if (!armArrived()) return;
    aUntil = now + A_SETTLE_MS; aPhase = 2; return;
  } else if (aPhase == 3) {                // v2.19: 건전지가 전자석 밑에 와서 벨트가 멈출 때까지
    if (!beltHold) return;
    beltHoldAt = now;
  } else {                                 // 기다리는 중
    if ((long)(now - aUntil) < 0) return;
  }
  aPhase = 0;                              // 다음 단계
  if (++aSeqPos >= aSeqLen) {
    aSeqLen = 0; aStepMs = A_STEP_MS; aWaitClear = true; aIrSince = 0;
    for (uint8_t i = 0; i < AN; i++) aJointStep[i] = 0;
    Serial.print(F("■ 로봇팔2 끝 ("));
    Serial.print((millis() - aSeqStart) / 1000.0, 1); Serial.println(F("초)"));
    if (!qCount) releaseResortWait(F("로봇팔2 분류 끝"));   // v2.18: 앞 퍽 다 분류했으면 재분류 퍽 50
  }
}

// 대기 중: 도착 IR 보기 (5ms 마다) — 빈 자리 확인 → 건전지 있음 30ms 계속이면 집기 시작
void armWatchIR() {
  if (!armOn || estop || !(beltRun || autoMode || armSolo)) { aIrSince = 0; return; }
  unsigned long now = millis();
  if (now - aIrLast < 5) return;
  aIrLast = now;
  int a = readArmIR();
  bool battery = armBatterySeen(a);
  if (aWaitClear) {
    if (!battery) { if (!aIrSince) aIrSince = now; if (now - aIrSince >= ARM_CLEAR_MS) { aWaitClear = false; aIrSince = 0; } }
    else {
      aIrSince = 0;
      if (now - aClearMsgAt >= 5000) { aClearMsgAt = now; Serial.print(F("로봇팔2: 빈 자리 기다리는 중... 센서 ")); Serial.println(a); }
    }
    return;
  }
  if (!battery) { aIrSince = 0; return; }
  if (!aIrSince) aIrSince = now;
  if (now - aIrSince < ARM_IR_STABLE_MS) return;
  aIrSince = 0;
  int box = armQueuePop();
  armCount++;
  Serial.print(F("--- 로봇팔2: 건전지 #")); Serial.print(armCount); Serial.print(F(" 도착 (센서 ")); Serial.print(a); Serial.print(F(") → "));
  if (box < 0) {
    if (armDefaultBox < 0) { Serial.println(F("결과 없음 → 안 집음 (오감지로 봄) ---")); aWaitClear = true; return; }
    box = armDefaultBox; Serial.print(F("결과 없음 → "));
  }
  Serial.print(POSE_NAME[box]); Serial.println(F(" ---"));
  releaseHold(F("로봇팔2 가 건전지 잡음"));
  armStart(box, true);
}

void armService() {                        // service() 에서 계속 부름
  updateArmServos();
  if (armBusy()) armTickSeq(); else armWatchIR();
}

void armInit() {
  pinMode(MAG_IN3, OUTPUT); pinMode(MAG_IN4, OUTPUT);
  digitalWrite(MAG_IN3, LOW); digitalWrite(MAG_IN4, LOW);   // 전자석 꺼진 채로 시작
  pinMode(ARM_DO, INPUT_PULLUP);                            // 11-26 도착 IR DO (선 안 꽂혀 있으면 HIGH = 없음)
  loadPoses();
  for (uint8_t i = 0; i < AN; i++) {
    acur[i] = atarget[i] = ASTART[i];
    aattached[i] = false;
    aAttach(i);
    aarrivedAt[i] = millis();
    delay(300);                            // 하나씩 켜서 전류 몰림 방지
  }
}

void armWatchPrint() {                     // rir: 도착 IR 3초
  Serial.print(F("도착 IR 3초 — 지금 기준: "));
  if (armIrUseDo) Serial.println(F("DO(D27) = 초록 LED 켜지면 건전지 있음")); else { Serial.print(F("AO(A5) < ")); Serial.println(armIrOn); }
  for (uint8_t k = 0; k < 30; k++) {
    int a = readArmIR();
    Serial.print(F("  AO ")); Serial.print(a);
    Serial.print(F("  DO ")); Serial.print(digitalRead(ARM_DO) == LOW ? F("LOW(LED 켜짐)") : F("HIGH(꺼짐)"));
    Serial.println(armBatterySeen(a) ? F("  → 건전지 있음") : F("  → 없음"));
    if (!waitMs(100)) return;
  }
}

// r 로 시작하는 로봇팔2 명령. 처리했으면 true
bool handleArm(String c) {
  if (c[0] != 'r' || c == "reset") return false;
  String a = c.substring(1);
  if (a == "m0") { magnetOff(); return true; }
  if (estop) { Serial.println(F("비상정지 중 (버튼 풀고 reset)")); return true; }
  if (a == "i") { armPrintNow(); armQueuePrint(); Serial.print(F("자동 집기 ")); Serial.print(armOn ? F("켜짐") : F("꺼짐"));
                  Serial.print(F("  결과 없을 때 ")); if (armDefaultBox < 0) Serial.print(F("안 집음")); else Serial.print(POSE_NAME[armDefaultBox]); Serial.print(F("  rdown ")); Serial.print(armDownDelayMs); Serial.print(F("ms  rapos ")); Serial.print(armPosMs);
                  Serial.print(F("ms  IR 기준 ")); if (armIrUseDo) Serial.println(F("DO(D27, 초록 LED)")); else { Serial.print(F("AO < ")); Serial.println(armIrOn); } return true; }
  if (a == "irdo") { armIrUseDo = true;  aWaitClear = true; Serial.println(F("로봇팔2 IR: DO(D27) — 초록 LED 켜지면 건전지 있음")); return true; }
  if (a == "irao") { armIrUseDo = false; aWaitClear = true; Serial.print(F("로봇팔2 IR: AO(A5) < ")); Serial.println(armIrOn); return true; }
  if (a == "poses") { printPoses(); return true; }
  if (a == "ir") { armWatchPrint(); return true; }
  if (a == "q") { armQueuePrint(); return true; }
  if (a == "qclear") { qCount = 0; Serial.println(F("로봇팔2 대기열 비움")); return true; }
  if (a.startsWith("solo ")) { int k = poseIndex(a.substring(5)); if (k < 0) { Serial.println(F("예: rsolo vb / rsolo ok / rsolo ng")); return true; }
                              armSolo = true; armOn = true; armDefaultBox = k; aWaitClear = true; stepUs = SPD_AFTER_OK; beltRun = true;   // 11-26: 벨트도 200 으로 돌림 (측정은 안 함)
                              Serial.print(F("로봇팔만 테스트: 센서 앞에 건전지 두면 ")); Serial.print(POSE_NAME[k]); Serial.println(F(" 으로 (벨트 200 으로 돎, 측정기에서 안 멈춤, x 로 끝)")); return true; }
  if (a == "on")  { armOn = true;  aWaitClear = true; Serial.println(F("로봇팔2 자동 집기 켬")); return true; }
  if (a == "off") { armOn = false; Serial.println(F("로봇팔2 자동 집기 끔")); return true; }
  if (a == "box none") { armDefaultBox = -1; Serial.println(F("결과 없을 때 → 안 집음")); return true; }
  if (a.startsWith("box ")) { int k = poseIndex(a.substring(4)); if (k < 0) { Serial.println(F("예: rbox vb / rbox none")); return true; }
                              armDefaultBox = k; Serial.print(F("결과 없을 때 → ")); Serial.println(POSE_NAME[k]); return true; }
  if (a.startsWith("th")) { int v = a.substring(2).toInt(); if (v < 100 || v > 1022) { Serial.println(F("예: rth950 (100~1022, 이보다 작으면 건전지 있음)")); return true; }
                            armIrOn = v; armIrUseDo = false; aWaitClear = true; Serial.print(F("로봇팔2 IR: AO(A5) < ")); Serial.println(armIrOn); return true; }
  if (a.startsWith("down")) { armDownDelayMs = constrain(a.substring(4).toInt(), 0, 5000);
                              Serial.print(F("인식 후 내려가기까지 ")); Serial.print(armDownDelayMs); Serial.println(F("ms")); return true; }
  if (a.startsWith("apos")) { armPosMs = constrain(a.substring(4).toInt(), 0, 3000);
                              Serial.print(F("집기 위치에서 기다리는 시간 ")); Serial.print(armPosMs); Serial.println(F("ms")); return true; }
  if (a == "stop1" || a == "stop0") {      // v2.19
    if (armBusy()) { Serial.println(F("로봇팔2 동작 중 — 끝나고 다시")); return true; }
    armStopBelt = a == "stop1";
    Serial.println(armStopBelt ? F("집을 때 벨트 멈춤: 켬") : F("집을 때 벨트 멈춤: 끔 (예전처럼 움직이는 채로 집기)")); return true; }
  if (a.startsWith("wigt")) { if (a.length() > 4) armWiggleMs = constrain(a.substring(4).toInt(), 10, 300);
                              Serial.print(F("손목 흔들기 1도당 ")); Serial.print(armWiggleMs); Serial.println(F("ms (클수록 천천히)")); return true; }
  if (a.startsWith("wign")) { if (a.length() > 4) armWiggleN = constrain(a.substring(4).toInt(), 1, 3);
                              Serial.print(F("손목 흔들기 ")); Serial.print(armWiggleN); Serial.println(F("번")); return true; }
  if (a.startsWith("wig")) { if (a.length() > 3) armWiggle = constrain(a.substring(3).toInt(), 0, 20);   // v2.20
                             Serial.print(F("집을 때 손목 흔들기 ±")); Serial.print(armWiggle); Serial.println(armWiggle ? F("도") : F("도 (안 흔듦)")); return true; }
  if (a.startsWith("lift")) { if (a.length() > 4) armLiftMs = constrain(a.substring(4).toInt(), 10, 200);   // v2.20
                              Serial.print(F("들어올리기 속도 rlift")); Serial.print(armLiftMs); Serial.println(F(" (클수록 천천히)")); return true; }
  if (a.startsWith("gap")) { if (a.length() > 3) armGapMs = constrain(a.substring(3).toInt(), 50, 5000);
                             Serial.print(F("벨트 멈추는 위치 rgap")); Serial.println(armGapMs); return true; }
  if (armBusy()) { Serial.println(F("로봇팔2 동작 중 — 멈추려면 x")); return true; }
  if (a == "m1") { magnetOn(); return true; }
  if (a.startsWith("t ")) { int k = poseIndex(a.substring(2)); if (k < 0) { Serial.println(F("예: rt ok / rt vb / rt ng")); return true; }
                            armStart(k, false); return true; }
  if (a.startsWith("save ")) { int k = poseIndex(a.substring(5)); if (k < 0) { Serial.println(F("예: rsave vb")); return true; } savePose(k); return true; }
  if (a.startsWith("go "))   { int k = poseIndex(a.substring(3)); if (k < 0) { Serial.println(F("예: rgo vb")); return true; }
                               for (uint8_t i = 0; i < AN; i++) aMoveTo(i, pose[k][i]); armPrintNow(); return true; }
  if (a == "0" || a == "c") { for (uint8_t i = 0; i < AN; i++) aMoveTo(i, ASTART[i]); armPrintNow(); return true; }
  if (a == "1") { for (uint8_t i = 0; i < AN; i++) aMoveTo(i, APICK[i]); armPrintNow(); return true; }
  if (a.startsWith("p ")) {                // rp 바닥 어깨 팔꿈치 손목
    int vals[AN], n = 0, from = 2;
    while (n < AN && from < (int)a.length()) {
      while (from < (int)a.length() && a[from] == ' ') from++;
      int sp = a.indexOf(' ', from);
      String part = sp < 0 ? a.substring(from) : a.substring(from, sp);
      if (part.length() == 0 || !isDigit(part[0])) break;
      vals[n++] = part.toInt();
      if (sp < 0) break;
      from = sp + 1;
    }
    if (n != AN) { Serial.println(F("예: rp 180 70 130 100 (바닥 어깨 팔꿈치 손목)")); return true; }
    for (uint8_t i = 0; i < AN; i++) aMoveTo(i, vals[i]);
    armPrintNow(); return true;
  }
  for (uint8_t i = 0; i < AN; i++) {       // rb120 / rs+5 / re-3 / rw100
    if (a[0] != AKEY[i] || a.length() < 2) continue;
    String v = a.substring(1);
    if (v[0] == '+' || v[0] == '-') aMoveTo(i, atarget[i] + v.toInt());
    else if (isDigit(v[0])) aMoveTo(i, v.toInt());
    else break;
    armPrintNow(); return true;
  }
  Serial.println(F("모르는 로봇팔2 명령 (? 로 도움말)"));
  return true;
}

// ───────── 자동 라인: 벨트 → 감지 → 멈춤 → 측정 → 다시 출발 ─────────
uint8_t gradeBox(const char* g) {          // 측정 결과 → 로봇팔2 박스
  if (strcmp(g, "정상") == 0) return 0;
  return 1;                                // 전압불량 (그 밖의 "중단" 등도 불량 쪽으로)
}

void autoStep() {
  if (estop) { autoMode = false; Serial.println(F("비상정지 → 자동 모드 끔")); return; }
  if (waitLeave) {
    if (irStable(false)) { waitLeave = false; Serial.println(F("빈 벨트 확인 → 퍽 기다리는 중")); return; }
    static unsigned long lastMsg = 0;
    if (millis() - lastMsg >= 1000) {
      lastMsg = millis();
      Serial.print(F("빈 벨트 기다리는 중... 센서 ")); Serial.print(readIR());
      Serial.print(F(" ("));  Serial.print(irOff); Serial.println(F("보다 커야 함. 퍽이 없는데 계속 뜨면 cal)"));
    }
    return;
  }
  if (!irStable(true)) return;

  if (yoloResort) {                    // YOLO 에서 이미 재분류 → 멈추지 않고 측정 건너뜀, IR 지나고 2초 뒤 게이트
    yoloResort = false;
    puckCount++;
    Serial.print(F("--- 퍽 #")); Serial.print(puckCount); Serial.println(F(" 통과 — YOLO 재분류라 측정 건너뜀 ---"));
    gateScheduleOpen();
    if (resortWait) Serial.println(F("벨트 200 그대로 — 로봇팔2 분류 끝나면 50 (게이트는 그때까지 열어 둠)"));
    else setSpeed(SPD_RESORT, RESORT_SPEED_MS, "재분류 → 게이트");
    waitLeave = true;
    return;
  }
  if (yoloNg) {                        // YOLO 외관불량 → 멈추지 않고 측정 건너뜀, 바로 불량으로
    yoloNg = false;
    puckCount++;
    Serial.print(F("--- 퍽 #")); Serial.print(puckCount); Serial.println(F(" 통과 — YOLO 외관불량이라 측정 건너뜀 ---"));
    Serial.println(F("결과: 외관불량(YOLO)"));
    routeGate("외관불량");               // 게이트 열려 있으면 닫기
    armQueuePush(2);                     // v2.16: 로봇팔2 → 외관불량 칸
    startHold("외관불량 → 로봇팔2");
    waitLeave = true;
    return;
  }

  if (posMs) waitMs(posMs);           // 헤드 밑 중앙까지 조금 더
  beltRun = false; service();          // 벨트 멈춤
  puckCount++;
  Serial.print(F("--- 퍽 #")); Serial.print(puckCount); Serial.println(F(" 도착, 벨트 멈춤 ---"));
  if (!waitMs(STOP_WAIT_MS)) return;
  const char* grade = autoCycle();
  if (estop) return;
  routeGate(grade);
  if (isResort(grade)) setSpeed(SPD_RESORT, RESORT_SPEED_MS, "재분류 → 게이트");   // YOLO 재분류와 같은 13초
  else { armQueuePush(gradeBox(grade)); startHold("정상·불량 → 로봇팔2"); }
  waitLeave = true;
  beltRun = true;
  Serial.println(F("벨트 다시 출발"));
}

// ───────── 센서 기준값 잡기 ─────────
// 일정 시간 동안 센서 최소·최대·평균
void sampleIR(unsigned long ms, int &mn, int &mx, long &avg) {
  mn = 1023; mx = 0; long s = 0; long n = 0;
  unsigned long t0 = millis();
  while (millis() - t0 < ms && !estop) {
    int a = readIR();
    if (a < mn) mn = a;
    if (a > mx) mx = a;
    s += a; n++;
    waitMs(5);
  }
  avg = n ? s / n : 0;
}

void calEmpty() {   // cal: 빈 벨트를 돌리면서 2초
  bool was = beltRun;
  beltRun = true;
  Serial.println(F("빈 벨트 재는 중 (벨트 돌림, 퍽 치우세요)..."));
  waitMs(DRIVER_STARTUP_MS + RAMP_MS + 200);
  int mn, mx; long avg;
  sampleIR(2000, mn, mx, avg);
  beltRun = was;
  calEmptyMin = mn;
  Serial.print(F("빈 벨트: 최소 ")); Serial.print(mn); Serial.print(F("  최대 ")); Serial.print(mx);
  Serial.print(F("  평균 ")); Serial.println(avg);
  Serial.println(F("이제 퍽을 센서 앞에 두고 calp"));
}

void calPuck() {    // calp: 퍽을 센서 앞에 둔 채 1초 (벨트 멈춤)
  if (calEmptyMin < 0) { Serial.println(F("먼저 cal (빈 벨트)")); return; }
  bool was = beltRun;
  beltRun = false; service();
  int mn, mx; long avg;
  sampleIR(1000, mn, mx, avg);
  beltRun = was;
  Serial.print(F("퍽 있음: 최소 ")); Serial.print(mn); Serial.print(F("  최대 ")); Serial.print(mx);
  Serial.print(F("  평균 ")); Serial.println(avg);
  int gap = calEmptyMin - mx;
  if (gap < 30) {
    Serial.println(F("빈 벨트와 퍽 값 차이가 너무 작음 → 센서 높이·각도 조정 필요. 기준값 안 바꿈"));
    return;
  }
  irOn  = mx + gap / 3;            // 퍽 최대값보다 조금 위
  irOff = calEmptyMin - gap / 3;   // 빈 벨트 최소값보다 조금 아래
  Serial.print(F("새 기준: 퍽 있음 < ")); Serial.print(irOn);
  Serial.print(F("   퍽 없음 > ")); Serial.println(irOff);
}

// ───────── 명령 ─────────
void status() {
  Serial.print(F("자동 ")); Serial.print(autoMode ? F("ON") : F("OFF"));
  Serial.print(F("  벨트 ")); Serial.print(beltRun ? F("ON") : F("OFF"));
  Serial.print(F("  방향 ")); Serial.print(reverse ? F("역방향") : F("정방향"));
  Serial.print(F("  속도 ")); Serial.print(stepUs); Serial.print(F(" us"));
  Serial.print(F("  위치보정 ")); Serial.print(posMs); Serial.print(F(" ms"));
  Serial.print(F("  센서기준 ")); Serial.print(irOn); Serial.print(F("/")); Serial.print(irOff);
  Serial.print(F("  누름 ")); Serial.print(overMs); Serial.print(F(" ms"));
  Serial.print(F("  조명 ")); Serial.print(lightOn ? F("켜짐 ") : F("꺼짐 ")); Serial.print(lightLevel);
  Serial.print(F("  게이트 g")); Serial.print(gateAngle);
  Serial.print(F("  로봇팔2 ")); Serial.print(armOn ? F("자동") : F("수동")); Serial.print(F(" 대기열 ")); Serial.println(qCount);
}

void help() {
  Serial.println(F("[라인] p=자동 라인 시작  x=모두 정지  i=상태  reset=비상정지 해제"));
  Serial.println(F("[벨트] 1=켜기  0=끄기  f/b=정/역방향  숫자=속도(30~5000, 클수록 느림)  pos200=감지 후 200ms 더 감"));
  Serial.println(F("[센서] cal=빈 벨트 재기  calp=퍽 놓고 재기(기준 자동 설정)  ir 180 230=직접 설정  (1 켜고 w로 값 보기)"));
  Serial.println(F("[측정] over450=더 누르는 시간  a=1회  a5=5회  v=전압  w=전압·센서 3초  m=측정만  d/u=실린더 0.5초  h=실린더 초기화"));
  Serial.println(F("[게이트] 재분류면 (측정 끝나고 벨트 출발 / YOLO 재분류는 IR 지난 뒤) 2초 뒤 50도 → 9초 유지 → 0도, 벨트 50 은 13초  g50 / g0 = 직접 각도"));
  Serial.println(F("[YOLO] yok=정상 → 50us 로 측정기까지 / yng=외관불량 → 측정 건너뛰고 불량으로 / yre=재분류 → 측정 건너뛰고 IR 지난 뒤 2초에 게이트  (평소 200us, 로봇팔2 쪽 200us, 재분류 50us)"));
  Serial.println(F("[조명] l100=밝기(0~255)  l+20 / l-20  lon / loff"));
  Serial.println(F("[진단] L=실린더로 눌러 부하 10초  LL=부하만 10초 (홀더 직접 연결)  gnd=실린더로 눌러 A0·A1 을 GND 기준으로 따로 보기"));
  Serial.println(F("[로봇팔2] 벨트 돌 때 도착 IR(A5)이 건전지 잡으면 대기열 결과대로 자동 집기 (정상 / 전압불량 / 외관불량 칸)"));
  Serial.println(F("   ron/roff=자동 집기 켜기/끄기  rsolo vb=벨트+로봇팔만 테스트(측정 없이, 건전지 오면 그 칸으로, x 끝)  rq=대기열  rqclear=비우기  rbox vb / rbox none=결과 없을 때 칸 (기본 안 집음)  rdown500=인식 후 내려가기까지  rapos500=집기 위치에서 기다림  rir=IR 값 3초  rirao / rth950=AO 숫자 기준(기본 950)  rirdo=DO(D27, 초록 LED) 기준  ri=상태"));
  Serial.println(F("   rstop1=집을 때 벨트 멈춤 / rstop0=안 멈춤  rgap800=멈추는 위치 (건전지가 덜 오면 늘리고 지나치면 줄임)  rlift80=들어올리기 속도 (클수록 천천히)  rwig5=집을 때 손목 흔들기 각도 (rwig0 = 안 흔듦)  rwigt167=흔들기 1도당 ms  rwign1=흔드는 횟수"));
  Serial.println(F("   rt ok / rt vb / rt ng=손 테스트(0→1→집기→박스)  r0 / r1=초기·집기 자세  rm1 / rm0=전자석  rb120 rs+5 re-3 rw100  rp 180 70 130 100"));
  Serial.println(F("   rposes=자세 목록  rsave vb=지금 자세를 박스 자세로 저장  rgo vb=그 자세로"));
}

void handle(String c) {
  if (c == "x") {                      // 모두 정지 (v2.14: 속도·YOLO 표시·게이트 예약도 취소, 게이트 0도로 / v2.16: 로봇팔2 동작도 멈춤)
    autoMode = false; beltRun = false; stopCyl(); digitalWrite(LOAD_PIN, LOW);
    speedBackAt = 0; stepUs = SPD_BASE; yoloResort = false; yoloNg = false; holdSlow = false; pendingFast = false; resortWait = false;
    gateOpenAt = 0; gateOpenUntil = 0;
    armAbort(F("x"));
    if (armSolo) { armSolo = false; armDefaultBox = -1; Serial.println(F("로봇팔만 테스트 끝")); }
    if (gateAngle != GATE_HOME) gateTo(GATE_HOME);
    Serial.println(F("모두 정지"));
    return;
  }
  if (c == "i") { status(); return; }
  if (c == "?") { help(); return; }
  if (c == "reset") {
    if (digitalRead(BUTTON_PIN) == HIGH) Serial.println(F("버튼이 아직 눌려 있음"));
    else { estop = false; Serial.println(F("비상정지 해제")); }
    return;
  }
  if (handleArm(c)) return;            // v2.16: r 로 시작하는 로봇팔2 명령
  if (estop) { Serial.println(F("비상정지 중 (버튼 풀고 reset)")); return; }

  if (c == "lon")  { lightOn = true;  applyLight(); Serial.println(F("조명 켜짐")); return; }
  if (c == "loff") { lightOn = false; applyLight(); Serial.println(F("조명 꺼짐")); return; }
  if (c[0] == 'l' && c.length() > 1 && (isDigit(c[1]) || c[1] == '+' || c[1] == '-')) {
    long v = (c[1] == '+' || c[1] == '-') ? (long)lightLevel + (c[1] == '+' ? 1 : -1) * c.substring(2).toInt()
                                          : c.substring(1).toInt();
    lightLevel = constrain(v, 0L, 255L); lightOn = true; applyLight();
    Serial.print(F("조명 밝기 ")); Serial.println(lightLevel);
    return;
  }
  if (c == "hold1") { holdForArm2 = true;  Serial.println(F("로봇팔2 쪽 퍽 지나는 동안 200 유지: 켬")); return; }
  if (c == "hold0") { holdForArm2 = false; holdSlow = false; pendingFast = false; Serial.println(F("로봇팔2 쪽 퍽 지나는 동안 200 유지: 끔 (YOLO 판정 나오면 바로 50)")); return; }
  if (c == "yok") { yoloResort = false; yoloNg = false; requestFast(SPD_TO_STATION, "YOLO 정상 → 전압측정기"); return; }
  if (c == "yng") { yoloResort = false; yoloNg = true; requestFast(SPD_TO_STATION, "YOLO 외관불량 → 측정 건너뛰고 불량으로"); return; }
  if (c == "yre") {
    yoloNg = false;
    yoloResort = true;                        // 게이트는 퍽이 측정기 IR 을 지나고 2초 뒤에 작동
    if (qCount || armBusy()) {                // v2.18: 로봇팔2 쪽으로 가는 퍽 있음 → 분류 끝날 때까지 속도 그대로
      resortWait = true; resortWaitUntil = millis() + RESORT_WAIT_MAX_MS;
      Serial.print(F("YOLO 재분류 → 로봇팔2 대기 ")); Serial.print(qCount); Serial.println(F("개 분류 끝나면 50 (그때까지 속도 그대로)"));
    } else requestFast(SPD_RESORT, "YOLO 재분류 → 측정 건너뛰고 게이트");
    return;
  }
  if (c == "p") {
    stepUs = SPD_BASE; speedBackAt = 0; yoloResort = false; yoloNg = false; holdSlow = false; pendingFast = false; resortWait = false;
    autoMode = true; waitLeave = true; beltRun = true;   // 빈 벨트를 먼저 확인한 뒤 감지 시작
    aWaitClear = true;                                   // v2.16: 로봇팔2 도 빈 자리 확인부터
    if (qCount) { Serial.print(F("로봇팔2 대기열 ")); Serial.print(qCount); Serial.println(F("개 비움 (라인 새로 시작)")); qCount = 0; }   // 12-02: 지난 시험 결과가 남아 다음 퍽에 잘못 붙던 것
    if (!armBusy()) for (uint8_t i = 0; i < AN; i++) aMoveTo(i, ASTART[i], true);   // 로봇팔2 초기 자세(0)에서 대기
    Serial.println(F("자동 라인 시작 (x로 정지)"));
    return;
  }
  if (c == "cal")  { if (autoMode) { Serial.println(F("x로 자동 끄고 하세요")); return; } calEmpty(); return; }
  if (c == "calp") { if (autoMode) { Serial.println(F("x로 자동 끄고 하세요")); return; } calPuck(); return; }
  if (c.startsWith("ir ")) {
    int sp = c.indexOf(' ', 3);
    int on = c.substring(3, sp).toInt(), off = c.substring(sp + 1).toInt();
    if (sp < 0 || on <= 0 || off <= on) { Serial.println(F("예: ir 180 230 (앞이 작아야 함)")); return; }
    irOn = on; irOff = off; status(); return;
  }
  if (c == "1") { beltRun = true;  aWaitClear = true; status(); return; }
  if (c == "0") { beltRun = false; status(); return; }
  if (c == "f") { setDir(false); status(); return; }
  if (c == "b") { setDir(true);  status(); return; }
  if (c.startsWith("over")) { overMs = constrain(c.substring(4).toInt(), 0, 1500); status(); return; }
  if (c.startsWith("pos")) { posMs = constrain(c.substring(3).toInt(), 0, 3000); status(); return; }
  if (isDigit(c[0])) {
    long v = c.toInt();
    if (v < (long)MIN_US || v > (long)MAX_US) { Serial.println(F("속도는 30 ~ 5000")); return; }
    stepUs = v; status(); return;
  }

  if (autoMode) { Serial.println(F("자동 모드 중 (x로 끄고 하세요)")); return; }
  if (c == "a")  { routeGate(autoCycle()); return; }
  if (c == "a5") { for (int k = 0; k < 5 && !estop; k++) { routeGate(autoCycle()); waitMs(1000); } return; }
  if (c.startsWith("g") && c.length() > 1 && isDigit(c[1])) { gateOpenAt = 0; gateOpenUntil = 0; gateTo(c.substring(1).toInt()); return; }
  if (c == "v")  { Serial.print(F("전압: ")); Serial.print(avgV(10), 4); Serial.println(F(" V")); return; }
  if (c == "w")  { watch(); return; }
  if (c == "m")  { Serial.print(F("결과: ")); Serial.println(measure()); return; }
  if (c == "gnd") {   // 실린더로 눌러 고정한 채 GND 점검 → 끝나면 올림
    unsigned long down = lowerUntilContact();
    if (down == 0) { Serial.println(F("접촉 못 함 — 퍽 위치 확인")); return; }
    waitMs(SETTLE_MS);
    groundCheck();
    raise(down);
    return;
  }
  if (c == "LL") {   // 진단: 실린더 안 쓰고 부하만 10초 (홀더·클립으로 직접 연결했을 때)
    Serial.print(F("  개방전압 ")); Serial.print(avgV(10), 4); Serial.println(F(" V"));
    Serial.println(F("부하 10초 켬 — 멀티미터로 재 보세요"));
    digitalWrite(LOAD_PIN, HIGH);
    for (int k = 0; k < 20 && !estop; k++) {
      float vl = avgV(3);
      Serial.print(F("  ADS ")); Serial.print(vl, 4); Serial.print(F(" V  (계산 전류 "));
      Serial.print(vl / LOAD_OHMS * 1000, 0); Serial.println(F(" mA)"));
      waitMs(500);
    }
    digitalWrite(LOAD_PIN, LOW);
    Serial.println(F("부하 끔"));
    return;
  }
  if (c == "L")  {   // 진단: 실린더로 눌러 고정 → 부하 10초 켜 두고 0.5초마다 ADS 전압 표시 → 그동안 멀티미터로 재서 비교
    Serial.println(F("진단 L: 실린더로 누른 채 부하 10초 — 그동안 멀티미터로 재 보세요"));
    unsigned long down = lowerUntilContact();
    if (down == 0) { Serial.println(F("접촉 못 함 — 퍽 위치 확인")); return; }
    Serial.print(F("  개방전압 ")); Serial.print(avgV(10), 4); Serial.println(F(" V"));
    digitalWrite(LOAD_PIN, HIGH);
    for (int k = 0; k < 20 && !estop; k++) {
      float vl = avgV(3);
      Serial.print(F("  ADS ")); Serial.print(vl, 4); Serial.print(F(" V  (계산 전류 "));
      Serial.print(vl / LOAD_OHMS * 1000, 0); Serial.println(F(" mA)"));
      waitMs(500);
    }
    digitalWrite(LOAD_PIN, LOW);
    Serial.println(F("부하 끔 → 실린더 올림"));
    raise(down);
    return;
  }
  if (c == "d")  { downCyl(); waitMs(500); stopCyl(); Serial.println(F("내림 0.5초")); return; }
  if (c == "u")  { upCyl();   waitMs(500); stopCyl(); Serial.println(F("올림 0.5초")); return; }
  if (c == "h")  { home(); return; }
  Serial.println(F("모르는 명령 (?로 도움말)"));
}

void setup() {
  Serial.begin(115200);
  Wire.begin();
  // 컨베이어
  digitalWrite(STEP_PIN, HIGH); pinMode(STEP_PIN, OUTPUT);
  pinMode(DIR_PIN, OUTPUT); setDir(DEFAULT_REVERSE);
  digitalWrite(RELAY_PIN, LOW); pinMode(RELAY_PIN, OUTPUT);
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  pinMode(LED_BUILTIN, OUTPUT);
  motorStop();
  timerInit();
  // 측정
  pinMode(LOAD_PIN, OUTPUT); digitalWrite(LOAD_PIN, LOW);
  pinMode(IN1, OUTPUT); pinMode(IN2, OUTPUT); stopCyl();

  lastButton = digitalRead(BUTTON_PIN) == HIGH;
  estop = lastButton;
  Serial.println(F("측정 스테이션 + 컨베이어 + 로봇팔2 v2.20"));
  inaInit();
  Serial.print(F("ADS1115 0x48 : ")); Serial.println(i2cFound(ADS_ADDR) ? F("OK") : F("없음 ← SDA/SCL·전원 확인"));
  Serial.print(F("INA219  0x40 : ")); Serial.println(inaOk ? F("OK (전류 직접 측정)") : F("없음 → 계산 전류 사용 (SDA/SCL·VCC·점퍼 확인)"));
  ring.begin(); applyLight();
  Serial.print(F("조명 (D8) 켜짐, 밝기 ")); Serial.println(lightLevel);
  gateHwInit();
  for (int k = 0; k < GATE_HOLD_PULSES; k++) gatePulse(GATE_HOME);   // 시작하면 0도로
  gateRelease();
  Serial.print(F("재분류 게이트 (D7) g")); Serial.println(GATE_HOME);
  armInit();                                                          // v2.16 로봇팔2 초기 자세 (하나씩 0.3초)
  Serial.println(F("로봇팔2 초기 자세 (0) — 어깨 90~119도는 안 씀"));
  printPoses();
  if (estop) Serial.println(F("⚠ 비상정지 눌린 상태로 시작함"));
  home();
  help();
  status();
}

void loop() {
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == '\n') { inLine.trim(); if (inLine.length()) handle(inLine); inLine = ""; }
    else if (inLine.length() < 30) inLine += ch;
  }
  service();
  gateService();
  speedService();
  if (autoMode) autoStep();
}
