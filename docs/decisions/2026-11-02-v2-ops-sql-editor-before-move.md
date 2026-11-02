# 이사 전에는 v2 운영 일(Board 행사·숨기기, 졸업 정보, 피드백 답)을 ops_queue가 아니라 SQL 편집기로 직접 한다

- 날짜: 2026-11-02
- 상태: 확정
- 정한 사람: 개발자(firebim)

## 배경

Supabase 기간(이사를 마칠 때까지)에는 DB에 직접 접속하는 운영 명령을 쓰지 않는다. 그래서 운영 일은 개발 담당이 SQL 편집기에서 `ops_queue`에 한 줄을 넣고 서비스가 운영 명령과 같은 함수로 처리한다(account 명세 5-1절, server.md S30). `ops_queue.action`의 CHECK는 지금 네 값(`purge-test-accounts`, `terminate`, `objection-result`, `fix-department`)만 받는다.

v2 반영(`docs/planning/spec/v2-1106.md` 5절)이 운영 명령 여섯(`board-event`, `board-hide`, `board-unhide`, `credits-add`, `credits-clear`, `feedback-reply`)을 더한다. S59 마이그레이션 리뷰에서, 이 여섯을 큐에 넣으면 CHECK에 막힌다는 지적이 나왔다. v2 마이그레이션은 S59 하나뿐이고 뒤 작업(S60~S67)은 마이그레이션을 고치지 않는다.

## 결정

이사를 마칠 때까지 v2 운영 일 여섯은 `ops_queue`로 하지 않는다. 개발 담당이 SQL 편집기에서 같은 값을 한 줄로 넣거나 고치고 접속 대장에 적는다. `ops_queue.action`은 바꾸지 않는다. `ops.py`의 여섯 명령은 이사 뒤에 쓴다.

## 이유

- 여섯 모두 한 표의 한 줄을 넣거나 칸 하나를 고치는 일이다. 탈퇴·해지처럼 여러 표를 같은 순서로 지워야 하는 일이 아니라서 같은 코드로 처리하지 않아도 틀린 값이 남지 않는다.
- 칸 모양은 S59의 DB 제약(종류·대상·글자 수·학회)이 막는다.
- 큐로 하려면 마이그레이션과 S66·S67 작업 설명을 바꾸고 밤샘 작업에 큐 처리 코드가 늘어난다. 11/6까지 시간이 없다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| S59 마이그레이션에서 `ops_queue.action`에 여섯 값을 더함 | 명세 2절·S66·S67을 고쳐야 하고 밤샘 작업이 늘어난다. 한 줄짜리 일이라 같은 코드로 처리하는 이득이 작다 |

## 영향

- S66·S67은 운영 명령을 `ops.py`에만 더하고 `ops_queue` 처리는 만들지 않는다.
- 11/6 전에 홈커밍 행사 넣기(`board_posts`, `author_id` 빈 값, `created_at`에 `now()`)와 문제 글 숨기기(`UPDATE board_posts SET hidden_at = now() WHERE id = …`)는 SQL 편집기에서 하고 접속 대장에 적는다.
- 이사를 마치면 이 결정은 쓸 일이 없다. 그때부터는 운영 명령으로 한다.
