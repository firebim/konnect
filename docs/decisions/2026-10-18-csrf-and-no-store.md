# 다른 출처에서 온 요청은 서버가 막고, `/api` 응답은 캐시하지 않는다

- 날짜: 2026-10-18
- 상태: 확정
- 정한 사람: firebim(개발 담당)

## 배경

프론트 F2(서버 호출 함수) 보안 리뷰에서 두 가지가 나왔다.

- 로그인 쿠키는 `SameSite=Lax`다(account 4-4절). 10/28 이사 뒤 주소 `kitri.kookmin.ac.kr`은 `ac.kr`이 공개 접미사라 다른 `*.kookmin.ac.kr`과 같은 사이트가 된다. 그래서 그 페이지들(또는 그중 한 곳의 XSS)이 보낸 POST에도 쿠키가 실린다. 본문 없는 API(`POST /api/me/restart`)는 물론이고, Content-Type 없이 보낸 본문도 FastAPI가 JSON으로 읽으므로 JSON 본문 API(`POST /api/me/withdraw`)도 막히지 않는다. Vercel 기간(`*.vercel.app`도 공개 접미사)에는 해당하지 않는다.
- `/api/me` 같은 응답에 캐시를 막는 설정이 없어, 학교 실습실 같은 공용 PC의 브라우저 캐시에 개인정보가 남을 수 있다.

## 결정

- 서버가 GET·HEAD가 아닌 요청을 모두 검사한다. `Sec-Fetch-Site`가 있으면 `same-origin`이어야 하고, 없으면 `Origin`이 있을 때 `APP_URL`의 출처(스킴·호스트·포트)와 같아야 한다. 아니면 403 `cross_site`. 두 헤더가 다 없으면 지나간다(브라우저가 아닌 요청). `APP_URL`이 없으면 앱이 켜지지 않는다.
- `/api` 응답은 오류 응답까지 모두 `Cache-Control: no-store`다. 사진(`GET /api/users/{id}/photo`, 11/6)은 그 작업(server.md S36)이 따로 정한다.
- 프론트는 바꾸지 않는다. 브라우저가 두 헤더를 붙인다.
- 할 곳은 server.md S1이다. 규칙은 base 새 판 6-1절과 account 4-4절에 들어간다.

## 이유

- 모든 요청이 지나는 서버 한 곳에서 막으면 API마다 따로 챙길 일이 없다.
- 같은 출처 `fetch`는 `Sec-Fetch-Site: same-origin`을 붙이고, 그 헤더가 없는 옛 브라우저(iOS 16.3 이하 Safari 등)도 POST에는 `Origin`을 붙인다. Vite 개발 서버의 넘기기와 IIS ARR도 두 헤더를 그대로 넘긴다. 그래서 정상 요청을 막지 않고 프론트 코드도 그대로다.
- 캐시 막기도 응답 머리 한 줄로 모든 API에 걸린다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| 프론트가 모든 요청에 고정 헤더(`X-Konnect: 1`)를 붙이고 서버가 확인 | 서버 검사만으로 막히고, 프론트와 서버 두 곳을 맞춰야 한다 |
| 이사 전에 따로 정함 | Vercel 기간에는 해당하지 않지만, S1 뼈대를 만들 때 넣는 것이 가장 싸다 |
| 프론트 `fetch`에 `cache: 'no-store'` | 서버 머리 한 줄이면 화면 밖에서 여는 응답까지 막힌다 |

## 영향

- 서버 시험(`TestClient`)은 두 헤더를 붙이지 않으므로 지나간다. 다른 출처 막기 시험은 헤더를 넣어 본다(server.md S1 시험 줄).
- `APP_URL`이 틀리면 `Sec-Fetch-Site`를 보내지 않는 기기의 POST가 모두 403이 된다. 서버 `.env`와 Vercel 환경변수의 `APP_URL`을 배포 때 확인한다.
- 이 규칙이 못 막는 것: 옆 하위 도메인이 `Domain=kookmin.ac.kr`로 쿠키를 심는 것, 같은 `kitri.kookmin.ac.kr`의 다른 앱이 보내는 요청(`same-origin`). 명세 세션이 base·account 11절 한계로 적는다.
- 사진 응답을 캐시하려면 S36에서 이 응답만 따로 정한다.
