# 크롤러가 학교 사이트에 보내는 요청은 httpx로 보내고, 모두 한 함수를 거친다

- 날짜: 2026-10-13
- 상태: 확정
- 정한 사람: firebim(개발 담당)

## 배경

크롤러는 robots.txt 확인, 같은 호스트 3초·전체 1초 간격, 쿠키·로그인 없이 GET만, 팀 연락처가 든 User-Agent를 지켜야 한다(`docs/planning/spec/collect.md` 4-2절). 리다이렉트도 한 단계씩 robots.txt와 차단 안내(`security/warning.do`)를 다시 검사한다. 이 규칙을 지키려면 HTTP 요청 라이브러리가 필요하다. 작업 목록(`docs/planning/tasks/collect.md` 1번)은 `httpx`를 추천했다.

## 결정

HTTP 요청 라이브러리는 `httpx`를 쓴다. 학교 사이트로 가는 모든 요청은 `backend/konnect/crawler/fetch.py`의 `Fetcher.get`을 거친다. robots.txt는 Python 기본 기능 `urllib.robotparser`로 읽는다.

## 이유

- httpx는 리다이렉트를 자동으로 따라가지 않는 것이 기본이다. 그래서 넘어가는 주소마다 검사를 다시 하기 쉽다.
- 테스트에서 학교 사이트에 요청하지 않고 가짜 응답을 줄 수 있다(`httpx.MockTransport`). 라이브러리를 더 넣지 않아도 된다.
- 요청을 3초 간격으로 하나씩 보내므로 동시에 여러 요청을 보내는 기능(비동기)은 필요 없다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| `requests` | GET이 리다이렉트를 자동으로 따라가는 것이 기본이라 끄는 것을 잊으면 검사 없이 넘어간다. 테스트용 가짜 응답 기능이 들어 있지 않다 |
| Python 기본 `urllib.request` | 리다이렉트를 자동으로 따라가는 것이 기본이고, 끄려면 처리기를 직접 바꿔야 한다. 가짜 응답 시험도 직접 만들어야 한다 |

## 영향

- httpx를 다른 파일에서 직접 불러 학교 사이트에 요청하지 않는다. 새 엔진도 `Fetcher.get`을 쓴다.
- `follow_redirects=True`를 켜지 않는다. 리다이렉트는 `Fetcher`가 한 단계씩 검사한다(작업 목록 3번).
- httpx는 받은 쿠키를 저장해 다음 요청에 보낸다. 그래서 `Fetcher`가 요청마다 쿠키를 비운다. 이 줄을 지우면 `test_fetch.py`가 실패한다.
- 주소는 httpx가 실제로 보낼 모양(`..` 정리, `#` 뒤 빼기)으로 바꾼 뒤 robots.txt를 검사한다. 주소에 계정 정보(`user:pw@`)가 있으면 httpx가 로그인 헤더를 만들므로 요청하지 않는다(Codex 리뷰에서 찾음).
- robots.txt의 `*`·`$` 규칙은 Python 3.14의 `urllib.robotparser`가 읽는다. 경영대 robots.txt도 `*` 규칙을 쓴다. `test_robots_wildcards_block`이 이를 지킨다.
