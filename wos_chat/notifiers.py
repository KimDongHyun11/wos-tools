"""알림 출력. Notifier 인터페이스만 맞추면 디스코드 등으로 교체할 수 있다."""
from __future__ import annotations

import logging
from typing import Protocol

import requests

from .config import NotifierConfig

log = logging.getLogger(__name__)


class Notifier(Protocol):
    def send(self, messages: list[str]) -> None: ...


class ConsoleNotifier:
    """웹훅 없이 시험할 때 쓰는 출력기."""

    def send(self, messages: list[str]) -> None:
        for m in messages:
            print(f"[연맹 채팅] {m}")


class SlackWebhookNotifier:
    def __init__(self, webhook_url: str, timeout: float = 10):
        if not webhook_url:
            raise ValueError("SLACK_WEBHOOK_URL 이 비어 있습니다. .env 나 환경변수에 넣어 주세요.")
        self.webhook_url = webhook_url
        self.timeout = timeout

    def send(self, messages: list[str]) -> None:
        if not messages:
            return
        text = "\n".join(f"• {m}" for m in messages)
        resp = requests.post(self.webhook_url, json={"text": text}, timeout=self.timeout)
        if resp.status_code != 200:
            log.error("슬랙 전송 실패 %s: %s", resp.status_code, resp.text[:200])
            resp.raise_for_status()


def build_notifier(cfg: NotifierConfig) -> Notifier:
    if cfg.type == "slack":
        return SlackWebhookNotifier(cfg.webhook_url or "")
    if cfg.type == "console":
        return ConsoleNotifier()
    raise ValueError(f"알 수 없는 알림 방식: {cfg.type} (slack 또는 console)")
