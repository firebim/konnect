# 리뷰·대화에 딸린 줄은 함께 지우고, 서로 얽히는 번호 칸에는 FK를 걸지 않는다

- 날짜: 2026-10-21
- 상태: 확정
- 정한 사람: 개발 담당(S39 테이블 계획에서 AI 제안을 골랐다)

## 배경

community 테이블(server.md S39)을 만들면서 community 명세 7절에는 `chat_messages.request_id`만 `ON DELETE CASCADE`로 적혀 있었다. 그런데 5절 운영 문장(`DELETE FROM reviews …`, 숨기기 3번의 "지울 때는 `DELETE`")은 리뷰를 바로 지운다. 도움이 됐어요(`review_helpful`)나 인증 사진(`review_proofs`)이 달린 리뷰는 FK 오류로 지워지지 않는다. 또 `reviews.hold_id`(`objection_holds.id`)와 `chat_requests.from_read_id`·`to_read_id`(`chat_messages.id`)를 FK로 걸지 정해야 했다.

## 결정

- `review_helpful.review_id`, `review_proofs.review_id`도 `ON DELETE CASCADE`다. `reports.review_id`·`request_id`는 명세대로 `ON DELETE SET NULL`이다.
- `reviews.hold_id`, `chat_requests.from_read_id`·`to_read_id`는 FK 없이 번호만 둔다.
- 계정 쪽 칸(`users.id`를 가리키는 칸)에는 명세대로 연쇄 삭제가 없다.

## 이유

- 도움이 됐어요와 인증 사진은 리뷰에 딸린 줄이다. 리뷰 없이는 뜻이 없어 `chat_messages`와 같다.
- `hold_id`는 `release_hold`가 번호로 찾아 지우고, 같은 거래에서 `objection-result`가 보관 줄을 지운다. FK는 지우는 순서 제약만 더한다.
- 읽은 위치에 FK를 걸면 `chat_requests`와 `chat_messages`가 서로를 가리킨다. 그러면 운영팀이 글 하나를 지울 때 막힌다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| CASCADE 없이 5절 문장에 "도움이 됐어요·사진 줄을 먼저 지운다"를 더한다 | 운영자가 SQL 편집기에서 손으로 하는 일이라 빠뜨리기 쉽다 |
| `hold_id`를 `objection_holds.id`에 FK로 건다 | 위 '이유'. 그때 `objection_holds`는 아직 머지 전이었다 |

## 영향

- 운영 문장으로 리뷰를 지우면 `review_proofs` 줄은 사라지지만 `PROOF_DIR`의 사진 파일은 남는다. S54가 지우는 길을 만든다(server.md S54 'S39에서 넘김').
- 계정 쪽에 연쇄 삭제가 없으므로, 처리 전 신고 때문에 남겨 두는 리뷰·대화방에서도 탈퇴한 사람 칸을 비워야 `users` 줄을 지울 수 있다(server.md S53 'S39에서 넘김').
- community 명세 7절 표는 명세 작업이 이 기록에 맞춘다.
