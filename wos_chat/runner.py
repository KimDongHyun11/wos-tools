"""캡처 → OCR → 메시지 묶기 → 중복 거르기 → 알림 루프."""
from __future__ import annotations

import logging
import time as _time
from datetime import datetime, time
from typing import Callable, Optional

from .capture import Capturer
from .dedup import Deduper
from .notifiers import Notifier
from .ocr import OcrEngine
from .parser import ChatMessage, ChatParser

log = logging.getLogger(__name__)


def in_window(now: time, start: Optional[time], end: Optional[time]) -> bool:
    """start~end 사이인지. 둘 다 없으면 항상 True. 자정을 넘기는 구간(22:00~02:00)도 처리."""
    if start is None and end is None:
        return True
    if start is None:
        return now < end
    if end is None:
        return now >= start
    if start <= end:
        return start <= now < end
    return now >= start or now < end


class ChatWatcher:
    def __init__(
        self,
        capturer: Capturer,
        ocr: OcrEngine,
        notifier: Notifier,
        deduper: Deduper,
        parser: ChatParser | None = None,
        send_on_start: bool = False,
    ):
        self.capturer = capturer
        self.ocr = ocr
        self.notifier = notifier
        self.deduper = deduper
        self.parser = parser or ChatParser()
        self._baseline_done = send_on_start

    def tick(self) -> list[ChatMessage]:
        """한 번 확인하고 새로 보낸 메시지를 돌려준다."""
        img = self.capturer.grab()
        messages = self.parser.parse(self.ocr.read(img))
        new = self.deduper.filter_new(messages)
        if not self._baseline_done:
            # 켤 때 화면에 이미 있던 메시지는 기록만 하고 보내지 않는다.
            self._baseline_done = True
            log.info("시작 기준 메시지 %d개 기록 (보내지 않음)", len(new))
            return []
        if new:
            self.notifier.send([m.format() for m in new])
            log.info("새 메시지 %d개 전송", len(new))
        return new


def run_loop(
    watcher: ChatWatcher,
    interval: float,
    start: Optional[time] = None,
    end: Optional[time] = None,
    now_fn: Callable[[], datetime] = datetime.now,
    sleep_fn: Callable[[float], None] = _time.sleep,
    max_ticks: Optional[int] = None,
) -> None:
    """Ctrl+C 로 멈출 때까지 반복한다. 작업 시간 밖에서는 확인을 쉰다."""
    ticks = 0
    paused = False
    try:
        while max_ticks is None or ticks < max_ticks:
            ticks += 1
            if not in_window(now_fn().time(), start, end):
                if not paused:
                    log.info("작업 시간이 아니라 쉬는 중 (%s~%s)", start, end)
                    paused = True
                sleep_fn(interval)
                continue
            if paused:
                log.info("작업 시간 시작, 다시 확인합니다")
                paused = False
            try:
                watcher.tick()
            except Exception:  # 한 번 실패해도 계속 돈다
                log.exception("확인 중 오류")
            sleep_fn(interval)
    except KeyboardInterrupt:
        log.info("종료합니다")
