/*
보드: ESP32 Dev Module / 라이브러리: ESP32Servo / 시리얼 115200, New Line / 블루투스: AGV-01
H: 출발·복귀, D: 채운 팔레트 하역(위 오른쪽), N: 새 팔레트(위 왼쪽)
시작: H 정지 띠 위에 센서 줄을 맞추고 sethome → go → return

명령: sethome / go / return / all(go 후 바로 return) / estop / reset / d(센서 출력) / x(지게 올림) / c(지게 내림) / spin
초음파(HC-SR04, Trig 32 / Echo 33): us(거리 출력) / usd N(멈출 거리 cm) / usw N(비면 출발까지 초) / uson / usoff

v95: H 출발 때 후진 2.0초 → 3.0초(hback N ms로 현장 조정), H 180도 회전 방향을 반대로(HOME_SPIN_DIR)
     N에서 새 팔레트를 들고 도는 회전은 그대로
*/

#include <Arduino.h>
#include "BluetoothSerial.h"
#include <ESP32Servo.h>

constexpr int MOTOR_RX = 16;
constexpr int MOTOR_TX = 17;

constexpr uint8_t FORWARD_DIRECTION[] = {1, 1, 2, 2};
constexpr uint8_t LEFT_MOTORS[] = {3, 4};
constexpr uint8_t RIGHT_MOTORS[] = {1, 2};

struct LineSensor {
  int pin;
  unsigned long thresholdUs;
};

constexpr LineSensor SENSORS[] = {
  {13, 500},
  {14, 500},
  {12, 500},
  {25, 500},
  {26, 450},
  {27, 450}
};

constexpr int SENSOR_COUNT = sizeof(SENSORS) / sizeof(SENSORS[0]);
constexpr int DEAD_SENSOR = -1;
constexpr int DEAD_CONFIRM = 10;
constexpr bool S03_IS_LEFT = false;
constexpr int LEFT_OUTER = S03_IS_LEFT ? 0 : SENSOR_COUNT - 1;
constexpr int RIGHT_OUTER = S03_IS_LEFT ? SENSOR_COUNT - 1 : 0;

constexpr unsigned long TIMEOUT_US = 5000;
constexpr unsigned long CONTROL_INTERVAL_MS = 30;

constexpr int BASE_SPEED = 60;
// 선 보정 세기를 맞춰 둔 기준 속도(이 속도에서 KP·FOLLOW_CORR_MAX를 그대로 씀)
constexpr int REF_SPEED = 70;
constexpr int RETURN_SPEED = 50;
constexpr int MAX_SPEED = 100;
constexpr int FOLLOW_MIN_SPEED = 60;
constexpr int FOLLOW_CORR_MAX = 25;
constexpr float KP = 8.0f;
constexpr int SPEED_STEP = 5;

constexpr int BACK_SPEED = 60;
constexpr int TURN_SPEED = 55;
constexpr int TURN_SLOW_SPEED = 55;
// 돌아올 때 회전 중 선이 보이면 이 속도로 늦춰 선을 지나치지 않게 함 (45는 짐 실으면 모터가 멈춤)
constexpr int RETURN_TURN_SLOW_SPEED = 50;
constexpr int SEARCH_SPEED = 55;
constexpr unsigned long RESEARCH_MAX_MS = 1500;
constexpr int RESEARCH_MAX_COUNT = 5;
constexpr int RESEARCH_SWEEP_MAX = 3;
constexpr int ALIGN_SPEED = 55;
constexpr int ALIGN_CORR_MAX = 15;

constexpr int MARK_MIN_BLACK = 5;
constexpr unsigned long ALIGN_MARK_IGNORE_MS = 250;
constexpr unsigned long MARK_ARM_MS = 800;
constexpr unsigned long JUNCTION_ARM_MS = 2000;
constexpr unsigned long NH_STABLE_MS = 500;
// 평소 흔들림은 오차 2까지 나옴. 3 이상(선이 0·1번이나 4·5번 쪽)이면 선이 가장자리로 밀린 것
constexpr float NH_OFFCENTER_ERR = 3.0f;
constexpr int CORNER_MIN_BLACK = 4;
constexpr int DETECT_CONFIRM = 2;
constexpr int NORMAL_CONFIRM = 3;
constexpr int NORMAL_LINE_MAX = 3;

unsigned long homeBackupMs = 3000;
constexpr unsigned long HOME_BACKUP_MAX_MS = 6000;
constexpr unsigned long BACKUP_MS = 2500;
constexpr unsigned long BACKUP_N_MS = 1500;
constexpr int REV_SPEED = 50;
constexpr int REV_CORR_MAX = 15;
constexpr float REV_KP = 5.0f;
constexpr float REV_KD = 15.0f;
constexpr unsigned long REV_PAST_MS = 100;
unsigned long revFwdMs = 400;
constexpr unsigned long REV_TIME_MS = 6000;
constexpr bool REV_STOP_AT_CORNER = true;
constexpr float REV_LINE_KP = 3.0f;
constexpr float REV_LINE_KD = 6.0f;
constexpr int REV_LINE_MAX = 8;
int revTrim = 0;
constexpr unsigned long REV_TEST_MS = 3000;
constexpr unsigned long REV_MAX_MS = 15000;
constexpr unsigned long REV_MIN_MS = 2000;
// D 하역 직후 후진: 선 보정을 바로 쓰면 비스듬히 빠지며 지게가 팔레트에 걸림(현장 확인)
// → 처음 이 시간은 보정 없이 똑바로 후진해 팔레트에서 빠진 뒤 선 보정 후진 (속도 50 ≈ 10.8cm/s 추정 → 1500ms ≈ 16cm)
unsigned long revStraightMs = 1500;
bool revLineStarted = false;

constexpr unsigned long SPIN_MIN_MS = 480;
// 180도 출발 회전(H·N): 정상은 3.7~4.2초에 선을 잡음. 후진이 선을 넘어가 끝나면
// 방금 지나온 선을 0.5초 만에 잡고 반대 방향으로 출발함(로그 750줄) → 1.5초 전에는 선 무시
constexpr unsigned long UTURN_MIN_MS = 1500;
bool spinIsUturn = false;
constexpr unsigned long SPIN_MAX_MS = 9000;

constexpr unsigned long JUNC_FWD_MS = 230;
// N→H T: 감지 후 멈추면 이미 홈 줄기를 지나 있음(0ms·230ms·400ms 모두 지나침, 현장 확인)
// → 멈춘 뒤 오른쪽 끝 센서가 홈 줄기를 다시 볼 때까지 후진 = 센서가 줄기 위
// → 그 자리에서 H→D T(잘 됨)와 똑같이 속도 60으로 230ms 전진 후 우회전
// 회전 중심 = 센서 줄에서 7cm(앞바퀴 축) + 14cm÷2 = 약 14cm 뒤 (현장 측정, 바퀴 4개 모두 구동)
// 줄기 위에 센서가 있을 때 14cm 더 가야 회전 중심이 T에 온다.
// 속도 50 ≈ 10.8cm/s (D→N 가로선 68cm/6.3초에서 추정, 확인 필요) → 약 1300ms
long juncFwdNhMs = 1300;
constexpr unsigned long NH_STOP_MS = 200;
constexpr unsigned long NH_BACK_MAX_MS = 2500;
int nhAdvPhase = 0;
unsigned long nhAdvAt = 0;
constexpr unsigned long TURN_SETTLE_MS = 120;
constexpr unsigned long PIVOT_MIN_MS = 500;
constexpr unsigned long PIVOT_MAX_MS = 9000;
constexpr unsigned long LAST_CORNER_MIN_MS = 400;
constexpr unsigned long PIVOT_ACCEPT_MS = 700;
constexpr int MIDDLE_MAX_BLACK = 3;
constexpr float MIDDLE_MAX_ERROR = 1.5f;

constexpr unsigned long LINE_CHECK_MS = 100;
constexpr unsigned long ALIGN_PROBE_MS = 180;
constexpr unsigned long ALIGN_MAX_MS = 3000;
constexpr float ALIGN_ROTATE_ERR = 2.0f;
constexpr float HIDDEN_ERR_MAX = 2.0f;
constexpr unsigned long HIDDEN_MAX_GO_MS = 250;
constexpr unsigned long HIDDEN_MAX_RETURN_MS = 250;

constexpr unsigned long CLEAR_MIN_MS = 250;
constexpr unsigned long CLEAR_MAX_MS = 1500;
constexpr unsigned long CROSS_MIN_MS = 350;
constexpr unsigned long CROSS_MAX_MS = 1500;
constexpr int CROSS_WHITE_TURN = 4;

constexpr unsigned long SETTLE_MS = 400;
constexpr unsigned long BACK_LIMIT_MS = 2500;
constexpr unsigned long LOST_STOP_MS = 3000;
constexpr unsigned long LOST_GIVEUP_MS = 15000;
constexpr unsigned long LOST_SWEEP_MS = 800;
constexpr unsigned long NH_CORNER_SEARCH_MS = 3000;

constexpr int TURN_LEFT = -1;
constexpr int GO_STRAIGHT = 0;
constexpr int TURN_RIGHT = 1;

// H 출발 180도 회전 방향 (v94까지 TURN_RIGHT). N에서 도는 방향은 N_SPIN_DIR로 따로 둠
constexpr int HOME_SPIN_DIR = TURN_LEFT;
constexpr int N_SPIN_DIR = TURN_RIGHT;

const int ROUTE_HD[] = {
  TURN_RIGHT,
  TURN_LEFT
};

// 코너는 선 따라가기로 돌고, 갈림길만 지점으로 센다
const int ROUTE_DN[] = {
  GO_STRAIGHT
};

const int ROUTE_NH[] = {
  TURN_RIGHT
};

// 초음파 장애물 정지: 앞으로 가는 중(선 추종·직진)에만 본다. 회전·후진 중에는 안 봄
// N 직전(D→N 갈림길 뒤)은 새 팔레트로 들어가야 하므로 안 봄
constexpr int US_TRIG_PIN = 32;
constexpr int US_ECHO_PIN = 33;
constexpr unsigned long US_READ_MS = 60;
constexpr unsigned long US_ECHO_TIMEOUT_US = 6000;   // 약 1m까지만 기다림 (라인 제어가 밀리지 않게)
constexpr int US_CONFIRM = 2;                        // 연속 이만큼 가까우면 정지
// 다시 출발: 멈춘 뒤 usStopCm 안에 아무것도 없는 상태가 usClearMs 동안 이어지면 출발
// (v92는 멈춘 거리 + 5cm 밖이어야 출발해서, 10~20cm에 뭔가 있으면 계속 멈춰 있었음)
// 한 번 튀는 값으로 기다림이 처음부터 다시 시작되지 않게, 연속 2번 가까울 때만 다시 셈
float usStopCm = 10.0f;
unsigned long usClearMs = 10000;
bool usEnabled = true;
bool usPrint = false;
bool obstacleHold = false;
unsigned long obstacleAt = 0;
float lastUsCm = -1.0f;

const char* BT_NAME = "AGV-01";
constexpr unsigned long HB_MS = 1000;
constexpr unsigned long LINK_TIMEOUT_MS = 3000;

constexpr int FORK_PIN = 18;
constexpr int FORK_DOWN_DEG = 180;
constexpr int FORK_LIFT_DEG = 155;
// D에서 팔레트를 내려놓고 빼면 팔레트가 지게에 끌려 같이 옴(현장 확인) → 지게가 덜 내려가 팔레트 밑에 닿는 것으로 봄
// 180도(2400us)가 write()로 줄 수 있는 끝이라, 내림만 펄스 폭(us)으로 직접 줘서 더 내릴 수 있게 함
// 각도 ↔ 펄스는 기존 attach(500, 2400)과 같은 비율 (155도 = 2136us, 180도 = 2400us)
// fus N 으로 50씩 늘려 보며 맞춤. 서보에서 "지잉" 소리가 계속 나면 끝에 닿은 것 → 한 단계 줄일 것
constexpr int SERVO_MIN_US = 500;
constexpr int SERVO_MAX_US = 2400;
constexpr int FORK_DOWN_MAX_US = 2600;
int forkDownUs = 2400;
constexpr unsigned long FORK_MS = 1500;

BluetoothSerial BT;
Servo forkServo;

enum Task {
  T_HOME,
  T_GOING,
  T_AWAY,
  T_RETURNING,
  T_STOPPED,
  T_ESTOP
};

Task task = T_HOME;
bool loaded = false;
long curId = 0;

enum Step {
  S_LIFT,
  S_DROP,
  S_SPIN,
  S_TURN_LEFT,
  S_BACKUP,
  S_BACKUP_N,
  S_LEG_HD,
  S_LEG_DN,
  S_REV_DN,
  S_REV_BLIND,
  S_LEG_NH,
  S_REV_TEST,
  S_T_TEST,
  S_END
};

void runPlan(const Step* p);
void finishPlan(bool ok, const char* err);
void command(const String& c, long id, long count);

const Step PLAN_GO[] = {
  S_LIFT,
  S_BACKUP,
  S_SPIN,
  S_LEG_HD,
  S_DROP,
  S_END
};

const Step PLAN_RETURN[] = {
  S_REV_BLIND,
  S_TURN_LEFT,
  S_LEG_DN,
  S_LIFT,
  S_BACKUP_N,
  S_SPIN,
  S_LEG_NH,
  S_DROP,
  S_END
};

const Step PLAN_SPIN_TEST[] = {
  S_SPIN,
  S_END
};

const Step PLAN_REV_TEST[] = {
  S_REV_TEST,
  S_END
};

// N→H T 우회전만 따로 시험: 가로선 위(T 앞 25~30cm)에 D쪽을 보게 놓고 tt
const Step PLAN_T_TEST[] = {
  S_T_TEST,
  S_DROP,
  S_END
};

const Step* plan = nullptr;
int stepIdx = 0;

enum Drive {
  D_IDLE,
  D_WAIT_FORK,
  D_BACKUP,
  D_SPIN,
  D_CLEAR,
  D_FOLLOW,
  D_ADVANCE,
  D_TURN_SETTLE,
  D_PIVOT,
  D_CROSS,
  D_SETTLE_MARK,
  D_BACK_MARK,
  D_ROTATE_CHECK,
  D_ALIGN,
  D_RESEARCH,
  D_REV_FOLLOW,
  D_REV_PAST,
  D_REV_BLIND,
  D_REV_TEST
};

Drive drv = D_IDLE;

unsigned long drvAt = 0;
unsigned long lostAt = 0;
unsigned long rotationAt = 0;

const int* route = nullptr;
int routeCount = 0;
int routeIdx = 0;
int turnDirection = TURN_LEFT;
int rotateDir = TURN_RIGHT;
int researchCount = 0;
Drive researchFrom = D_ROTATE_CHECK;
unsigned long researchAt = 0;
int researchSweep = 0;

unsigned long backupMs = 0;
unsigned long segmentAt = 0;
bool autoReturn = false;
bool revCleared = false;
bool revBlindDone = false;
int featureSeen = 0;
int normalSeen = 0;
int centerSeen = 0;
int alignLostSeen = 0;

bool rotationIsSpin = false;
bool leftOldLine = false;
bool debugPrint = false;

const char* legName = "-";

unsigned long lastLink = 0;
unsigned long lastHb = 0;

String bufBT;
String bufUSB;

const char* taskName(int t) {
  switch (t) {
    case T_HOME: return "home";
    case T_GOING: return "going";
    case T_AWAY: return "away";
    case T_RETURNING: return "returning";
    case T_STOPPED: return "stopped";
    default: return "estop";
  }
}

void sendBT(const String& s) {
  if (BT.hasClient()) {
    BT.println(s);
  }
  Serial.println(s);
}

void ack(long id, bool ok, const char* err = nullptr) {
  if (id < 0) {
    Serial.printf(
      "(직접) %s %s\n",
      ok ? "받음" : "거절",
      err ? err : ""
    );
    return;
  }

  String s = "{\"t\":\"ack\",\"id\":" + String(id)
           + ",\"ok\":" + (ok ? "1" : "0");

  if (!ok && err) {
    s += ",\"err\":\"" + String(err) + "\"";
  }

  sendBT(s + "}");
}

void doneMsg(long id, bool ok, const char* err = nullptr) {
  if (id < 0) {
    Serial.printf(
      "(직접) %s %s\n",
      ok ? "끝" : "실패",
      err ? err : ""
    );
    return;
  }

  String s = "{\"t\":\"done\",\"id\":" + String(id)
           + ",\"ok\":" + (ok ? "1" : "0");

  if (!ok && err) {
    s += ",\"err\":\"" + String(err) + "\"";
  }

  sendBT(s + "}");
}

void sendMotor(uint8_t motor, uint8_t direction, uint8_t speed) {
  const uint8_t packet[] = {
    motor, direction, speed, '\r', '\n'
  };

  Serial2.write(packet, sizeof(packet));
}

void drive(int leftSpeed, int rightSpeed) {
  leftSpeed = constrain(leftSpeed, -MAX_SPEED, MAX_SPEED);
  rightSpeed = constrain(rightSpeed, -MAX_SPEED, MAX_SPEED);

  leftSpeed = (leftSpeed / SPEED_STEP) * SPEED_STEP;
  rightSpeed = (rightSpeed / SPEED_STEP) * SPEED_STEP;

  static int prevLeft = 999;
  static int prevRight = 999;
  static unsigned long sentAt = 0;

  if (leftSpeed == prevLeft &&
      rightSpeed == prevRight &&
      millis() - sentAt < 200) {
    return;
  }

  prevLeft = leftSpeed;
  prevRight = rightSpeed;
  sentAt = millis();

  for (uint8_t motor : LEFT_MOTORS) {
    uint8_t dir = FORWARD_DIRECTION[motor - 1];

    if (leftSpeed < 0) {
      dir = (dir == 1) ? 2 : 1;
    }

    sendMotor(motor, dir, abs(leftSpeed));
  }

  for (uint8_t motor : RIGHT_MOTORS) {
    uint8_t dir = FORWARD_DIRECTION[motor - 1];

    if (rightSpeed < 0) {
      dir = (dir == 1) ? 2 : 1;
    }

    sendMotor(motor, dir, abs(rightSpeed));
  }

  Serial2.flush();
}

void pivot(int direction, int speed = TURN_SPEED) {
  if (direction == TURN_RIGHT) {
    drive(-speed, speed);
  } else {
    drive(speed, -speed);
  }
}

void readSensors(unsigned long elapsed[]) {
  unsigned long releasedAt[SENSOR_COUNT];
  bool pending[SENSOR_COUNT];
  int remaining = SENSOR_COUNT;

  for (const LineSensor& s : SENSORS) {
    digitalWrite(s.pin, HIGH);
    pinMode(s.pin, OUTPUT);
  }

  delayMicroseconds(10);

  for (int i = 0; i < SENSOR_COUNT; i++) {
    pinMode(SENSORS[i].pin, INPUT);
    releasedAt[i] = micros();
    pending[i] = true;
  }

  while (remaining > 0) {
    for (int i = 0; i < SENSOR_COUNT; i++) {
      if (!pending[i]) continue;

      unsigned long duration = micros() - releasedAt[i];

      if (duration >= TIMEOUT_US) {
        elapsed[i] = TIMEOUT_US;
      } else if (digitalRead(SENSORS[i].pin) == LOW) {
        elapsed[i] = duration;
      } else {
        continue;
      }

      pending[i] = false;
      remaining--;
    }
  }
}

int sensorPos(int i) {
  int p = 2 * i - (SENSOR_COUNT - 1);
  return S03_IS_LEFT ? p : -p;
}

int degToUs(int deg) {
  return SERVO_MIN_US + (long)deg * (SERVO_MAX_US - SERVO_MIN_US) / 180;
}

void forkTo(int deg) {
  int us = (deg == FORK_DOWN_DEG) ? forkDownUs : degToUs(deg);
  forkServo.writeMicroseconds(us);
  Serial.printf("지게 서보 → %d도 (%dus)\n", deg, us);
}

bool middleLine(const bool black[], int count, float error,
                int maxBlack = 2, float maxError = 1.2f) {
  return count > 0 &&
         count <= maxBlack &&
         (black[SENSOR_COUNT / 2 - 1] ||
          black[SENSOR_COUNT / 2]) &&
         !black[LEFT_OUTER] &&
         !black[RIGHT_OUTER] &&
         fabsf(error) <= maxError;
}

float lastError = 0.0f;

float prevFollowError = 0.0f;
float searchSign = 1.0f;
bool nhCornerUsed = false;
unsigned long nhOffCenterAt = 0;
// N→H: 선 위에서 실제로 따라간 시간(놓쳐서 찾는 시간 제외). T는 코너를 지나 한참 뒤에 나온다
// 로그 기준: 초록 코너 ≈ 3.5초, T ≈ 7.5초 → 그 사이 값
unsigned long nhFollowMs = 0;
unsigned long nhTArmMs = 6000;   // 코너를 못 알아봤을 때만 쓰는 예비 기준
bool nhArmedPrinted = false;
// 초록 코너 → T = 약 34cm(현장 측정), 속도 50에서 약 3초.
// 선 따라간 시간만으로 T를 찾게 하면 T를 지나친 뒤에 찾기 시작해 D쪽 모서리에서 우회전함(v84 로그)
// → 초록 코너(왼쪽 넓은 검정)를 본 뒤 1초부터 T를 찾는다
constexpr unsigned long NH_CORNER_MIN_FOLLOW_MS = 1500;
constexpr unsigned long NH_AFTER_CORNER_MS = 1000;
bool nhCornerSeen = false;
unsigned long nhCornerFollowMs = 0;
bool nhCornerSearch = false;

int turnSlowSpeed() {
  return ((plan == PLAN_RETURN || plan == PLAN_T_TEST)) ? RETURN_TURN_SLOW_SPEED : TURN_SLOW_SPEED;
}

int curBaseSpeed() {
  // 돌아올 때는 팔레트를 실어 관성이 커서 갈림길을 지나치므로 느리게
  return ((plan == PLAN_RETURN || plan == PLAN_T_TEST)) ? RETURN_SPEED : BASE_SPEED;
}

void followAligned(float error) {
  prevFollowError = lastError;
  lastError = error;
  // 속도를 낮춰도 보정은 그대로면 상대적으로 너무 세게 꺾여 지그재그가 된다 → 속도 비율만큼 줄인다
  int base = curBaseSpeed();
  float scale = static_cast<float>(base) / REF_SPEED;
  int limit = static_cast<int>(FOLLOW_CORR_MAX * scale);

  int correction = constrain(
    static_cast<int>(KP * scale * error),
    -limit,
    limit
  );

  drive(
    base + correction,
    base - correction
  );
}

void checkRotationLine() {
  drive(0, 0);
  drv = D_ROTATE_CHECK;
  drvAt = millis();
  centerSeen = 0;

  Serial.println("中央 선 감지 → 정지 확인");
}

int researchTurn = TURN_LEFT;

void alignAligned(float error) {
  lastError = error;
  int correction = constrain(static_cast<int>(KP * error),
                             -ALIGN_CORR_MAX, ALIGN_CORR_MAX);
  drive(ALIGN_SPEED + correction, ALIGN_SPEED - correction);
}

void startResearch(Drive from, bool towardLastLine = false) {
  if (researchCount >= RESEARCH_MAX_COUNT) {
    finishPlan(false, "align_line_lost");
    return;
  }

  researchCount++;
  researchFrom = from;

  if (towardLastLine) {
    // lastError>0 이면 followAligned가 drive(+,-) 쪽으로 보정하므로 같은 방향으로 찾는다
    researchTurn = (lastError >= 0) ? TURN_LEFT : TURN_RIGHT;
  } else {
    researchTurn = (rotateDir == TURN_RIGHT) ? TURN_LEFT : TURN_RIGHT;
  }
  researchAt = millis();
  researchSweep = 0;
  drv = D_RESEARCH;

  Serial.printf("선 놓침 → 반대로 천천히 돌며 재탐색 (%d/%d)\n",
                researchCount, RESEARCH_MAX_COUNT);
}

void enterClear() {
  drive(0, 0);
  drv = D_CLEAR;
  drvAt = millis();

  featureSeen = 0;
  normalSeen = 0;
  lostAt = 0;
  segmentAt = drvAt;
}

void startLeg(int which) {
  routeIdx = 0;

  if (which == 0) {
    route = ROUTE_HD;
    routeCount = 2;
    legName = "H-D";
  } else if (which == 1) {
    route = ROUTE_DN;
    routeCount = 1;
    legName = "D-N";
  } else {
    route = ROUTE_NH;
    routeCount = 1;
    nhCornerUsed = false;
    nhCornerSearch = false;
    nhOffCenterAt = millis();
    nhFollowMs = 0;
    nhArmedPrinted = false;
    nhCornerSeen = false;
    nhCornerFollowMs = 0;
    legName = "N-H";
  }

  Serial.printf("구간 %s 시작\n", legName);
  enterClear();
}

void stopAll() {
  obstacleHold = false;
  drv = D_IDLE;
  plan = nullptr;
  drive(0, 0);
}

void finishPlan(bool ok, const char* err) {
  const Step* oldPlan = plan;
  stopAll();

  if (!ok) {
    task = T_STOPPED;
  } else if (oldPlan == PLAN_GO) {
    task = T_AWAY;
  } else if (oldPlan == PLAN_RETURN) {
    task = T_HOME;
  }

  if (!ok) {
    String msg = String("stop:") + (err ? err : "?");
    if (BT.hasClient()) BT.println(msg);
    Serial.println(msg);
  }

  doneMsg(curId, ok, err);
  curId = 0;

  if (!ok) {
    autoReturn = false;
  } else if (autoReturn && oldPlan == PLAN_GO) {
    autoReturn = false;
    Serial.println("all: D 작업 끝 → 바로 return");
    command("return", -1, 0);
  }
}

void startStep() {
  drvAt = millis();

  switch (plan[stepIdx]) {
    case S_LIFT:
      forkTo(FORK_LIFT_DEG);
      loaded = true;
      drv = D_WAIT_FORK;
      break;

    case S_DROP:
      forkTo(FORK_DOWN_DEG);
      loaded = false;
      drv = D_WAIT_FORK;
      break;

    case S_BACKUP:
      backupMs = (plan == PLAN_GO) ? homeBackupMs : BACKUP_MS;
      Serial.printf("회전 전 후진 %lums\n", backupMs);
      drv = D_BACKUP;
      break;

    case S_BACKUP_N:
      Serial.println("새 팔레트 들고 후진");
      backupMs = BACKUP_N_MS;
      drv = D_BACKUP;
      break;

    case S_SPIN:
    case S_TURN_LEFT:
      leftOldLine = false;
      centerSeen = 0;
      rotationIsSpin = true;
      rotationAt = drvAt;
      if (plan[stepIdx] == S_SPIN) {
        // spin 시험(PLAN_SPIN_TEST)은 H 출발 회전을 시험하는 용도라 H 방향을 따름
        rotateDir = (plan == PLAN_RETURN) ? N_SPIN_DIR : HOME_SPIN_DIR;
      } else {
        rotateDir = TURN_LEFT;
      }
      Serial.printf("%s (%s)\n",
                    plan[stepIdx] == S_SPIN ? "출발 회전·선 탐색" : "후진 끝 → 좌회전·선 탐색",
                    rotateDir == TURN_RIGHT ? "TURN_RIGHT" : "TURN_LEFT");
      spinIsUturn = (plan[stepIdx] == S_SPIN);
      researchCount = 0;
      drv = D_SPIN;
      break;

    case S_LEG_HD:
      startLeg(0);
      break;

    case S_LEG_DN:
      startLeg(1);
      break;

    case S_REV_BLIND:
      Serial.println("D에서 후진(선 약하게 보정) → 코너 보이면(최대 6초) 좌회전");
      drv = D_REV_BLIND;
      featureSeen = 0;
      revBlindDone = false;
      revLineStarted = false;
      break;

    case S_REV_DN:
      startLeg(1);
      Serial.println("D에서 후진으로 코너까지");
      drv = D_REV_FOLLOW;
      drvAt = millis();
      normalSeen = 0;
      featureSeen = 0;
      revCleared = false;
      break;

    case S_LEG_NH:
      startLeg(2);
      break;

    case S_REV_TEST:
      Serial.printf("후진 직진 테스트 3초 (trim %d)\n", revTrim);
      drv = D_REV_TEST;
      break;

    case S_T_TEST:
      Serial.printf("T 우회전 시험 (nfwd %ldms) → 가로선 따라가다 T에서 우회전, H 띠에서 정지\n",
                    juncFwdNhMs);
      startLeg(2);
      nhFollowMs = NH_CORNER_MIN_FOLLOW_MS;
      nhOffCenterAt = millis();
      break;

    case S_END:
      finishPlan(true, nullptr);
      break;
  }
}

void nextStep() {
  drive(0, 0);
  stepIdx++;
  startStep();
}

void runPlan(const Step* p) {
  plan = p;
  stepIdx = 0;
  startStep();
}

void finishRotationAlignment() {
  drive(0, 0);

  if (rotationIsSpin) {
    Serial.println("출발 정렬 완료 → 직선 추종");
    nextStep();
  } else {
    Serial.println("코너 정렬 완료 → 직선 추종");
    routeIdx++;
    enterClear();
  }
}

void failCurrent(const char* err) {
  if (curId == 0) return;

  stopAll();
  doneMsg(curId, false, err);
  curId = 0;
}

void command(const String& c, long id, long count) {
  if (c == "estop") {
    failCurrent("estop");
    stopAll();
    task = T_ESTOP;
    ack(id, true);
    doneMsg(id, true);
    return;
  }

  if (c == "reset") {
    if (task == T_ESTOP) {
      task = T_STOPPED;
    }

    ack(id, true);
    doneMsg(id, true);
    return;
  }

  if (id == 0) {
    ack(id, false, "invalid_id");
    return;
  }

  if (curId != 0) {
    ack(id, false, "busy");
    return;
  }

  if (task == T_ESTOP) {
    ack(id, false, "estop");
    return;
  }

  if (c == "go") {
    if (task != T_HOME) {
      ack(id, false, "not_home");
      return;
    }

    curId = id;
    task = T_GOING;

    ack(id, true);
    runPlan(PLAN_GO);
    return;
  }

  if (c == "return") {
    if (task != T_AWAY) {
      ack(id, false, "not_away");
      return;
    }

    curId = id;
    task = T_RETURNING;

    ack(id, true);
    runPlan(PLAN_RETURN);
    return;
  }

  ack(id, false, "unknown");
}

void control() {
  unsigned long elapsed[SENSOR_COUNT];
  readSensors(elapsed);

  bool black[SENSOR_COUNT];
  int blackCount = 0;
  int positionSum = 0;

  for (int i = 0; i < SENSOR_COUNT; i++) {
    black[i] = elapsed[i] > SENSORS[i].thresholdUs
            && elapsed[i] < TIMEOUT_US;
  }

  static int timeoutSeen[SENSOR_COUNT] = {0};
  static bool dead[SENSOR_COUNT] = {false};

  for (int i = 0; i < SENSOR_COUNT; i++) {
    timeoutSeen[i] = elapsed[i] >= TIMEOUT_US ? timeoutSeen[i] + 1 : 0;
    bool nowDead = (i == DEAD_SENSOR) || timeoutSeen[i] >= DEAD_CONFIRM;

    if (nowDead != dead[i]) {
      dead[i] = nowDead;
      Serial.printf("센서 %d %s\n", i, nowDead ? "고장으로 봄 → 옆 센서로 대신" : "정상 복귀");
    }
  }

  int deadCount = 0;
  for (int i = 0; i < SENSOR_COUNT; i++) {
    if (dead[i]) deadCount++;
  }

  if (deadCount == 1) {
    for (int i = 0; i < SENSOR_COUNT; i++) {
      if (!dead[i]) continue;

      if (i == 0) {
        black[i] = black[1];
      } else if (i == SENSOR_COUNT - 1) {
        black[i] = black[i - 1];
      } else {
        black[i] = black[i - 1] || black[i + 1];
      }
    }

    // 선이 센서 한 칸 폭이라 고장 센서 바로 밑에 오면 전부 흰색으로 보임
    // → 방금까지 가운데였으면 잠깐은 고장 센서 밑에 선이 있다고 본다
    static unsigned long hiddenSince = 0;
    bool anyBlack = false;
    for (int i = 0; i < SENSOR_COUNT; i++) anyBlack = anyBlack || black[i];

    int deadIdx = -1;
    for (int i = 1; i < SENSOR_COUNT - 1; i++) if (dead[i]) deadIdx = i;

    bool following = ((plan != PLAN_RETURN && plan != PLAN_T_TEST)) || drv == D_FOLLOW || drv == D_CLEAR;
    if (following && !anyBlack && deadIdx >= 0 &&
        fabsf(lastError - sensorPos(deadIdx)) <= HIDDEN_ERR_MAX) {
      if (hiddenSince == 0) hiddenSince = millis();
      unsigned long hiddenMax = ((plan == PLAN_RETURN || plan == PLAN_T_TEST)) ? HIDDEN_MAX_RETURN_MS : HIDDEN_MAX_GO_MS;
      if (millis() - hiddenSince <= hiddenMax) black[deadIdx] = true;
    } else if (anyBlack) {
      hiddenSince = 0;
    }
  }

  for (int i = 0; i < SENSOR_COUNT; i++) {
    if (black[i]) {
      blackCount++;
      positionSum += sensorPos(i);
    }
  }

  float error = blackCount
    ? static_cast<float>(positionSum) / blackCount
    : 0.0f;

  bool normal =
    blackCount > 0 &&
    blackCount <= NORMAL_LINE_MAX;

  bool fullBar = blackCount >= MARK_MIN_BLACK;

  unsigned long now = millis();

  if (debugPrint) {
    static unsigned long printedAt = 0;

    if (now - printedAt >= 300) {
      printedAt = now;

      for (int i = 0; i < SENSOR_COUNT; i++) {
        Serial.printf(
          "%5lu%s ",
          elapsed[i],
          black[i] ? "*" : " "
        );
      }

      Serial.printf(
        "검정 %d %s [%s] 구간:%s 단계:%d/%d 제어:%d 가운데:%d 흰색지남:%d 회전:%lums\n",
        blackCount,
        fullBar ? "전체" : "",
        taskName(task),
        legName,
        routeIdx,
        routeCount,
        static_cast<int>(drv),
        middleLine(black, blackCount, error) ? 1 : 0,
        leftOldLine ? 1 : 0,
        (drv == D_PIVOT || drv == D_SPIN) ? now - rotationAt : 0UL
      );
    }
  }

  bool rotating =
    drv == D_SPIN ||
    drv == D_PIVOT ||
    drv == D_ROTATE_CHECK ||
    drv == D_ALIGN;

  unsigned long turnLimit = rotationIsSpin
    ? SPIN_MAX_MS
    : PIVOT_MAX_MS;

  if (rotating && now - rotationAt >= turnLimit) {
    finishPlan(
      false,
      rotationIsSpin ? "spin_lost" : "turn_lost"
    );
    return;
  }

  if (obstacleHold) {
    drive(0, 0);
    return;
  }

  switch (drv) {
    case D_IDLE:
      drive(0, 0);
      return;

    case D_WAIT_FORK:
      drive(0, 0);

      if (now - drvAt >= FORK_MS) {
        nextStep();
      }
      return;

    case D_BACKUP:
      if (now - drvAt >= backupMs) {
        nextStep();
      } else {
        drive(-BACK_SPEED, -BACK_SPEED);
      }
      return;

    case D_SPIN:
      pivot(rotateDir,
            (leftOldLine && blackCount > 0) ? turnSlowSpeed() : TURN_SPEED);

      if (blackCount == 0) {
        leftOldLine = true;
      }

      // 고장 센서를 옆 값으로 채우면 선이 3칸으로 보여 엄격한 판정(2칸)을 자주 놓친다
      // → 3칸·오차 1.5까지 받고, 비뚤게 서도 다음 정렬 단계에서 제자리 회전으로 바로잡는다
      if (leftOldLine &&
          now - rotationAt >= (spinIsUturn ? UTURN_MIN_MS : SPIN_MIN_MS) &&
          middleLine(black, blackCount, error, MIDDLE_MAX_BLACK, MIDDLE_MAX_ERROR)) {
        checkRotationLine();
      }
      return;

    case D_CLEAR:
      if (route != nullptr && route != ROUTE_NH &&
          routeIdx >= routeCount && fullBar) {
        featureSeen++;
        if (featureSeen >= DETECT_CONFIRM) {
          Serial.println("추종 시작 중 정지 띠 감지 → 정지");
          drive(0, 0);
          featureSeen = 0;
          drvAt = now;
          drv = D_SETTLE_MARK;
        }
        return;
      }

      normalSeen = normal ? normalSeen + 1 : 0;

      if (now - drvAt >= CLEAR_MIN_MS &&
          normalSeen >= NORMAL_CONFIRM) {
        drv = D_FOLLOW;
        featureSeen = 0;
        lostAt = 0;
      } else if (now - drvAt >= CLEAR_MAX_MS) {
        finishPlan(false, "clear_lost");
      } else if (blackCount == 0) {
        drive(0, 0);
        startResearch(D_CLEAR, true);
      } else {
        followAligned(error);
      }
      return;

    case D_RESEARCH:
      if (blackCount > 0) {
        drive(0, 0);
        drvAt = now;

        if (researchFrom == D_CLEAR) {
          Serial.println("선 다시 찾음 → 직선 추종 시작");
          drv = D_CLEAR;
          normalSeen = 0;
        } else {
          Serial.println("선 다시 찾음 → 정렬");
          rotationAt = now;
          drv = D_ROTATE_CHECK;
          centerSeen = 0;
        }
      } else if (now - researchAt >= (researchSweep == 0 ? RESEARCH_MAX_MS : RESEARCH_MAX_MS * 2)) {
        if (researchSweep < RESEARCH_SWEEP_MAX) {
          researchSweep++;
          researchTurn = (researchTurn == TURN_RIGHT) ? TURN_LEFT : TURN_RIGHT;
          researchAt = now;
          Serial.printf("못 찾음 → 반대로 돌며 다시 탐색 (%d/%d)\n",
                        researchSweep, RESEARCH_SWEEP_MAX);
        } else {
          finishPlan(false, "research_lost");
        }
      } else {
        pivot(researchTurn, SEARCH_SPEED);
      }
      return;

    case D_FOLLOW: {
      bool hasEvent = routeIdx < routeCount;
      bool detected = false;

      // 마지막 코너를 선만 따라 지나쳤으면 다음에 만나는 넓은 검정은 정지 띠다
      bool markInsteadOfCorner =
        hasEvent && route != ROUTE_NH &&
        routeIdx == routeCount - 1 &&
        now - segmentAt >= MARK_ARM_MS &&
        blackCount >= MARK_MIN_BLACK &&
        black[LEFT_OUTER] && black[RIGHT_OUTER];

      if (markInsteadOfCorner) {
        featureSeen++;
        if (featureSeen >= DETECT_CONFIRM) {
          Serial.println("코너 대신 정지 띠 → 정지");
          drive(0, 0);
          drvAt = now;
          featureSeen = 0;
          routeIdx = routeCount;
          drv = D_SETTLE_MARK;
        }
        return;
      }

      if (!hasEvent) {
        detected = fullBar;
      } else if (route == ROUTE_HD && routeIdx == 0) {
        detected = blackCount == SENSOR_COUNT;
      } else if (route == ROUTE_DN) {
        // D→N 갈림길: 아래로 내려가는 줄기가 왼쪽에 보임 (코너는 오른쪽)
        detected = now - segmentAt >= JUNCTION_ARM_MS &&
                   black[LEFT_OUTER] && !black[RIGHT_OUTER] && blackCount >= 3;
      } else if (route == ROUTE_NH) {
        // 선이 가장자리로 밀리거나 놓쳤다가 돌며 다시 잡는 중이면 선이 센서를 쓸고 지나가며
        // 갈림길(오른쪽 3~4칸) 모양이 잠깐 생긴다 → 코너에서 우회전 착각.
        // 선을 가운데로 0.5초 이상 안정되게 따라가던 중에만 홈 갈림길로 인정
        if (blackCount == 0 ||
            (blackCount <= NORMAL_LINE_MAX && fabsf(error) >= NH_OFFCENTER_ERR)) {
          nhOffCenterAt = now;
        }
        bool nhStable = now - nhOffCenterAt >= NH_STABLE_MS;
        static unsigned long nhLastAt = 0;
        if (blackCount > 0 && now - nhLastAt < 100) nhFollowMs += now - nhLastAt;
        nhLastAt = now;
        // 주의: 센서 이름(LEFT_OUTER=5번)과 실제 방향이 반대다.
        // 5번 쪽 = 실제 오른쪽. 현장에서 T 위에 세워 잰 값이 001111(5번 쪽)이었고,
        // 지금까지 "초록 코너"로 찍힌 001111이 실제 T, 우회전한 111100은 T에서 34cm 더 간 D쪽 모서리였다.
        // 초록 코너(실제 왼쪽 꺾임)는 0번 쪽에 보이므로 T 판정에 걸리지 않는다.
        bool nhArmed = nhFollowMs >= NH_CORNER_MIN_FOLLOW_MS;
        if (nhArmed && !nhArmedPrinted) {
          nhArmedPrinted = true;
          Serial.printf("  선 따라간 시간 %lums → 이제부터 T 갈림길 찾음\n", nhFollowMs);
        }
        // T 갈림길: 홈 줄기가 오른쪽으로 가로질러 보이는 시간이 짧아 한 번만 봐도 인정
        // 넓은 검정(5개 이상)만으로는 인정하지 않음 (코너의 넓은 검정을 갈림길로 볼 수 있어서)
        detected = nhArmed && nhStable && now - segmentAt >= JUNCTION_ARM_MS &&
                   black[LEFT_OUTER] && black[LEFT_OUTER - 1] &&
                   !black[RIGHT_OUTER] && blackCount >= 3;
      } else if (route == ROUTE_HD && routeIdx == 1) {
        detected =
          black[LEFT_OUTER] &&
          blackCount >= CORNER_MIN_BLACK;
      } else {
        detected = blackCount >= CORNER_MIN_BLACK;
      }

      featureSeen = detected ? featureSeen + 1 : 0;

      if (featureSeen >= (route == ROUTE_NH ? 1 : DETECT_CONFIRM)) {
        drive(0, 0);
        drvAt = now;
        featureSeen = 0;

        if (!hasEvent) {
          Serial.println("목적지 정지 띠 감지");
          drv = D_SETTLE_MARK;
        } else {
          turnDirection = route[routeIdx];

          if (route == ROUTE_NH) {
            Serial.printf("  감지 순간 센서(0~5): %d%d%d%d%d%d  선 따라간 시간 %lums\n",
                          black[0], black[1], black[2], black[3], black[4], black[5], nhFollowMs);
          }
          Serial.printf(
            "%s %d번째 지점: %s\n",
            legName,
            routeIdx + 1,
            turnDirection == TURN_LEFT ? "좌회전" :
            turnDirection == TURN_RIGHT ? "우회전" : "직진"
          );

          if (turnDirection == GO_STRAIGHT) {
            drv = D_CROSS;
            normalSeen = 0;
          } else {
            drv = D_ADVANCE;
            nhAdvPhase = 0;
            nhAdvAt = now;
          }
        }
        return;
      }

      if (blackCount == 0) {
        if (lostAt == 0) {
          lostAt = now;
          // 마지막 위치 + 움직이던 방향으로 선이 빠져나간 쪽을 예측
          float predicted = lastError + 3.0f * (lastError - prevFollowError);
          searchSign = (predicted >= 0) ? 1.0f : -1.0f;
          // N→H 첫 코너는 항상 좌회전 → 왼쪽(pivot TURN_LEFT = drive(+,-))부터 찾는다
          // 코너 한 번만 적용. 이후 가로선에서 놓칠 때까지 왼쪽으로 돌면 홈 반대로 간다
          nhCornerSearch = (route == ROUTE_NH && routeIdx == 0 && !nhCornerUsed);
          if (nhCornerSearch) {
            nhCornerUsed = true;
            searchSign = 1.0f;
          }
          Serial.printf("선 놓침 → %s 쪽으로 돌며 찾기\n",
                        searchSign > 0 ? "보정(+)" : "보정(-)");
        }

        if (now - lostAt >= LOST_GIVEUP_MS) {
          finishPlan(false, "line_lost");
          return;
        }

        // 마지막 쪽 0.8초 → 반대쪽 1.6초 → 다시 처음 쪽 2.4초 … 점점 넓게 좌우로 찾는다
        unsigned long t = now - lostAt;
        // N→H 첫 코너는 90도 좌회전이라 첫 탐색을 길게 잡아 반대로 꺾지 않게 한다
        unsigned long span = nhCornerSearch ? NH_CORNER_SEARCH_MS : LOST_SWEEP_MS;
        bool towardLast = true;
        while (t >= span) {
          t -= span;
          span += LOST_SWEEP_MS;
          towardLast = !towardLast;
        }
        bool turnPlus = (searchSign > 0) == towardLast;
        if (turnPlus) {
          drive(SEARCH_SPEED, -SEARCH_SPEED);
        } else {
          drive(-SEARCH_SPEED, SEARCH_SPEED);
        }
        return;
      }

      lostAt = 0;
      followAligned(error);
      return;
    }

    case D_REV_FOLLOW: {
      if (now - drvAt >= REV_MAX_MS) {
        finishPlan(false, "rev_lost");
        return;
      }

      if (!revCleared) {
        normalSeen = normal ? normalSeen + 1 : 0;
        if (normalSeen >= NORMAL_CONFIRM) {
          revCleared = true;
          featureSeen = 0;
          Serial.println("D 정지 띠 벗어남 → 코너 찾는 중");
        }
      } else {
        bool cornerHere = now - drvAt >= REV_MIN_MS &&
                          blackCount >= CORNER_MIN_BLACK;
        featureSeen = cornerHere ? featureSeen + 1 : 0;
        if (featureSeen >= DETECT_CONFIRM) {
          Serial.println("후진 중 코너 감지 → 조금 더 후진");
          featureSeen = 0;
          drv = D_REV_PAST;
          drvAt = now;
          return;
        }
      }

      if (blackCount == 0) {
        if (lostAt == 0) lostAt = now;
        if (now - lostAt >= LOST_STOP_MS) {
          finishPlan(false, "rev_line_lost");
          return;
        }
        if (lastError >= 0) drive(SEARCH_SPEED, -SEARCH_SPEED);
        else drive(-SEARCH_SPEED, SEARCH_SPEED);
      } else {
        lostAt = 0;
        static float prevRevError = 0.0f;
        float dError = (lastError == 0.0f && prevRevError == 0.0f) ? 0.0f : error - prevRevError;
        prevRevError = error;
        lastError = error;
        // 센서가 뒤따라오는 쪽이라, 전진처럼 선 쪽으로 틀면 점점 벌어진다(트레일러와 같음)
        // → 반대로 틀고, 변화량(D)으로 흔들림을 잡는다
        float u = -(REV_KP * error + REV_KD * dError);
        int c = constrain(static_cast<int>(u), -REV_CORR_MAX, REV_CORR_MAX);
        drive(-(REV_SPEED - c), -(REV_SPEED + c));
      }
      return;
    }

    case D_REV_BLIND: {
      if (now - drvAt < revStraightMs) {
        drive(-(REV_SPEED + revTrim), -(REV_SPEED - revTrim));
        return;
      }
      bool cornerHere = REV_STOP_AT_CORNER &&
                        now - drvAt >= REV_MIN_MS && blackCount >= CORNER_MIN_BLACK;
      featureSeen = cornerHere ? featureSeen + 1 : 0;

      if (featureSeen >= DETECT_CONFIRM) {
        Serial.printf("후진 중 코너 감지 → %lums 앞으로 간 뒤 좌회전\n", revFwdMs);
        featureSeen = 0;
        revBlindDone = true;
        drv = D_REV_PAST;
        drvAt = now;
      } else if (now - drvAt >= REV_TIME_MS) {
        Serial.println("코너 못 보고 최대 시간 → 좌회전");
        nextStep();
      } else if (blackCount > 0 && blackCount <= NORMAL_LINE_MAX) {
        // 센서가 뒤따라오는 쪽이라 선 반대 방향으로 약하게 틀고(트레일러처럼),
        // 변화량으로 흔들림을 줄인다. 약하게만 써서 시간 후진을 살짝 바로잡는 정도
        static float prevE = 0.0f;
        if (!revLineStarted) {
          revLineStarted = true;
          prevE = error;
          Serial.printf("  똑바로 후진 %lums 끝 → 선 보정 후진\n", revStraightMs);
        }
        float dE = error - prevE;
        prevE = error;
        float u = -(REV_LINE_KP * error + REV_LINE_KD * dE);
        int c = constrain(static_cast<int>(u), -REV_LINE_MAX, REV_LINE_MAX);
        drive(-(REV_SPEED + revTrim - c), -(REV_SPEED - revTrim + c));
      } else {
        drive(-(REV_SPEED + revTrim), -(REV_SPEED - revTrim));
      }
      return;
    }

    case D_REV_TEST:
      if (now - drvAt >= REV_TEST_MS) {
        nextStep();
      } else {
        drive(-(REV_SPEED + revTrim), -(REV_SPEED - revTrim));
      }
      return;

    case D_REV_PAST:
      if (revBlindDone) {
        // 후진 때는 센서가 뒤따라오므로 센서가 코너를 볼 때 차체 중심은 이미 코너를 지나 있다
        // → 제자리 회전 원이 선에 안 닿음. 중심이 코너 위에 오도록 조금 앞으로 간 뒤 돈다
        if (now - drvAt >= revFwdMs) {
          drive(0, 0);
          revBlindDone = false;
          nextStep();
        } else {
          drive(REV_SPEED, REV_SPEED);
        }
        return;
      }
      if (now - drvAt >= REV_PAST_MS) {
        drive(0, 0);
        if (revBlindDone) {
          revBlindDone = false;
          nextStep();
          return;
        }
        turnDirection = route[routeIdx];
        drvAt = now;
        drv = D_TURN_SETTLE;
      } else {
        drive(-REV_SPEED, -REV_SPEED);
      }
      return;

    case D_ADVANCE: {
      if (route == ROUTE_NH && nhAdvPhase < 2) {
        if (nhAdvPhase == 0) {
          drive(0, 0);
          if (now - nhAdvAt < NH_STOP_MS) return;
          if (black[LEFT_OUTER]) {
            Serial.println("  멈춘 자리에서 홈 줄기 보임 → 바로 전진 단계");
            nhAdvPhase = 2;
            drvAt = now;
          } else {
            Serial.println("  멈춘 자리에 홈 줄기 없음(지나침) → 줄기 보일 때까지 후진");
            nhAdvPhase = 1;
            nhAdvAt = now;
          }
          return;
        }
        // nhAdvPhase == 1: 오른쪽 끝 센서가 홈 줄기를 다시 볼 때까지 후진
        if (black[LEFT_OUTER] && !black[RIGHT_OUTER]) {
          drive(0, 0);
          Serial.printf("  후진 %lums 만에 홈 줄기 다시 봄 → %ldms 전진 후 우회전\n",
                        now - nhAdvAt, juncFwdNhMs);
          nhAdvPhase = 2;
          drvAt = now;
        } else if (now - nhAdvAt >= NH_BACK_MAX_MS) {
          drive(0, 0);
          Serial.println("  후진해도 홈 줄기 못 봄 → 그 자리에서 우회전");
          nhAdvPhase = 3;
          drv = D_TURN_SETTLE;
          drvAt = now;
        } else {
          drive(-REV_SPEED, -REV_SPEED);
        }
        return;
      }
      long moveMs = (route == ROUTE_NH) ? juncFwdNhMs : (long)JUNC_FWD_MS;
      int fwdSpeed = curBaseSpeed();
      if ((route == ROUTE_HD && routeIdx == 1) ||
          now - drvAt >= (unsigned long)labs(moveMs)) {
        drive(0, 0);
        drv = D_TURN_SETTLE;
        drvAt = now;
      } else if (moveMs < 0) {
        drive(-BACK_SPEED, -BACK_SPEED);
      } else {
        drive(fwdSpeed, fwdSpeed);
      }
      return;
    }

    case D_TURN_SETTLE:
      drive(0, 0);

      if (now - drvAt >= TURN_SETTLE_MS) {
        drv = D_PIVOT;
        drvAt = now;
        rotationAt = now;
        rotationIsSpin = false;
        leftOldLine = false;
        centerSeen = 0;
        rotateDir = turnDirection;
        researchCount = 0;
      }
      return;

    case D_PIVOT: {
      pivot(turnDirection,
            (leftOldLine && blackCount > 0) ? turnSlowSpeed() : TURN_SPEED);

      if (blackCount == 0) {
        leftOldLine = true;
      }

      bool lastCorner =
        route == ROUTE_HD && routeIdx == 1;

      unsigned long minTurnMs = lastCorner
        ? LAST_CORNER_MIN_MS
        : PIVOT_MIN_MS;

      if (!leftOldLine && now - rotationAt >= PIVOT_ACCEPT_MS) {
        leftOldLine = true;
        Serial.println("흰색 못 봤지만 충분히 돌았음 → 가운데 선 찾으면 멈춤");
      }

      // N→H 홈 줄기 우회전: 줄기를 비스듬히 지나가면 4~5칸으로 보이거나 잠깐만 보여서
      // 가운데 판정(3칸 이하, 2번 연속)을 못 하고 그대로 돌아버린다
      // → 흰색을 지난 뒤 검정이 한 칸이라도 보이면 바로 멈추고, 정렬 단계에서 바로잡는다
      // 시간만 지나서 넘어간 경우(가로선 위에 그대로 있음)는 제외: 실제로 흰색을 본 뒤에만
      static bool nhSawWhite = false;
      if (now - rotationAt < 30) nhSawWhite = false;
      if (blackCount == 0) nhSawWhite = true;
      if (route == ROUTE_NH && routeIdx == 0 && nhSawWhite &&
          now - rotationAt >= PIVOT_MIN_MS && blackCount > 0) {
        Serial.printf("  홈 줄기 봄 %lums 센서(0~5): %d%d%d%d%d%d → 멈춤\n",
                      now - rotationAt,
                      black[0], black[1], black[2], black[3], black[4], black[5]);
        checkRotationLine();
        return;
      }

      centerSeen = (leftOldLine &&
                    now - rotationAt >= minTurnMs &&
                    middleLine(black, blackCount, error,
                               MIDDLE_MAX_BLACK, MIDDLE_MAX_ERROR))
        ? centerSeen + 1
        : 0;

      if (centerSeen >= DETECT_CONFIRM) {
        checkRotationLine();
      }
      return;
    }

    case D_ROTATE_CHECK:
      drive(0, 0);

      if (now - drvAt < LINE_CHECK_MS) {
        return;
      }

      if (blackCount == 0) {
        startResearch(D_ROTATE_CHECK);
        return;
      }

      Serial.println("회전 종료 → 좌우 속도로 직선 정렬");

      drv = D_ALIGN;
      drvAt = now;
      centerSeen = 0;
      return;

    case D_ALIGN:
      if (!rotationIsSpin && route != ROUTE_NH &&
          routeIdx == routeCount - 1 &&
          now - drvAt >= ALIGN_MARK_IGNORE_MS && fullBar) {
        featureSeen++;
        if (featureSeen >= DETECT_CONFIRM) {
          Serial.println("마지막 회전 후 정렬 중 정지 띠 감지 → 정지");
          drive(0, 0);
          routeIdx = routeCount;
          featureSeen = 0;
          drvAt = now;
          drv = D_SETTLE_MARK;
        }
        return;
      }
      featureSeen = 0;

      if (blackCount == 0) {
        drive(0, 0);
        startResearch(D_ROTATE_CHECK, true);
        return;
      }

      // 돌아올 때는 고장 센서 채움 때문에 선이 가운데 근처여도 3칸으로 보여 엄격 판정(2칸)을
      // 끝내 통과 못 하고 align_timeout이 남 → 돌아올 때는 회전 판정과 같은 완화 기준 사용
      centerSeen = (rotationIsSpin && (plan != PLAN_RETURN && plan != PLAN_T_TEST)
                     ? middleLine(black, blackCount, error)
                     : middleLine(black, blackCount, error,
                                  MIDDLE_MAX_BLACK, MIDDLE_MAX_ERROR))
        ? centerSeen + 1
        : 0;

      if (now - drvAt >= ALIGN_PROBE_MS &&
          centerSeen >= NORMAL_CONFIRM) {
        finishRotationAlignment();
      } else if (now - drvAt >= ALIGN_MAX_MS) {
        finishPlan(false, "align_timeout");
      } else {
        if (fabsf(error) >= ALIGN_ROTATE_ERR) {
          lastError = error;
          if (error > 0) drive(SEARCH_SPEED, -SEARCH_SPEED);
          else drive(-SEARCH_SPEED, SEARCH_SPEED);
        } else {
          alignAligned(error);
        }
      }
      return;

    case D_CROSS: {
      normalSeen = normal ? normalSeen + 1 : 0;

      // D→N에서 갈림길이라 보고 직진했는데 앞에 선이 없으면 갈림길이 아니라 코너다 → 우회전
      static int crossWhite = 0;
      if (now - drvAt < 50) crossWhite = 0;
      crossWhite = (blackCount == 0) ? crossWhite + 1 : 0;
      if (route == ROUTE_DN && crossWhite >= CROSS_WHITE_TURN) {
        Serial.println("직진할 선 없음 → 코너로 보고 우회전");
        drive(0, 0);
        crossWhite = 0;
        turnDirection = TURN_RIGHT;
        drvAt = now;
        drv = D_TURN_SETTLE;
        return;
      }

      if (now - drvAt >= CROSS_MIN_MS &&
          normalSeen >= NORMAL_CONFIRM) {
        routeIdx++;
        featureSeen = 0;
        lostAt = 0;
        drv = D_FOLLOW;
      } else if (now - drvAt >= CROSS_MAX_MS) {
        finishPlan(false, "cross_lost");
      } else {
        drive(curBaseSpeed(), curBaseSpeed());
      }
      return;
    }

    case D_SETTLE_MARK:
      drive(0, 0);

      if (now - drvAt < SETTLE_MS) {
        return;
      }

      if (fullBar) {
        nextStep();
      } else {
        Serial.println("정지 띠 재탐색 후진");
        drv = D_BACK_MARK;
        drvAt = now;
      }
      return;

    case D_BACK_MARK:
      if (fullBar) {
        nextStep();
      } else if (now - drvAt >= BACK_LIMIT_MS) {
        finishPlan(false, "mark_lost");
      } else {
        drive(-BACK_SPEED, -BACK_SPEED);
      }
      return;
  }
}

float readUsCm() {
  digitalWrite(US_TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(US_TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(US_TRIG_PIN, LOW);
  unsigned long us = pulseIn(US_ECHO_PIN, HIGH, US_ECHO_TIMEOUT_US);
  return us == 0 ? -1.0f : us / 58.0f;
}

bool movingForward() {
  if (plan == nullptr) return false;
  if (route == ROUTE_DN && routeIdx >= routeCount) return false;
  switch (drv) {
    case D_CLEAR:
    case D_FOLLOW:
    case D_CROSS:
      return true;
    case D_ADVANCE:
      return (route != ROUTE_NH || nhAdvPhase >= 2) &&
             (route != ROUTE_NH || juncFwdNhMs > 0);
    default:
      return false;
  }
}

void releaseObstacle() {
  // 멈춰 있던 시간만큼 시간 기준값을 뒤로 밀어, 다시 출발했을 때 시간 초과로 실패하지 않게 함
  unsigned long held = millis() - obstacleAt;
  drvAt += held;
  segmentAt += held;
  rotationAt += held;
  researchAt += held;
  nhOffCenterAt += held;
  nhAdvAt += held;
  if (lostAt != 0) lostAt += held;
  obstacleHold = false;
  Serial.printf("장애물 치워짐 → 다시 출발 (%.1f초 멈춤)\n", held / 1000.0f);
}

void updateObstacle() {
  static unsigned long readAt = 0;
  static int nearCount = 0;
  static int farCount = 0;
  unsigned long now = millis();
  if (now - readAt < US_READ_MS) return;
  readAt = now;

  float cm = readUsCm();
  lastUsCm = cm;
  if (usPrint) {
    static unsigned long printedAt = 0;
    if (now - printedAt >= 300) {
      printedAt = now;
      if (cm < 0) Serial.println("초음파: 범위 밖");
      else Serial.printf("초음파: %.1f cm%s\n", cm, obstacleHold ? " (장애물 정지 중)" : "");
    }
  }

  bool nearRaw = cm > 0 && cm <= usStopCm;
  static unsigned long clearSince = 0;

  if (!obstacleHold) {
    bool nearNow = usEnabled && movingForward() && nearRaw;
    nearCount = nearNow ? nearCount + 1 : 0;
    if (nearCount >= US_CONFIRM) {
      nearCount = 0;
      farCount = 0;
      obstacleHold = true;
      obstacleAt = now;
      clearSince = 0;
      drive(0, 0);
      Serial.printf("앞 %.1fcm 장애물 → 정지 (%.0fcm 안이 %lu초 비면 다시 출발)\n",
                    cm, usStopCm, usClearMs / 1000);
      if (BT.hasClient()) BT.println("{\"t\":\"obstacle\",\"on\":1}");
    }
    return;
  }

  if (!usEnabled) {
    releaseObstacle();
    if (BT.hasClient()) BT.println("{\"t\":\"obstacle\",\"on\":0}");
    return;
  }
  farCount = nearRaw ? 0 : farCount + 1;
  nearCount = nearRaw ? nearCount + 1 : 0;
  if (nearCount >= US_CONFIRM) {
    if (clearSince != 0) Serial.println("  다시 가까이 있음 → 기다림 처음부터");
    clearSince = 0;
  } else if (!nearRaw && clearSince == 0) {
    clearSince = now;
  }
  if (clearSince != 0 && now - clearSince >= usClearMs) {
    farCount = 0;
    nearCount = 0;
    clearSince = 0;
    releaseObstacle();
    if (BT.hasClient()) BT.println("{\"t\":\"obstacle\",\"on\":0}");
  }
}

String getStr(const String& j, const char* key) {
  String k = String("\"") + key + "\":\"";
  int p = j.indexOf(k);

  if (p < 0) return "";

  p += k.length();
  int e = j.indexOf('"', p);

  return e < 0 ? "" : j.substring(p, e);
}

long getNum(const String& j, const char* key) {
  String k = String("\"") + key + "\":";
  int p = j.indexOf(k);

  return p < 0 ? 0 : j.substring(p + k.length()).toInt();
}

void handleLine(String line, bool fromBT) {
  line.trim();

  if (!line.length()) return;

  if (fromBT) {
    lastLink = millis();
  }

  if (line.startsWith("{")) {
    String c = getStr(line, "c");

    if (c == "hb") return;

    command(c, getNum(line, "id"), getNum(line, "count"));
    return;
  }

  if (line == "d") {
    debugPrint = !debugPrint;

    Serial.println(
      debugPrint ? "센서 출력 켬" : "센서 출력 끔"
    );
    return;
  }

  if (line == "us") {
    usPrint = !usPrint;
    Serial.println(usPrint ? "초음파 거리 출력 켬" : "초음파 거리 출력 끔");
    return;
  }

  if (line.startsWith("usd ")) {
    usStopCm = constrain(line.substring(4).toFloat(), 5.0f, 100.0f);
    Serial.printf("장애물 멈출 거리 = %.1f cm\n", usStopCm);
    return;
  }

  if (line.startsWith("fus ")) {
    forkDownUs = constrain(static_cast<int>(line.substring(4).toInt()), degToUs(FORK_LIFT_DEG) + 50, FORK_DOWN_MAX_US);
    Serial.printf("지게 내림 펄스 = %dus (기본 2400) — 지금 내려 보려면 c\n", forkDownUs);
    return;
  }

  if (line.startsWith("hback ")) {
    homeBackupMs = constrain(line.substring(6).toInt(), 0L, (long)HOME_BACKUP_MAX_MS);
    Serial.printf("H 출발 후진 = %lums (기본 3000)\n", homeBackupMs);
    return;
  }

  if (line.startsWith("usw ")) {
    usClearMs = (unsigned long)(constrain(line.substring(4).toFloat(), 0.5f, 60.0f) * 1000);
    Serial.printf("장애물이 사라진 뒤 다시 출발까지 = %.1f초\n", usClearMs / 1000.0f);
    return;
  }

  if (line == "uson" || line == "usoff") {
    usEnabled = (line == "uson");
    Serial.println(usEnabled ? "장애물 정지 켬" : "장애물 정지 끔");
    return;
  }

  if (line.startsWith("nharm ")) {
    nhTArmMs = constrain(static_cast<int>(line.substring(6).toInt()), 0, 20000);
    Serial.printf("N→H T 갈림길 찾기 시작 = 선 따라간 지 %lums 뒤\n", nhTArmMs);
    return;
  }

  if (line.startsWith("nfwd ")) {
    juncFwdNhMs = constrain(static_cast<long>(line.substring(5).toInt()), -1500L, 1500L);
    Serial.printf("N→H 갈림길 감지 후 이동 = %ldms (%s)\n", juncFwdNhMs,
                  juncFwdNhMs < 0 ? "뒤로" : "앞으로");
    return;
  }

  if (line.startsWith("rstr ")) {
    revStraightMs = constrain(static_cast<int>(line.substring(5).toInt()), 0, 4000);
    Serial.printf("D 하역 뒤 똑바로 후진 = %lums\n", revStraightMs);
    return;
  }

  if (line.startsWith("fwd ")) {
    revFwdMs = constrain(static_cast<int>(line.substring(4).toInt()), 0, 1500);
    Serial.printf("코너 감지 후 전진 시간 = %lums\n", revFwdMs);
    return;
  }

  if (line.startsWith("trim ")) {
    revTrim = constrain(static_cast<int>(line.substring(5).toInt()), -20, 20);
    Serial.printf("후진 trim = %d (왼쪽 %d / 오른쪽 %d)\n",
                  revTrim, REV_SPEED + revTrim, REV_SPEED - revTrim);
    return;
  }

  if (line == "all") {
    autoReturn = (task == T_HOME && curId == 0);
    command("go", -1, 0);
    return;
  }

  if (line == "go" ||
      line == "return" ||
      line == "estop" ||
      line == "reset") {
    command(line, -1, 0);
    return;
  }

  if (line == "x" ||
      line == "c" ||
      line == "spin" ||
      line == "rt" ||
      line == "tt" ||
      line == "sethome") {
    if (task == T_ESTOP) {
      Serial.println("reset으로 비상정지를 해제하세요");
      return;
    }

    if (curId != 0) {
      Serial.println("작업 중에는 안 됨");
      return;
    }

    if (line == "x") {
      forkTo(FORK_LIFT_DEG);
    } else if (line == "c") {
      forkTo(FORK_DOWN_DEG);
    } else if (line == "spin") {
      curId = -1;
      runPlan(PLAN_SPIN_TEST);
    } else if (line == "rt") {
      curId = -1;
      runPlan(PLAN_REV_TEST);
    } else if (line == "tt") {
      curId = -1;
      runPlan(PLAN_T_TEST);
    } else {
      task = T_HOME;
      loaded = false;
      Serial.println("ok sethome (H)");
    }
    return;
  }

  Serial.println(
    "명령: go / return / all / estop / reset / sethome / d / x / c / spin / rt / tt / trim N / fwd N / rstr N / nfwd N / nharm N / us / usd N / usw N / uson / usoff / fus N / hback N"
  );
}

void readLines(Stream& input, String& buf, bool fromBT) {
  while (input.available()) {
    char ch = input.read();

    if (ch == '\n' || ch == '\r') {
      handleLine(buf, fromBT);
      buf = "";
    } else if (buf.length() < 120) {
      buf += ch;
    }
  }
}

void setup() {
  Serial.begin(115200);
  Serial2.begin(9600, SERIAL_8N1, MOTOR_RX, MOTOR_TX);

  for (const LineSensor& s : SENSORS) {
    pinMode(s.pin, INPUT);
  }

  drive(0, 0);

  pinMode(US_TRIG_PIN, OUTPUT);
  digitalWrite(US_TRIG_PIN, LOW);
  pinMode(US_ECHO_PIN, INPUT);

  forkServo.setPeriodHertz(50);
  forkServo.attach(FORK_PIN, SERVO_MIN_US, FORK_DOWN_MAX_US);
  forkServo.writeMicroseconds(forkDownUs);

  BT.begin(BT_NAME);

  Serial.println("AGV 6센서 중앙 감지 / 직선 보정 버전 (v95)");
  Serial.println("중앙 우회전: 검정 센서 6개, 2회 연속 확인");
  Serial.println("회전 후에는 재회전 없이 좌우 속도로 정렬");

  Serial.println(
    "명령: sethome / go / return / all / estop / reset / d / x / c / spin / hback N"
  );
}

void loop() {
  readLines(BT, bufBT, true);
  readLines(Serial, bufUSB, false);

  unsigned long now = millis();

  if (curId > 0 && now - lastLink > LINK_TIMEOUT_MS) {
    task = T_STOPPED;
    failCurrent("link_lost");
  }

  static unsigned long lastControlAt = 0;

  if (now - lastControlAt >= CONTROL_INTERVAL_MS) {
    if (lastControlAt != 0 && now - lastControlAt > 200) {
      Serial.printf("제어 지연 %lums\n", now - lastControlAt);
    }
    lastControlAt = now;
    control();
  }

  updateObstacle();

  if (now - lastHb >= HB_MS) {
    lastHb = now;

    if (BT.hasClient()) {
      BT.println(
        "{\"t\":\"hb\",\"st\":\"" + String(taskName(task)) +
        "\",\"load\":" + (loaded ? "1" : "0") + "}"
      );
    }
  }
}
