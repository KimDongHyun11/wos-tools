"""설정 로드: config.yaml + 환경변수(.env)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import time
from pathlib import Path
from typing import Optional

import yaml


@dataclass
class Region:
    left: int
    top: int
    width: int
    height: int


@dataclass
class CaptureConfig:
    method: str = "screen"  # "screen" | "adb"
    region: Optional[Region] = None  # 채팅창 영역. None이면 전체 화면
    monitor: int = 1  # screen 방식에서 쓸 모니터 번호(mss 기준, 1부터)
    adb_path: str = "adb"
    adb_serial: Optional[str] = None  # 예: "127.0.0.1:5555" (BlueStacks)


@dataclass
class OcrConfig:
    engine: str = "easyocr"
    languages: list[str] = field(default_factory=lambda: ["ko", "en"])
    min_confidence: float = 0.35  # 본문 글자에만 적용. 이보다 낮은 글자는 버림
    gpu: bool = False


@dataclass
class NotifierConfig:
    type: str = "slack"  # "slack" | "console"
    webhook_url: Optional[str] = None


@dataclass
class ScheduleConfig:
    start: Optional[time] = None  # 이 시간 이전에는 확인하지 않음
    end: Optional[time] = None  # 이 시간 이후에는 확인하지 않음


@dataclass
class Config:
    capture: CaptureConfig = field(default_factory=CaptureConfig)
    ocr: OcrConfig = field(default_factory=OcrConfig)
    notifier: NotifierConfig = field(default_factory=NotifierConfig)
    schedule: ScheduleConfig = field(default_factory=ScheduleConfig)
    interval_seconds: float = 5.0
    dedup_size: int = 500
    alliance_tag: Optional[str] = None  # 예: "HAN". 넣으면 이름 줄을 더 정확히 찾고 [HAN] 표기를 바로잡음
    ignore_patterns: list[str] = field(default_factory=list)  # 추가로 무시할 줄(정규식)
    send_on_start: bool = False  # 켤 때 화면에 이미 있던 메시지도 보낼지


def _parse_time(value) -> Optional[time]:
    if value is None or value == "":
        return None
    if isinstance(value, time):
        return value
    if isinstance(value, int):  # YAML이 09:00 을 분 단위 정수로 읽는 경우
        return time(value // 60, value % 60)
    h, m = str(value).split(":")
    return time(int(h), int(m))


def load_dotenv(path: Path) -> None:
    """아주 단순한 .env 로더. 이미 있는 환경변수는 덮어쓰지 않는다."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


def load_config(path: str | Path = "config.yaml") -> Config:
    path = Path(path)
    load_dotenv(path.parent / ".env")
    data = {}
    if path.exists():
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    cap = data.get("capture", {}) or {}
    region = cap.get("region")
    capture = CaptureConfig(
        method=cap.get("method", "screen"),
        region=Region(**region) if region else None,
        monitor=cap.get("monitor", 1),
        adb_path=cap.get("adb_path", "adb"),
        adb_serial=cap.get("adb_serial"),
    )

    o = data.get("ocr", {}) or {}
    ocr = OcrConfig(
        engine=o.get("engine", "easyocr"),
        languages=o.get("languages", ["ko", "en"]),
        min_confidence=float(o.get("min_confidence", 0.35)),
        gpu=bool(o.get("gpu", False)),
    )

    n = data.get("notifier", {}) or {}
    notifier = NotifierConfig(
        type=n.get("type", "slack"),
        # 웹훅 URL은 환경변수가 우선. 설정 파일에 직접 넣는 것도 허용.
        webhook_url=os.environ.get("SLACK_WEBHOOK_URL") or n.get("webhook_url"),
    )

    s = data.get("schedule", {}) or {}
    schedule = ScheduleConfig(start=_parse_time(s.get("start")), end=_parse_time(s.get("end")))

    return Config(
        capture=capture,
        ocr=ocr,
        notifier=notifier,
        schedule=schedule,
        interval_seconds=float(data.get("interval_seconds", 5)),
        dedup_size=int(data.get("dedup_size", 500)),
        alliance_tag=(data.get("chat", {}) or {}).get("alliance_tag"),
        ignore_patterns=(data.get("chat", {}) or {}).get("ignore_patterns", []) or [],
        send_on_start=bool(data.get("send_on_start", False)),
    )
