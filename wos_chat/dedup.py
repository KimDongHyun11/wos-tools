"""이미 보낸 메시지를 걸러낸다.

같은 메시지라도 OCR이 프레임마다 한두 글자를 다르게 읽을 수 있어서,
정확한 해시가 같거나, 보낸 사람이 같고 본문이 거의 같으면(유사도 기준) 이미 본 것으로 친다.
"""
from __future__ import annotations

import hashlib
import re
from collections import OrderedDict
from difflib import SequenceMatcher

from .parser import ChatMessage

_STRIP = re.compile(r"[\s\W_]+", re.UNICODE)


def normalize(text: str) -> str:
    """띄어쓰기·문장부호 차이를 무시하도록 정규화."""
    return _STRIP.sub("", text).lower()


def message_hash(text: str) -> str:
    return hashlib.sha1(normalize(text).encode("utf-8")).hexdigest()


class Deduper:
    def __init__(self, max_size: int = 500, similarity: float = 0.85, min_fuzzy_len: int = 6):
        self.max_size = max_size
        self.similarity = similarity
        self.min_fuzzy_len = min_fuzzy_len  # 이보다 짧은 본문은 정확히 같을 때만 중복
        # hash -> (정규화한 보낸 사람, 정규화한 본문)
        self._seen: OrderedDict[str, tuple[str, str]] = OrderedDict()

    def _find(self, msg: ChatMessage) -> str | None:
        h = message_hash(msg.key)
        if h in self._seen:
            return h
        sender, body = normalize(msg.sender), normalize(msg.body)
        if len(body) < self.min_fuzzy_len:
            return None
        for key, (s, b) in reversed(self._seen.items()):
            if len(b) < self.min_fuzzy_len:
                continue
            if SequenceMatcher(None, s, sender).ratio() >= self.similarity and \
                    SequenceMatcher(None, b, body).ratio() >= self.similarity:
                return key
        return None

    def filter_new(self, messages: list[ChatMessage]) -> list[ChatMessage]:
        """처음 보는 메시지만 돌려주고 기록한다."""
        new = []
        for m in messages:
            if not normalize(m.key):
                continue
            found = self._find(m)
            if found:
                # 아직 화면에 보이는 메시지는 기록을 새로 고쳐 밀려나지 않게 한다.
                self._seen.move_to_end(found)
                continue
            self._seen[message_hash(m.key)] = (normalize(m.sender), normalize(m.body))
            while len(self._seen) > self.max_size:
                self._seen.popitem(last=False)
            new.append(m)
        return new
