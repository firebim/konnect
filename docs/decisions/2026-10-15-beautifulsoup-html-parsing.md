# 크롤러는 학교 페이지 HTML을 beautifulsoup4와 Python 기본 해석기(html.parser)로 읽는다

- 날짜: 2026-10-15
- 상태: 확정
- 정한 사람: firebim(개발 담당)

## 배경

크롤러는 받은 목록·상세 페이지에서 글번호, 제목, 게시일, 작성 부서, 본문 같은 칸을 읽어야 한다(`docs/planning/spec/collect.md` 4-1, 6-1절). 엔진은 본교, board-v2, cms, linc/rise 4개이고 칸 위치는 `docs/recon/detail-structure.md` 2절에 CSS 선택자로 적혀 있다. 정찰 스크립트는 lxml(XPath)을 썼다. 작업 목록(`docs/planning/tasks/collect.md` 5번)은 `beautifulsoup4`를 추천했다.

## 결정

HTML 읽기는 `beautifulsoup4`로 하고, 해석기는 Python에 들어 있는 `html.parser`를 쓴다(`BeautifulSoup(html, "html.parser")`). 칸은 CSS 선택자(`select`, `select_one`)로 찾는다. 본교 엔진(`backend/konnect/crawler/engines/syworks.py`)에서 처음 썼다.

## 이유

- 정찰 문서의 칸 위치가 CSS 선택자라서 코드로 그대로 옮길 수 있다.
- `html.parser`는 Python에 들어 있어 따로 설치할 것이 없다. 더 들어오는 라이브러리는 `beautifulsoup4`와 CSS 선택자용 `soupsieve`뿐이다.
- 학교 페이지의 어긋난 HTML도 읽는다. 본교 목록은 `<a>` 안에 `<div>`가 들어 있는데 그대로 읽힌다.
- 한 실행에 받는 쪽이 수백 개라(평소 하루 약 210 요청, collect 4-4절) 해석 속도는 문제가 되지 않는다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| lxml(정찰 때 쓴 것) | 빠르지만 속도가 필요 없다. 라이브러리를 하나 더 설치해야 한다 |
| beautifulsoup4 + lxml 해석기 | 위와 같다. 해석기마다 어긋난 HTML을 고치는 방식이 달라 하나로 정해 둔다 |
| 정규식으로 직접 찾기 | 태그 중첩이나 속성 순서가 조금만 바뀌어도 깨진다 |

## 영향

- 다른 엔진(`boardv2.py`, `kmucms.py`, `lincrise.py`)도 `BeautifulSoup(html, "html.parser")`로 읽는다.
- 해석기를 바꾸면 같은 HTML에서 다른 모양이 나올 수 있다. 바꾸려면 새 결정 기록을 쓰고, 모든 fixtures 테스트를 다시 확인한다.
- 이 라이브러리는 받은 HTML을 읽기만 한다. 학교 사이트로 가는 요청은 그대로 `Fetcher.get`을 거친다(`2026-10-13-httpx-crawler-requests.md`).
