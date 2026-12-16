from datetime import datetime, time

from PIL import Image

from wos_chat.config import load_config
from wos_chat.dedup import Deduper, normalize
from wos_chat.ocr import TextBox
from wos_chat.parser import PLACEHOLDER, ChatMessage, ChatParser, group_lines
from wos_chat.runner import ChatWatcher, in_window, run_loop


def box(text, left, top, h=48, w=200, conf=0.9):
    return TextBox(text, left, top, left + w, top + h, conf)


# 실제 화면(1080 폭) 배치를 흉내 낸 글자 상자. 이름 199, 본문 250, 답장 인용 221, R배지 136.
def name(text, top, left=199, conf=0.6, alias=None):
    out = [box("R3", 136, top - 4, h=32, w=46, conf=0.3), box(text, left, top, w=300, conf=conf)]
    if alias:
        out.append(box(alias, 520, top, w=80, conf=1.0))
    return out


def body(text, top, conf=0.8):
    return [box(text, 250, top, w=400, conf=conf)]


def frame_a():
    return [
        box("채팅", 133, 125), box("월드", 158, 256), box("연망 공지", 451, 385),  # 상단 탭
        box("[1개 선택] 무기공장 꼭! 참여하실분만", 56, 512, w=620),  # 고정 투표 배너
        box("시작자: Bin", 242, 610), box("참여 인원수: 18/85(참가함)", 242, 664),
        box("그게 중은거 아녀?", 250, 816),  # 위쪽에서 이름이 잘린 메시지
        *name("[HANJSinGGang", 926, alias="소주"), *body("120떠는 남음?", 1012),
        *name("VIP3 [HANJSERHAN", 1120),
        *body("@NAPOLEON B Hayir, Url", 1200), *body("atabilirsiniz ama yukleyip", 1254),
        box("NAPOLEON B: 이 대화에서 사진...", 221, 1330, w=500, conf=0.7),  # 답장 인용
        box("2026-12-16 02.35", 387, 1420, w=300),  # 시간 구분선
        *name("[HANJnDns", 1500),  # 스티커만 있는 메시지
        box("J96 JLy alsl", 472, 1600, conf=0.1),  # 못 읽는 언어(신뢰도 낮음)
        *name("VIP5 [HANYYarr", 1700, alias="술주식"), *body("야르", 1790, conf=0.8),
        box("[연행] 터지하여 입력하기", 42, 2227, w=380), box("발송", 880, 2226, w=84),  # 입력창
    ]


def test_parser_on_real_layout():
    msgs = ChatParser(alliance_tag="HAN").parse(frame_a())
    assert [(m.sender, m.body) for m in msgs] == [
        ("[HAN]SinGGang | 소주", "120떠는 남음?"),
        ("VIP3 [HAN]SERHAN", "@NAPOLEON B Hayir, Url atabilirsiniz ama yukleyip"),
        ("[HAN]nDns", PLACEHOLDER),
        ("VIP5 [HAN]Yarr | 술주식", "야르"),
    ]
    assert msgs[1].quote == "NAPOLEON B: 이 대화에서 사진..."


def test_parser_without_tag_still_splits():
    msgs = ChatParser().parse(frame_a())
    assert [m.body for m in msgs] == [
        "120떠는 남음?",
        "@NAPOLEON B Hayir, Url atabilirsiniz ama yukleyip",
        PLACEHOLDER,
        "야르",
    ]
    assert msgs[0].sender == "[HANJSinGGang | 소주"


def test_parser_no_names():
    assert ChatParser().parse([box("아무 글자", 250, 100)]) == []
    assert ChatParser().parse([]) == []


def test_clean_sender_fixes_bracket_misreads():
    p = ChatParser(alliance_tag="HAN")
    assert p.clean_sender("[HANlmarm") == "[HAN]marm"
    assert p.clean_sender("VIP4  (HANJ marm") == "VIP4 [HAN]marm"
    assert p.clean_sender("[HAN]Yarr") == "[HAN]Yarr"


def test_group_lines_merges_same_row_and_orders_left_to_right():
    lines = group_lines([box("세계", 120, 2), box("안녕", 0, 0), box("다음줄", 0, 80)])
    assert [l.text for l in lines] == ["안녕 세계", "다음줄"]


def test_format():
    assert ChatMessage("A", "hi", "B: yo").format() == "*A*  hi\n> ↪ B: yo"


# ---- dedup


def msg(sender, text):
    return ChatMessage(sender, text)


def test_normalize_ignores_spaces_and_punctuation():
    assert normalize("곰 사냥, 10분 뒤!") == normalize("곰사냥 10분뒤")


def test_deduper_filters_seen_and_evicts_old():
    d = Deduper(max_size=2)
    a, b, c = msg("A", "a"), msg("B", "b"), msg("C", "c")
    assert d.filter_new([a, b, a]) == [a, b]
    assert d.filter_new([a, c]) == [c]
    assert d.filter_new([b]) == [b]  # 크기 2라 b 는 밀려났음


def test_deduper_tolerates_small_ocr_differences():
    d = Deduper()
    assert d.filter_new([msg("[HAN]SinGGang | 소주", "임무 선택권 사용법 알고는 있음?")])
    # 다음 프레임에서 한 글자 다르게 읽힘
    assert d.filter_new([msg("[HAN]SinGGang | 소주", "임무 선택권 사용법 알고는 있움?")]) == []
    # 다른 사람이 같은 말을 하면 새 메시지
    assert d.filter_new([msg("[HAN]Yarr", "임무 선택권 사용법 알고는 있음?")])


def test_deduper_short_messages_need_exact_match():
    d = Deduper()
    assert d.filter_new([msg("[HAN]Yarr", "ㅇㅇ")])
    assert d.filter_new([msg("[HAN]Yarr", "ㅇㅋ")])
    assert d.filter_new([msg("[HAN]Yarr", "ㅇㅇ")]) == []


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
    old = [*name("[HANJA", 100), *body("옛날 메시지", 180)]
    new = [*name("[HANJB", 300), *body("새 메시지", 380)]
    n = FakeNotifier()
    w = ChatWatcher(FakeCapturer(), FakeOcr([old, old + new, old + new]), n, Deduper(), ChatParser("HAN"))
    assert w.tick() == []
    assert [m.body for m in w.tick()] == ["새 메시지"]
    assert w.tick() == []
    assert n.sent == [["*[HAN]B*  새 메시지"]]


def test_watcher_send_on_start():
    n = FakeNotifier()
    frame = [*name("[HANJA", 100), *body("hi", 180)]
    w = ChatWatcher(FakeCapturer(), FakeOcr([frame]), n, Deduper(), send_on_start=True)
    assert len(w.tick()) == 1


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


def test_load_config(tmp_path, monkeypatch):
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
    (tmp_path / "config.yaml").write_text(
        "capture:\n  method: adb\n  region: {left: 1, top: 2, width: 3, height: 4}\n"
        "schedule:\n  start: '09:00'\n  end: '18:30'\nnotifier:\n  webhook_url: from-file\n"
        "chat:\n  alliance_tag: HAN\n  ignore_patterns: ['^공지']\n",
        encoding="utf-8",
    )
    (tmp_path / ".env").write_text("SLACK_WEBHOOK_URL=from-env\n", encoding="utf-8")
    cfg = load_config(tmp_path / "config.yaml")
    assert cfg.capture.method == "adb"
    assert cfg.capture.region.width == 3
    assert cfg.schedule.start == time(9) and cfg.schedule.end == time(18, 30)
    assert cfg.notifier.webhook_url == "from-env"
    assert cfg.alliance_tag == "HAN" and cfg.ignore_patterns == ["^공지"]
