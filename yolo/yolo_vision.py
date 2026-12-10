r"""
YOLO 검사 프로그램 (yolo_vision.py) — 통신 규약 v1.4, 3-2
============================================================
카메라 3대(위 top · 앞 front · 뒤 back)로 검사 부스를 지나는 퍽을 판정해서
vision/result를 퍽 하나당 1건 보낸다. 서버 PC에서 돈다. client_id = yolo

  - 퍽이 "기준 카메라" 화면의 기준선을 지나면 → 세 카메라로 몇 장씩 찍어 판정 → 합쳐서 1건 전송
  - 외관 합치기: 앞·뒤를 합쳐 흠이 신뢰도 0.45 이상으로 나온 프레임이 2장 이상이면 불량
  - 극 방향 합치기: 위 카메라 신뢰도 ≥ TOP_CONF → 위 카메라 값
                    아니면 앞·뒤가 같은 값일 때만 채택 → 그 외 unknown
  - 카메라 한 대라도 화면이 안 오면 status failed (error camera_error)
    앞·뒤에서 건전지를 못 찾으면 status failed (error low_confidence)
  - 같은 퍽 중복 방지: 화면 안 물체를 이전 화면과 짝지어 기준선 통과를 한 번만 셈 + 최소 간격(MIN_GAP_SEC)
  - cmd/yolo scan_pallet: 팔레트 카메라가 정해지기 전까지는 "가득 찬 팔레트에서 집어 간 칸을 뺀 목록"으로 답함
    (12/09) 라인이 대기(idle)일 때 시작(ui/cmd start)하면 항상 가득 찬 팔레트로 봄 → 중간에 끊고 다시 시작해도 0,0부터
            예전에는 팔레트가 다 비었을 때만 새 팔레트로 봐서, 중간에 끊으면 다음 회차가 집다 만 칸부터 이어서 집었음
  - 1초마다 hb/yolo (카메라별 상태 cams 포함), 끊기면 status/yolo offline (LWT)

모델 자리
  - 앞·뒤는 models\side_best.pt (YOLO11n)를 공유한다. 실제 카메라 번호를 CAMERAS의 source에 지정한다.
  - 상단 모델이 학습되면 top의 "model"에 파일 경로를 넣는다.
  - 학습 클래스 이름 약속 (아래 "클래스 이름" 설정, 학습 설정은 train\top.yaml · train\side.yaml)
      위(top): minus_up, plus_up  (박스 = 위에서 보이는 건전지 윗면)
      앞·뒤  : 건전지 몸통 박스 = object (극 방향 구분 없음). 기존 모델의 battery, normal도 몸통으로 인식한다.
               불량 부위 박스 = scratch, damage, corrosion → 이름 그대로 defects[].type
      모델을 열 때 약속에 없는 클래스 이름이 있으면 경고를 띄운다 (대문자·띄어쓰기는 자동으로 맞춤)
  - 실제 모드에서 모델이 아직 없는 카메라: 위 = 판정 없음(앞·뒤 값으로), 앞·뒤 = 정상·방향 모름 (무작위 가짜 판정 안 씀)

필요한 것: Python 3.11 이상
  python -m pip install "aiomqtt>=2" pydantic opencv-python
  python -m pip install ultralytics          ← 실제 모델(.pt)을 쓸 때만
  ..\server\line_common.py 를 같이 씀 (이 폴더를 C:\depal\yolo 에 두면 자동으로 찾음)

사용법
  python yolo_vision.py --fake            카메라·모델 없이 가짜 판정. 로봇팔 1이 퍽을 올리면 BOOTH_SEC 뒤 결과 전송
                                          (가짜 장치들과 회차 시험용. run_all.py --yolo-fake가 이것으로 켬)
  python yolo_vision.py                   CAMERAS에 설정한 실제 카메라·모델 사용
                                          동시에 http://127.0.0.1:8080/top · /left · /right MJPEG 송출
  python yolo_vision.py --show            기준 카메라 화면에 기준선·박스를 띄움 (기준선 위치 맞출 때)
  python yolo_vision.py --check           카메라·모델만 열어 보고 종료 (MQTT 없이)
  가짜 판정 확률 조절: --defect 0.15 --plus-up 0.1 --fail 0.0 --seed 1

SC-200 모드 (SC200_FRONT_SIDE를 "left"/"right"로 지정)
  - 같은 폴더의 sc200_fixed_settings.py로 카메라마다 DSHOW 프리셋(포커스 278/450/465 등)을 넣은 뒤 MSMF로 촬영한다.
  - 카메라 번호: SC200_USB_LOCATIONS(USB 위치 → 역할)가 채워져 있으면 cam_identify.py의 방법으로
    DSHOW 번호와 MSMF 번호를 각각 찾는다. 같은 카메라라도 두 방식의 번호가 다를 수 있기 때문이다.
    못 찾으면(패키지 없음, 위치 미설정, 한 대라도 못 찾음, 번호 겹침) 세 대 모두 SC200_SOURCES 번호를 쓴다.
  - USB 위치 확인: python cam_identify.py  (python -m pip install cv2_enumerate_cameras)
"""

import os

# MSMF 카메라가 하드웨어 변환을 쓰면 여는 데 10초 넘게 걸린다 (11/26 노트북 시험).
# cv2를 처음 불러오기 전에 넣어야 하므로 맨 위에 둔다. cmd에서 직접 값을 정하면 그 값이 우선이다.
os.environ.setdefault("OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS", "0")

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# ===================== 수정할 값 =====================
BROKER_HOST = "127.0.0.1"
BROKER_PORT = 1883

# 카메라별 설정. source: 카메라 번호(0, 1, 2) / 동영상 파일 경로 / None(카메라 없음)
#                model : 모델 파일 경로(이 폴더 기준) 또는 "fake"
#                backend : "auto", "dshow", "msmf" (Windows 카메라 번호에만 적용)
#                flip_horizontal : 학습 때 좌우 반전한 L 카메라에만 True
#                controls : 장치별 gain, auto_exposure, exposure, auto_wb, wb_temperature 실측 설정
CAMERAS = {
    "top":   {"source": 0,    "model": "fake"},        # 학습 후 예: r"models\top_best.pt"
    "front": {"source": None, "model": r"models\side_best.pt", "flip_horizontal": False, "controls": {}},
    "back":  {"source": None, "model": r"models\side_best.pt", "flip_horizontal": False, "controls": {}},
}
# SC-200 시험 PC에서 앞 카메라가 물리적으로 "left"/"right" 중 어느 쪽인지 정한다.
# None이면 위 CAMERAS를 사용한다. USB를 다시 꽂은 날은 번호를 먼저 확인한다.
SC200_FRONT_SIDE: str | None = "left"   # 서버 PC: 측면 두 대가 같은 위치라 어느 쪽이든 됨 (12/03)
# 역할 → USB 위치 (cam_identify.py 표의 "USB 위치" 열, 예: "0007.0000.0003.001.002.000.000.000.000").
# 서버 PC에서 확인해 넣는다. USB 자리를 옮기면 다시 확인한다. 셋 다 채워야 사용한다.
SC200_USB_LOCATIONS: dict[str, str | None] = {  # 서버 PC 12/03 확인
    "top":   "0000.0014.0000.001.000.000.000.000.000",
    "right": "0000.0014.0000.005.000.000.000.000.000",
    "left":  "0000.0014.0000.006.000.000.000.000.000",
}
SC200_VID = 0x32E6               # SC-200 (VID_32E6&PID_9251)
# USB 위치로 못 찾을 때 쓰는 번호 (DSHOW·MSMF 공통). 서버 PC 값(12/03): 상단 0 / 오른쪽 1 / 왼쪽 2
SC200_SOURCES = {"top": 0, "right": 1, "left": 2}
FRAME_WIDTH, FRAME_HEIGHT = 640, 480
CAMERA_CONTROL_PROPERTIES = {
    "gain": "CAP_PROP_GAIN",
    "auto_exposure": "CAP_PROP_AUTO_EXPOSURE",
    "exposure": "CAP_PROP_EXPOSURE",
    "auto_wb": "CAP_PROP_AUTO_WB",
    "wb_temperature": "CAP_PROP_WB_TEMPERATURE",
}

# 기준선 (🟡 실물 시험 후 정함) — 규약 3-2: 앞 카메라 기준
TRIGGER_CAM = "front"
TRIGGER_FALLBACK = "top"         # 앞 카메라에 모델·카메라가 없으면 이 카메라로 기준선을 봄 (측면 모델 전)
LINE_AXIS = "x"                  # "x" = 세로선(벨트가 좌우로 흐를 때), "y" = 가로선
LINE_POS = 0.5                   # 화면 폭(또는 높이)의 비율. 0.5 = 가운데
LINE_DIR = +1                    # +1 = 왼쪽→오른쪽(위→아래)으로 지날 때, -1 = 반대
MAX_JUMP_PX = 150                # 이전 화면의 같은 물체로 볼 최대 이동 거리(픽셀)
MIN_GAP_SEC = 1.0                # 🟡 이 시간 안의 두 번째 통과는 같은 퍽으로 보고 버림 (벨트 속도로 계산)

# 판정
FRAMES_PER_CAM = 3               # 상단 및 기본 모드의 촬영 장수
FRAME_GAP_SEC = 0.05             # 기본 프레임 간격(초)
# 서버 PC에서 측정한 화면 1/3 → 2/3 이동 시간(초). None이면 기본 촬영을 사용한다.
# 값을 지정하면 측면만 2장 촬영하고, 앞 카메라 기준선을 이동 방향의 첫 1/3 지점에 둔다.
SIDE_POSITION_GAP_SEC: float | None = None
CAM_DELAY_SEC = {"top": 0.0, "front": 0.0, "back": 0.0}  # 기준선 통과 뒤 이 카메라를 찍기까지 (카메라 위치가 다를 때)
TOP_CONF = 0.50                  # 🟡 위 카메라 극 방향을 믿을 최소 신뢰도
SIDE_CONF = 0.50                 # 🟡 앞·뒤에서 건전지를 찾았다고 볼 최소 신뢰도
DEFECT_CONF = 0.45               # 불량 후보 박스의 최소 신뢰도
DEFECT_MIN_FRAMES = 2            # 앞·뒤 합산. 같은 프레임의 박스가 여러 개여도 한 장
TRIGGER_CONF = 0.40              # 기준선 통과를 볼 때 쓰는 최소 신뢰도
IMGSZ = 640                      # 학습 때 이미지 크기와 같게
CAM_TIMEOUT_SEC = 1.0            # 이 시간 넘게 새 화면이 없으면 카메라 오류
CHECK_WAIT_MAX_SEC = 10.0        # --check: 카메라마다 첫 화면이 올 때까지 기다리는 최대 시간

# WPF용 MJPEG. 실제 검사 모드에서만 켜며 Camera.latest()의 최신 화면을 재사용한다.
# LAN 송출 허용: 방화벽에서 승인된 관리자 PC만 접근하도록 제한한다.
MJPEG_HOST = "0.0.0.0"
MJPEG_PORT = 8080
MJPEG_MAX_FPS = 10.0
MJPEG_JPEG_QUALITY = 80
MJPEG_STALE_SEC = CAM_TIMEOUT_SEC

# 클래스 이름 (규약 3-2. 라벨링을 시작한 뒤에는 순서·이름을 바꾸지 않는다)
POLARITY_CLASSES = {"minus_up", "plus_up"}
NORMAL_CLASSES = {"object", "battery", "normal"}  # 몸통 클래스 (battery·normal은 기존 모델 호환)
DEFECT_CLASSES = {"scratch", "damage", "corrosion"}
IGNORE_CLASSES: set[str] = set()

# 판정 사진 저장 (확인·추가 학습용). captures\날짜\seq번호_카메라.jpg
SAVE_FRAMES = True
SAVE_DIR = HERE / "captures"
# 박스를 그린 사본도 captures\날짜\box\에 따로 저장 (원본은 학습용이라 그대로 둔다)
SAVE_BOX_FRAMES = True

# --fake 모드
BOOTH_SEC = 3.0                  # 퍽이 벨트에 올라간 뒤 부스 기준선까지 (--speed 1 기준, 가짜 Mega와 같은 값)
FAKE_DEFECT_TYPES = sorted(DEFECT_CLASSES)

# 팔레트 (팔레트 카메라 미정 ❓ — 정해지기 전까지 가득 찬 팔레트로 가정)
PALLET_ROWS, PALLET_COLS = 2, 3   # 팔레트 한 판 6개 = 2줄 × 3칸 (11/21 변경, 규약 v1.5.3. v1.5.1은 2×4)
# ====================================================

sys.path.insert(0, str(HERE.parent / "server"))   # line_common.py

import argparse
import asyncio
import contextlib
import json
import random
import threading
import time
from datetime import datetime

import aiomqtt

from line_common import now_str, run_device, run_main

CAM_NAMES = ("top", "front", "back")
SIDE_CAMS = ("front", "back")


def log(msg):
    print(f"{datetime.now():%H:%M:%S} {msg}", flush=True)


def class_name(name) -> str:
    """학습 클래스 이름 → 규약 값 (영문 소문자, 띄어쓰기·- 는 _, 64자 이하). 예: Plus-Up → plus_up"""
    return str(name).strip().lower().replace(" ", "_").replace("-", "_")[:64]


# ---------------------------------------------------------------- 카메라

SC200_ROLES = ("top", "left", "right")


def _strip_backend_offset(index: int, api: int) -> int:
    """cv2_enumerate_cameras 버전에 따라 번호에 백엔드 값(MSMF 1400, DSHOW 700)이 더해져 나온다 → 빼서 OpenCV 번호로"""
    return index - api if index >= api else index


def find_sc200_by_usb(locations, dshow_list, msmf_list, loc_of):
    """USB 위치로 역할별 (DSHOW 번호, MSMF 번호)를 찾는다.
    dshow_list·msmf_list: [(번호, 장치 경로, vid)], loc_of(장치 경로) → USB 위치 문자열 또는 "".
    다 찾으면 ({역할: (dshow, msmf)}, None), 하나라도 문제가 있으면 (None, 이유)."""
    if any(not locations.get(r) for r in SC200_ROLES):
        return None, "SC200_USB_LOCATIONS가 비어 있음"
    want = {str(locations[r]).strip().upper(): r for r in SC200_ROLES}
    if len(want) != 3:
        return None, "SC200_USB_LOCATIONS에 같은 USB 위치가 두 번 들어 있음"
    found = {"dshow": {}, "msmf": {}}
    for kind, items in (("dshow", dshow_list), ("msmf", msmf_list)):
        for index, path, vid in items:
            if vid is not None and vid != SC200_VID:
                continue
            role = want.get((loc_of(path) or "").strip().upper())
            if role is None:
                continue
            if role in found[kind]:
                return None, f"{kind.upper()}에서 {role} 위치의 카메라가 두 대로 보임"
            found[kind][role] = index
    missing = [f"{kind.upper()} {r}" for kind in ("dshow", "msmf") for r in SC200_ROLES if r not in found[kind]]
    if missing:
        return None, "못 찾음: " + ", ".join(missing)
    for kind in ("dshow", "msmf"):
        if len(set(found[kind].values())) != 3:
            return None, f"{kind.upper()} 번호가 겹침 {found[kind]}"
    return {r: (found["dshow"][r], found["msmf"][r]) for r in SC200_ROLES}, None


def _list_cameras(api):
    """[(OpenCV 번호, 장치 경로, vid)]"""
    from cv2_enumerate_cameras import enumerate_cameras
    return [(_strip_backend_offset(c.index, api), getattr(c, "path", "") or "", getattr(c, "vid", None))
            for c in enumerate_cameras(api)]


def resolve_sc200_numbers():
    """역할 → (DSHOW 번호, MSMF 번호). USB 위치로 못 찾으면 SC200_SOURCES를 둘 다에 쓴다."""
    fallback = {r: (SC200_SOURCES[r], SC200_SOURCES[r]) for r in SC200_ROLES}
    reason = None
    if all(SC200_USB_LOCATIONS.get(r) for r in SC200_ROLES):
        try:
            import cv2
            from cam_identify import instance_id_from_path, location_map
            locs = location_map()
            loc_of = lambda path: locs.get(instance_id_from_path(path) or "", "")
            numbers, reason = find_sc200_by_usb(SC200_USB_LOCATIONS, _list_cameras(cv2.CAP_DSHOW),
                                                _list_cameras(cv2.CAP_MSMF), loc_of)
            if numbers:
                log("[yolo] SC-200 번호 (USB 위치로 찾음): " + ", ".join(
                    f"{r} DSHOW {d} / MSMF {m}" for r, (d, m) in numbers.items()))
                return numbers
        except ModuleNotFoundError as exc:
            reason = f"{exc.name} 없음 (python -m pip install cv2_enumerate_cameras, cam_identify.py는 이 폴더에)"
        except Exception as exc:  # noqa: BLE001 - 찾기 실패는 대체 번호로 계속한다
            reason = f"찾기 오류: {exc!r}"
    else:
        reason = "SC200_USB_LOCATIONS 미설정"
    log(f"[yolo] SC-200 번호: SC200_SOURCES 사용 {SC200_SOURCES} ({reason}). "
        f"USB를 다시 꽂았다면 번호를 먼저 확인하세요.")
    return fallback


def sc200_configs(front_side):
    if front_side not in ("left", "right"):
        raise SystemExit("[yolo] SC200_FRONT_SIDE는 left, right 또는 None이어야 합니다.")
    if os.name != "nt":
        raise SystemExit("[yolo] SC-200 DSHOW/MSMF 모드는 Windows에서 지원합니다.")
    if (any(type(SC200_SOURCES[k]) is not int or SC200_SOURCES[k] < 0 for k in ("top", "left", "right"))
            or len(set(SC200_SOURCES.values())) != 3):
        raise SystemExit("[yolo] SC200_SOURCES에 서로 다른 카메라 번호 3개를 넣으세요.")
    back_side = "right" if front_side == "left" else "left"
    numbers = resolve_sc200_numbers()
    configs = {}
    for name, preset in (("top", "top"), ("front", front_side), ("back", back_side)):
        dshow_no, msmf_no = numbers[preset]
        cfg = dict(CAMERAS[name], source=msmf_no, preset_source=dshow_no, backend="msmf",
                   flip_horizontal=preset == "left", controls={}, preset=preset)
        if name == "top" and cfg["model"] == "fake":
            cfg["model"] = r"models\top_best.pt"
        configs[name] = cfg
    return configs


def apply_sc200_presets(configs):
    try:
        from sc200_fixed_settings import open_camera, apply_settings, PRESETS
    except ModuleNotFoundError as exc:
        if exc.name != "sc200_fixed_settings":
            raise
        raise SystemExit("[yolo] 이 파일과 같은 폴더에 sc200_fixed_settings.py를 넣으세요.") from exc
    for name, cfg in configs.items():
        index, preset = cfg.get("preset_source", cfg["source"]), cfg["preset"]
        try:
            cap = open_camera(index)
        except RuntimeError as exc:
            raise SystemExit(f"[yolo] {name} ({preset}, DSHOW 번호 {index}): 프리셋을 넣으려고 열지 못함 → "
                             f"cam_identify.py로 번호를 확인하세요") from exc
        try:
            if cap is None or not cap.isOpened():
                raise SystemExit(f"[yolo] {name} ({preset}, DSHOW 번호 {index}): DSHOW 프리셋 초기화 실패")
            if apply_settings(cap, PRESETS[preset]):
                log(f"[cam {name}] DSHOW 프리셋 적용 확인: {preset}, DSHOW 번호 {index} → MSMF 번호 {cfg['source']}")
            else:
                log(f"[cam {name}] ⚠ DSHOW 프리셋 일부 미적용: {preset}, DSHOW 번호 {index} "
                    f"(바로 위 목록 확인. 포커스가 다르면 다른 카메라에 들어갔거나 번호가 바뀐 것)")
        finally:
            if cap is not None:
                cap.release()
        time.sleep(0.3)


class Camera(threading.Thread):
    """카메라 하나를 계속 읽어 마지막 화면만 들고 있는다 (끊기면 2초마다 다시 열기)"""

    def __init__(self, name, source, *, backend="auto", flip_horizontal=False, controls=None, diagnostic=False):
        super().__init__(daemon=True, name=f"cam-{name}")
        self.cam_name, self.source = name, source
        self.backend = backend
        self.flip_horizontal = flip_horizontal
        self.controls = controls or {}
        self.diagnostic = diagnostic
        self.lock = threading.Lock()
        self.frame, self.t = None, 0.0
        self.count = 0
        self.stop_flag = False
        self.is_file = isinstance(source, str) and not source.isdigit()

    def _open(self):
        import cv2
        src = int(self.source) if isinstance(self.source, str) and self.source.isdigit() else self.source
        backends = [("auto", cv2.CAP_ANY)]
        if isinstance(src, int) and os.name == "nt":
            backends = [("dshow", cv2.CAP_DSHOW), ("msmf", cv2.CAP_MSMF)]
            if self.backend != "auto":
                backends = [(name, api) for name, api in backends if name == self.backend]
        for name, api in backends:
            cap = cv2.VideoCapture(src, api)
            if not cap.isOpened():
                cap.release()
                if self.diagnostic:
                    log(f"[cam {self.cam_name}] {name}: 열기 실패")
                continue
            applied = {}
            if isinstance(src, int):
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
                # 자동 제어 모드를 먼저 설정한 뒤 수동 값을 적용한다.
                for key in ("auto_exposure", "auto_wb", "gain", "exposure", "wb_temperature"):
                    if key in self.controls:
                        prop = getattr(cv2, CAMERA_CONTROL_PROPERTIES[key])
                        applied[key] = cap.set(prop, self.controls[key])
            ok, frame = cap.read()
            if not ok:
                cap.release()
                if self.diagnostic:
                    log(f"[cam {self.cam_name}] {name}: 첫 프레임 읽기 실패")
                continue
            log(f"[cam {self.cam_name}] {cap.getBackendName()} 열림 "
                f"(source={src!r}, {frame.shape[1]}x{frame.shape[0]}, 좌우반전={self.flip_horizontal})")
            if isinstance(src, int):
                for key, prop_name in CAMERA_CONTROL_PROPERTIES.items():
                    if self.diagnostic or key in applied:
                        value = cap.get(getattr(cv2, prop_name))
                        requested = f"요청={self.controls[key]}, set={applied[key]}, " if key in applied else ""
                        log(f"[cam {self.cam_name}] {key}: {requested}읽기값={value:.4g}")
            return cap, frame
        return None, None

    def run(self):
        import cv2
        reported = False
        while not self.stop_flag:
            cap, frame = self._open()
            if cap is None:
                if not reported:
                    log(f"[cam {self.cam_name}] 열 수 없음 (source={self.source!r}) → 2초마다 다시 시도")
                    reported = True
                time.sleep(2.0)
                continue
            reported = False
            fps = cap.get(5) or 30.0
            while not self.stop_flag:
                if frame is not None:
                    if self.flip_horizontal:
                        frame = cv2.flip(frame, 1)
                    with self.lock:
                        self.frame, self.t = frame, time.monotonic()
                        self.count += 1
                    if self.is_file:
                        time.sleep(1.0 / max(fps, 1.0))
                ok, frame = cap.read()
                if not ok:
                    if not self.is_file:
                        log(f"[cam {self.cam_name}] 화면을 읽지 못함 → 다시 열기")
                        break
                    cap.set(1, 0)               # 동영상 파일은 끝나면 처음부터 다시
                    frame = None
            cap.release()
            time.sleep(0.5)

    def latest(self, newer_than=0.0):
        """(화면, 시각). 화면이 없거나 newer_than보다 오래됐으면 (None, 0)"""
        with self.lock:
            if self.frame is None or self.t <= newer_than:
                return None, 0.0
            return self.frame.copy(), self.t

    def ok(self):
        with self.lock:
            return self.frame is not None and time.monotonic() - self.t < CAM_TIMEOUT_SEC


# ---------------------------------------------------------------- WPF용 MJPEG 송출

def mjpeg_camera_map(front_side):
    """URL의 물리 위치(top/left/right) → 내부 카메라 역할(top/front/back)."""
    if front_side == "right":
        return {"top": "top", "left": "back", "right": "front"}
    # SC200_FRONT_SIDE가 left이면 front가 왼쪽이다. SC-200 모드가 아니면 기존 front/left 관례를 쓴다.
    return {"top": "top", "left": "front", "right": "back"}


def make_mjpeg_handler(cameras, routes):
    from http.server import BaseHTTPRequestHandler
    from urllib.parse import urlsplit

    # One cache per camera, shared by all HTTP clients.
    # No background encoding when nobody is viewing.
    states = {
        name: {"lock": threading.Lock(), "jpg": None, "t": 0.0, "next": 0.0}
        for name in cameras
    }

    def latest_jpeg(cam_name):
        import cv2
        state = states[cam_name]
        with state["lock"]:
            now = time.monotonic()
            if now >= state["next"]:
                state["next"] = now + 1.0 / MJPEG_MAX_FPS
                frame, captured_at = cameras[cam_name].latest(newer_than=state["t"])
                if frame is not None and now - captured_at <= MJPEG_STALE_SEC:
                    ok, encoded = cv2.imencode(
                        ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), MJPEG_JPEG_QUALITY]
                    )
                    if ok:
                        state["jpg"], state["t"] = encoded.tobytes(), captured_at
            if time.monotonic() - state["t"] > MJPEG_STALE_SEC:
                return None, 0.0
            return state["jpg"], state["t"]

    class MjpegHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def do_GET(self):
            endpoint = urlsplit(self.path).path.strip("/")
            cam_name = routes.get(endpoint)
            if cam_name not in cameras:
                self.send_error(404, "camera stream not found")
                return

            # Slow clients cannot hold the shared cache lock during socket writes.
            self.connection.settimeout(3.0)
            self.send_response(200)
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Connection", "close")
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.end_headers()

            period = 1.0 / MJPEG_MAX_FPS
            last_t = 0.0
            last_sent = time.monotonic()
            try:
                while True:
                    jpg, captured_at = latest_jpeg(cam_name)
                    if jpg is not None and captured_at > last_t:
                        header = ("--frame\r\nContent-Type: image/jpeg\r\n"
                                  f"Content-Length: {len(jpg)}\r\n\r\n").encode("ascii")
                        self.wfile.write(header + jpg + b"\r\n")
                        self.wfile.flush()
                        last_t = captured_at
                        last_sent = time.monotonic()
                    elif time.monotonic() - last_sent > 5.0:
                        # Reconnect through the existing WPF retry logic.
                        return
                    time.sleep(period)
            except (OSError, TimeoutError):
                pass

        def log_message(self, fmt, *args):
            return

    return MjpegHandler


def start_mjpeg_server(cameras, front_side, host=MJPEG_HOST, port=MJPEG_PORT):
    """송출 서버를 시작한다. 포트 충돌이어도 YOLO 검사는 중단하지 않는다."""
    from http.server import ThreadingHTTPServer

    routes = mjpeg_camera_map(front_side)
    try:
        server = ThreadingHTTPServer((host, port), make_mjpeg_handler(cameras, routes))
    except OSError as exc:
        log(f"[mjpeg] ⚠ {host}:{port} 포트를 열 수 없음 ({exc}). 영상 송출 없이 YOLO 검사는 계속합니다.")
        return None
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True, name="mjpeg-server").start()
    shown_port = server.server_address[1]
    mapping = ", ".join(f"/{url}←{cam}" for url, cam in routes.items())
    log(f"[mjpeg] http://{host}:{shown_port} 송출 시작 (최대 {MJPEG_MAX_FPS:g}FPS, {mapping})")
    return server


# ---------------------------------------------------------------- 모델

class Model:
    """YOLO 모델 하나 (카메라마다 따로). 여러 스레드에서 부를 수 있게 잠금"""

    def __init__(self, path):
        p = Path(path)
        if not p.is_absolute():
            p = HERE / p
        if not p.exists():
            raise FileNotFoundError(f"모델 파일이 없음: {p}")
        from ultralytics import YOLO
        self.path = p
        self.yolo = YOLO(str(p))
        self.lock = threading.Lock()
        self.names = {i: class_name(n) for i, n in self.yolo.names.items()}
        unknown = [n for n in self.names.values()
                   if n not in POLARITY_CLASSES | NORMAL_CLASSES | DEFECT_CLASSES | IGNORE_CLASSES]
        if unknown:
            log(f"[yolo] ⚠ {p.name}: 약속에 없는 클래스 {unknown}. "
                f"학습 설정(train\\*.yaml)과 클래스 이름을 확인하세요.")

    def warmup(self):
        """빈 화면으로 한 번 돌려 둔다 (첫 판정만 1초 넘게 걸리는 것 방지). 걸린 시간(ms)을 돌려준다"""
        import numpy as np
        t0 = time.monotonic()
        self.detect(np.zeros((FRAME_HEIGHT, FRAME_WIDTH, 3), dtype=np.uint8), 0.25)
        return (time.monotonic() - t0) * 1000

    def detect(self, frame, conf):
        """[(클래스 이름, 신뢰도, (x1, y1, x2, y2)), ...]"""
        with self.lock:
            r = self.yolo.predict(frame, conf=conf, imgsz=IMGSZ, verbose=False)[0]
        out = []
        if r.boxes is None:
            return out
        for c, p, b in zip(r.boxes.cls.tolist(), r.boxes.conf.tolist(), r.boxes.xyxy.tolist()):
            if self.names[int(c)] in IGNORE_CLASSES:
                continue
            out.append((self.names[int(c)], float(p), tuple(b)))
        return out


def draw_boxes(frame, dets, cam):
    """저장용 사본에 검출 박스를 그린다. 판정 기준 신뢰도를 넘은 박스는 색(불량 빨강·극 방향 파랑·몸통 초록),
    못 넘은 박스는 얇은 회색 (판정에는 안 쓰였지만 모델이 본 것)"""
    import cv2
    view = frame.copy()
    for name, conf, (x1, y1, x2, y2) in dets:
        if name in DEFECT_CLASSES:
            color, need = (0, 0, 255), DEFECT_CONF
        elif name in POLARITY_CLASSES:
            color, need = (255, 128, 0), TOP_CONF if cam == "top" else SIDE_CONF
        else:
            color, need = (0, 200, 0), SIDE_CONF
        if conf < need:
            color, thick = (160, 160, 160), 1
        else:
            thick = 2
        p1, p2 = (int(x1), int(y1)), (int(x2), int(y2))
        cv2.rectangle(view, p1, p2, color, thick)
        cv2.putText(view, f"{name} {conf:.2f}", (p1[0], max(15, p1[1] - 5)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, thick)
    return view


# ---------------------------------------------------------------- 카메라별 판정

def judge_top(dets_per_frame):
    """위 카메라: 여러 장 중 신뢰도가 가장 높은 극 방향 박스 → (polarity 또는 None, conf)"""
    best = None
    for dets in dets_per_frame:
        for name, conf, _ in dets:
            if name in POLARITY_CLASSES and (best is None or conf > best[1]):
                best = (name, conf)
    if best is None:
        return None, 0.0
    return best[0], round(best[1], 3)


def judge_side(cam, dets_per_frame):
    """한 카메라의 프레임별 불량과 극 방향을 모은다."""
    found_conf = 0.0        # 어떤 클래스든 건전지를 찾음 (불량 부위만 보여도 찾은 것)
    body_conf = 0.0         # 건전지 몸통 박스의 신뢰도 → 정상일 때 conf
    defects: dict[str, float] = {}
    defect_frames = 0
    pol = None
    for dets in dets_per_frame:
        frame_has_defect = False
        for name, conf, _ in dets:
            found_conf = max(found_conf, conf)
            if name in POLARITY_CLASSES or name in NORMAL_CLASSES:
                body_conf = max(body_conf, conf)
            if name in POLARITY_CLASSES:
                if pol is None or conf > pol[1]:
                    pol = (name, conf)
            elif name in DEFECT_CLASSES and conf >= DEFECT_CONF:
                frame_has_defect = True
                defects[name] = max(defects.get(name, 0.0), conf)
        defect_frames += int(frame_has_defect)
    found = found_conf >= SIDE_CONF
    d_list = [{"type": t, "conf": round(c, 3), "cam": cam} for t, c in sorted(defects.items(), key=lambda x: -x[1])]
    return {"found": found,
            "result": "defect" if d_list else "normal",
            "conf": round(max(defects.values()) if d_list else (body_conf or found_conf), 3),
            "defects": d_list, "defect_frames": defect_frames, "normal_conf": round(body_conf or found_conf, 3),
            "polarity": pol[0] if pol else None,
            "pol_conf": round(pol[1], 3) if pol else 0.0}


class FakeJudge:
    """가짜 판정 (모델 자리). 카메라·모델 없이 같은 형식의 결과를 만든다"""

    def __init__(self, rnd, defect, plus_up, fail):
        self.rnd, self.defect, self.plus_up, self.fail = rnd, defect, plus_up, fail
        self.cur = None

    def new_puck(self):
        """퍽 하나의 '정답'을 먼저 정해 두고, 세 카메라가 그것을 보게 한다"""
        r = self.rnd
        x = r.random()
        self.cur = {
            "fail": r.random() < self.fail,
            "polarity": "plus_up" if x < self.plus_up else "minus_up",
            "top_unsure": r.random() < 0.08,            # 가끔 위 카메라가 애매 → 앞·뒤로 넘어감
            "defect_cam": r.choice(SIDE_CAMS) if r.random() < self.defect else None,
            "defect_type": r.choice(FAKE_DEFECT_TYPES),
        }

    def top(self):
        c = self.cur
        conf = self.rnd.uniform(0.25, 0.45) if c["top_unsure"] else self.rnd.uniform(0.85, 0.98)
        return c["polarity"], round(conf, 3)

    def side(self, cam):
        c, r = self.cur, self.rnd
        d = []
        if c["defect_cam"] == cam:
            d = [{"type": c["defect_type"], "conf": round(r.uniform(0.75, 0.97), 3), "cam": cam}]
        return {"found": True, "result": "defect" if d else "normal",
                "conf": d[0]["conf"] if d else round(r.uniform(0.85, 0.98), 3), "defects": d,
                "defect_frames": DEFECT_MIN_FRAMES if d else 0,
                "polarity": c["polarity"] if r.random() < 0.9 else None, "pol_conf": round(r.uniform(0.6, 0.9), 3)}


def neutral_side():
    """실제 모드에서 모델이 아직 없는 앞·뒤 카메라: 정상·방향 모름으로 둔다.
    무작위 가짜 판정을 섞으면 실제 건전지가 불량·재분류로 잘못 갈 수 있어서다 (가짜 판정은 --fake 때만)"""
    return {"found": True, "result": "normal", "conf": 1.0, "defects": [], "defect_frames": 0,
            "polarity": None, "pol_conf": 0.0}


# ---------------------------------------------------------------- 합치기 (규약 3-2)

def combine(seq, top, sides, cam_error):
    """top: (polarity, conf), sides: {"front": dict, "back": dict}, cam_error: 오류 난 카메라 이름 목록"""
    body = {"seq": seq, "ts": now_str()}
    fail = {"status": "failed", "result": None, "conf": None, "polarity": None, "defects": []}
    if cam_error:
        return body | fail | {"error": "camera_error", "cams": cam_error}
    not_found = [cam for cam in SIDE_CAMS if not sides[cam]["found"]]
    if not_found:
        return body | fail | {"error": "low_confidence", "cams": not_found}

    # 외관
    defect_frames = sum(sides[c]["defect_frames"] for c in SIDE_CAMS)
    if defect_frames >= DEFECT_MIN_FRAMES:
        defects = [d for c in SIDE_CAMS for d in sides[c]["defects"]]
        result, conf = "defect", max(d["conf"] for d in defects)
    else:
        result, conf = "normal", min(sides[c].get("normal_conf", sides[c]["conf"]) for c in SIDE_CAMS)
        defects = []

    # 극 방향: 위 카메라 우선 → 앞·뒤 일치 → unknown
    top_pol, top_conf = top
    if top_pol and top_conf >= TOP_CONF:
        polarity = top_pol
    elif sides["front"]["polarity"] and sides["front"]["polarity"] == sides["back"]["polarity"]:
        polarity = sides["front"]["polarity"]
    else:
        polarity = "unknown"

    per_cam = [{"cam": "top", "result": None, "conf": top_conf, "polarity": top_pol or "unknown"}]
    per_cam += [{"cam": c, "result": sides[c]["result"], "conf": sides[c]["conf"],
                 "polarity": sides[c]["polarity"] or "unknown"} for c in SIDE_CAMS]
    return body | {"status": "ok", "result": result, "conf": round(conf, 3), "polarity": polarity,
                   "defects": defects, "sides": per_cam, "defect_frames": defect_frames}


# ---------------------------------------------------------------- 기준선 감시 (스레드)

class LineWatcher(threading.Thread):
    """기준 카메라 화면에서 물체가 기준선을 지나면 on_cross() 호출"""

    def __init__(self, cam: Camera, model: Model, on_cross, show=False, line_pos=LINE_POS):
        super().__init__(daemon=True, name="line-watcher")
        self.cam, self.model, self.on_cross, self.show = cam, model, on_cross, show
        self.line_pos = line_pos
        self.stop_flag = False
        self.last_fire = 0.0

    def run(self):
        import cv2
        prev: list[float] = []      # 이전 화면 물체들의 위치(기준 축 좌표)
        last_t = 0.0
        while not self.stop_flag:
            frame, t = self.cam.latest(newer_than=last_t)
            if frame is None:
                time.sleep(0.01)
                continue
            last_t = t
            h, w = frame.shape[:2]
            line = (w if LINE_AXIS == "x" else h) * self.line_pos
            dets = self.model.detect(frame, TRIGGER_CONF)
            # 건전지 몸통 박스만 센다 (앞·뒤 모델은 몸통 + 불량 부위 박스가 같이 나오므로 한 퍽이 두 번 세지지 않게)
            bodies = [d for d in dets if d[0] in POLARITY_CLASSES | NORMAL_CLASSES]
            cur = []
            for _, _, (x1, y1, x2, y2) in bodies:
                cur.append((x1 + x2) / 2 if LINE_AXIS == "x" else (y1 + y2) / 2)
            fired = False
            for c in cur:
                if fired:
                    break
                if not prev:
                    break
                p = min(prev, key=lambda v: abs(v - c))           # 이전 화면의 같은 물체 (가장 가까운 것)
                if abs(p - c) > MAX_JUMP_PX:
                    continue
                if LINE_DIR * (p - line) < 0 <= LINE_DIR * (c - line):   # 이번 화면에서 기준선을 넘음
                    now = time.monotonic()
                    fired = True
                    if now - self.last_fire >= MIN_GAP_SEC:
                        self.last_fire = now
                        self.on_cross()
                    else:
                        log(f"[yolo] 기준선 통과 {now - self.last_fire:.2f}초 만에 또 → 같은 퍽으로 보고 버림")
            prev = cur
            if self.show:
                view = frame.copy()
                if LINE_AXIS == "x":
                    cv2.line(view, (int(line), 0), (int(line), h), (0, 255, 255), 2)
                else:
                    cv2.line(view, (0, int(line)), (w, int(line)), (0, 255, 255), 2)
                for name, conf, (x1, y1, x2, y2) in dets:
                    cv2.rectangle(view, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
                    cv2.putText(view, f"{name} {conf:.2f}", (int(x1), max(15, int(y1) - 5)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                cv2.imshow(f"trigger: {self.cam.cam_name} (q = close window)", view)
                if (cv2.waitKey(1) & 0xFF) in (ord("q"), 27):
                    cv2.destroyAllWindows()
                    self.show = False


# ---------------------------------------------------------------- 본체

class Vision:
    def __init__(self, args):
        self.a = args
        self.rnd = random.Random(args.seed)
        self.fake = FakeJudge(self.rnd, args.defect, args.plus_up, args.fail)
        self.cams: dict[str, Camera] = {}
        self.models: dict[str, Model | None] = {}
        self.queue: asyncio.Queue | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.client: aiomqtt.Client | None = None
        self.seq = 0
        self.watcher: LineWatcher | None = None
        self.mjpeg_server = None
        # 팔레트 (scan_pallet)
        self.all_cells = [(r, c) for r in range(PALLET_ROWS) for c in range(PALLET_COLS)]
        self.pallet = set(self.all_cells)
        self.pick_cmds: dict[str, int] = {}
        self.pick_cells: dict[str, tuple] = {}   # cmd_id → 칸 (pick 실패 때 목록에 되돌림)
        self.line_mode: str | None = None        # server/line의 mode (idle일 때 온 start만 새 팔레트로 봄)

    # ----- 준비 -----
    def setup(self):
        if self.a.fake:
            log("[yolo] --fake: 카메라·모델 없이 가짜 판정 (로봇팔 1이 퍽을 올리면 결과 전송)")
            return
        if SIDE_POSITION_GAP_SEC is not None and not (0 < SIDE_POSITION_GAP_SEC < float("inf")):
            raise SystemExit("[yolo] SIDE_POSITION_GAP_SEC에 양수 초 단위의 실측값을 넣으세요.")
        configs = CAMERAS
        if SC200_FRONT_SIDE is not None:
            configs = sc200_configs(SC200_FRONT_SIDE)
            apply_sc200_presets(configs)
        for name in CAM_NAMES:
            cfg = configs[name]
            if name in SIDE_CAMS and cfg["source"] is None:
                self.models[name] = None
                log(f"[yolo] {name}: 카메라 번호 미설정")
                continue
            if cfg["model"] == "fake":
                self.models[name] = None
            else:
                try:
                    self.models[name] = Model(cfg["model"])
                except FileNotFoundError as exc:
                    if not self.a.check:
                        raise
                    self.models[name] = None
                    log(f"[yolo] {name}: {exc}")
                else:
                    log(f"[yolo] {name} 모델: {self.models[name].path.name} 클래스 {list(self.models[name].names.values())}")
            if cfg["source"] is not None:
                backend = cfg.get("backend", "auto")
                controls = cfg.get("controls", {})
                if backend not in ("auto", "dshow", "msmf") or controls.keys() - CAMERA_CONTROL_PROPERTIES.keys():
                    raise SystemExit(f"[yolo] {name}: CAMERAS의 backend 또는 controls 설정을 확인하세요.")
                self.cams[name] = Camera(name, cfg["source"], backend=backend, controls=controls,
                                         flip_horizontal=cfg.get("flip_horizontal", False), diagnostic=self.a.check)
                self.cams[name].start()
            elif self.models[name] is not None:
                raise SystemExit(f"[yolo] {name}: 모델은 있는데 카메라(source)가 없음 → CAMERAS 확인")
        self.warmup_models()
        if self.a.check:
            return
        self.trigger = next((c for c in (TRIGGER_CAM, TRIGGER_FALLBACK)
                             if self.models.get(c) is not None and c in self.cams), None)
        if self.trigger is None:
            raise SystemExit(f"[yolo] 기준 카메라 {TRIGGER_CAM}(없으면 {TRIGGER_FALLBACK})에 카메라와 모델이 있어야 "
                             f"기준선 통과를 볼 수 있음\n       → CAMERAS를 확인하거나, 시험만 하려면 --fake")
        if SIDE_POSITION_GAP_SEC is not None and (
            self.trigger != "front" or not all(self.models[n] is not None for n in SIDE_CAMS)
        ):
            raise SystemExit("[yolo] 측면 2장 시험에는 앞 기준 카메라와 앞·뒤 모델을 설정해야 합니다.")
        if self.trigger != TRIGGER_CAM:
            log(f"[yolo] 기준 카메라 {TRIGGER_CAM}에 모델이 없어 {self.trigger}로 기준선을 봄")
        fakes = [n for n in CAM_NAMES if self.models[n] is None]
        if fakes:
            log(f"[yolo] 가짜 판정 카메라: {fakes} (모델이 생기면 CAMERAS에 경로를 넣으세요)")
        # --fake는 setup() 맨 앞에서, --check는 위에서 이미 반환하므로 실제 검사에만 송출한다.
        self.mjpeg_server = start_mjpeg_server(self.cams, SC200_FRONT_SIDE)

    def warmup_models(self):
        """불러온 모델을 빈 화면으로 한 번씩 돌린다 (앞·뒤는 같은 파일이라도 객체가 따로라 각각)"""
        for name, model in self.models.items():
            if model is not None:
                ms = model.warmup()
                log(f"[yolo] {name} 모델 미리 실행 {ms:.0f}ms ({model.path.name})")

    def cam_state(self):
        if self.a.fake:
            return {n: "fake" for n in CAM_NAMES}
        out = {}
        for n in CAM_NAMES:
            if n in self.cams:
                out[n] = "ok" if self.cams[n].ok() else "error"
            else:
                out[n] = "fake"
        return out

    # ----- 기준선 통과 → 판정 대기열 -----
    def on_cross(self):
        """다른 스레드에서 부름"""
        if self.loop and self.queue:
            self.loop.call_soon_threadsafe(self.queue.put_nowait, time.monotonic())

    # ----- 퍽 하나 판정 -----
    def _shoot(self, name):
        """카메라 하나로 프레임을 모은 뒤 판정한다. 필요한 프레임이 없으면 None."""
        cam = self.cams[name]
        side_gap = SIDE_POSITION_GAP_SEC if name in SIDE_CAMS else None
        frame_count = 2 if side_gap is not None else FRAMES_PER_CAM
        frame_gap = side_gap if side_gap is not None else FRAME_GAP_SEC
        frames = []
        next_capture = time.monotonic() + CAM_DELAY_SEC.get(name, 0.0)
        while len(frames) < frame_count and time.monotonic() < next_capture + CAM_TIMEOUT_SEC:
            f, t = cam.latest(newer_than=next_capture)
            if f is None:
                time.sleep(0.005)
                continue
            frames.append(f)
            next_capture = t + frame_gap
        if not frames or (side_gap is not None and len(frames) != frame_count):
            return None
        conf = min(TOP_CONF, SIDE_CONF, DEFECT_CONF) * 0.5 if name == "top" else min(SIDE_CONF, DEFECT_CONF) * 0.5
        dets = [self.models[name].detect(f, conf) for f in frames]
        return frames, dets

    def _judge_real(self, seq):
        """세 카메라 판정 (블로킹 → 스레드에서 실행)"""
        self.fake.new_puck()
        shots, cam_error = {}, []
        threads = {}

        def work(n):
            shots[n] = self._shoot(n)

        for n in CAM_NAMES:
            if self.models[n] is not None:
                threads[n] = threading.Thread(target=work, args=(n,))
                threads[n].start()
        for th in threads.values():
            th.join()

        top = (None, 0.0)            # 위 모델 없음 → 극 방향은 앞·뒤 값 또는 unknown(측정으로 확인)
        sides = {}
        for n in CAM_NAMES:
            if self.models[n] is None:
                if n != "top":
                    sides[n] = neutral_side()
                continue
            if shots.get(n) is None:
                cam_error.append(n)
                continue
            _, dets = shots[n]
            if n == "top":
                top = judge_top(dets)
            else:
                sides[n] = judge_side(n, dets)
        body = combine(seq, top, sides, cam_error)
        if SAVE_FRAMES and not self.a.no_save:
            mid = {n: len(s[0]) // 2 for n, s in shots.items() if s}
            self._save(seq, {n: shots[n][0][i] for n, i in mid.items()},
                       {n: shots[n][1][i] for n, i in mid.items()})
        return body

    def _judge_fake(self, seq):
        self.fake.new_puck()
        if self.fake.cur["fail"]:
            return combine(seq, (None, 0.0), {}, ["front"])
        return combine(seq, self.fake.top(), {c: self.fake.side(c) for c in SIDE_CAMS}, [])

    def _save(self, seq, frames, dets=None):
        import cv2
        folder = SAVE_DIR / datetime.now().strftime("%Y%m%d")
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%H%M%S")
        for n, f in frames.items():
            cv2.imwrite(str(folder / f"{stamp}_seq{seq:04d}_{n}.jpg"), f)
        if not SAVE_BOX_FRAMES or not dets:
            return
        box_folder = folder / "box"
        box_folder.mkdir(exist_ok=True)
        for n, f in frames.items():
            if n in dets:
                cv2.imwrite(str(box_folder / f"{stamp}_seq{seq:04d}_{n}_box.jpg"), draw_boxes(f, dets[n], n))

    async def judge_loop(self, client):
        self.client = client
        self.loop = asyncio.get_running_loop()
        self.queue = asyncio.Queue()
        if not self.a.fake and self.watcher is None:
            line_pos = LINE_POS
            if SIDE_POSITION_GAP_SEC is not None:
                line_pos = 1 / 3 if LINE_DIR > 0 else 2 / 3
            self.watcher = LineWatcher(self.cams[self.trigger], self.models[self.trigger], self.on_cross,
                                       self.a.show, line_pos=line_pos)
            self.watcher.start()
            log(f"[yolo] 기준선 감시 시작: {self.trigger} 카메라, {LINE_AXIS}={line_pos:.3f}, 방향 {LINE_DIR:+d}")
        while True:
            queued_at = await self.queue.get()   # 퍽 하나 → 순서대로 처리 (서버는 결과 순서로 퍽을 짝지음)
            self.seq += 1
            t0 = time.monotonic()
            if self.a.fake:
                body = self._judge_fake(self.seq)
            else:
                body = await asyncio.to_thread(self._judge_real, self.seq)
            ms = (time.monotonic() - t0) * 1000
            log(f"[yolo] vision/result seq {body['seq']}: {body['status']} {body.get('result')} "
                f"{body.get('polarity')}" + (f" {[d['type'] for d in body['defects']]}" if body.get("defects") else "")
                + (f" ({body.get('error')} {body.get('cams')})" if body.get("error") else "")
                + f" 흠 프레임={body.get('defect_frames', '-')} [{ms:.0f}ms]")
            with contextlib.suppress(aiomqtt.MqttError):
                await client.publish("vision/result", json.dumps(body, ensure_ascii=False), qos=1)
                if not self.a.fake:
                    elapsed_ms = (time.monotonic() - queued_at) * 1000
                    log(f"[yolo] seq {body['seq']}: 기준선 감지 → 브로커 발행 확인 {elapsed_ms:.0f}ms")

    # ----- MQTT: 다른 장치 메시지 -----
    async def _fake_booth(self):
        await asyncio.sleep(BOOTH_SEC * self.a.speed)
        if self.queue:
            self.queue.put_nowait(time.monotonic())

    def on_extra(self, topic, text):
        try:
            msg = json.loads(text)
        except ValueError:
            return
        if not isinstance(msg, dict):
            return
        if topic == "cmd/arm1" and msg.get("action") == "pick":
            cell = tuple((msg.get("params") or {}).get("cell", ()))
            self.pallet.discard(cell)
            self.pick_cmds[msg.get("cmd_id")] = msg.get("battery_id")
            self.pick_cells[msg.get("cmd_id")] = cell
        elif topic == "res/arm1" and msg.get("cmd_id") in self.pick_cmds:
            if msg.get("status") == "done":
                self.pick_cmds.pop(msg["cmd_id"])
                self.pick_cells.pop(msg["cmd_id"], None)
                if self.a.fake:                  # 가짜 모드: 퍽이 벨트에 올라감 → 곧 부스 통과
                    asyncio.get_running_loop().create_task(self._fake_booth())
            elif msg.get("status") in ("failed", "rejected"):
                self.pick_cmds.pop(msg["cmd_id"], None)
                cell = self.pick_cells.pop(msg["cmd_id"], None)
                if cell in self.all_cells and msg.get("error") not in ("no_puck", "estop"):
                    self.pallet.add(cell)        # 못 집은 칸은 다시 시도 (no_puck=빈 칸, estop=이미 집은 칸은 이번 회차에서 뺌 — 이어가면 pick을 다시 보냄, 다음 start에서 6칸 복원)
        elif topic == "server/line":
            self.line_mode = msg.get("mode")
        elif topic == "ui/cmd" and msg.get("action") == "start" and self.line_mode in (None, "idle"):
            # 회차 도중에 온 start는 컨트롤러가 무시하므로 팔레트도 그대로 둠
            self.pallet = set(self.all_cells)
            self.pick_cmds.clear()
            self.pick_cells.clear()
            log("[yolo] 새 팔레트로 봄 → 0,0부터 (팔레트 카메라 정해지기 전 임시)")

    async def handler(self, action, params):
        if action == "scan_pallet":
            cells = sorted(self.pallet)
            return "done", {"cells": [list(c) for c in cells], "conf": [1.0 for _ in cells]}, None
        return "rejected", {}, f"unknown action {action}"

    async def run(self):
        await run_device("yolo", self.handler, host=BROKER_HOST, port=BROKER_PORT,
                         info_fn=lambda: {"cams": self.cam_state(), "fake": bool(self.a.fake)},
                         extra_topics=("cmd/arm1", "res/arm1", "ui/cmd", "server/line"), on_extra=self.on_extra,
                         extra_tasks=(self.judge_loop,), log=log)


def check(v: Vision):
    """--check: 카메라·모델 확인 후 종료"""
    v.setup()
    t0 = time.monotonic()
    while v.cams and time.monotonic() - t0 < CHECK_WAIT_MAX_SEC:
        if all(c.count > 0 for c in v.cams.values()):
            time.sleep(1.0)          # 첫 화면 뒤 1초 더 받아 초당 장수를 볼 수 있게
            break
        time.sleep(0.1)
    waited = time.monotonic() - t0
    print(f"  (카메라 대기 {waited:.1f}초, 최대 {CHECK_WAIT_MAX_SEC:.0f}초)")
    for n in CAM_NAMES:
        if n in v.cams:
            c = v.cams[n]
            f, _ = c.latest()
            size = f"{f.shape[1]}x{f.shape[0]}" if f is not None else "-"
            print(f"  {n:5s}: 카메라 {'OK' if c.ok() else '화면 없음'} ({size}, {waited:.1f}초 동안 {c.count}장)"
                  f", 모델 {v.models[n].path.name if v.models[n] else 'fake'}")
            if f is not None and v.models[n]:
                t1 = time.monotonic()
                d = v.models[n].detect(f, 0.25)
                print(f"         추론 {(time.monotonic() - t1) * 1000:.0f}ms (미리 실행한 뒤), 찾은 것 {[(x[0], round(x[1], 2)) for x in d]}")
        else:
            print(f"  {n:5s}: 카메라 미설정")
    for camera in v.cams.values():
        camera.stop_flag = True


def parse(argv=None):
    p = argparse.ArgumentParser(description="YOLO 검사 프로그램 (vision/result)")
    p.add_argument("--fake", action="store_true", help="카메라·모델 없이 가짜 판정")
    p.add_argument("--show", action="store_true", help="기준 카메라 화면에 기준선·박스 표시")
    p.add_argument("--check", action="store_true", help="카메라·모델만 확인하고 종료")
    p.add_argument("--no-save", action="store_true", help="판정 사진을 저장하지 않음")
    p.add_argument("--speed", type=float, default=0.3, help="--fake 때 시간 배율 (가짜 Mega와 같게, 1=실제)")
    p.add_argument("--defect", type=float, default=0.15, help="가짜 판정: 외관 불량 확률")
    p.add_argument("--plus-up", type=float, default=0.1, help="가짜 판정: +극이 위 확률")
    p.add_argument("--fail", type=float, default=0.0, help="가짜 판정(--fake): 검사 실패 확률")
    p.add_argument("--seed", type=int, default=None, help="난수 시드")
    return p.parse_args(argv)


if __name__ == "__main__":
    args = parse()
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    vision = Vision(args)
    if args.check:
        check(vision)
    else:
        vision.setup()
        run_main(vision.run)
