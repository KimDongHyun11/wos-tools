"""이미 보낸 메시지를 해시로 걸러낸다."""
from __future__ import annotations

import hashlib
import re
from collections import OrderedDict

_STRIP = re.compile(r"[\s\W_]+", re.UNICODE)


def normalize(text: str) -> str:
    """OCR이 띄어쓰기·문장부호를 매번 조금씩 다르게 읽어도 같은 메시지로 보도록 정규화."""
    return _STRIP.sub("", text).lower()


def message_hash(text: str) -> str:
    return hashlib.sha1(normalize(text).encode("utf-8")).hexdigest()


class Deduper:
    def __init__(self, max_size: int = 500):
        self.max_size = max_size
        self._seen: OrderedDict[str, None] = OrderedDict()

    def seen(self, text: str) -> bool:
        return message_hash(text) in self._seen

    def add(self, text: str) -> None:
        h = message_hash(text)
        self._seen[h] = None
        self._seen.move_to_end(h)
        while len(self._seen) > self.max_size:
            self._seen.popitem(last=False)

    def filter_new(self, messages: list[str]) -> list[str]:
        """처음 보는 메시지만 돌려주고 기록한다. 빈 메시지는 버린다."""
        new = []
        for m in messages:
            if not normalize(m):
                continue
            if self.seen(m):
                # 아직 화면에 보이는 메시지는 기록을 새로 고쳐 밀려나지 않게 한다.
                self._seen.move_to_end(message_hash(m))
                continue
            self.add(m)
            new.append(m)
        return new
