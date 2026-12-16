"""명령줄 진입점.

    python -m wos_chat run          # 켜기 (Ctrl+C 로 끄기)
    python -m wos_chat snapshot     # 캡처 영역 확인용 이미지 저장
    python -m wos_chat ocr-test     # 지금 화면을 OCR 해서 메시지로 묶은 결과 출력 (전송 안 함)
    python -m wos_chat slack-test   # 슬랙 웹훅 연결 확인
"""
from __future__ import annotations

import argparse
import logging
import sys

from .config import load_config


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="wos_chat", description="WOS 연맹 채팅을 슬랙으로 보내기")
    p.add_argument("-c", "--config", default="config.yaml", help="설정 파일 경로")
    sub = p.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="채팅 감시 시작 (Ctrl+C 로 종료)")
    run.add_argument("--console", action="store_true", help="슬랙 대신 화면에만 출력")
    run.add_argument("--ignore-schedule", action="store_true", help="작업 시간 설정을 무시하고 바로 동작")
    snap = sub.add_parser("snapshot", help="캡처한 화면을 이미지로 저장")
    snap.add_argument("-o", "--output", default="snapshot.png")
    snap.add_argument("--full", action="store_true", help="영역 설정을 무시하고 전체 화면 저장 (좌표 잡기용)")
    ocr = sub.add_parser("ocr-test", help="한 번 OCR 해서 결과만 출력")
    ocr.add_argument("-i", "--image", help="캡처 대신 이 이미지 파일을 읽기")
    ocr.add_argument("--raw", action="store_true", help="OCR 글자 상자를 좌표·신뢰도와 함께 그대로 출력")
    sub.add_parser("slack-test", help="슬랙으로 시험 메시지 보내기")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    cfg = load_config(args.config)

    if args.cmd == "slack-test":
        from .notifiers import SlackWebhookNotifier

        SlackWebhookNotifier(cfg.notifier.webhook_url or "").send(["WOS 연맹 채팅 알림 연결 확인"])
        print("보냈습니다. 슬랙 채널을 확인하세요.")
        return 0

    if args.cmd == "snapshot":
        from .capture import build_capturer

        if args.full:
            cfg.capture.region = None
        build_capturer(cfg.capture).grab().save(args.output)
        print(f"{args.output} 저장 ({'전체 화면' if args.full else '설정 영역'})")
        return 0

    if args.cmd == "ocr-test":
        from PIL import Image

        from .capture import build_capturer
        from .ocr import build_ocr
        from .parser import ChatParser

        img = Image.open(args.image).convert("RGB") if args.image else build_capturer(cfg.capture).grab()
        boxes = build_ocr(cfg.ocr).read(img)
        if args.raw:
            for b in sorted(boxes, key=lambda b: (b.top, b.left)):
                print(f"{b.left:5.0f} {b.top:5.0f} {b.right:5.0f} {b.bottom:5.0f} {b.confidence:.2f} {b.text}")
            return 0
        parser = ChatParser(cfg.alliance_tag, cfg.ocr.min_confidence, cfg.ignore_patterns)
        for i, m in enumerate(parser.parse(boxes), 1):
            print(f"--- {i}\n{m.format()}")
        return 0

    if args.cmd == "run":
        from .capture import build_capturer
        from .dedup import Deduper
        from .notifiers import ConsoleNotifier, build_notifier
        from .ocr import build_ocr
        from .parser import ChatParser
        from .runner import ChatWatcher, run_loop

        notifier = ConsoleNotifier() if args.console else build_notifier(cfg.notifier)
        watcher = ChatWatcher(
            build_capturer(cfg.capture),
            build_ocr(cfg.ocr),
            notifier,
            Deduper(cfg.dedup_size),
            ChatParser(cfg.alliance_tag, cfg.ocr.min_confidence, cfg.ignore_patterns),
            cfg.send_on_start,
        )
        start, end = (None, None) if args.ignore_schedule else (cfg.schedule.start, cfg.schedule.end)
        logging.info("시작합니다. 끄려면 Ctrl+C 를 누르세요.")
        run_loop(watcher, cfg.interval_seconds, start, end)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
