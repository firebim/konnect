# 첨부 글자 뽑기는 OCR 환경에서 PDF는 pypdfium2, HWP는 olefile로, HWPX는 표준 기능으로 한다

- 날짜: 2026-10-25
- 상태: 확정
- 정한 사람: luke2176(10/24부터 데이터 작업을 맡음)

## 배경

- 새 파이프라인은 수집 직후 본문·포스터·첨부 글자를 꺼낸 뒤 중복 제거를 한다(그림 `docs/planning/파이프라인.png`, 10/25 사용자가 순서를 '수집 → 글자 뽑기 → 중복 제거 → 가리기 → Qwen'으로 정함).
- 받은 첨부(10/24 첫 수집, 최근 60일, 48곳)는 PDF 30, HWP 20, HWPX 2개다. 받을 수 있는 첨부는 cms 게시판뿐이다(board-v2 첨부는 허가 전, `2026-10-16-no-crawl-notice.md`).
- 글자가 없는 스캔 PDF는 쪽을 이미지로 바꿔 OCR해야 하는데, 그림 라이브러리(Pillow)와 PaddleOCR은 OCR 환경(`ocr/`, Python 3.13, `2026-10-16-local-ocr-paddleocr.md`)에만 있다.

## 결정

- 첨부 글자 뽑기는 OCR 환경의 `ocr/read.py`가 한다. 이미지처럼 경로를 받아 글자를 돌려주고, 가리기와 저장은 백엔드가 한다(지금 OCR과 같다).
- PDF: **pypdfium2**. 글자를 꺼내고, 글자가 없는 쪽은 이미지로 바꿔 PaddleOCR로 읽는다.
- HWP(5.0): **olefile**로 문서를 열고 본문 문단 기록에서 글자만 꺼낸다(직접 쓴 짧은 코드).
- HWPX: 새 라이브러리 없이 Python 표준 기능(zip, XML)으로 꺼낸다.
- 읽지 못하는 첨부(배포용 암호 HWP, 압축 파일, 그 밖의 형식)는 글자 없음으로 두어 화면에 '원문 확인 필요'로 보인다.

## 이유

- pypdfium2는 글자 꺼내기와 쪽 이미지 만들기를 하나로 해서 스캔 PDF도 OCR까지 이어진다. 최신판 5.14.0(2026-10-04)에 Windows 64비트용 `py3-none` 배포 파일이 있어 Python 버전과 관계없이 돈다(10/25 PyPI 확인). 라이선스는 BSD-3·Apache-2.0이다.
- HWP는 본문 글자만 필요해서 olefile 위에 짧은 코드면 된다. olefile 0.47(2023-12-01)은 순수 Python이고 BSD다.
- 스캔 PDF를 OCR하려면 Pillow·PaddleOCR이 있는 OCR 환경에서 하는 것이 환경 하나로 끝난다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| PyMuPDF | AGPL 라이선스 |
| pypdf | 스캔 PDF를 이미지로 바꾸지 못한다 |
| pyhwp(hwp5txt) | AGPL이고 오래 관리되지 않았다 |
| LibreOffice로 변환 | 서버에 큰 프로그램을 설치해야 한다 |
| 백엔드 환경에서 뽑기 | 스캔 PDF OCR을 위해 결국 OCR 환경을 또 불러야 한다 |

## 영향

- `ocr/pyproject.toml`·`uv.lock`에 pypdfium2·olefile을 더한다(`ocr` 폴더에서 `uv add`).
- `ocr/read.py`가 이미지 말고 PDF·HWP·HWPX 경로도 받는다. 가리기 전 글자를 파일로 쓰지 않는 원칙은 그대로다.
