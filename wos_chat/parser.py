"""OCR 결과(글자 상자)를 WOS 연맹 채팅 메시지로 묶는다.

실제 화면(모바일 세로 1080x2340)을 보고 만든 규칙이다.

    [아바타+R등급]  VIP5 [HAN]이름 | 별칭      <- 이름 줄: 가장 왼쪽에서 시작, [태그] 로 시작
                    ( 말풍선 본문 )             <- 본문: 이름보다 한 글자쯤 안쪽에서 시작
                    NAME: 답장 인용...          <- 답장 인용: 이름보다 반 글자쯤 안쪽, "이름:" 형식
                 2026-12-16 15:26              <- 시간 구분선: 가운데, 날짜/시각만 있음

- 아바타의 R등급 배지(R3, R4)는 이름 줄보다 왼쪽에 있어서 버린다.
- 이름 줄이 나오기 전의 글자(상단 탭, 고정 투표 배너, 잘린 메시지)는 버린다.
- 이름 줄보다 훨씬 왼쪽에서 시작하는 줄(입력창, 배너 제목)도 버린다.
- 본문 글자를 하나도 못 읽은 메시지(이모티콘, 스티커, OCR이 못 읽는 언어)는 자리표시 문구로 보낸다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from statistics import median
from typing import Optional

from .ocr import TextBox

PLACEHOLDER = "(이모티콘/이미지 또는 읽지 못한 글)"

# OCR은 [HAN] 의 닫는 괄호를 J, l, I, j, Y 등으로 잘못 읽는 일이 많아서 느슨하게 잡는다.
DEFAULT_NAME_RE = r"^(VIP\s*\d+\s*)?[\[\(\{|lI1]\s*[A-Za-z0-9]{2,5}"
TIME_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}\s*)?\d{1,2}[:.]\d{2}$")
QUOTE_RE = re.compile(r"^[^:]{1,30}:\s*\S")
DEFAULT_IGNORE = [
    r"^\[\d+\s*개\s*선택\]",  # 고정 투표 배너
    r"^시작자\s*:",
    r"^참여\s*인원수",
    r"^투표\s*종료까지",
]


@dataclass
class ChatMessage:
    sender: str
    body: str
    quote: Optional[str] = None

    @property
    def key(self) -> str:
        """중복 판단용 키. 답장 인용은 넣지 않는다."""
        return f"{self.sender}\n{self.body}"

    def format(self) -> str:
        text = f"*{self.sender}*  {self.body}"
        if self.quote:
            text += f"\n> ↪ {self.quote}"
        return text


@dataclass
class Line:
    boxes: list[TextBox]

    @property
    def text(self) -> str:
        return " ".join(b.text for b in self.boxes)

    @property
    def left(self) -> float:
        return min(b.left for b in self.boxes)

    @property
    def top(self) -> float:
        return min(b.top for b in self.boxes)

    @property
    def height(self) -> float:
        return max(b.bottom for b in self.boxes) - self.top

    def confident_text(self, min_conf: float) -> str:
        return " ".join(b.text for b in self.boxes if b.confidence >= min_conf)


def group_lines(boxes: list[TextBox]) -> list[Line]:
    """세로 위치가 겹치는 상자를 한 줄로 묶고, 줄 안에서는 왼쪽부터 정렬."""
    lines: list[list[TextBox]] = []
    for box in sorted(boxes, key=lambda b: b.center_y):
        if lines:
            last = lines[-1]
            top = min(b.top for b in last)
            bottom = max(b.bottom for b in last)
            if abs(box.center_y - (top + bottom) / 2) < max(bottom - top, box.height) / 2:
                last.append(box)
                continue
        lines.append([box])
    return [Line(sorted(l, key=lambda b: b.left)) for l in lines]


class ChatParser:
    def __init__(
        self,
        alliance_tag: Optional[str] = None,
        min_confidence: float = 0.35,
        ignore_patterns: Optional[list[str]] = None,
    ):
        self.alliance_tag = alliance_tag
        self.min_confidence = min_confidence
        if alliance_tag:
            self.name_re = re.compile(r"^(VIP\s*\d+\s*)?\W?\s*" + re.escape(alliance_tag), re.IGNORECASE)
        else:
            self.name_re = re.compile(DEFAULT_NAME_RE)
        self.ignore = [re.compile(p) for p in (DEFAULT_IGNORE + (ignore_patterns or []))]

    # ---- 이름 정리

    def clean_sender(self, text: str) -> str:
        text = re.sub(r"^VIP\s*(\d+)\s*", r"VIP\1 ", text)
        if self.alliance_tag:
            tag = re.escape(self.alliance_tag)
            # "[HANJYarr", "(HANlmarm", "[HANYYarr" -> "[HAN]Yarr"
            text = re.sub(r"\W?\s*" + tag + r"\s*[\]\)\}JjlIY|1]?\s*", f"[{self.alliance_tag}]", text, count=1, flags=re.IGNORECASE)
        return re.sub(r"\s+", " ", text).strip()

    def sender_from(self, line: Line) -> str:
        """이름 줄의 상자들을 "VIP5 [HAN]이름 | 별칭" 모양으로 합친다."""
        parts = [b.text.strip() for b in line.boxes]
        if len(parts) > 1 and re.fullmatch(r"VIP\s*\d+", parts[0]):
            parts = [parts[0] + " " + parts[1]] + parts[2:]
        parts = [p.strip(" |") for p in parts]
        return " | ".join([self.clean_sender(parts[0])] + [p for p in parts[1:] if p])

    # ---- 분류

    def _is_name(self, line: Line) -> bool:
        return bool(self.name_re.match(line.text))

    def parse(self, boxes: list[TextBox]) -> list[ChatMessage]:
        boxes = [b for b in boxes if b.text.strip()]
        # 이름 줄의 시작 위치(기준선)를 이름처럼 보이는 상자들로 잡는다.
        name_boxes = [b for b in boxes if self.name_re.match(b.text.strip())]
        if not name_boxes:
            return []
        name_left = median(b.left for b in name_boxes)
        h = median(b.height for b in name_boxes) or 1.0

        # 이름 줄 기준선보다 확실히 왼쪽에만 있는 상자(R등급 배지)는 버린다.
        lines = group_lines([b for b in boxes if b.right > name_left - 0.2 * h])

        messages: list[ChatMessage] = []
        cur: Optional[dict] = None

        def flush():
            nonlocal cur
            if cur is not None:
                body = " ".join(cur["body"]).strip() or PLACEHOLDER
                messages.append(ChatMessage(cur["sender"], body, cur["quote"]))
            cur = None

        for line in lines:
            text = line.text.strip()
            indent = (line.left - name_left) / h
            if any(p.search(text) for p in self.ignore):
                continue
            if TIME_RE.match(re.sub(r"\s+", " ", text)):
                flush()
                continue
            if indent < -0.5:  # 입력창, 배너 제목 등 이름보다 훨씬 왼쪽
                continue
            if abs(indent) < 0.3 and self._is_name(line):
                flush()
                cur = {"sender": self.sender_from(line), "body": [], "quote": None}
                continue
            if cur is None:  # 첫 이름 줄 이전: 탭, 배너, 위쪽에서 잘린 메시지
                continue
            if 0.2 <= indent < 0.75 and QUOTE_RE.match(text):
                conf_text = line.confident_text(self.min_confidence)
                if conf_text and len(conf_text) >= len(text) * 0.6:
                    cur["quote"] = text
                continue
            body = line.confident_text(self.min_confidence)
            if body:
                cur["body"].append(body)
        flush()
        return messages
