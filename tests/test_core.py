from datetime import datetime, time

from PIL import Image

from wos_chat.config import load_config
from wos_chat.dedup import Deduper, normalize
from wos_chat.ocr import TextBox
from wos_chat.parser import group_lines, group_messages
from wos_chat.runner import ChatWatcher, in_window, run_loop


def box(text, left, top, h=20, w=100):
    return TextBox(text, left, top, left + w, top + h, 0.9)


# ---- parser


def test_group_lines_merges_same_row_and_orders_left_to_right():
    lines = group_lines([box("세계", 120, 2), box("안녕", 0, 0), box("다음줄", 0, 40)])
    assert [[b.text for b in l] for l in lines] == [["안녕", "세계"], ["다음줄"]]


def test_group_messages_splits_on_big_gap():
    boxes = [
        box("[R4] 철수", 0, 0),
        box("곰 사냥 10분 뒤", 0, 24),  # 줄 간격 4px -> 같은 메시지
        box("[R1] 영희", 0, 80),  # 간격 36px > 20*0.8 -> 새 메시지
        box("넵", 0, 104),
    ]
    assert group_messages(boxes, 0.8) == ["[R4] 철수\n곰 사냥 10분 뒤", "[R1] 영희\n넵"]


def test_group_messages_empty():
    assert group_messages([]) == []


# ---- dedup


def test_normalize_ignores_spaces_and_punctuation():
    assert normalize("곰 사냥, 10분 뒤!") == normalize("곰사냥 10분뒤")


def test_deduper_filters_seen_and_evicts_old():
    d = Deduper(max_size=2)
    assert d.filter_new(["a", "b", "a"]) == ["a", "b"]
    assert d.filter_new(["a", "c"]) == ["c"]  # a 는 이미 봄
    assert d.filter_new(["b"]) == ["b"]  # 크기 2라 b 는 밀려났음
    assert d.filter_new(["", "  ", "!!"]) == []


# ---- schedule


def test_in_window():
    nine, six = time(9), time(18)
    assert in_window(time(12), nine, six)
    assert not in_window(time(8, 59), nine, six)
    assert not in_window(time(18), nine, six)
    assert in_window(time(3), None, None)
    assert in_window(time(23), time(22), time(2))
    assert in_window(time(1), time(22), time(2))
    assert not in_window(time(12), time(22), time(2))


# ---- watcher


class FakeCapturer:
    def grab(self):
        return Image.new("RGB", (10, 10))


class FakeOcr:
    def __init__(self, frames):
        self.frames = list(frames)

    def read(self, img):
        return self.frames.pop(0)


class FakeNotifier:
    def __init__(self):
        self.sent = []

    def send(self, messages):
        self.sent.append(list(messages))


def test_watcher_skips_baseline_then_sends_only_new():
    frames = [
        [box("옛날 메시지", 0, 0)],
        [box("옛날 메시지", 0, 0), box("새 메시지", 0, 60)],
        [box("옛날 메시지", 0, 0), box("새 메시지", 0, 60)],
    ]
    n = FakeNotifier()
    w = ChatWatcher(FakeCapturer(), FakeOcr(frames), n, Deduper())
    assert w.tick() == []
    assert w.tick() == ["새 메시지"]
    assert w.tick() == []
    assert n.sent == [["새 메시지"]]


def test_watcher_send_on_start():
    n = FakeNotifier()
    w = ChatWatcher(FakeCapturer(), FakeOcr([[box("hi", 0, 0)]]), n, Deduper(), send_on_start=True)
    assert w.tick() == ["hi"]


def test_run_loop_pauses_outside_window_and_survives_errors():
    calls = []

    class W:
        def tick(self):
            calls.append(1)
            raise RuntimeError("boom")

    times = iter([datetime(2026, 1, 1, 8), datetime(2026, 1, 1, 10), datetime(2026, 1, 1, 11)])
    run_loop(W(), 0, time(9), time(18), now_fn=lambda: next(times), sleep_fn=lambda s: None, max_ticks=3)
    assert len(calls) == 2


# ---- config


def test_load_config_env_overrides_webhook(tmp_path, monkeypatch):
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
    (tmp_path / "config.yaml").write_text(
        "capture:\n  method: adb\n  region: {left: 1, top: 2, width: 3, height: 4}\n"
        "schedule:\n  start: '09:00'\n  end: '18:30'\nnotifier:\n  webhook_url: from-file\n",
        encoding="utf-8",
    )
    (tmp_path / ".env").write_text("SLACK_WEBHOOK_URL=from-env\n", encoding="utf-8")
    cfg = load_config(tmp_path / "config.yaml")
    assert cfg.capture.method == "adb"
    assert cfg.capture.region.width == 3
    assert cfg.schedule.start == time(9) and cfg.schedule.end == time(18, 30)
    assert cfg.notifier.webhook_url == "from-env"
