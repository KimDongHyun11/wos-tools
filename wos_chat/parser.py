"""OCR 결과(글자 상자)를 줄로 묶고, 줄을 메시지 단위로 묶는다.

채팅창 레이아웃을 몰라도 동작하도록 단순한 규칙만 쓴다.
- 세로 위치가 겹치는 상자는 같은 줄
- 줄 사이 간격이 글자 높이 * gap_ratio 보다 크면 다른 메시지
실제 화면을 보고 나서 이름/시간 위치 등 규칙을 더 다듬는다.
"""
from __future__ import annotations

from .ocr import TextBox


def group_lines(boxes: list[TextBox]) -> list[list[TextBox]]:
    lines: list[list[TextBox]] = []
    for box in sorted(boxes, key=lambda b: b.center_y):
        if lines:
            last = lines[-1]
            ref_top = min(b.top for b in last)
            ref_bottom = max(b.bottom for b in last)
            ref_h = ref_bottom - ref_top
            if abs(box.center_y - (ref_top + ref_bottom) / 2) < max(ref_h, box.height) / 2:
                last.append(box)
                continue
        lines.append([box])
    return [sorted(line, key=lambda b: b.left) for line in lines]


def line_text(line: list[TextBox]) -> str:
    return " ".join(b.text for b in line)


def group_messages(boxes: list[TextBox], gap_ratio: float = 0.5) -> list[str]:
    lines = group_lines(boxes)
    messages: list[list[list[TextBox]]] = []
    prev_bottom = None
    for line in lines:
        top = min(b.top for b in line)
        bottom = max(b.bottom for b in line)
        height = bottom - top
        if prev_bottom is not None and messages and (top - prev_bottom) <= height * gap_ratio:
            messages[-1].append(line)
        else:
            messages.append([line])
        prev_bottom = bottom
    return ["\n".join(line_text(l) for l in msg) for msg in messages]
