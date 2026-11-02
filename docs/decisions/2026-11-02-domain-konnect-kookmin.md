# 서비스 주소는 홈커밍 뒤 `konnect.kookmin.ac.kr`(루트)로 정한다

- 날짜: 2026-11-02
- 상태: 확정
- 정한 사람: 팀(luke2176이 정리)

## 배경

- `2026-10-31-homecoming-on-vercel-then-kislab.md`는 홈커밍 뒤 KISLAB 컴퓨터(Linux)로 옮기고 학교 하위 도메인은 교수님이 만든다고 했다. 도메인 이름은 "예: `konnect.kookmin.ac.kr`"로만 적었다.
- 그 전에 kitri 서버로 가려던 계획은 주소가 `https://kitri.kookmin.ac.kr/konnect/`(하위 경로)였다. 화면의 Vite `base`와 라우터 `basename`, `frontend/public/web.config`가 `/konnect/` 기준이다.

## 결정

- 새 주소는 `https://konnect.kookmin.ac.kr`로 확정한다. 하위 경로가 아니라 도메인 루트(`/`)에서 연다.
- 11/6 홈커밍까지는 지금 주소(`konnect-virid.vercel.app`)를 그대로 쓴다. 바꾸는 때는 홈커밍 뒤 KISLAB 컴퓨터로 옮길 때다.

## 이유

- 학교 도메인은 개인정보를 믿고 넣게 하려는 목적에 맞다(10/31 기록과 같다).
- 도메인 루트라 `/konnect/` 하위 경로용 설정이 필요 없다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| `kitri.kookmin.ac.kr/konnect/` 하위 경로 | kitri 서버(IIS)로 가지 않기로 했다(10/31 기록). 하위 경로는 `base`·`basename`·카카오 주소가 모두 복잡해진다 |

## 영향

- 이사 때 고칠 곳: Vite `base`(`/konnect/` → `/`)와 라우터 `basename`, `APP_URL`, 카카오 SDK 도메인과 제품 링크 웹 도메인, 구글 로그인 돌아올 주소, 푸시 구독(주소마다 따로 구독해야 해서 새로 받아야 한다), 개인정보 처리방침의 주소.
- 도메인 등록, SSL 인증서 발급·갱신 주기, 서버 도착 날짜는 아직 모른다. 11/7쯤 교수님께 다시 묻는다.
- Vercel 주소로 들어오는 사람은 새 주소로 넘긴다(10/31 기록 그대로).
