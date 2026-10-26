# 온보딩 '시작하기'(POST /api/me/onboarding)에도 me_id를 실어 서버가 세션의 계정과 다르면 거절한다

- 날짜: 2026-10-26
- 상태: 확정
- 정한 사람: firebim(개발 담당)

## 배경

`2026-10-26-patch-me-me-id.md`의 '영향'은 온보딩 `POST /api/me/onboarding`('시작하기')을 아직 확인이 없는 쓰기 요청으로 남겼다. PR #325 리뷰 3명도 이 경로를 미룬 일로 짚었다.

같은 브라우저의 두 탭에서 한 탭이 다른 계정으로 로그인하면, 계정이 바뀌기 전에 열어 둔 온보딩 탭의 '시작하기'가 온보딩 전인 새 계정에 이름·학점·장학금을 저장한다. 새 계정은 아직 `already_onboarded`가 아니라서 막히지 않고, 저장되면 온보딩이 끝난 것으로 돼 새 계정의 첫 정보가 옛 계정의 값이 된다.

2026-10-26 개발자가 이 요청을 파일럿(10/27) 전으로 당기고 별도 PR로 닫기로 정했다. 사진 `PUT·DELETE /api/me/photo`는 같은 PR에 넣지 않기로 했다.

## 결정

`POST /api/me/onboarding`이 `me_id`(필수 정수)를 받고, 세션의 사용자와 다르면 아무것도 저장하지 않고 409 `account_changed`로 거절한다. 이 확인은 `already_onboarded` 확인과 `users` 줄 잠그기보다 먼저 한다. `me_id`가 빠졌거나 정수가 아니면 422다. `me_id`는 `users` 칸이 아니므로 검사 전에 본문에서 뺀다. 화면은 `me.id`를 싣고, 409의 토스트 문구는 `me.ts`의 `toastMeError`를 쓴다.

## 이유

- 온보딩 전 계정은 바로 이 요청이 저장하는 계정이라, 확인 없이는 옛 탭의 값이 새 계정에 그대로 들어간다. 동의 저장·프로필 수정과 같은 등급이다.
- `already_onboarded`보다 먼저인 것은 옛 탭이 그것을 받으면 첫 탭으로 가 버려 계정이 바뀐 줄 모르기 때문이다(처음부터와 같은 이유).
- 이미 만든 `account_changed`·`me_id` 틀을 그대로 쓴다. 서버는 `PATCH /api/me`와 같은 함수(`_check_me_id`)를 쓴다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| 사진 `PUT·DELETE /api/me/photo`도 이번 PR에 같이 한다 | `PUT`은 본문이 그림 파일 그대로이고 `DELETE`는 본문이 없어 `me_id`를 본문에 못 담는다. 쿼리나 헤더로 받으려면 6-10절 모양을 바꾸는 새 결정이 필요하다. 사진은 11/6부터 열리므로 그 전에 별도 PR로 한다 |
| `me_id`를 선택으로 둔다(없으면 확인 없이 통과) | 빠뜨린 호출이나 옛 화면이 확인 없이 지나가 구멍이 그대로 남는다. 동의·탈퇴·처음부터·프로필 수정이 모두 필수다 |
| 온보딩 전에는 확인하지 않는다(마친 계정만 `already_onboarded`로 막는다) | 막히는 것은 마친 계정뿐이고, 옛 탭이 새 계정을 덮는 경우는 온보딩 전 계정이다 |

## 영향

- account 3-5절·3-6절·6-6절·10절, front.md F33·F34, server.md S15를 이 결정대로 고쳤다. 서버는 `api/routers/me.py`의 `onboarding`과 `_check_me_id`(`patch_me`도 같은 함수), 화면은 `Onboarding.tsx`가 `me_id`를 싣는다. 본문을 `dict`로 받아 OpenAPI 요청 모양이 빈 object이므로 `schema.ts`는 다시 만들지 않는다.
- 기존 온보딩 시험은 요청 본문·보낸 본문의 기대값에 `me_id`만 더했고 기대 응답과 상태는 바꾸지 않았다(개발자 승인, 2026-10-26). 서버 `test_api_me.py`·`test_account_delete.py`·`test_api_common.py`, 화면 `StudentOnboarding`·`AlumniOnboarding`·`client` 시험이다.
- 아직 확인이 없는 쓰기 요청: `DELETE /api/me/photo`·`PUT /api/me/photo`(11/6 전에 별도 PR, `me_id`를 어디에 실을지 먼저 정한다), 추천인 찾기 `POST /api/referrers/search`(옛 탭의 찾기가 새 계정의 하루 10번을 쓴다. 고른 추천인은 온보딩 409에 막혀 저장되지 않는다), 활동 `PUT /api/me/activities`, 채팅·리뷰 등 나머지(base, 11/6 시연 전). `2026-10-26-patch-me-me-id.md`의 '영향'은 고치지 않는다.
- 온보딩 화면은 `meId`를 맨 위 주소의 `me.id`에서 그때그때 읽는다. 온보딩에서 `me.id`가 바뀌는 경로는 지금 없다(`/join`에서 창을 열고 닫아도 내 정보를 다시 받지 않는다, shell `shouldReload` 규칙 3). `/join`에 내 정보 다시 받기를 넣게 되면 `meId`를 화면을 열 때 잡거나 `StudentOnboarding`·`AlumniOnboarding`에 `key={me.id}`를 붙인다. 안 그러면 앞 계정이 입력한 값이 새 계정 번호로 저장된다.
- 이 변경을 배포하기 전에 열어 둔 온보딩 탭은 `me_id` 없이 '시작하기'를 보내 422(토스트 "입력한 값을 확인해 주세요")가 된다. 저장되지 않고 새로 고치면 풀린다.
- '이유'와 '버린 안'은 AI가 정리한 것이라 개발자 확인이 필요하다.
