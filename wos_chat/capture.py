"""화면 캡처. 게임을 읽기만 하며 입력이나 메모리 접근은 하지 않는다.

캡처 방식은 Capturer 인터페이스로 교체할 수 있다.
- ScreenCapturer: PC 화면의 지정 영역 캡처 (PC 클라이언트, 창 모드 에뮬레이터 모두 가능)
- AdbCapturer: 안드로이드 에뮬레이터(BlueStacks 등)에서 adb screencap 으로 캡처
"""
from __future__ import annotations

import io
import subprocess
from typing import Optional, Protocol

from PIL import Image

from .config import CaptureConfig, Region


class Capturer(Protocol):
    def grab(self) -> Image.Image: ...


def crop(img: Image.Image, region: Optional[Region]) -> Image.Image:
    if region is None:
        return img
    return img.crop((region.left, region.top, region.left + region.width, region.top + region.height))


class ScreenCapturer:
    def __init__(self, region: Optional[Region] = None, monitor: int = 1):
        import mss  # 필요할 때만 불러온다

        self._sct = mss.mss()
        self.region = region
        self.monitor = monitor

    def grab(self) -> Image.Image:
        if self.region:
            box = {
                "left": self.region.left,
                "top": self.region.top,
                "width": self.region.width,
                "height": self.region.height,
            }
        else:
            box = self._sct.monitors[self.monitor]
        shot = self._sct.grab(box)
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")


class AdbCapturer:
    def __init__(self, region: Optional[Region] = None, adb_path: str = "adb", serial: Optional[str] = None):
        self.region = region
        self.cmd = [adb_path] + (["-s", serial] if serial else []) + ["exec-out", "screencap", "-p"]

    def grab(self) -> Image.Image:
        out = subprocess.run(self.cmd, capture_output=True, check=True, timeout=15).stdout
        img = Image.open(io.BytesIO(out)).convert("RGB")
        return crop(img, self.region)


def build_capturer(cfg: CaptureConfig) -> Capturer:
    if cfg.method == "screen":
        return ScreenCapturer(cfg.region, cfg.monitor)
    if cfg.method == "adb":
        return AdbCapturer(cfg.region, cfg.adb_path, cfg.adb_serial)
    raise ValueError(f"알 수 없는 캡처 방식: {cfg.method} (screen 또는 adb)")
