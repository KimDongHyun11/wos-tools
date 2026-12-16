# wos-tools

화이트아웃 서바이벌(WOS)용 도구 모음입니다.

## 연맹 채팅 → 슬랙 알림 (`wos_chat`)

게임 화면의 연맹 채팅창을 주기적으로 캡처해 OCR로 읽고, 새로 올라온 메시지만 슬랙으로 보냅니다.
필요할 때 직접 켜고 Ctrl+C로 끄는 방식입니다.

> **읽기 전용입니다.** 화면을 캡처해서 글자를 읽기만 합니다. 패킷 가로채기, 메모리 읽기, 자동 입력은 하지 않습니다.

### 동작 방식

```
캡처(screen / adb) → OCR(EasyOCR) → 줄·메시지 묶기 → 해시로 중복 거르기 → 알림(슬랙)
```

- 켤 때 화면에 이미 있던 메시지는 기준으로만 기록하고 보내지 않습니다 (`send_on_start: true` 로 바꿀 수 있음).
- 작업 시간(`schedule.start` ~ `schedule.end`)을 넣으면 그 시간에만 확인하고, 나머지 시간엔 쉽니다.
- 캡처·OCR·알림은 각각 인터페이스(`Capturer`, `OcrEngine`, `Notifier`)로 나뉘어 있어 교체할 수 있습니다. 디스코드는 `Notifier` 를 하나 더 만들면 됩니다.

### 설치 (Windows / macOS, Python 3.10+)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   macOS: source .venv/bin/activate
pip install -r requirements.txt
```

EasyOCR은 PyTorch를 함께 설치해서 용량이 큽니다(수백 MB~). 첫 실행 때 OCR 모델도 한 번 내려받습니다.

### 설정

1. `config.example.yaml` 을 `config.yaml` 로 복사합니다.
2. `.env.example` 을 `.env` 로 복사하고 `SLACK_WEBHOOK_URL` 에 슬랙 Incoming Webhook URL을 넣습니다.
   (`config.yaml`, `.env` 는 깃에 올라가지 않습니다.)
3. 캡처 방식을 고릅니다.
   - **PC 클라이언트 또는 창 모드 에뮬레이터**: `capture.method: screen`
   - **BlueStacks 등 안드로이드 에뮬레이터**: `capture.method: adb`, 에뮬레이터 설정에서 ADB를 켜고 `adb_serial` 에 주소(예: `127.0.0.1:5555`)를 넣습니다.
4. 채팅창 영역을 잡습니다.
   ```bash
   python -m wos_chat snapshot --full -o full.png   # 전체 화면 저장 → 그림판 등에서 채팅창 좌표 확인
   # config.yaml 의 capture.region 에 left/top/width/height 입력 후
   python -m wos_chat snapshot -o chat.png          # 채팅창만 잘 잘렸는지 확인
   ```

### 사용

```bash
python -m wos_chat slack-test          # 슬랙 연결 확인
python -m wos_chat ocr-test            # 지금 화면을 읽어서 메시지 묶음만 출력 (전송 안 함)
python -m wos_chat run --console       # 슬랙 대신 터미널에 출력하며 시험 운행
python -m wos_chat run                 # 시작. 끄려면 Ctrl+C
python -m wos_chat run --ignore-schedule   # 작업 시간 설정 무시하고 바로 동작
```

### 조정 팁

- 메시지는 이름 줄(`VIP5 [HAN]이름 | 별칭`)을 기준으로 나눕니다. 아바타의 R등급 배지, 시간 구분선, 상단 고정 투표 배너, 화면 위쪽에서 잘린 메시지, 입력창은 보내지 않습니다.
- 답장한 메시지는 인용 줄을 `> ↪ 이름: ...` 로 붙입니다 (인용 글자를 제대로 읽었을 때만).
- 이모티콘·스티커만 있는 메시지, OCR이 못 읽는 언어(아랍어, 태국어 등)는 `(이모티콘/이미지 또는 읽지 못한 글)` 로 보냅니다. EasyOCR은 한국어와 영어만 같이 읽을 수 있습니다.
- `config.yaml` 의 `chat.alliance_tag` 에 연맹 태그를 넣으면 이름 인식이 더 정확해집니다.
- 이상하게 나뉘면 `python -m wos_chat ocr-test --raw` 로 글자 위치를 보고 알려주세요.
- 같은 사람이 같은 말을 연속으로 하면 두 번째는 중복으로 걸러질 수 있습니다.
- 글자가 잘 안 읽히면 게임 글자 크기를 키워 보세요.
- OCR은 한글 몇 글자를 틀릴 수 있습니다 (예: 연맹 → 연망). 중복 판단은 띄어쓰기·문장부호를 무시합니다.

### 테스트

```bash
pip install -r requirements-dev.txt
python -m pytest
```
