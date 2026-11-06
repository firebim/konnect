# 서버 작업 목록 (10/23 account API, 10/24 programs·community·notify API)

- 작성일: 2026-10-18. community·notify(S38~S58)는 2026-10-21에 더했다.
- 기준: account 명세(`docs/planning/spec/account.md`)와 programs 명세(`docs/planning/spec/programs.md`). S38~S58은 community 명세(`community.md`)와 notify 명세(`notify.md`)다. 제목 옆 괄호는 그 명세의 절 번호다(S38~S58은 그 줄의 명세). 규칙·문구·값·오류 코드는 명세에 있고, 여기에는 순서와 완료 기준만 적는다.
- 바닥(S1~S4): account·programs API에 꼭 필요한 base·collect 일만 최소로 넣었다. 근거는 base 명세 3-3절·5-2절·6절·9절, collect 명세 8절, `collect-process.md` P9, 결정 기록 `2026-10-15-pilot-on-vercel-supabase.md`다. 다시 쓴 base·collect 명세(#94)와 그 뒤 고친 account·programs 명세에 S1~S4와 테이블 작업(S5, S22, S31, S33)을 맞췄다(10/19).
  - base 5-2절·8절의 백엔드 이름은 S1 코드(#115)와 다르다. 코드를 따른다(base 명세를 고치는 것은 명세 작업이다): 지금 시각은 `core/clock.py`(base는 `core/time.py`), `api_error`는 `api/deps.py`(base는 `api/errors.py`), 엔진은 불러올 때 만들지 않고 `make_engine(url)`·`open_session()`으로 연다(운영 명령은 `DATABASE_URL` 없이 돈다, S34). `get_conn`은 SQLAlchemy `Session`을 주고 4xx에서도 확정한다(base의 '오류 없이 끝나면 확정'이면 S7의 틀린 횟수가 4xx 응답과 함께 사라진다). 다른 모듈 함수가 받는 `conn`도 이 `Session`이다.
  - notify 8-1절·4-3절과 S56 코드가 다르다. 코드를 따른다(10/22 사용자 정함, S56 리뷰): `request_received`·`request_accepted`·`message_sent`는 `None`이 아니라 보낼 알림을 돌려주고(`message_sent`는 보고 있으면 `None`), 부른 경로가 `background.add_task(push.deliver, …)`로 확정·응답 뒤에 보낸다. 돌려받은 값을 버리면 오류 없이 대화 휴대폰 알림이 하나도 나가지 않는다. 지난 보는 중 줄은 '같은 문장'이 아니라 덮어쓰기 뒤의 문장에서 지운다(S56 '정한 것').
- 범위: `backend/`의 API·테이블·운영 명령과 Vercel 설정(`vercel.json`). 화면은 `front.md`, 가공·적재는 `collect-process.md`다. base의 교수님 서버 배포·백업·이사는 다음 PR에서 이 파일에 이어 붙인다('이 목록에 넣지 않은 것').
- 쓰는 법: `collect.md`와 같다. 작업 하나가 PR 하나다(코드 100줄 안팎. 학과 목록, 메일 문구 같은 데이터와 Alembic이 만든 마이그레이션 파일은 빼고 센다). 큰 작업은 완료 기준을 ①·②로 나눴고 PR 둘로 한다. ①·②로 나눈 작업은 ① PR에서 제목 끝에 '(① 끝남)'을 붙이고, ② PR에서 `[x]`로 바꾼다. 끝난 작업은 `[ ]`를 `[x]`로 바꿔 같은 PR에 넣는다. 새 대화에서는 "작업 시작" 뒤 자기 줄의 첫 `[ ]`부터 한다.
- 테스트: `backend` 폴더에서 `uv run --env-file ../.env pytest tests/test_<이름>.py`(AGENTS.md '테스트 먼저'). 완료 기준의 시험을 먼저 쓰고 실패를 본 뒤 코드를 쓴다. DB를 쓰는 시험은 개발용 DB(`docker compose up -d`)에서 돌고 시험마다 거래를 되돌린다(S1이 시험 도구를 만든다). 메일 서버(SMTP·IMAP)와 7-Zip, 휴대폰 알림 보내기는 가짜로 바꿔 바깥에 요청하지 않는다(account 10절, notify 10절). 10분·30분·90일·1년 같은 시간은 가짜 시계로 넘긴다. 공지는 시험 안에서 만든 가짜 공지를 쓴다(programs 10절).
- 시험 파일 이름: `test_account_<파일>.py`, `test_programs_<파일>.py`, `test_community_<파일>.py`, notify는 `test_notify.py`(notify 10절), API는 `test_api_<라우터>.py`, 테이블은 `test_tables_<모듈>.py`다. `collect-process.md` P7이 `test_judge.py`(추출 채점)를 쓰므로 겹치지 않게 모듈 이름을 앞에 붙인다(AI가 정함).
- API 확인: `backend`에서 `uv run --env-file ../.env uvicorn konnect.api.main:app --reload --host 127.0.0.1`로 띄우고 `http://127.0.0.1:8000/docs`에서 눌러 본다. 본 것은 PR 본문 '확인한 것'에 적는다.
- '보안' 줄이 있는 작업: 로그인·인증, 개인정보, 비밀값, 외부 입력을 다룬다. 리뷰에 security-reviewer를 더한다. AGENTS.md '멈추고 개발자에게 넘길 때'에도 들므로, 코드를 쓰기 전에 계획을 보이고 개발자 확인을 받는다.
- '개발자 확인' 줄이 있는 작업: `backend/migrations/`를 바꾼다(AGENTS.md, account 7절, programs 7절). 리뷰에 database-reviewer를 더한다. Supabase 화면에서 테이블을 만들거나 고치지 않는다(결정 기록 `2026-10-15-pilot-on-vercel-supabase.md`). Supabase에 적용하는 방법:
  - 10/26 0시 전: 머지되면 개발 담당이 직접 접속 주소로 `alembic upgrade head`를 돌린다(S3의 방법).
  - 10/26부터 이사를 마칠 때까지: 실제 이용자 정보가 있어 DB에 직접 접속하지 않는다(결정 기록 `2026-10-17-terms-review-followups.md` 결정 3). `alembic upgrade <Supabase의 지금 판>:head --sql`로 뽑은 SQL을 개발 담당이 SQL 편집기에서 돌리고 접속 대장에 적는다. 그래서 이 기간에 쓸 테이블은 되도록 10/26 전에 만든다.
  - 적용한 뒤 anon 키로 새 표가 읽히지 않고, 서비스 DB 계정으로 읽고 쓰기가 되는지 본다(S3).
  - Supabase 주소(`MIGRATION_DATABASE_URL`)는 테이블을 만들 때만 개발 담당 PC의 `.env`에 넣고 끝나면 지운다(S2, base 6-4절). 개발 PC의 `DATABASE_URL`은 늘 개발 DB다.
- `docs/repo-structure.md`를 고쳐도 원문-목록은 11/6 뒤에 한꺼번에 맞춘다. PR 본문에 따로 적지 않는다(AGENTS.md '원문-목록').
- 라이브러리: S1에서 `fastapi`, `uvicorn`, `sqlalchemy`를, S2에서 `alembic`을, S55에서 `pywebpush`를 `uv add`로 넣는다. 그 밖에는 더하지 않는다(account 9절, programs 9절, community 9절, notify 9절). 넣을 때 결정 기록을 남길지 묻는다(`pywebpush`는 결정 기록 `2026-10-13-web-push-notifications.md`에 이미 있다).
- `.env` 항목: 그 항목을 처음 쓰는 작업이 `.env.example`에 이름과 가짜 값만 더한다(account 9절). 실제 값은 각자 `.env`와 Vercel 환경변수 화면에만 둔다. Vercel 화면은 개발 담당이 넣는다.

## 언제까지

| 언제까지 | 할 일 | 근거 |
|---|---|---|
| 10/20 | S1, S2 | 다시 쓰는 base 초안의 빈 뼈대 날짜 |
| 10/21 | S3. 개발 밖(개발 담당): Supabase(서울)·Vercel 프로젝트 만들기, 팀 Gmail에 2단계 인증·앱 비밀번호·IMAP 켜기, Vercel 환경변수 넣기 | account 2절 10/21 |
| 10/22 | S4(공지 테이블, 개발 DB와 Supabase). 적재(`collect-process.md` P9)가 10/23까지 쓴다 | 아래 첫 줄, collect 1-2절 |
| 10/23 | S5~S17(account API), S18~S20(판정 함수), S22(programs 테이블), S30·S31·S33(account 10절의 나머지 시험). S38 ①, S39·S40(community·notify 테이블, 개발 DB). Vercel에서 시험 발송(아래 '시험 발송'). 채점(P7)과 Supabase 적재(P9)도 이날까지 한다. front F42 ①이 기다린다. 개발 밖(개발 담당): VAPID 서버 키 한 쌍을 만들어 Vercel 환경변수와 개발 담당 `.env`에 넣는다(notify 11절) | account 2절, programs 2절, community 2절, notify 2절 10/23 |
| 10/24 | S21, S23~S29(programs API). S37(QA 전, 늦어도 10/26 0시 가입을 열기 전). S38 ②, S41~S51(community API), S55~S57(notify API). QA(front.md 'QA'). front F42 ②·③이 기다린다 | programs 2절, account 2절, community 2절, notify 2절 |
| 10/25 | 시험 계정 지우기(S30으로 개발 담당이 한다). S39·S40을 Supabase에 적용한다(개발 담당, '개발자 확인' 줄의 10/26 0시 전 방법) | account 2-2절, base 6-4절 |
| 10/26 0시 | 실제 가입을 연다. 적재된 실제 공지로 홈 목록이 보인다. 그 전에 S47·S48(나가기·차단과 대화 지우기), S50 ②(열 수 있는 사람만 프로필·대화 요청), S52(추천인), S53(탈퇴 때 community 지우기), S55(로그아웃 때 구독 끊기)가 끝나 있다 | account 2-1절, programs 2절, community 2-1절, notify 2절 |
| 이사를 마치기 전(늦어도 11/5) | S32, S34 ①. 이사 뒤에는 `ops_queue`가 아니라 운영 명령으로 하므로, 그 사이에 해지·이의 결과·학과 고치기를 할 길이 비지 않게 한다 | account 2절 이사 행, 5-1절 |
| 11/5 | S34 ②, S35, S36, S54(참여 인증 사진), S58(마감 휴대폰 알림). S34·S35·S58은 10/28 이사 뒤 교수님 서버에서 돈다 | account 2절, 5절, community 2절, notify 2절 |

- 10/18 사용자 정함: 채점(`collect-process.md` P7)과 적재(P9)를 10/23까지 당긴다. programs 2절의 10/24 QA(시험 명단 재학생 계정으로 홈 목록·상세·달력)와 10/26 0시("적재된 실제 공지로 홈 목록이 보인다")가 적재된 공지를 쓰기 때문이다. 순서는 collect 1절대로 채점(잘못 숨긴 공지 0건) 뒤 적재다(결정 기록 `2026-10-18-judge-and-load-before-qa.md`). 그래서 공지 테이블(S4)은 10/22까지 만든다(AI가 정함: P9가 10/23까지 적재할 수 있게).
- 10/21 사용자 정함: 채점에서 잘못 숨긴 공지가 0건이 되지 않아(시험 데이터 Opus 70/883건, 리뷰에서 세는 법을 고친 뒤 60건) 0건을 기다리지 않고 적재한다. 10/23 마감은 그대로다(결정 기록 `2026-10-21-load-before-zero-hidden.md`).
- 10/18 사용자 정함: account 2절대로 10/23에 10절 시험이 모두 통과한다. 그래서 시험 계정 지우기(S30), 해지(S31), 파기 요청 목록(S33)과 `public_profile`(S10)도 10/23까지 한다. 10절 '시험 계정 지우기'의 리뷰 부분만은 community가 없어 지울 리뷰가 없으므로 community 작업이 더한다. account 테이블은 모두 10/26 전에 Supabase에 생긴다('개발자 확인' 줄의 적용 방법).
- 10/21 community·notify를 더했다(S38~S58). 날짜는 community·notify 2절 그대로다: 테이블은 개발 DB 10/23·Supabase 10/25(base 6-4절), API와 QA 10/24, 처음 실제 가입 전에 갖출 것(community 2-1절, notify 2절 10/26 0시)은 10/26 0시. programs가 두 모듈에 주는 함수(programs 8절)는 S38로 따로 뺐다. 11/4 묶기(collect) 뒤의 community 일은 따로 두지 않았다. S41이 처음부터 `series_key`를 읽어 묶음 단위로 센다(community 2절 11/4).
- 서버 API가 이 날짜를 맞추지 못하면 front F42와 QA가 밀린다(front.md '언제까지').

## 순서

```
S1 뼈대 ─┬→ S2 Alembic ─┬→ S4 공지 테이블(collect P9도 기다린다) ─┐
         │              └→ S5 account 테이블(로그인·가입) ──────────┴→ S22 programs 테이블
         └→ S3 Vercel·Supabase(S2 뒤)
account 줄:  S6 → S7 → S8 → S9 → S10 → S11 → S12 → S13 → S14 → S15 → S16 → S17
programs 줄: S18 → S19 → S20 → S21 ─┐
             S22 → S23 ─────────────┴→ S24 → S25 → S26 → S27 → S28 → S29
운영 줄:     S17 뒤 S30, S31, S33(10/23) → S32 → S34 → S35. S36은 S17 뒤 아무 때나
두 줄이 만나는 곳: S13 → S27(값 검사), S10 → S24(내 정보 읽기), S17 ↔ S22(탈퇴가 programs 지우기를 부른다)
바닥 덧붙임: S37은 S1 뒤 아무 때나(10/24 QA 전)

community·notify 바닥: S38 ①(S23 뒤), S38 ②(S25·S26 뒤). S22 → S39 community 테이블 → S40 notify 테이블
community 줄: S41 → S42 → S43 → S44 → S45 → S46 → S47 → S48 → S53 → S50 → S51
              S49는 S41 뒤 아무 때나(점수는 테이블 줄로 센다), S50 앞
notify 줄:    S55 → S56 → S57 ①(S46 ② 뒤) → S57 ②(S38 ② 뒤)
따로:         S52(S39·S15 뒤 아무 때나)
11/5:         S54(S53·S36 뒤), S58(S57 ② 뒤)
줄이 만나는 곳: S56 → S45(대화 요청이 notify 함수를 부른다), S46 ② → S57 ①(chat_alert_items), S38 → S41·S57 ②,
               S53 ↔ S17·S30·S32·S34 ②, S55 ↔ S17(로그아웃), S52 ↔ S15(온보딩)
```

- community 줄은 S41~S44(묶음·리뷰·신고)가 notify를 기다리지 않는다. 그동안 notify 줄이 S55·S56을 마치면 S45가 바로 notify 함수를 부를 수 있다.
- 10/26 0시에 꼭 있어야 하는 것(S47·S48·S52·S53·S55)이 줄 가운데에 있다. 늦으면 '위험'을 본다.

- DB와 API 없이 짤 수 있는 것: S6, S8 ①, S13, S18~S21. 바닥(S1·S2)을 기다리지 않고 다른 작업 폴더에서 나란히 시작한다.
- 줄 안의 순서는 쌓는 순서다. 위의 DB 없는 작업은 앞당겨도 된다.

## 바닥

### [x] S1. FastAPI 뼈대와 DB 연결 (base 5-2절, 6-1·6-2절)

`backend/konnect/api/main.py`에 FastAPI 앱을 만들고 DB 연결과 `/api/health`를 둔다(STR-031의 빈 뼈대). 모든 API 경로는 `/api`로 시작한다.

- 완료 기준(시험):
  - `core/db.py`: DB 주소를 받아 엔진을 만드는 함수를 두고, 불러올 때(import) 만들지 않는다. 서비스는 `DATABASE_URL`, 운영 명령(S34)은 서비스 `DATABASE_URL` 없이 `OPS_DATABASE_URL`로 돈다(account 5-1절). psycopg의 자동 준비 문장을 끈다(`prepare_threshold=None`. Supabase 연결 묶음(pooler)에서 깨진다). Vercel(`VERCEL` 환경변수가 있음)에서는 연결을 묶어 두지 않는다.
  - FastAPI 의존성 `get_conn()`은 요청 하나에 DB 거래 하나를 연다. 정상 응답과 오류 함수로 낸 4xx 응답이면 확정하고, 그 밖의 예외(500대)면 되돌린다. 4xx에서도 확정해야 인증번호 틀린 횟수(S7)가 남는다. 그래서 4xx를 내는 갈래는 쓰기 전에 검사한다. 시험: 4xx 응답 전에 쓴 줄은 남고, 예상 밖 예외 전에 쓴 줄은 남지 않는다.
    - DB 오류로 깨진 거래는 확정하지 않고 500이다. PostgreSQL은 깨진 거래의 COMMIT을 오류 없이 모두 되돌린다. DB 오류를 잡아 응답하는 갈래는 그 문장을 `session.begin_nested()`로 감싼다(S1 리뷰).
  - 오류 응답 `{"detail": {"code": "<영문 코드>", ...}}`을 만드는 함수 하나(account 6-1절). 값 형식 오류는 FastAPI 기본 422 그대로다.
  - 잡지 않은 DB 오류는 종류·SQLSTATE·제약 이름만 서버 기록에 남기고 500이다. 오류 글의 DETAIL에 이메일 같은 값이 그대로 있다(S1 리뷰).
  - `GET /api/health`: 로그인 없이 DB에 `SELECT 1`을 보내 200 `{"status": "ok", "db": 1}`. DB에 닿지 못하면 503 `db_unavailable`.
  - 지금 시각은 한 함수로 읽어 시험이 바꿔 끼운다. '오늘'·'올해'는 한국 시간이다(account 4-6절, programs 4-2절). Windows에는 시간대 자료가 없어 `ZoneInfo("Asia/Seoul")`가 실패하므로 고정 +09:00 시간대를 쓴다(한국은 서머타임이 없다).
  - 시험 도구(`tests/conftest.py`): 시험마다 거래를 열고 끝나면 되돌리는 DB 연결, 그 연결을 쓰는 `TestClient`, 가짜 시계. 뒤 작업이 모두 쓴다.
    - 앱이 확정해도 시험의 바깥 거래 안에서 SAVEPOINT로만 확정되게 한다(SQLAlchemy `join_transaction_mode="create_savepoint"`). 그래야 4xx 확정 시험이 되고 시험이 끝나면 아무것도 남지 않는다.
    - 이용자 요청과 따로 확정하는 일(S8 ②, S30)은 거래를 여는 함수를 바꿔 끼울 수 있게 하고, 시험에서는 같은 연결의 SAVEPOINT를 쓴다.
    - DB 호스트가 `127.0.0.1`이 아니면 시험을 멈춘다(Supabase에서 시험이 돌지 않게). 이름이 `DATABASE_URL`로 끝나는 환경변수를 모두 보고, 주소 뒤 `?` 값이나 `PGHOST`·`PGHOSTADDR`·`PGSERVICE`가 있어도 멈춘다(호스트를 바꿀 수 있다, S1 리뷰).
  - 다른 출처에서 온 요청 막기(10/18 사용자 정함, 결정 기록 `2026-10-18-csrf-and-no-store.md`, base 6-1절, account 4-4절): 10/28 이사 뒤 `kitri.kookmin.ac.kr`은 다른 `*.kookmin.ac.kr`과 같은 사이트라 `SameSite=Lax` 쿠키가 그 페이지들이 보낸 POST에도 실린다. 본문 없는 API(`POST /api/me/restart` 등)뿐 아니라, Content-Type 없이 보낸 본문도 FastAPI가 JSON으로 읽으므로 JSON 본문 API(`POST /api/me/withdraw` 등)도 막히지 않는다. 그래서 GET·HEAD가 아닌 요청은 모두 `Sec-Fetch-Site`가 있으면 `same-origin`이어야 하고, 없으면 `Origin`이 있을 때 그 값이 `APP_URL`의 출처(경로를 뺀 스킴·호스트·포트, 예: `https://kitri.kookmin.ac.kr`, 개발 PC는 `http://127.0.0.1:5173`)와 같아야 한다. 아니면 403 `cross_site`. 두 헤더가 다 없으면 지나간다(브라우저가 아닌 요청). 프론트는 바꿀 것이 없다(브라우저가 두 헤더를 붙인다).
  - `APP_URL`(base 9절)을 이 작업이 처음 쓴다. `.env.example`에 `APP_URL=http://127.0.0.1:5173`을 더하고, 값이 없으면 앱이 켜지지 않는다(시험은 `conftest.py`가 넣는다).
  - `/api` 응답에는 오류 응답까지 모두 `Cache-Control: no-store`를 붙인다(10/18 사용자 정함). 공용 PC 브라우저 캐시에 `/api/me` 같은 개인정보가 남지 않게 한다. 사진(`GET /api/users/{id}/photo`, 11/6)의 캐시는 그 작업이 정한다.
  - 시험: health 200, 닿지 않는 DB 주소로 503. 다른 출처 막기는 시험 안에서 붙인 POST 경로로 본다: `Sec-Fetch-Site: same-site`인 POST와 `Origin`이 다른 POST는 403, `same-origin`인 POST, `APP_URL=https://x.example/konnect`일 때 `Origin: https://x.example`만 있는 POST, 두 헤더가 없는 POST, GET은 지나간다. 200·403·422 응답 모두 `Cache-Control: no-store`.
  - `README.md` '자주 쓰는 명령'에 API 실행 명령을 더한다.
- 파일: `backend/pyproject.toml`, `backend/uv.lock`, `konnect/api/main.py`, `konnect/api/routers/health.py`, `konnect/core/db.py`, `tests/conftest.py`, `tests/test_api_health.py`, `tests/test_api_common.py`(다른 출처 막기·`no-store`, base 10절), `.env.example`, `README.md`, `docs/repo-structure.md`(`routers/` 목록)
- 보안: 비밀값(`DATABASE_URL`), 다른 출처 요청 막기, 캐시 막기
- 먼저 끝나야 할 것: 없음

### [x] S2. Alembic과 테이블 모델 자리 (base 1단계 '개발 환경과 DB')

테이블은 `backend/migrations/`(Alembic)로만 만든다(STR-020). 이 작업은 도구만 놓고 테이블은 만들지 않는다.

- 완료 기준:
  - `backend/alembic.ini`(`script_location = migrations`, 파일 이름 `<날짜>_<시각>_<짧은 영어>.py`), `migrations/env.py`, `core/tables/__init__.py`(`MetaData` 하나와 제약 이름 규칙). 모듈마다 `core/tables/<모듈>.py`에 SQLAlchemy Core `Table`로 적는다.
  - 대상 DB 주소는 `MIGRATION_DATABASE_URL`이 있으면 그것, 없으면 `DATABASE_URL`이다. Supabase는 연결 묶음 주소로 마이그레이션을 돌리지 않는다(S3). `.env.example`에 이름과 설명을 더한다. `migrations/env.py`는 돌기 전에 대상 DB 호스트를 찍어 보인다.
  - Supabase에 테이블을 만들 때만 개발 담당 PC의 `.env`에 `MIGRATION_DATABASE_URL`(Supabase 소유 계정의 직접 연결 주소)을 넣고, `upgrade head`가 끝나면 그 줄을 지운다(base 6-4절, 9절). 그 줄이 있는 동안에는 `alembic downgrade`도 Supabase로 가므로 하지 않는다(`pytest`는 S1 시험 도구가 멈춘다). `README.md`에 적는다.
  - 개발 DB에서 `uv run --env-file ../.env alembic upgrade head`와 `alembic check`가 된다.
  - CI 백엔드 작업에서 `uv run pytest` 앞에 `alembic upgrade head`와 `alembic check`를 돌린다. 테이블 모델과 마이그레이션이 다르면 실패한다.
  - 마이그레이션 작업(S4, S5 등)을 나란히 하면 머리가 둘이 된다. 나중에 머지하는 PR이 자기 `down_revision`을 먼저 머지된 판으로 고친다. 이 규칙을 `README.md`에 적는다.
  - `README.md`에 마이그레이션 명령(새로 만들기, 적용), `docs/repo-structure.md`에 `core/tables/`와 `alembic.ini`.
- 파일: `backend/pyproject.toml`, `backend/uv.lock`, `backend/alembic.ini`, `backend/migrations/`, `konnect/core/tables/__init__.py`, `.github/workflows/ci.yml`, `.env.example`, `README.md`, `docs/repo-structure.md`
- 개발자 확인: `backend/migrations/`. CI 설정은 맞는 리뷰어가 없어 직접 본다.
- 보안: 비밀값(`MIGRATION_DATABASE_URL`)
- 먼저 끝나야 할 것: S1

### [x] S3. Vercel·Supabase에 빈 뼈대 올리기 (결정 기록 `2026-10-15-pilot-on-vercel-supabase.md`)

10/26부터 이사를 마칠 때까지 화면과 FastAPI는 Vercel, DB는 Supabase(PostgreSQL로만 쓴다)다.

- 개발 밖(개발 담당): Supabase 프로젝트(지역 서울 `ap-northeast-2`, 만든 뒤 바꿀 수 없다), Vercel 프로젝트, Vercel 환경변수(`DATABASE_URL`은 연결 묶음 주소, `APP_URL`은 그 Vercel 주소). 아래는 10/23 시험 발송 전에 한다. 그때 팀원의 실제 Gmail이 처음 DB에 들어간다(결정 기록 `2026-10-17-terms-privacy-choices.md` "데이터를 받는 날부터", `2026-10-17-terms-review-followups.md`).
  - Supabase·Vercel 계정에 2단계 인증을 켜고, Supabase 조직 멤버는 개발 담당만 둔다. 접속 대장 양식(일시, 목적, 조회 대상)을 만든다.
  - Supabase 관리 화면에서 AI 도우미에 데이터나 구조를 보내는 조직 설정이 꺼져 있는지 본다.
  - 이용 통계 도구(Vercel Analytics 등)는 켜지 않는다.
- 완료 기준:
  - Supabase의 자동 API(Data API)를 끈다(`2026-10-17-terms-privacy-choices.md`의 '끄거나 모든 표에 RLS' 가운데 끄는 쪽, base 2-1절). 끌 수 없을 때만 `deploy/supabase-rls.sql`(`public`의 모든 표에 RLS를 켜고 `konnect_app`에만 모두 허용)을 만들어 10/25 테이블을 다 만든 뒤 SQL 편집기에서 돌린다. 지금은 표가 없으므로, 표가 생긴 뒤(S4부터) anon 키로 `/rest/v1/<표>`를 불러도 읽히지 않는지 '개발자 확인' 줄대로 본다.
  - 서비스는 따로 만든 DB 계정 `konnect_app`으로 접속하고(`DATABASE_URL`), 마이그레이션은 표를 가진 계정(Supabase는 `postgres`)으로 돌린다(`MIGRATION_DATABASE_URL`). 계정과 기본 권한(`ALTER DEFAULT PRIVILEGES`. 새 표도 저절로 `konnect_app`이 읽고 쓰고 지운다)은 `deploy/db-roles.sql`에 두고 Supabase SQL 편집기에서 한 번 손으로 돌린다. 비밀번호는 파일에 넣지 않는다. 교수님 서버도 이사 때 같은 파일을 쓴다(base 6-4절). 기록 설정(pgaudit 등)은 관리 화면 SQL 편집기가 쓰는 계정에만 켠다(`2026-10-17-terms-review-followups.md`).
  - 저장소 최상위 `vercel.json`(base 3-3절): `/api/*`는 FastAPI로, 그 밖의 파일이 없는 주소는 `index.html`로(새로고침), 빌드 결과에 있는 파일(`assets/`, notify의 `sw.js`·`manifest.webmanifest`)은 파일 그대로, FastAPI 지역은 서울(`icn1`). 화면 빌드는 `frontend`에서 `npm ci`와 `npm run build`, 결과 폴더는 `frontend/dist`. FastAPI 입구 파일과 Python 3.14·`uv.lock`으로 설치하는 방법, 파일이 규칙보다 먼저 나가는지는 Vercel 공식 문서로 확인한다(`source-driven-development`).
  - Supabase에 마이그레이션을 돌리는 방법(`MIGRATION_DATABASE_URL`에 직접 접속 주소. 무료 요금제의 직접 접속 주소가 IPv6만 되어 개발 PC에서 막히면 세션 방식 연결 묶음 주소를 쓴다. 해 보기 전에는 확실하지 않다)과 Vercel에 올리는 방법을 `README.md`에 적는다.
  - 휴대폰 LTE로 Vercel 주소의 `/api/health`를 열면 Supabase에서 읽은 `"db": 1`이 보이고, 응답 머리 `x-vercel-id`의 함수 지역(id 바로 앞 칸. 맨 앞 칸은 거친 엣지라 한국에서는 늘 `icn1`이다)이 `icn1`이다. 화면(front F1)이 머지돼 있으면 화면도 열리고, 깊은 주소(예: `/programs/1`)에서 새로고침해도 열린다. `/docs`는 열리지 않는다(base 10절).
  - `docs/repo-structure.md` 전체 구조에 `vercel.json`, deploy 절에 `db-roles.sql`을 더한다.
- 파일: `vercel.json`, FastAPI 입구 파일(문서로 확인해 정함), `deploy/db-roles.sql`, `README.md`, `docs/repo-structure.md`
- 개발자 확인: `deploy/`(AGENTS.md). `db-roles.sql`은 database-reviewer가 본다.
- 보안: 비밀값(환경변수), DB 계정 권한. `vercel.json`은 맞는 리뷰어가 없어 직접 본다.
- 먼저 끝나야 할 것: S1, S2
- S4 리뷰에서 넘어온 것: 적재(P9)가 `nextval(pg_get_serial_sequence('notices', 'id'))`를 직접 부르므로 `db-roles.sql`의 기본 권한에 시퀀스도 넣는다(`ALTER DEFAULT PRIVILEGES … GRANT USAGE ON SEQUENCES TO konnect_app`). 개발 DB와 CI는 소유 계정 하나라 시험으로 드러나지 않는다. Data API를 끌 수 없으면 `supabase-rls.sql`을 10/25가 아니라 10/22 공지 테이블 전에 만들어, Supabase에 테이블을 만들 때마다 바로 돌린다(10/22~25 사이 anon 키로 `notices.url`을 고칠 수 있다. base 2-1절과 다르므로 명세에 넘긴다).
- DB에 닿지 못하면 psycopg 기본 연결 대기 130초를 health가 기다린다(S1 확인). `connect_timeout`을 넣을지 여기서 Vercel에 올려 보고 정한다.
- S1 리뷰에서 넘어온 것: FastAPI 기본 `/docs`·`/redoc`·`/openapi.json`은 켜 둔다. Vercel과 IIS는 `/api`만 넘기므로 바깥에 열리지 않는다(base 6-3절). `DATABASE_URL`에 `sslmode`를 정하지 않으면 `prefer`라 암호화 없이 붙을 수 있다. 비밀번호의 `@`·`:` 같은 글자는 퍼센트 인코딩해야 호스트로 읽히지 않는다(`README.md`에 적는다). health는 로그인 없는 요청마다 DB 연결을 연다. DB 역할의 시간대를 `Asia/Seoul`로 둘 수 있는지(`ALTER ROLE … SET timezone`) Supabase 연결 묶음에서 확인한다. 되면 S7·S11·S23의 시간대 메모가 뿌리에서 풀린다(S1 2차 리뷰).
- 문서로 정한 것(10/19, `feat/vercel-skeleton`): 화면과 FastAPI는 Vercel `services`(베타, 모든 요금제)로 `frontend/`·`backend/`를 각자 빌드한다. FastAPI 입구 파일을 따로 두지 않고 `vercel.json`의 `entrypoint: konnect.api.main:app`이다. 서비스는 받은 경로(`/api/...`)를 그대로 받고, 파일이 있으면 규칙보다 먼저 나간다. Python은 `backend/.python-version`(3.14)과 `uv.lock`으로 설치된다. Vercel 빌드의 Node는 24(26이 없다, 10/19 개발자 정함. 저장소의 26 고정은 그대로). Data API는 끌 수 있어 `supabase-rls.sql`은 만들지 않는다. 연결 묶음에 `konnect_app.<프로젝트 번호>`로 붙는다. 배포는 `main`만이고(AI가 정함: 리뷰 전 브랜치가 운영 비밀값으로 돌지 않게) 환경변수는 Production에만 넣는다. `konnect_app` 비밀번호는 SQL 편집기 대신 psql `\password`로 정한다(AI가 정함: SQL 편집기의 `postgres`는 `log_statement = ddl`이라 평문이 DB 기록에 남는다).
- S3 리뷰: pgaudit에 `role`도 남긴다(AI가 정함: GRANT·ALTER ROLE이 남게. base 3-7절은 읽기·쓰기·구조 바꾸기). `sslmode=verify-full`은 CA 파일을 저장소에 두고 Vercel에서 경로를 다뤄야 해 하지 않고 'Enforce SSL'만 켠다. `konnect_app`이 `alembic_version`을 고칠 수 있는 것은 두었다(막으려면 `migrations/env.py`나 마이그레이션마다 REVOKE). 보안 응답 머리(`X-Frame-Options`, `nosniff`)는 IIS와 함께 명세에 넘긴다.
- Supabase·Vercel 올리기: 10/22 끝남(개발 담당). Supabase(서울), Data API 끄기, SSL 강제, `db-roles.sql`·pgaudit 적용, Vercel 환경변수 4개(`DATABASE_URL`, `APP_URL`, `SIGNUP_OPEN_AT`, `SIGNUP_TEST_EMAILS`, Production만), 재배포 뒤 `/api/health`가 `"db": 1`·함수 지역 `icn1`, 깊은 주소 새로고침, `/docs`는 화면이다(휴대폰 확인 포함). pgaudit는 SQL 편집기의 읽기가 `AUDIT`으로 남는 것을 봤다. 남은 것: 메일·인증 환경변수(`AUTH_SECRET`, `EMAIL_HASH_KEY`, `SMTP_*`, `MAIL_FROM`, `IMAP_HOST`, `TEAM_GMAIL`)와 VAPID 키는 10/23 시험 발송 전에 넣는다. `connect_timeout`과 DB 역할 시간대(위 줄)는 아직 보지 않았다. 프로젝트 설정에 `createDeployments: disabled`가 보여, `main` 머지 뒤 자동 배포가 생기는지 10/23에 본다.

### [x] S4. 공지 테이블 (collect 8절, programs 5절)

`boards`, `crawl_runs`, `notices`, `notice_files`, `notice_facts`를 collect 8절의 칸대로 만든다. collect 적재(`collect-process.md` P9)와 programs(S23부터)가 쓴다. 적재를 10/24 QA 전으로 당겼으므로 10/22까지 만든다('언제까지').

- 완료 기준(시험):
  - 다섯 테이블의 칸·자료형·기본 키·유일 조건·가리키는 칸(`board_key`, `rep_id`, `notice_id`)을 collect 8-2절 표 그대로 담는다(collect 8-1절 'base'). 글자는 `text`, 시각은 `timestamptz`, 날짜는 `date`다.
  - `notices`의 (`board_key`, `post_no`)가 유일하다. 같은 키로 두 번 넣으면 줄이 하나이고 `id`가 바뀌지 않는다(collect 8-1절).
  - `rep_id`는 빈 값이 없다. 새 공지를 자기 자신이 대표인 줄로 넣을 수 있다(적재 P9가 쓴다).
  - programs가 읽는 칸이 모두 있다(programs 5절 표): `rep_id`, `series_key`, `title`, `dept`, `posted_at`, `fetched_at`, `is_pinned`, `url`, `category`, `info_location`, `notice_facts.apply_start`·`apply_end`·`facts`, `notice_files.status`·`has_text`. 파일 주소와 뽑은 글자는 칸이 없다(collect 8-2절).
  - 값 제한(collect 8-1절): `category`는 카테고리 6개의 한국어 이름·"화면에서 뺌"·빈 값, `info_location`은 다섯 값·빈 값, `notice_files.status`는 다섯 값만 받는다. `apply_start`·`apply_end`는 글자 `YYYY-MM-DD`·`YYYY-MM-DDTHH:MM`·빈 값만 받는다(시각이 없는 마감을 가르려고 날짜 자료형으로 두지 않는다). 시험: `2026-10-30 18:00`, 모르는 카테고리 이름은 넣지 못한다.
  - 개발 DB에서 `alembic upgrade head`·`check`·`downgrade`가 된다. 10/22에 Supabase에도 '개발자 확인' 줄대로 적용한다(collect 1-2절).
- 파일: `konnect/core/tables/notices.py`, `migrations/versions/…`, `tests/test_tables_notices.py`
- 개발자 확인: `backend/migrations/`
- 먼저 끝나야 할 것: S2(Supabase 적용은 S3 뒤)
- collect 명세의 칸이 바뀌면 새 마이그레이션으로 맞춘다. 적재를 시작한 뒤에는 이용자 데이터가 `notices.id`를 가리키므로 테이블을 지우고 다시 만들지 않는다(collect 8-1절).
- Supabase 적용: 10/22 끝남(개발 담당). 표 7판을 `alembic upgrade head`로 올렸다(판 `61c14cc54de9`). `konnect_app`의 읽기·쓰기·지우기 권한을 보고, Data API가 꺼진 것과 anon 키로 읽히지 않는 것을 봤다.
- S4 리뷰에서 넘어온 것(P9): 새 공지는 `nextval`로 번호를 먼저 받아 `id`와 `rep_id`에 같이 넣는다(`tests/test_tables_notices.py`의 `add_notice`). 대표 공지의 `title`·`url`·`info_location`이 빈 값이 아닌 것(collect 8-1절)은 DB가 막지 않으므로 P9 시험에서 본다. `rep_id` 색인은 없다. 느리면 S23에서 더한다.

### [x] S37. 오류 응답 줄이기와 본문 크기 상한 (base 6-1절, account 6-1절)

S14·S15 리뷰에서 넘어온 일이다. FastAPI 기본 422는 빠진 칸마다 보낸 본문 전체를 `input`으로 되돌려 줘서, 로그인 없는 `POST /api/auth/verify`도 100KB 본문에 300KB로 답한다(10/21 TestClient로 잼, `/api/auth/code`는 200KB). 10/26 0시에 가입을 열기 전에 막는다.

- 완료 기준(시험):
  - 422는 FastAPI 기본 모양(`{"detail": [{"type", "loc", "msg", ...}]}`)에서 `input`만 빼고 앞의 10개만 돌려준다. 앱 전체 처리기 하나(`api/main.py`)에서 한다. `profile.validate_patch`가 내는 `RequestValidationError`도 이 처리기를 거친다. 온보딩에서 따로 쓴 `include_input=False`(`routers/me.py`)는 이 처리기로 합친다. 시험: 빠진 칸이 여럿이고 큰 칸이 든 본문(로그인 없는 `/api/auth/verify`, 온보딩, 경력 칸이 빠진 `PATCH`)에도 응답이 본문 크기와 관계없이 작다. 오류가 11개 이상이어도 10개다.
  - 403·422 응답은 `ensure_ascii=True`로 그린다. 시험: `PATCH {"\ud800": 1}`(403 `not_allowed`)과 `{"name": "\ud800"}`(422)이 500이 아니다.
  - JSON 본문이 64KB를 넘으면 처리 전에 413 `too_large`다. `Content-Length`가 없는(chunked) 요청도 읽은 바이트로 센다. 사진(`PUT /api/me/photo`, S36)은 그 작업이 5MB로 따로 연다. 시험: 64KB+1바이트는 413, 정상 `PATCH` 전체는 통과.
  - 명세: base 6-1절과 account 6-1절의 'FastAPI 기본 422 그대로'를 '`input`을 뺀 앞의 10개'로 고치고, 413 `too_large`를 공통 오류에 더한다. 프론트는 422의 `detail`을 토스트 고르기에만 쓰므로(`errors.ts`) 화면은 바뀌지 않는다.
- 파일: `konnect/api/main.py`, `konnect/api/routers/me.py`, `tests/test_api_common.py`, `docs/planning/spec/base.md`, `docs/planning/spec/account.md`
- 보안: 외부 입력
- 먼저 끝나야 할 것: S1
- 정한 것(10/21 개발자 확인): `input` 빼기, 앞의 10개, 64KB. 64KB는 account 본문 가운데 가장 큰 `PATCH` 전체가 2KB 안팎이고 community의 가장 긴 글(리뷰 2,000자·1,000자)도 10KB 안쪽이라 고른 값이다. Vercel·IIS가 따로 두는 요청 크기 상한은 확인하지 않았다.
- 남은 것(S37 리뷰): 64KB를 넘는 `Content-Length` 요청은 본문을 다 받기 전에 413으로 답한다. uvicorn에서는 413이 그대로 오는 것을 봤지만, IIS(교수님 서버, base 3-4절)가 이 413을 그대로 전하는지 502로 바꾸는지는 확인하지 않았다. 10/28 이사 때 본다.

## account 줄

### [x] S5. account 테이블(로그인·가입) (7절)

로그인·가입·내 정보에 쓰는 `users`, `consents`, `sessions`, `login_codes`, `termination_records`, `mail_cleanup`, `ops_queue`를 7절 칸대로 만든다. 경고·해지 알림·이의는 S31, 동문 정보·파기 요청은 S33이 만든다.

- 완료 기준(시험):
  - `users.email`(정리한 주소)이 유일하다. 마지막 로그인 시각·IP 칸이 없다(4-4절).
  - `sessions`는 `token_hash`(기본 키), `user_id`, `max_expires_at`뿐이다(4-4절).
  - `login_codes`는 `email_key`가 기본 키이고 이메일 칸이 없다(4-1절).
  - 개발 DB에서 `alembic upgrade head`·`check`·`downgrade`가 된다.
  - 시각 칸은 DB `now()` 기본값이 아니라 `clock.now()`로 넣는다(가짜 시계, S1).
  - `users.email`에는 정리한 주소 모양 CHECK(`email ~ '^[a-z0-9]+@gmail\.com$'`)를 건다. 이의 기록 표의 이메일 칸도 그 표를 만드는 작업에서 같게(S6 보안 리뷰).
- 파일: `konnect/core/tables/account.py`, `migrations/versions/…`, `tests/test_tables_account.py`
- 개발자 확인: `backend/migrations/`
- 보안: 개인정보를 담는 테이블
- 먼저 끝나야 할 것: S2
- 10/19 개발자 정함: `ops_queue`의 `created_at`(`now()`)·`args`(`'{}'`)만 DB 기본값을 둔다(사람이 SQL 편집기로 넣는다). CHECK는 `users.email`·`role`, `consents.kind`, `ops_queue.action`(5-1절 이름 넷)과, 원래 주소나 번호가 잘못 들어가지 않게 `email_key`·`code_hash`·`email_hash`의 16진 64자(S5 리뷰)만 걸고 값 범위는 S13이 본다. 기본 키·유일 조건 밖의 색인은 두지 않는다(느리면 그때 더한다).
- AI가 정함(뒤 작업이 따른다): 연쇄 삭제가 없어 `delete_user`(S17)가 동의·세션을 먼저 지우지 않으면 `users` 줄이 지워지지 않는다. 해시와 키(`token_hash`, `email_key`, `code_hash`, `email_hash`)는 소문자 16진 64자(`hexdigest()`)다. jsonb 칸은 `None`을 JSON `null`이 아니라 빈 값으로 넣는다(`none_as_null`, S5 리뷰). `termination_records`의 기본 키는 (`email_hash`, `terminated_at`)이고 `expires_at`은 날짜(해지된 날 + 6개월)다(S11·S31). `mail_cleanup`은 `since`가 기본 키이고 줄을 하나만 둘지는 S8 ②가 정한다. `login_codes`의 `sent_at`·`code_expires_at`은 빈 값이 없다(번호를 보낼 때만 줄이 생긴다, S7).
- Supabase 적용: 10/22 끝남(개발 담당). 표 7판을 `alembic upgrade head`로 올렸다(판 `61c14cc54de9`). `konnect_app`의 읽기·쓰기·지우기 권한을 보고, Data API가 꺼진 것과 anon 키로 읽히지 않는 것을 봤다.

### [x] S6. 이메일 정리와 키 (4-1, 3-2, 6-2)

`backend/konnect/account/email.py`. 가입, 이미 가입한 이메일 판정, 인증번호 잠금, 해지 기록이 모두 이 함수로 정리하고 비교한다.

- 완료 기준(시험):
  - 아이디 검사가 3-2절 순서대로 6-2절 오류 넷을 가른다: 붙어 온 '@gmail.com'은 떼고, '@kookmin.ac.kr' `email_kookmin`, 빈 값 `email_empty`, '@'·빈칸 `email_has_at`, 쓸 수 없는 글자 `email_invalid`.
  - `normalize_email`: 소문자로 바꾸고 '+'부터 끝까지 지운 뒤 점을 지운다. 'Konnect.Sample01+abc'와 'konnectsample01'이 같은 주소다(10절). 인증번호는 적은 주소로 보내므로 적은 주소도 함께 돌려준다(DIFF-031).
  - `email_key = HMAC-SHA256(AUTH_SECRET, 정리한 주소)`, `email_hash = HMAC-SHA256(EMAIL_HASH_KEY, 정리한 주소)`. 키 검사는 이 두 함수를 부를 때 하고, 키가 비어 있으면 오류를 낸다. `normalize_email`은 키 없이 돈다. 운영 명령은 `AUTH_SECRET` 없이 돌기 때문이다(4-1절, 5-1절).
  - `.env.example`에 `AUTH_SECRET`, `EMAIL_HASH_KEY`(가짜 값). `EMAIL_HASH_KEY`는 바꾸지 않는다는 설명을 단다(4-1절).
  - (AI가 정함, 10/18 개발자 확인) 검사는 `normalize_email` 안에서 한다(아이디·주소 전체·정리한 주소를 모두 받고, `EmailError.code`로 낸다). 앞뒤 빈칸은 떼고, '@gmail.com'·'@kookmin.ac.kr'은 대소문자를 가리지 않는다. 대문자는 받아 정리할 때 소문자로 바꾸고 적은 주소는 그대로 둔다. 빈칸은 탭·줄바꿈·전각 빈칸도 `email_has_at`이다. 영문은 ASCII만이고(전각·한글·켈빈 기호, 전각 '＠'는 `email_invalid`), 소문자는 검사 뒤에 바꾼다. '+'가 둘 이상이거나 '+' 앞이 비면, 점이 맨 앞·맨 끝이거나 이어지면(RFC 5321), 아이디가 64자를 넘으면 `email_invalid`다. '@googlemail.com' 같은 다른 도메인은 `email_has_at`이다. `email_key`·`email_hash`는 주소를 다시 정리한다. 키는 `secret(name)`(S7·S9도 쓴다)이 부를 때 읽고, 앞뒤 빈칸을 뗀 뒤 32자보다 짧으면 RuntimeError(문장에는 변수 이름만)다. 서버(`COOKIE_SECURE`가 정확히 "0"이 아님)에서 `dev-only-`로 시작하는 예시 키와, `EMAIL_HASH_KEY`와 같은 `AUTH_SECRET`도 RuntimeError로 거절한다(S6 리뷰). 정리 규칙과 키 다루기는 10/26 뒤 바꾸지 않는다(해지 기록과 맞지 않는다). 시험의 `email_hash` 고정 값이 지킨다.
- 파일: `konnect/account/email.py`, `tests/test_account_email.py`, `.env.example`, `docs/repo-structure.md`(`account/` 폴더). 저장소에 `__init__.py`가 없어 만들지 않는다(10/18 개발자 확인)
- 보안: 비밀값, 개인정보
- 먼저 끝나야 할 것: 없음

### [x] S7. 인증번호 규칙 (4-2)

`account/codes.py`: 번호 만들기, 확인, 다시 받기 간격, 잠금, 지난 기록 지우기. 메일은 S8, API는 S11이다.

- 완료 기준(시험, 가짜 시계):
  - 번호는 6자리 무작위 숫자(`secrets`)다. `login_codes`에는 `HMAC-SHA256(AUTH_SECRET, email_key + 번호)`만 있고 번호와 이메일은 없다. 비교는 `hmac.compare_digest`다(10절 'DB에는 해시만').
  - 10분이 지났거나 받은 번호가 없으면 `code_expired`. 다시 받으면 앞 번호는 맞지 않는다(DIFF-213).
  - 맞으면 그 줄을 지운다(10절).
  - 앞 메일에서 60초 안에 다시 받으면 `too_soon`과 `resend_at`(10절).
  - 틀리면 `code_mismatch`와 `wrong_count`(1~4). 다시 받아도 이어서 센다. 5번째로 틀리면 `locked`와 `until`(10분 뒤)이고, 잠긴 동안 받기·확인이 모두 `locked`다. 10분 뒤에는 0부터 센다. 'a.b'와 'ab+x'를 같은 이메일로 센다(10절).
  - 지우기 함수(4-2절 '지우는 때', INT-041, INT-042): 틀린 기록이 없는 줄은 번호의 유효 시간이 지나면 줄째 지운다. 틀린 기록이 있는 줄은 유효 시간이 지나면 `code_hash`만 비운다. 마지막으로 틀린 때부터 30분이 지나면 틀린 횟수와 잠금을 지우고, 아직 유효한 번호가 없으면 줄째 지운다(그사이 다시 받은 번호를 지우지 않게). 인증 요청(S11)과 `GET /api/me`(S10)가 처리 전에 부른다(12절 질문 3). 시험: 틀리지 않고 10분이 지난 줄은 지우기 뒤 없다. 틀린 줄은 30분 뒤 없다.
- 파일: `konnect/account/codes.py`, `tests/test_account_codes.py`
- 보안: 로그인·인증
- 먼저 끝나야 할 것: S5, S6
- S5 리뷰에서 넘어온 것: 요청 둘이 같은 줄을 함께 읽고 더해 쓰면 5번 잠금과 60초 다시 받기를 비켜 간다(Vercel·Supabase에서는 요청이 나란히 돈다). 받기와 확인 모두 줄을 읽기 전에 `SELECT … FOR UPDATE`로 잠근다(받기는 줄이 없을 수 있어 `INSERT … ON CONFLICT (email_key) DO NOTHING`을 먼저 한다). 확인이 잠그지 않고 견주면, 틀린 횟수를 원자적으로 더해도 동시에 보낸 확인들이 잠금 전에 각자 번호를 맞혀 본다(S5 2차 리뷰).
- S8 ②에서 넘김: 번호는 앞자리 0을 채운 6자리 글자로 `send_code`에 넘긴다(예: `f"{secrets.randbelow(10**6):06d}"`). 사본 지우기는 제목 전체가 `[Konnect] 인증번호 [0-9]{6}`인 메일만 지워, '42'처럼 넘기면 사본이 남는다(S8 ② 보안 리뷰).
- DB 세션 시간대는 UTC다(개발 DB `Etc/UTC`). DB에서 읽은 시각으로 날짜를 낼 때는 `astimezone(clock.KST)` 뒤에 내고, SQL `now()`·`CURRENT_DATE`로 시각·날짜를 만들지 않는다. 한국 시간 0~9시에 하루 어긋난다(S1 리뷰).
- AI가 정함(10/19, 뒤 작업이 따른다): `new_code(conn, address)`는 (번호, `expires_at`, `resend_at`)을 돌려주고, `check_code(conn, address, code)`는 맞으면 줄을 지운다. 둘 다 6-2·6-3절 표의 `locked`·`too_soon`·`code_expired`·`code_mismatch`를 `api_error`로 낸다. 시각은 초까지 자른 한국 시간이다(6-1절, 위 S1 메모). 지우기는 `drop_expired_codes(conn)`이고 S10·S11이 `drop_expired_sessions`와 함께 부른다. 다른 요청이 잠근 줄은 건너뛴다(`SKIP LOCKED`, 메일을 보내는 요청 뒤에 줄을 서지 않게, S7 리뷰). 그래서 잠금이 풀렸거나 틀린 지 30분이 지난 줄은 다음 받기·확인 때도 틀린 기록을 비운다. S11은 `new_code` 뒤에 메일을 보낸다(보내지 못해 502면 get_conn이 되돌려 새 번호와 다시 받기 간격이 남지 않는다).
- 남은 것(S7 리뷰 낮음): 나란한 요청을 막는 줄 잠금(`with_for_update`, 먼저 하는 INSERT, 지우기의 `SKIP LOCKED`)은 시험이 지키지 않는다. 시험의 `conn`이 연결 하나라 빼도 통과한다. 연결 둘로 확정된 줄을 두고 `lock_timeout`으로 기다리는지 보는 시험을 더할지 정한다. 받기의 INSERT와 잠금 사이에 다른 요청이 줄을 지우면 500이 난다(드묾, 코드에 `ponytail:`로 적음).

### [x] S8. 인증번호 메일과 사본 지우기 (4-2)

`account/mail.py`. Gmail SMTP·IMAP의 동작(STARTTLS, 특수 용도 표시 `\Sent`·`\Trash`, 휴지통에서 지우기)은 공식 문서로 확인한다(`source-driven-development`).

- 완료 기준(시험, 가짜 SMTP·IMAP):
  - ① 보내기: 팀 Gmail SMTP(`smtplib`, STARTTLS, 587)로 적은 주소에 보낸다. 제목과 본문은 4-2절 문구 그대로다. 보내지 못하면 오류를 내고 S11이 502 `mail_failed`로 바꾼다.
  - ① 개발 PC에서 `SMTP_HOST`가 비면 보내지 않고 서버 창에 번호를 찍는다(4-2절). 판정은 `COOKIE_SECURE`가 정확히 "0"일 때만 개발 PC, 비면 서버(S6과 같다). 서버(Vercel과 교수님 서버)에서 비어 있으면 번호를 찍지 않고 오류를 낸다(AI가 정함: 서버 기록에 번호가 남지 않게).
  - ① 팀 알림 메일 함수: 제목과 본문을 받아 팀 Gmail이 `TEAM_GMAIL`로 한 통 보낸다. 사본 지우기 실패(②), 운영 일 실패(S30), 파기 요청(S33)이 쓴다.
  - ① `.env.example`에 `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM`, `IMAP_HOST`, `TEAM_GMAIL`.
  - ② 사본 지우기: 보낸 직후 IMAP으로 `\Sent`에서 제목이 '[Konnect] 인증번호'로 시작하는 메일을 모두 `\Trash`로 옮기고 휴지통에서 지운다. 폴더는 이름이 아니라 특수 용도 표시로 찾는다. IMAP이 실패해도 보내기는 성공이다(DEC-991).
  - ② `mail_cleanup` 표시: 지우기 전에 적고 성공하면 지운다. 0통을 찾았으면 성공으로 보지 않는다. 표시가 남아 있으면 다음에 오는 API 요청 때 다시 해 본다(10분에 한 번까지). 다시 해 보기는 이용자 요청의 거래와 따로 확정한다(AI가 정함: 요청이 되돌려져도 표시와 시도 시각이 남게). 처음 실패했을 때 팀 Gmail로 "[Konnect] 인증번호 메일 사본 지우기 실패"를 한 번 보낸다. 보낸 지 1일이 지나도 0통이면 표시를 지우고 서버 기록에 남긴다. 요청과 따로 확정하는 일은 요청 거래의 첫 문장 전에 끝낸다(시험의 SAVEPOINT가 겹치지 않게. 운영에서는 연결이 달라 요청 거래의 잠금을 기다리며 멈출 수 있는데, 연결 하나로 도는 시험은 이것을 잡지 못한다. S1).
  - ② 시험(10절): IMAP 지우기가 실패하면 표시가 남고 알림 메일이 한 번 가며, 다음 요청 때 다시 지운다.
- 파일: `konnect/account/mail.py`, `tests/test_account_mail.py`, `.env.example`, ②는 요청마다 부르는 곳(`api/main.py`)과 `tests/test_account_mail_cleanup.py`(DB를 쓰는 시험이라 ①과 나눔)
- ②를 요청마다 부르는 곳은 HTTP 미들웨어로 만들지 않는다. 미들웨어에서 난 DB 오류는 S1의 DB 오류 처리기를 거치지 않고 DETAIL째 기록되고, async 미들웨어에서 동기 세션은 이벤트 루프를 막는다. 앱 전체 의존성(`FastAPI(dependencies=[...])`, `def`)으로 만들거나 DB 오류를 잡아 `log_db_error`로 기록한다(S1 2차 리뷰). S30도 같다.
- 보안: 비밀값(SMTP 비밀번호), 개인정보(이메일)
- 먼저 끝나야 할 것: ① 없음, ② S1, S5
- `.env.example`의 `COOKIE_SECURE`는 빈 값이다(서버로 본다). `setup.ps1`이 서버에서 복사해도 Secure가 꺼지거나 `SMTP_HOST`를 빠뜨렸을 때 인증번호가 서버 기록에 찍히지 않는다. 개발 PC는 `.env`에 0을 직접 적는다(S6·S8 ① 보안 리뷰, 10/19 개발자 정함).
- ① 보낸 뒤(DATA에 250) QUIT이 실패해도 성공이다. 실패하면 QUIT 없이 닫는다(S8 ① 리뷰).
- ② 지우는 기준이 '[Konnect] 인증번호'로 시작이면 실패 알림 제목 "[Konnect] 인증번호 메일 사본 지우기 실패"도 걸린다. 알림이 `\Sent`에 남아 함께 지워지고, 진짜 사본이 0통이어도 알림을 세어 '0통이면 성공 아님'이 무력해진다. 기준을 `^\[Konnect\] 인증번호 \d{6}$`로 정확히 하거나 알림 제목을 바꾼다(S8 ① 리뷰, 명세에도 넘김). 알림은 팀 Gmail이 자기 주소로 보내 `\Sent`와 받은편지함이 같은 메일이라, 휴지통에서 지우면 팀이 알림을 못 본다. IMAP `SEARCH SUBJECT`는 부분 일치만 하므로 정확한 기준은 제목을 FETCH한 뒤 코드에서 거른다(S8 ① 2차 리뷰).
- ② AI가 정함(10/19 개발자 확인): `clean_copies()`(S11이 보낸 직후 부름)와 앱 전체 의존성 `retry_cleanup()`. 표시는 메일 한 통에 한 줄(`since`는 보낸 시각)이고, 지우기에 성공하면 지운 통수만큼 오래된 줄부터 지운다(이번 시도가 못 본 메일의 줄은 남는다. 동시에 '없으면 넣기'를 막을 방법이 없어 한 줄로 두지 않는다). 표시를 고치는 거래는 첫 문장에 같은 `pg_advisory_xact_lock`을 걸어 하나씩 돈다(교착 막기, `lock_timeout` 5초). 요청마다 도는 다시 해 보기는 잠금을 기다리지 않고(`pg_try_advisory_xact_lock`을 UPDATE 조건에 둠) 표시가 없으면 잠그지 않으며 잠겨 있으면 건너뛴다(모든 요청이 한 줄로 서지 않게, 2차 리뷰). 표시를 적지 못해도 지우기는 해 보고, 줄이 없는데 실패하면 알린다. DB 오류는 연결 묶음 대기 초과(`sqlalchemy.exc.TimeoutError`)까지 잡아 종류만 기록한다. 다시 해 보기는 `last_try_at`이 10분 지난 줄을 `UPDATE … RETURNING` 한 문장으로 잡은 요청만 한다. '찾은 통수'는 휴지통에서 지운 수다(옮기기만 했으면 다시 한다). 0통이면 알림 없이 표시만 남기고, 알림은 IMAP 오류일 때 실패가 이어지는 동안 한 번이다(알림을 못 보내면 다음 실패 때 다시). 개발 PC에서 `SMTP_HOST`가 비면 아무것도 하지 않고, `IMAP_HOST`가 비면 실패로 본다. IMAP은 `SMTP_USER`·`SMTP_PASSWORD`를 같이 쓴다(993, 인증서 확인). 휴지통은 `UID EXPUNGE`로 우리 메일만 지운다. 시험은 `conftest.py`가 `SMTP_HOST`·`IMAP_HOST`를 지워 진짜 메일 서버에 붙지 않는다.
- ② 리뷰에서 남긴 것: 이제 모든 API 요청이 `mail_cleanup` 거래를 하나 더 연다(Vercel은 연결도 하나 더). Supabase에 S5를 적용하기 전에 main이 Vercel에 올라가면 요청마다 `DB 오류 mail_cleanup`(테이블 없음)이 기록되지만 응답은 그대로다. 프로세스마다 1분에 한 번만 보게 하는 안은 가짜 시계와 맞지 않아 두지 않았다. 10/23 시험 발송·10/24 QA 때 응답이 느리면 다시 본다.
- ② 공식 문서로 확인한 것: Gmail은 LIST 응답마다 특수 용도 표시를 붙인다(Gmail IMAP 확장), 다른 폴더에서 지운 메일의 기본 동작은 보관이다(Gmail API ImapSettings `expungeBehavior`). 문서에 없어 10/23 시험 발송(DEC-992)에서 볼 것: `MOVE`·`UIDPLUS` 지원, 휴지통에서 지우면 영구 삭제인지, `SEARCH SUBJECT "Konnect"`가 '[Konnect]'에 맞는지. 셋 중 하나라도 어긋나면 실패 알림이 오거나 1일 뒤 '0통' 기록이 남는다.
- S32 학과 고치기의 파기 요청 메일과 S34는 받는 주소가 `TEAM_GMAIL`이 아니다. 받는 주소를 받는 공개 보내기 함수는 그 작업에서 더한다(지금은 `send_code`·`send_team`만).

### [x] S9. 가입 중 쿠키와 로그인 상태 (4-3, 4-4)

가입 중 상태는 DB가 아니라 서명한 쿠키이고, 로그인 연장은 쿠키로만 한다. 로그인 상태 함수를 둘 파일은 9절 목록에 없어 이 작업이 정한다.

- 완료 기준(시험, 가짜 시계):
  - 가입 중 쿠키 `konnect_signup`: `{email, sent_to, role, exp}`를 `AUTH_SECRET`으로 서명한다(표준 라이브러리 `hmac`·`base64`·`json`). HttpOnly, SameSite=Lax, 30분. Secure도 `COOKIE_SECURE`를 따른다(AI가 정함: 4-3절은 적지 않았지만 로그인 쿠키와 같게). 서명이 틀리거나 `exp`가 지났으면 401 `no_signup`. 30분 지난 쿠키와 서명을 바꾼 쿠키는 401이다(10절).
  - 로그인: 무작위 토큰(32바이트)과 만료(지금 + 90일)를 서명해 `konnect_session`에 넣는다. DB `sessions`에는 토큰의 SHA256, 사람 번호, 최대 만료(로그인 + 1년)만 두고 고쳐 쓰지 않는다. HttpOnly, SameSite=Lax, Secure는 `COOKIE_SECURE`. Path는 `APP_URL`의 경로다(Vercel `/`, 교수님 서버 `/konnect`, base 8절).
  - 로그인이 필요한 API의 의존성 하나: 서명, DB 줄, 쿠키 만료, 최대 만료를 모두 본다. 하나라도 어긋나면 401 `not_logged_in`. 통과하면 만료를 '지금 + 90일'(최대 만료를 넘지 않게)로 바꾼 쿠키를 다시 보낸다.
  - 시험(10절): 로그인된 요청이 오면 쿠키 만료가 90일 뒤로 늘고 `sessions` 줄은 그대로다. 90일 동안 요청이 없거나 로그인한 지 1년이 지나면 401. 서명을 바꾼 쿠키는 401.
  - 시험: 앱의 `/api` 경로 가운데 4-4절의 로그인 없는 목록(`/api/health`, `/api/auth/code`, `/api/auth/verify`, `/api/auth/logout`, `/api/signup`, `/api/alumni-files/*`) 밖은 모두 이 의존성을 쓴다. 경로가 늘어도 같은 시험이 지킨다.
  - `.env.example`에 `COOKIE_SECURE`.
- 파일: `konnect/account/signup.py`, 로그인 상태 파일(이 작업이 정함), `tests/test_account_signup.py`, `tests/test_account_session.py`, `.env.example`
- 보안: 로그인·인증, 비밀값
- 먼저 끝나야 할 것: S1, S5
- S6에서 넘김: 쿠키 Secure와 개발 PC 판정은 `COOKIE_SECURE`가 정확히 "0"일 때만 꺼짐, 비면 켜짐(S6·S8과 같게. `COOKIE_SECURE` 줄은 S6이 `.env.example`에 넣었다). 쿠키 서명 입력 앞에 용도 이름(예: `signup:`, `session:`)을 붙인다(S6 보안 리뷰).
- S5 리뷰에서 넘어온 것: 최대 만료가 지난 `sessions` 줄을 지우는 곳이 명세에 없다. 두면 쓰지 않는 기기의 줄이 탈퇴할 때까지 남아 `max_expires_at` − 1년으로 로그인 날짜를 알 수 있다(4-4절, DEC-257, 처리방침 '지울 때가 정해진 정보는 그때 바로 지운다'). S7의 지우기와 같은 때(`/api/auth/*`, `GET /api/me`) `max_expires_at`이 지난 줄을 지운다(AI가 정함, 명세에도 넘긴다).
- AI가 정함(10/19 개발자 확인, 뒤 작업이 따른다): 로그인 상태 파일은 `account/session.py`이고 서명 함수(`write_cookie`·`read_cookie`·`drop_cookie`)도 여기 있어 `signup.py`가 쓴다. 쿠키 값은 `base64url(JSON).hex(HMAC-SHA256(AUTH_SECRET, "쿠키 이름:" + 앞 글자))`이고 `exp`는 Unix 초다(용도 이름은 쿠키 이름). 가입 중 쿠키의 Path도 `APP_URL`의 경로다(4-3절에 없다). 토큰은 `secrets.token_urlsafe(32)`, 1년은 365일이다. 의존성 `LoggedIn`은 사람 번호(int)를 주고, 경로가 `Response`를 직접 돌려주면 다시 보낸 쿠키가 실리지 않는다. 지난 세션 지우기는 `drop_expired_sessions(conn)`이고 S10·S11이 부른다. S11은 처음 이메일이면 `start_signup`, 가입한 이메일이면 `login`을 부르고 받기에서 `drop_cookie(response, SIGNUP)`로 가입 중 쿠키를 지운다. S12의 `PUT`은 `write_cookie(response, SIGNUP, data | {"role": role})`로 `exp`를 그대로 둔다.
- S9 리뷰에서 넘어온 것: `login()`은 경로의 맨 끝에 부른다(뒤에 4xx를 내면 쓰이지 않는 `sessions` 줄이 1년 남는다, S11·S12). 로그인이 필요한 경로가 4xx·422를 내거나 `Response`를 직접 돌려주면 늘린 쿠키가 빠진다(4-4절 문구에는 이 예외가 없어 명세에 넘긴다). 10/28 뒤 옆 하위 도메인이 `konnect_signup`도 심을 수 있다(공격자 계정으로 가입·온보딩하게 됨). base 11절·account 11절은 `konnect_session`만 적어 명세에 넘기고, `__Host-` 접두사를 정할 때 두 쿠키에 함께 적용한다.

### [x] S10. 내 정보 읽기와 학과 목록 (6-5, 6-11, 4-6)

내 정보를 응답 모양으로 만드는 함수 하나를 가입(S12), `PATCH`(S14), 온보딩(S15), 동의(S16)가 같이 쓴다.

- 완료 기준(시험):
  - `GET /api/me`가 6-5절 모양(재학생·졸업생)을 돌려준다. `student`·`alumni`는 신분에 맞는 하나만 객체다. 동의하지 않았거나 빈 칸은 `null`(`langs`는 `{}`, 목록은 `[]`)이고, `career`는 비었거나 동의하지 않았으면 `null`이다. 졸업생의 `notify_deadline`은 `null`.
  - `student.grade` = min(4, 이수 학기 ÷ 2의 몫 + 1). 0·1학기 1학년, 2·3학기 2학년, 4·5학기 3학년, 6학기 이상 4학년(4-6절, 10절).
  - `consents`는 `kind`마다 `consents`의 마지막 줄이다(재학생 `{opt_info}`, 졸업생 `{opt_career, alumni_share}`).
  - `features`는 2026-11-06 0시(한국 시간)부터 `photo`·`delete_reviews` 둘 다 참이다. 날짜는 `since(NOV6)`으로만 가른다(base 5-2절). `today()`·`since(날짜)`·`NOV6`은 이 작업이 `core/clock.py`에 더하고 S17·S36도 쓴다.
  - 처리 전에 지난 인증 기록을 지운다(S7).
  - `account.profile.public_profile(user_ids)`: 다른 사람에게 보이는 값만 준다(`id`, `name`, `role`, `department`, `adm_year`. `photo_url`과 `career_line`은 2026-11-06부터 값을 넣고, `career_line`에는 연차·이전 경력을 넣지 않는다)(8절). community가 쓴다. 시험(10절 '보이는 범위'): 성적·소득분위·장학금·관심 정보가 없다.
  - `GET /api/departments`: 6-11절 모양. 목록은 `core/departments.py` 한 곳이고 처음 값은 시안 목록(시안 konnect_ui.html:1302-1319)이다. programs(S18)·collect도 같은 목록을 쓴다.
- 파일: `konnect/account/profile.py`, `konnect/api/routers/me.py`, `konnect/core/departments.py`, `konnect/core/clock.py`, `tests/test_api_me.py`, `docs/repo-structure.md`(`routers/` 목록, `core/departments.py`)
- 보안: 개인정보(응답에 다른 사람의 값이나 동의하지 않은 칸이 섞이지 않게)
- 먼저 끝나야 할 것: S7, S9
- `core/departments.py`는 이 작업과 S18 가운데 먼저 하는 쪽이 만든다.
- AI가 정함(10/19 개발자 확인, 뒤 작업이 따른다): 응답 함수는 `profile.read_me(conn, user_id)`이고 dict를 준다. 경로는 `routers/me.py`의 응답 모델 `Me`로 내보낸다(base 6-3절 '모든 API는 응답 모델', S10 리뷰). 입력 검사 모델은 '올해부터 3년 뒤' 같은 검사가 있어 응답에 다시 쓰지 않는다. `users` 줄이 없으면 401 `not_logged_in`. 동의하지 않은 칸은 DB에 값이 있어도 비운다(`opt_info` 6칸, `opt_career`면 `career`, `alumni_share`면 연차·이전 경력. 남은 경력이 없으면 `null`). 동의의 마지막 줄은 `id`가 가장 큰 줄이다. 온보딩 전(이수 학기 없음)의 `grade`는 `null`이다. 지난 인증 기록·세션 지우기는 S11의 `auth.drop_expired`를 `GET /api/me`의 경로 의존성으로 걸어 로그인 확인보다 먼저 한다(4-2절 '올 때마다 먼저'. 요청 거래와 따로 확정해 로그아웃 상태의 401에서도 남는다, S10 리뷰). `public_profile(conn, user_ids)`는 `conn`을 받고 `{사람 번호: 값}`을 주며 없는 사람은 빠진다. `career_line`은 시안 `careerSummary`(konnect_ui.html:2147)에서 연차를 뺀 것('기타'는 적은 글, 상태가 없으면 `null`)이다.
- S10에서 넘김: S14·S16은 `users` 줄을 `FOR UPDATE`로 잠근 뒤 `read_me`를 부른다(`read_me`는 잠그지 않고, 잠근 뒤 문장은 확정된 값을 본다). S27은 보낸 이수 학기로 `profile.grade()`를 다시 부른다. `photo_url`은 `read_me`·`public_profile` 둘 다 `None`으로 두었고 S36이 채운다. S12·S14·S15·S16의 경로도 `response_model=Me`를 단다.
- S10 리뷰에서 넘어온 것: 온보딩 전 `grade`의 `null`은 6-5절 표('정수, 재학생이면 늘 있음')와 다르다. 이수 학기가 없어 셀 수 없고 온보딩 전에는 shell이 온보딩으로 보내 programs가 쓰지 않으므로 그대로 두고 명세에 넘긴다.
- S10 리뷰에서 남은 것(낮음): `response_model` 검사가 실패하면(DB 값의 모양이 어긋날 때) `ResponseValidationError` 글에 그 칸의 실제 값이 그대로 들어가 서버 기록에 남는다(`log_db_error`가 DB 오류 DETAIL을 막은 것과 같은 종류). `api/main.py`에 처리기를 두어 위치·종류만 기록하고 500을 낸다. 응답 모델을 다는 모든 경로에 해당한다. 응답 모델의 학사 상태·경력 칸은 `str`이라 gen:api의 `types.ts`에서 값 목록이 `string`이 된다. S13 입력 모델 안의 `Literal`을 이름 붙은 형으로 빼서 같이 쓰면 된다(F42 ① gen:api 전).

### [x] S11. 인증번호 받기·확인 API (6-2, 6-3, 2-2, 4-9)

- 완료 기준(시험, 가짜 메일):
  - `POST /api/auth/code`: S6 검사 → 가입 막기 → S7 → S8로 보내고 6-2절 응답(`sent_to`, `expires_at`, `resend_at`). 가입 중 쿠키를 지운다. 오류는 6-2절 표 그대로다.
  - 가입 막기(2-2절): `SIGNUP_OPEN_AT` 전에는 `SIGNUP_TEST_EMAILS`(정리한 주소로 비교) 밖의 이메일에 403 `signup_closed`와 `open_at`. 받기와 확인 둘 다다. 시험: 명단 밖은 403, 안은 200(10절). `.env.example`은 `SIGNUP_OPEN_AT=2000-01-01T00:00:00+09:00`, `SIGNUP_TEST_EMAILS=`(2-2절).
  - `POST /api/auth/verify`: 맞으면 가입한 이메일은 세션 쿠키와 `{"result": "member", "role", "onboarded"}`, 처음이면 가입 중 쿠키와 `{"result": "new"}`. 오류는 6-3절 표 그대로다.
  - 해지 기록(4-9절): 번호가 맞은 뒤 `termination_records`에 같은 `email_hash`가 있고 6개월이 지나지 않았으면 403 `terminated`와 `until`(해지된 날 + 6개월 − 1일). 6개월 지난 해지 기록은 인증 요청 때 먼저 지운다.
  - `/api/auth/*`는 처리 전에 지난 인증 기록을 지운다(S7).
  - 시험(10절): 인증에 성공해도 `users` 줄이 없다. 가입한 이메일은 `member`, 약관만 마친 계정은 `onboarded: false`. 해지 기록이 있으면 인증 직후 403과 `until`이고 6개월이 지나면 `new`다.
  - 시험(API로): 다시 받기를 섞어 5번 틀린 뒤 받기·확인이 모두 429 `locked`다. 4xx 응답에서도 틀린 횟수가 확정되는지 함께 지킨다(S1).
- 파일: `konnect/api/routers/auth.py`, `tests/test_api_auth.py`, `.env.example`
- 보안: 로그인·인증, 개인정보
- 먼저 끝나야 할 것: S7, S8 ①·②, S9
- S7에서 넘김: verify의 `code`는 Pydantic에서 `^[0-9]{6}$`로 검사한다(6-3절 '숫자 6자리'). `\d`는 '٤' 같은 유니코드 숫자도 받고, 짝 없는 서로게이트 글자가 `check_code`까지 가면 encode에서 500이 난다(S7 보안 리뷰). `drop_expired_codes`가 잠근 줄은 그 요청이 메일을 보내고 확정할 때까지 잡혀 있어, 그 줄 주인의 받기·확인이 길어야 SMTP 시간 초과만큼 기다린다. 지우기를 요청 거래 앞의 짧은 별도 거래로 돌릴지 정한다(S7 2차 리뷰 낮음, 위 'S1 리뷰에서 넘어온 것'의 확정 시점과 같이 정한다).
- S8 ②에서 넘김: `send_code`가 성공하면 `mail.clean_copies()`를 부른다(예외를 내지 않는다). 요청 거래를 확정해 연결을 놓은 뒤 부른다(경로에서 `session.commit()` 뒤 등). 요청 연결을 쥔 채 부르면 교수님 서버의 연결 묶음(5+10)에서 인증번호 받기가 15건 넘게 겹칠 때 두 번째 연결을 서로 기다리고, IMAP 동안(소켓 동작마다 10초까지) `login_codes` 잠금도 쥔다(S8 ② 리뷰). 응답은 IMAP 시간만큼 늦다.
- S6에서 넘김: `SIGNUP_TEST_EMAILS`에 형식이 틀린 항목이 있으면 `normalize_email`이 `EmailError`를 낸다(무시할지 500으로 낼지 정한다). `email_id`의 길이 상한(Pydantic `max_length`)을 둘지 정한다. verify도 같은 검사를 쓰면 6-3절 표에 없는 400 `email_*`가 나가므로 표에 더할지 정한다.
- S1 리뷰에서 넘어온 것:
  - 메일을 보낸 뒤 예외로 5xx가 나면 요청 거래가 되돌려져 `login_codes` 줄이 사라지고, 받은 번호가 맞지 않는다(`mail_cleanup` 표시는 S8 ②가 따로 확정해 남는다). 보내기 전에 확정하거나 보낸 뒤에는 5xx를 내지 않는 쪽을 여기서 정한다.
  - `until`(해지된 날 + 6개월 − 1일)처럼 DB 시각으로 날짜를 낼 때는 S7의 시간대 메모를 따른다.
  - `api_error`와 응답은 시각을 `isoformat()` 그대로 싣는다. DB에서 읽은 시각은 `+00:00`, `clock.now()`는 마이크로초가 붙으므로, 6-1절 모양(`2026-10-26T14:20:00+09:00`)으로 바꿔 넣는다.
  - 404·405·500과 잡지 않은 DB 오류(글자 "Internal Server Error")는 `{"detail": {"code"}}` 모양이 아니다. 화면의 서버 호출 함수가 이 모양을 어떻게 다루는지 맞추고, health 응답과 오류 응답 모델을 OpenAPI에 적을지 정한다.
- 정한 것(10/19 개발자 확인, 위 넘김 줄의 답):
  - 지난 인증번호·세션과 6개월 지난 해지 기록은 `/api/auth/*` 라우터 의존성 `auth.drop_expired()`가 요청 거래 앞의 짧은 별도 거래로 지운다. GET `/api/me`(S10)도 이것을 부르면 된다.
  - `SIGNUP_OPEN_AT`이 비었거나 시간대가 없으면, 또 연 시각 전에 `SIGNUP_TEST_EMAILS`에 Gmail이 아닌 항목이 있으면 RuntimeError(500)다(무시하면 시험 발송 때 그 팀원만 조용히 `signup_closed`가 된다). 연 뒤에는 명단을 읽지 않는다.
  - `email_id` 길이 상한은 두지 않는다(`normalize_email`이 64자를 넘으면 `email_invalid`). verify에서 이메일 형식이 틀리면 400 `code_expired`다(그 주소로 보낸 번호가 없다, 6-3절 표 그대로).
  - 메일을 보낸 뒤에는 확정만 남는다. 확정이 실패하면(DB 끊김) 받은 번호가 맞지 않아 다시 받는다. 보내기 전에 확정하면 메일 실패 때도 60초를 기다리게 된다. `mail_failed`는 서버 기록에 실패 종류를 남긴다.
  - 사본 지우기: 보내기에 성공하면 `mail.mark_copies(conn)`가 표시를 요청 거래에 적어 응답과 함께 확정하고, `mail.clean_marked`가 FastAPI `BackgroundTasks`로 응답 뒤에 지운다(요청 연결 반납 뒤). Vercel에서 응답 뒤 작업이 돌지 못해도 표시가 남아 다음 요청이 다시 지운다(S11 리뷰). 응답 뒤 작업이 끝까지 도는지와 받기 응답 시간은 10/23 시험 발송에서 본다.
  - 404·405·500 모양: 화면 `client.ts`가 JSON이 아닌 본문을 `code` 빈 글자로 받아 상태로 토스트를 띄워 바꿀 것이 없다. OpenAPI 오류 모델은 적지 않는다.
  - 가입 중 쿠키의 `sent_to`는 verify에 적어 보낸 주소다(`login_codes`에 이메일이 없다). 화면은 받기와 같은 아이디를 보낸다.
- 남은 것(S11 리뷰, 10/20 개발자 정함):
  - 발송 수 전체 상한이 없다. 아이디만 바꿔 보내면 이메일마다 거는 60초 제한을 비켜 가 팀 Gmail 하루 한도(500통, 11절)를 몇 분 만에 쓰고, 그날 모든 받기가 `mail_failed`가 되며 팀 알림(`send_team`)도 나가지 않는다. 4-2절이 60초 규칙의 목적으로 적은 '하루 발송 한도를 다 쓰지 못하게'를 지키지 못한다. 10/26 전에는 가입 막기가 가린다. 하루 수를 세려면 칸이나 표를 더해야 하고(`login_codes` 줄은 10~30분 뒤 지워진다), 11/6 시연처럼 몰리는 때를 받으면서 공격만 막는 상한은 없다(차면 우리가 막을 뿐 모두 못 받는 것은 같다). 상한을 둘지, 몇 통인지, 오류 코드와 화면 문구를 명세 질문으로 넘긴다.
  - 10/26 전에는 받기·확인의 403 `signup_closed`와 200으로 시험 명단에 든 주소인지 알 수 있다. 6-2·6-3절 표대로라 받아들인다(확인만 막아도 받기로 알 수 있어 verify 순서는 표대로 둔다, S11 2차 리뷰).
  - `mail.clean_copies`는 운영 코드에서 부르지 않고 S8 ② 시험만 부른다. `mark_copies`·`clean_marked`를 이어 부르는 모양이라 그 시험이 운영 길을 지켜 남긴다.
  - 메일이 나간 뒤 5xx로 끝나면(Gmail이 받은 뒤 답을 기다리다 시간이 지난 `MailError`, 보낸 뒤 확정 실패) 표시가 없다. 다음 발송이 성공하면 보낸편지함의 인증번호 메일을 모두 지우므로, 하루 동안 성공한 발송이 없을 때만 '늦어도 1일'을 넘긴다.

### [x] S12. 가입 중 API (6-4, 4-3)

약관 동의를 마칠 때까지 계정을 만들지 않는다(4-3절, 2-1절).

- 완료 기준(시험):
  - `GET /api/signup`: `sent_to`(적은 주소), `role`(안 골랐으면 `null`), `department`(11/6까지 '경영정보학부'), `expires_at`. 정리한 주소는 주지 않는다.
  - `PUT /api/signup {"role"}`: 쿠키를 다시 서명하지만 `exp`는 처음 값 그대로다. 둘이 아닌 값은 `bad_role`.
  - `POST /api/signup`: 6-4절 오류(`role_missing`, `required_missing`, `bad_consent`, 학과가 없는데 `alumni_share`면 409 `no_department`). 계정을 만들 때 학과 '경영정보학부', 내국인, 마감 알림 켬, 약관 판 '2026-10-26'(4-3절). [선택] 동의를 `consents`에 한 줄씩 쌓고, `alumni_share` 줄에는 그때의 받는 학과 이름을 적는다(4-5절). 동의 기록을 쓰는 함수 하나를 이 작업, S16, S32가 같이 쓴다. 세션 쿠키를 붙이고 가입 중 쿠키를 지운 뒤 201과 `GET /api/me` 모양.
  - 같은 이메일의 계정이 이미 있으면(두 번 누름) 새로 만들지 않고 그 계정으로 로그인시킨다(4-3절).
  - 시험(10절): `POST /api/signup` 뒤에 `users` 줄이 생긴다. 30분 지난 쿠키와 서명을 바꾼 쿠키는 401 `no_signup`.
- 파일: `konnect/api/routers/auth.py`, `konnect/account/signup.py`, `tests/test_api_auth.py`
- 보안: 로그인·인증, 개인정보
- 먼저 끝나야 할 것: S10, S11
- AI가 정함(10/20 개발자 확인, 뒤 작업이 따른다): 경로는 `konnect/api/routers/signup.py`, 시험은 `tests/test_api_signup.py`다(가입 완료 응답이 `me.py`의 `Me`이고 `me.py`가 `auth.py`의 `drop_expired`를 가져다 써서, `auth.py`에 두면 서로 불러온다). 동의 기록 함수는 `profile.record_consent(conn, user_id, kind, agreed, department)`이고 `department`(그 사람의 학과)는 `alumni_share` 줄에만 적는다(S16·S32가 쓴다). 가입 때는 동의한 [선택]만 줄을 쌓는다(동의하지 않은 것은 거두기가 아니고, 줄이 없으면 동의하지 않은 것이다). 학과는 `signup.department()`로 11/6(한국 날짜)까지 '경영정보학부', 11/7부터 `null`이다(PLAN-389 '11/6 시연까지만'). 두 번 누름은 `INSERT … ON CONFLICT (email) DO NOTHING`으로 받아 동시에 와도 500이 나지 않고, 있던 계정이면 동의 줄을 쌓지 않으며 응답은 둘 다 201이다. 모르는 동의 키도 `bad_consent`, `role`이 글자가 아니거나 동의 값이 참거짓이 아니면 422다. 졸업생도 `notify_deadline`은 참이다(4-3절, `read_me`가 졸업생에게 `null`로 준다). `/api/signup`은 지난 기록 지우기를 하지 않는다(4-2절 목록에 없다). 가입 완료는 가입 막기(`auth.check_open`)와 해지 기록(`auth.refuse_terminated`)을 다시 본다(S12 리뷰: 가입 중 쿠키가 30분 맞아서, 10/25 시험 명단을 비운 뒤나 해지 기록이 생긴 뒤에도 계정이 생긴다). 그래서 6-4절 표에 없는 403 `signup_closed`·`terminated`가 나갈 수 있어 명세에 넘긴다.
- 남은 것: 가입을 마친 뒤에도 가입 중 쿠키는 서명으로는 30분까지 맞다(서버에 상태가 없다, 4-3절). 브라우저는 지우지만 그 값을 가진 사람이 다시 보내면 그 계정의 세션이 하나 더 생긴다(두 번 누름과 같은 길).

### [x] S13. 값 검사 (4-5, 4-6, 6-6, 6-7)

`account/profile.py`의 `validate_patch` 하나를 `PATCH /api/me`(S14), 온보딩(S15), programs 판정 물어보기(S27)가 같이 쓴다(DEC-512). DB를 읽지 않고 저장된 내 정보와 보낸 칸을 넘겨받는다.

- 완료 기준(시험, '올해'는 한국 시간):
  - ① 재학생 칸: 4-6절 표와 6-7절 칸 목록의 범위(이름, 학과(학과 목록의 이름 하나), 신분 `is_intl`(참거짓), 학사 상태, `grad_plan`, 이수 학기, 입학년도, 평균 학점, 직전 학기 이수학점, 어학 시험별 범위, TOPIK, 소득분위, 기존 수혜 장학금, 신분별 관심 분야 키, 참여 목적, `notify_deadline`(참거짓)). 범위 밖과 필수를 비운 것은 FastAPI 기본 422 모양이다. 학과 목록에 없는 학과는 422다.
  - ① 동의: `opt_info`에 동의하지 않은 사람이 그 칸에 값을 보내면 403 `consent_required`와 `consent`. 빈 값(`null`, `[]`, `{}`)은 받는다(6-6절).
  - ① 신분에 없는 칸은 403 `not_allowed`와 `field`.
  - ① 학사 상태가 졸업예정이 아니면 `grad_plan`을 비운다. 신분을 바꾸면 새 신분에 없는 관심 분야(`intl`·`kor`)를 지우고 어학·TOPIK 값은 그대로 둔다(4-6절, 3-10절).
  - ② 졸업생 칸: 입학년도 1980~작년, 졸업 연도 입학년도+1~올해, 졸업 달 2·8, 경력 값(4-6절 '경력 값': `industry`·`jobs`는 '재직 중'·'창업 또는 프리랜서'일 때만, 직무 0~2개, '기타'면 `_etc` 1~30자). 졸업생의 `department`는 403 `not_allowed`.
  - ② 동의: 경력은 `opt_career`, `years`·`prev`는 `alumni_share`에도 동의했을 때만 받는다. 아니면 403 `consent_required`(4-5절).
  - 시험(10절): 학점 4.6, 이수 학기 9, 소득분위 11, 졸업생 입학년도 올해는 422. 졸업생 `department` 변경은 403. 신분을 유학생으로 바꾸면 관심 분야의 `intl`이 빠진다. `opt_info` 없이 `gpa`는 403. `alumni_share` 없이 `career.years`는 403. 학과 목록에 없는 학과는 422.
- ② 경력(10/19 개발자 확인, AI가 정함): `career`는 7칸을 모두 보낸다(6-6절 예, 프론트도 그렇다). 일하지 않는데(지금 상태 `null` 포함) 업종·직무·연차가 있거나 '기타'가 아닌데 `_etc`가 있으면 서버가 지우지 않고 422다(4-6절은 '때만'이고 `grad_plan` 같은 정리 규칙이 없다). 지금 상태 없이 이전 경력만 있는 것은 받는다(지금 상태 칩이 '(선택)'). 칸이 모두 빈 이전 경력은 `null`로, 지금 상태도 이전 경력도 없으면 `career`를 `null`로 돌려줘 동의 없이 받는다(6-5절 '비었으면 `null`', 6-6절 '빈 값은 받는다'). 졸업 달 `null`은 422다(처음 2, 고르기에 '선택'이 없다). 이름과 '기타' 칸은 결합 문자로 시작하면 422다(이체자 선택자 하나만 쓰면 빈 칸처럼 보인다. 결합 문자를 통째로 막으면 힌디어·태국어 이름이 막힌다).
- 남은 것: 결합 문자를 여러 개 쌓은 이름·'기타' 칸(`a` 뒤에 U+0336 열아홉 개 등)은 글자가 줄 밖으로 넘친다. 화면이 넘침을 자를지, 이어지는 결합 문자 수에 상한을 둘지 정한다. 분류로는 보이는 글자지만 빈 칸처럼 그려지는 글자(악보의 빈 음표 머리 U+1D159 등)도 `BLANKS`에 없어 받는다(S13 ② 보안 리뷰 낮음 둘).
- 파일: `konnect/account/profile.py`, `tests/test_account_profile.py`
- 보안: 외부 입력
- 먼저 끝나야 할 것: 없음(`core/departments.py`가 없으면 S10 줄대로 이 작업이 만든다)

### [x] S14. 내 정보 바꾸기 (6-7, 3-8 '알림 묶음')

- 완료 기준(시험):
  - `PATCH /api/me`: 보낸 칸만 S13으로 검사해 저장하고 `GET /api/me` 모양을 돌려준다. 선택 칸은 `null`(목록은 `[]`, `langs`는 `{}`)로 비운다. 오류는 6-7절 표 그대로다.
  - 보내지 않은 칸은 그대로다. 마감 알림(`notify_deadline`)을 켜고 끈다. 이수 학기를 바꾸면 응답의 `grade`도 바뀐다.
  - (10/26 추가, 결정 기록 `2026-10-26-patch-me-me-id.md`) `PATCH /api/me {"me_id", …}`: `me_id`가 세션의 사용자와 다르면 아무것도 바꾸지 않고 409 `account_changed`다. 이 확인이 `users` 줄을 잠그기 전이고 403·422 검사보다 먼저다. `me_id`가 빠졌거나 정수가 아니면 422. `me_id`는 `users` 칸이 아니므로 검사 전에 본문에서 뺀다. 시험(account 10절): 다른 계정의 번호면 `users` 줄이 그대로이고 동의 없는 칸을 같이 보내도 409이며, `me_id`가 없거나 `"1024"`·`true`·`null`이면 422이고 저장되지 않는다.
- 파일: `konnect/api/routers/me.py`, `tests/test_api_me.py`
- 보안: 개인정보, 외부 입력
- 먼저 끝나야 할 것: S10, S13
- S13에서 넘김: `validate_patch`는 넘겨받은 `me`만 보고 DB를 읽지 않는다. 동의를 거두는 요청(S16)과 겹쳐 동의 없는 값이 다시 저장되지 않게, `users` 줄을 `SELECT … FOR UPDATE`로 잠근 뒤 `consents`는 그다음 문장에서 따로 읽어(같은 문장의 조인·하위 질의는 기다리기 전 값을 본다) 검사하고 같은 거래에서 저장한다. `validate_patch`는 DB에 쓰기 전에 부른다. 403은 `get_conn`이 확정해 그 앞의 쓰기가 남고, 422(`RequestValidationError`)는 되돌려져 둘이 달라진다(S15도 같다). 본문은 `dict`로 받는다(`body: dict = Body()`). `validate_patch`는 받은 칸을 하나씩 돌므로 본문이 `5`·`null`이면 500, `"abc"`면 글자마다 403 `not_allowed`가 된다(S15·S27도 같다).
- S14 리뷰에서 고친 것: 목록·`langs`에 길이 상한이 없어 잘못된 항목마다 422 오류가 생겼다(`["x"]` 10만 개에 응답 20MB·4.6초, 그동안 `users` 잠금과 DB 연결을 쥔다). 목록은 고를 수 있는 값 수, `langs`는 5개를 항목 검사 전에 보고, `grad_plan`·`career`·`prev` 안의 모르는 키는 오류 하나로 멈춘다(`profile._unique`·`_at_most`·`_Strict._known_keys`).
- S14 리뷰에서 넘어온 것:
  - 짝 없는 서로게이트 글자(`{"\ud800": 1}`, `{"name": "\ud800"}`)를 보내면 403 `field`·422 `input`에 그 글자가 그대로 실려 응답을 만들다 500이 된다(값은 바뀌지 않는다). 모든 경로에 같아 base에 넘긴다: 403·422 처리기를 `ensure_ascii=True`로 그리고, 422는 앞의 몇 개만 돌려주고, 사진(5MB) 말고는 JSON 본문 크기 상한을 둔다. 422 `input`이 보낸 목록·dict를 그대로 되돌려줘(4.5MB 목록이면 응답을 그리는 데 약 3초) 오류 수 제한만으로는 막히지 않는다. → S37
  - 온보딩 전에도 `PATCH`로 이름·학과·이수 학기가 저장된다(6-7절이 막지 않는다). 그 이름이 `public_profile`로 보일 수 있어 막을지 명세에 넘긴다.
  - 본문을 `dict`로 받아 OpenAPI의 요청 모양이 빈 object다. gen:api의 `types.ts`에 `PATCH` 본문 형이 없다(F42 ① gen:api 때 정한다).
  - 칸 이름은 `COLUMNS`에 없으면 그대로 `users` 칸이 된다. S15가 같은 대응(`grad_year`→`alum_grad_year`, `grad_plan` 나누기)을 쓰면 함수 하나로 빼서 같이 쓴다. 입력 모델에 DB에 없는 칸을 더하면(S27) `PATCH`가 500이 된다.

### [x] S15. 온보딩 (6-6, 3-5, 3-6)

- 완료 기준(시험):
  - `POST /api/me/onboarding` 재학생: 필수(`name`, `academic_status`, `semester_now` 1~8, `adm_year`, 졸업예정이면 `grad_plan`). `semesters_done` = `semester_now` − 1(PLAN-528).
  - 졸업생: 필수(`name`, `adm_year`, `grad_year`), 졸업 달은 묻지 않고 2로 둔다(3-6절). `career`는 S13의 동의 규칙대로다.
  - S13으로 검사하고 온보딩 마친 시각을 적은 뒤 `GET /api/me` 모양. 이미 마쳤으면 409 `already_onboarded`.
  - `referrer_id`: 가입한 졸업생이 아니면 400 `bad_referrer`. 저장은 community의 함수다(8절). 그 함수가 생기기 전에는 `null`이 아닌 값을 400 `bad_referrer`로 거절한다(AI가 정함: 받은 값을 조용히 버리지 않으려고. front F34도 그때까지 `null`을 보낸다).
  - 시험: 재학생·졸업생 온보딩 뒤 `onboarded: true`, 두 번째는 409.
  - (10/26 추가, 결정 기록 `2026-10-26-onboarding-me-id.md`) `POST /api/me/onboarding {"me_id", …}`: `me_id`가 세션의 사용자와 다르면 아무것도 저장하지 않고 409 `account_changed`다. 이 확인이 `users` 줄을 잠그기 전이고 `already_onboarded`·403·422 검사보다 먼저다. `me_id`가 빠졌거나 정수가 아니면 422. `me_id`는 `users` 칸이 아니므로 검사 전에 본문에서 뺀다. 시험(account 10절): 다른 계정의 번호면 온보딩 전 계정도 마친 계정도 `users` 줄이 그대로이고 동의 없는 칸을 같이 보내도 409이며, `me_id`가 없거나 `"1024"`·`true`·`null`이면 422이고 저장되지 않는다.
- 파일: `konnect/api/routers/me.py`, `tests/test_api_me.py`
- 보안: 개인정보, 외부 입력
- 먼저 끝나야 할 것: S10, S13
- S13에서 넘김: `validate_patch`는 6-7절 칸 이름만 받고 신분에 없는 칸은 403 `not_allowed`다. `semester_now`는 1~8 정수인지(`true`·`"3"`·9는 422) 먼저 본 뒤 1을 빼 `semesters_done`으로, `referrer_id`는 빼고 넘긴다. `validate_patch`는 보낸 칸만 보므로 필수 칸이 빠졌는지는 이 작업이 본다.
- (front F33 ② 보안 리뷰) `restart`(S17)와 함께 올 수 있다. 저장할 때 S17의 잠금 규칙(같은 `users` 줄을 잠그거나 `UPDATE … WHERE onboarded = false`, 줄이 지워졌으면 401)을 따른다.
- 정한 것(10/20 개발자 확인): 온보딩은 필수 칸 말고는 PATCH와 같은 칸을 받는다. 6-6절에 없는 `department`·`is_intl`·`topik`·`notify_deadline`도 받고, 같이 보낸 `semesters_done`은 `semester_now`로 덮어쓴다. 졸업생의 `grad_term`은 보내지 않았을 때만 2다.
- S15 리뷰에서 넘어온 것: community의 `save_referral`은 `validate_patch` 뒤, `users`를 쓰기 전에 부른다(4xx도 확정돼 그 앞의 쓰기가 남는다). 그때 `referrer_id`가 정수(`true` 빼고)도 `null`도 아니면 422로 바꾼다(지금은 `null`이 아니면 모두 400). 400과 200의 차이로 그 번호가 가입한 졸업생인지 드러나고 온보딩 전에는 몇 번이든 보낼 수 있으므로, 추천인 찾기의 하루 10번(PLAN-544)과 함께 정한다. → S52가 한다.

### [x] S16. [선택] 동의하기·거두기 (6-8, 4-5)

- 완료 기준(시험):
  - `PUT /api/me/consents/{kind} {"me_id", "agreed"}`: `me_id`가 세션의 사용자와 다르면 409 `account_changed`(아무것도 바꾸지 않고, `kind` 확인보다 먼저, 결정 기록 `2026-10-25-consent-me-id.md`), 신분에 없는 `kind`는 404 `bad_kind`, 학과가 없는 졸업생의 `alumni_share` 동의는 409 `no_department`. S12의 동의 기록 함수로 `consents`에 한 줄씩 쌓고, 동문 정보 줄에는 그때의 받는 학과 이름을 적는다. 응답은 `GET /api/me` 모양.
  - 거두면 그 값을 바로 지운다: `opt_info`는 평균 학점·직전 학기 이수학점·어학·TOPIK·소득분위·기존 수혜 장학금, `opt_career`는 경력 전부, `alumni_share`는 연차·이전 경력(4-5절).
  - `alumni_share`는 답이 어느 쪽이든 `alumni_share_reask`를 끈다.
  - 시험(10절): `opt_info`를 거두면 6칸이 지워진다. `alumni_share`를 거두면 연차·이전 경력이 지워진다.
  - 동문 정보를 이미 준 학과가 있을 때 파기 요청 목록에 올리는 것은 S33이 더한다. 동문 정보는 이사 뒤에만 주므로 그 전에는 생기지 않는다(DIFF-203).
- 파일: `konnect/api/routers/me.py`, `tests/test_api_me.py`
- 보안: 개인정보
- 먼저 끝나야 할 것: S10, S12(동의 기록 함수)
- S13에서 넘김: 거둘 때 `users` 줄을 `SELECT … FOR UPDATE`로 잠그고 지운다. 같이 온 `PATCH /api/me`(S14)가 지운 값을 다시 쓰지 않게 하려는 것이다. `alumni_share`를 거둬 연차·이전 경력을 지운 뒤 지금 상태가 `null`이면 경력이 비므로 `career`를 `null`로 둔다(6-5절, `validate_patch`와 같다).

### [x] S17. 로그아웃, 탈퇴, 처음부터 (6-9, 4-8)

계정을 지우는 함수 `account/delete.py`의 `delete_user(conn, user_id, reason, delete_reviews)` 하나를 탈퇴, 처음부터, 운영 일(S30, S32)이 같이 쓴다(4-8절).

- 완료 기준(시험):
  - `delete_user`: 한 거래 안에서 다른 모듈의 `forget_user`를 `users` 줄을 지우기 전에 부르고(community는 숨긴 메시지 보관에 이메일을 쓴다), `consents`·세션·`users` 줄을 지운다(4-8절 3·4단계). 부를 `forget_user` 목록은 한 곳에 두고 각 모듈 작업이 자기 함수를 더한다(programs는 S22). 인자는 모듈마다 다르다(account 8절: programs `(conn, user_id)`, community `(conn, user_id, delete_reviews, hold_id)`). 해지 판정(1단계)은 S31, 파기 요청 목록(2단계)은 S33, 사진 파일은 S36이 더한다.
  - `POST /api/auth/logout`: 세션이 없어도 204. 세션 줄과 로그인 쿠키 `konnect_session`만 지우고 가입 중 쿠키 `konnect_signup`은 둔다(6-9절: 가입 중에 `/join`을 새로고침하면 notify가 로그아웃을 부를 수 있다). 시험: 가입 중 쿠키를 가진 채 로그아웃해도 `GET /api/signup`이 200이다. `push_endpoint`는 받기만 하고, 구독 지우기는 notify 작업(S55)이 붙인다.
  - `POST /api/me/withdraw {"me_id", "delete_reviews"}` → 204, 쿠키를 지운다. 2026-11-06 전에 `true`면 403 `not_yet`.
  - `POST /api/me/restart {"me_id"}` → 온보딩 전에만 `delete_user(reason='처음부터', delete_reviews=False)`로 지우고 세션 쿠키를 지운 뒤 204. 마쳤으면 409 `already_onboarded`이고 지우지 않는다.
  - (10/26 추가, 결정 기록 `2026-10-25-consent-me-id.md` '영향') 두 요청 모두 `me_id`가 세션의 사용자와 다르면 아무것도 지우지 않고 409 `account_changed`다. 이 확인이 `not_yet`·`already_onboarded`보다 먼저고 `users` 줄을 잠그기 전이다. `me_id`가 빠졌거나 정수가 아니면 422. 로그아웃은 `me_id`를 받지 않는다.
  - (front F33 ② 보안 리뷰) 다른 창에서 온보딩을 마치는 것처럼 `restart`와 `POST /api/me/onboarding`(S15)이 함께 올 수 있다. 마친 계정을 지우지 않게 `restart`는 한 거래 안에서 `users` 줄을 잠근 뒤(`SELECT … FOR UPDATE`) `onboarded`를 보고, 온보딩 저장도 같은 줄을 잠그거나 `UPDATE … WHERE onboarded = false`로 한다. 저장할 줄이 이미 지워졌으면 온보딩 저장은 200이 아니라 401이다. 시험: 두 요청을 겹쳐 보내도 온보딩을 마친 계정이 지워지지 않고, 지운 계정이 온보딩되지 않는다.
  - 시험(10절): 온보딩 전 계정에 `restart`를 보내면 `users` 줄과 세션이 지워지고 같은 이메일로 처음부터 다시 가입된다. 온보딩을 마친 계정이면 409이고 지워지지 않는다. 탈퇴하면 `users`·`consents`·세션이 지워지고 각 모듈의 `forget_user`가 불린다(가짜 모듈로 시험). 탈퇴한 이메일은 바로 다시 가입된다(4-8절). `me_id`가 다른 계정의 번호면 두 요청 모두 409 `account_changed`이고 `users`·`consents`·세션이 그대로이며 `forget_user`가 불리지 않는다.
- 파일: `konnect/account/delete.py`, `konnect/api/routers/auth.py`, `konnect/api/routers/me.py`, `tests/test_account_delete.py`
- 보안: 로그인·인증, 개인정보 지우기
- 먼저 끝나야 할 것: S10, S12
- S22에서 넘김: `programs.query.forget_user`는 S22에서 생겼다. S17이 `forget_user` 목록에 넣고, 담기·조회·체크 줄이 있는 계정이 진짜 programs 모듈로 탈퇴되는지 시험한다. 가짜 모듈 시험만으로는 빠뜨려도 잡히지 않는데, 빠지면 외래 키 때문에 상세를 한 번이라도 연 사람의 탈퇴가 모두 500이다. `delete_user`는 첫 문장에서 `users` 줄을 `SELECT … FOR UPDATE`로 잠근다. 잠그지 않으면 `forget_user`와 `users` 삭제 사이에 같은 사람의 다른 요청(상세 열기·담기)이 줄을 넣어 탈퇴가 외래 키 오류로 되돌려지고, 운영 일(ops_queue)은 `error`가 남아 다시 처리되지 않는다(S22 리뷰).
- S9 리뷰에서 넘어온 것: `withdraw`·`restart`는 `LoggedIn`(늘린 `konnect_session`)과 `drop_cookie`(지우기)가 한 응답에 Set-Cookie를 두 줄 낸다. 브라우저는 순서대로 처리해 지워지지만 RFC 6265 4.1.1은 권하지 않는다. 한 줄만 나가게 할지 정한다.
  - AI가 정함: 한 줄만 낸다. 세 경로 모두 `session.logged_out()`이 새로 만든 204 응답을 돌려줘 늘린 쿠키는 실리지 않고 지우는 줄만 나간다(시험이 본다).
- S17 리뷰에서 넘어온 것: 로그아웃은 로그인 없이 부를 수 있고 `push_endpoint`에 길이 상한이 없다. notify가 구독 지우기를 붙일 때 세션이 있으면 그 사람의 줄로 좁히고 길이 상한을 정한다. 지금은 값을 받기만 한다. → S55가 한다(좁히기는 notify 8-2절과 달라 개발자와 정한다).

### 시험 발송 (10/23, 개발 담당)

account 2절 10/23. S1~S17과 S3가 Vercel에 올라간 뒤 한다.

- Vercel 환경변수의 `SIGNUP_OPEN_AT`은 `2026-10-26T00:00:00+09:00`, `SIGNUP_TEST_EMAILS`는 팀원 Gmail이다(2-2절). 시험 명단은 저장소에 넣지 않는다.
- 시험 명단의 팀원 Gmail로 인증번호를 받는다. 팀 Gmail 보낸편지함·전체보관함·휴지통에 인증번호 메일 사본이 남지 않는지 본다(DEC-992). 남으면 S8 ②를 고친다.
- 결과는 S17까지의 마지막 PR이나 따로 남긴 메모에 적는다.

## programs 줄

### [x] S18. 조건 하나의 상태 (4-3 '조건 하나의 상태'·'조건 종류')

`backend/konnect/programs/judge.py`. DB를 읽지 않는 함수다. 공지의 조건(`{"type", "text", "value"}`)과 국적, 내 정보(account 6-5절 칸)를 받아 `pass`·`fail`·`missing`·`unknown`을 정한다.

- 완료 기준(시험, 10절):
  - 4-3절 표의 종류마다 충족·미충족이 나온다. 내 정보를 쓰는 종류는 그 칸이 비었을 때 `missing`, `value`가 "모름"이거나 표의 모양이 아니면 `unknown`. `gpa`(`scope: last`)·`history`·`unresolved`·`course`는 늘 `unknown`, `none`은 늘 `pass`.
  - 자동 유학생 여부: 유학생만 공지는 내국인에게, 내국인만 공지는 유학생에게 `fail`. 국적 "모름"은 `unknown`.
  - 유학생에게 `gpa`(`min` 3.0 이상)와 `lang`은 `unknown`이고 학점 2.5 이상은 평균 학점으로 판정한다. 내국인의 `topik`은 `unknown`.
  - 어학: `{"TOEIC": "850"}`이 기준 700을 충족, `{"IELTS": "6.5"}`가 6.5를 충족하고 7.0을 미충족, OPIc IM1이 IM2를 미충족. 읽지 못하는 점수 글자는 가지지 않은 것으로 본다. 요구 시험 가운데 가진 것이 하나도 없으면 `unknown`, 어학 성적이 `{}`면 `missing`.
  - TOPIK `0`과 `null`은 모두 `missing`(12절 질문 1). 소득분위 `null`은 `missing`.
  - 졸업예정은 `allowed`에 재학만 있어도 충족, 휴학은 미충족이다.
  - `major`의 `majors`에 학과 목록(`core/departments.py`) 밖 이름이 하나라도 있으면 `unknown`.
  - 학년은 account의 `student.grade`를 쓰고 따로 계산하지 않는다.
- 파일: `konnect/programs/judge.py`, `tests/test_programs_judge.py`, `docs/repo-structure.md`(`programs/` 폴더)
- 먼저 끝나야 할 것: 없음(`core/departments.py`가 없으면 S10 줄대로 이 작업이 만든다)

### [x] S19. 판정 넷과 덧붙는 조건 (4-3)

- 완료 기준(시험, 10절):
  - 미충족이 하나라도 있으면 `no`, 아니고 정보 없음이 있으면 `need_info`, 아니고 확인 필요가 있으면 `check`, 모두 충족이면 `ok`(PLAN-302).
  - 빈 조건 목록: `conds`가 `[]`이거나 `facts`가 없으면 확인 필요 조건 '지원 자격 확인 필요'를 더해 `check`다(DIFF-253). `[none]`이고 국적 `"any"`면 `ok`.
  - `facts`가 없으면(`notice_facts` 줄 없음) 자동 유학생 여부 조건을 두지 않는다. '원문 확인 필요'는 그대로 더한다(2026-10-19 사용자 정함).
  - 원문 확인 필요(`needs_original`): 정보 위치(`notices.info_location`)가 '이미지만'·'첨부만'이고 `status`가 '받음'이면서 `has_text`가 참인 파일이 하나도 없으면 참이고, 확인 필요 조건 '원문 확인 필요'를 더한다(`unresolved`가 있어도 더한다). 받은 파일에 `has_text`가 참이면 거짓. 정보 위치가 '링크만'·'원문 확인 필요'면 거짓이고, 조건이 없으면 '지원 자격 확인 필요'가 붙는다.
  - 동의 규칙(DIFF-259): `consents.opt_info`가 거짓이면 그 칸들을 값과 관계없이 빈 값으로 본다. 그 칸을 실제로 쓰는 조건(`gpa`의 `scope: cumulative`, `credits`, `lang`, `topik`, `income`)이 하나라도 있으면 다른 조건이 미충족이어도 `need_info`이고 이유 줄이 없다. `history`나 `gpa`(`scope: last`)만 있는 프로그램은 이 규칙에 들지 않아 동의와 관계없이 `check`다. 동의했지만 칸이 빈 사람은 다른 조건이 미충족이면 `no`다.
  - 유학생의 `lang`·학점 3.0 이상 조건과 내국인의 `topik` 조건은 내 칸을 쓰지 않고 늘 확인 필요이므로, 동의 규칙의 '그 칸을 실제로 쓰는 조건'에 넣지 않는다(AI가 정함: 4-3절의 판정 순서와 4-7절 건수의 기준이 같게).
- 파일: `konnect/programs/judge.py`, `tests/test_programs_judge.py`
- 먼저 끝나야 할 것: S18

### [x] S20. 칩 글·이유·질문 문장 (4-3 '칩 설명과 질문 문장')

화면은 받은 글을 그대로 그리므로 문구는 4-3절 그대로다.

- 완료 기준(시험):
  - 조건마다 `label`·`state`·`tone`·`tip`(4-3절 표의 칩 글자와 '설명'의 예). 칩 순서는 자동 유학생 여부가 맨 앞이고 그다음 collect가 준 순서다. 자동 유학생 여부는 미충족이면 '외국인 유학생 대상'·'내국인 재학생 대상', 유학생이 유학생만 공지를 충족하면 '유학생 지원 가능', 국적 "모름"은 '유학생 지원 여부 확인 필요'이고, 그 밖의 충족은 칩을 두지 않는다.
  - `reason`은 `no`일 때 첫 미충족 조건의 설명이고 아니면 `null`이다.
  - `asks`: 정보 없음인 칸마다 4-3절 표의 질문 문장 하나(같은 칸은 한 번). `langs`는 요구 시험 앞 둘을 '이나 '로 잇는다.
  - 학기가 위 한도를 넘으면 설명이 '{내 값} · {원문 문구} 대상'이다(DIFF-294).
- 파일: `konnect/programs/judge.py`, `tests/test_programs_judge.py`
- 먼저 끝나야 할 것: S19
- 부족 값(예: '0.20 부족')을 셀 때도 학점을 `float`로 바꿔 계산한다(DB 학점은 Decimal, S18 리뷰).
- 함수는 `explain(verdict, rows, me)`이고 S19 `judge()`의 값을 받아 `reason`·`conds`·`asks`를 준다. S24·S25·S27이 응답에 넣는다(S24는 `reason`만).
- 2026-10-19 사용자 정함(시안과-다른-것 74번): 어학 미충족 설명은 4-3절 미충족 모양대로 가진 요구 시험 가운데 첫 것으로 적는다(예 '내 TOEIC 650 · TOEIC 700 이상 필요'. 시안은 요구 시험 목록). 원문 문구(`text`)가 빈 조건(가리기 `text_ok`에 걸렸거나 AI가 빼먹은 것)의 칩 글자는 종류 이름('학년', '이수 학기' 등)이고 '{원문 문구} 대상' 자리는 '대상이 아니에요'다. 확인 필요 칩은 '지원 자격 확인 필요'다.
- AI가 정함(2026-10-19): 이수 학기·학년·학적은 재학생 필수 칸이라 질문 문장 표에 없어 `asks`에 넣지 않는다.

### [x] S21. 대신 지원과 입력하면 판정되는 건수 (4-6, 4-7)

DB를 읽지 않는 함수다. 4-2절로 거른 프로그램 목록과 판정을 넘겨받는다.

- 완료 기준(시험, 10절):
  - 대신 지원: 이 프로그램이 `no`일 때만 고른다. 같은 카테고리의 `ok` 가운데 마감이 가장 빠른 것, 없으면 조건이 `status`나 `none` 하나뿐인(자동 유학생 여부는 빼고 센다) `ok` 가운데 마감이 가장 빠른 것, 둘 다 없으면 `null`. 마감이 지난 것과 `course` 하나뿐인 것은 고르지 않는다. 마감을 모르는 것은 가장 늦은 것으로 본다(DIFF-261).
  - 건수 `by_field`: `department`, `adm_year`, `gpa`, `credits`, `langs`, `topik`, `income` 일곱 칸이 0이어도 늘 있다. 미충족 조건이 없으면서 그 칸을 쓰는 조건이 정보 없음인 프로그램만 센다. 미충족은 동의 규칙(S19)을 쓰기 전 상태로 본다. 유학생의 학점 3.0 이상·어학과 내국인의 `topik`은 그 칸을 쓰지 않는 것으로 본다.
  - `unknown_total`: 다섯 칸(`gpa`, `credits`, `langs`, `topik`, `income`) 가운데 하나라도 정보 없음인 조건이 있는 프로그램 수. 다섯 칸의 `by_field` 가운데 가장 큰 값 이상이다.
  - 다른 조건으로 이미 지원 불가인 프로그램과 유학생의 학점 3.0 이상은 세지 않는다(DIFF-293).
- 파일: `konnect/programs/judge.py`, `tests/test_programs_judge.py`
- 먼저 끝나야 할 것: S19
- 함수는 `alt(program, verdict, judged)`와 `gain(judged)`이고 `judged`는 4-2절로 보이는 [(프로그램, 판정, 줄)]이다. 프로그램은 6-2절 줄처럼 `id`·`category`·`apply_end`·`closed`를 가진다. 두 함수가 `closed`인 줄(6-2절 목록에 섞인 담은 것)을 빼고, `alt`는 이 프로그램도 뺀다(S27은 이 프로그램만 보낸 값으로 판정한다). 마감이 같으면 `id` 순이다(S21 리뷰).
- AI가 정함(2026-10-19): 카테고리를 못 정한 프로그램(`null`)끼리는 같은 카테고리로 보지 않는다. 시각이 없는 마감은 그날 끝으로 보아 같은 날 시각이 있는 마감보다 늦다.

### [x] S22. programs 테이블과 지우기 (7절, 4-9)

`saved_programs`, `program_views`, `task_checks`를 7절 칸대로 만든다. `program_id`는 `notices.id`, `user_id`는 `users.id`를 가리킨다.

- 완료 기준(시험):
  - `programs/query.py`의 `forget_user(conn, user_id)`는 그 사람의 세 테이블 줄을 지우고, `forget_student_plans(conn, user_id)`는 담기·체크만 지우고 조회는 둔다(4-9절).
  - `delete_user`(S17)가 `programs.forget_user`를 부른다. S17과 이 작업 가운데 나중에 하는 쪽이 잇고 탈퇴 시험에 더한다. → S22가 먼저 끝나 S17이 잇는다(S17의 'S22에서 넘김').
  - 시험(10절): `forget_user` 뒤 그 사람의 세 테이블 줄이 없고 조회 수가 준다. `forget_student_plans` 뒤 담기·체크는 없고 조회는 남는다.
  - 개발 DB에서 `alembic upgrade head`·`check`·`downgrade`가 된다.
- 파일: `konnect/core/tables/programs.py`, `migrations/versions/…`, `konnect/programs/query.py`, `tests/test_programs_query.py`
- 개발자 확인: `backend/migrations/`
- 보안: 개인정보 지우기
- 먼저 끝나야 할 것: S4, S5
- Supabase 적용: 10/22 끝남(개발 담당). 표 7판을 `alembic upgrade head`로 올렸다(판 `61c14cc54de9`). `konnect_app`의 읽기·쓰기·지우기 권한을 보고, Data API가 꺼진 것과 anon 키로 읽히지 않는 것을 봤다.

### [x] S23. 보이는 프로그램 읽기 (4-1, 4-2, 5절)

`programs/query.py`. 공지 테이블(S4)에서 프로그램을 읽고 거른다. 목록·상세·plans·pick이 같이 쓴다.

- 완료 기준(시험, 시험 안에서 만든 가짜 공지):
  - 프로그램은 대표 공지(`id = rep_id`)이고 카테고리가 "화면에서 뺌"이 아닌 것이다. 카테고리를 못 정한 공지는 `null`로 있다. 한국어 이름은 `CATEGORY_KEYS`로 키로 바꾸고('장학' → `sch`), 표에 없는 이름은 빈 값처럼 다룬다(5절, 10절).
  - 마감 지남(DIFF-290): 시각이 있으면 그 시각이 지금(한국 시간)보다 앞, 없으면 마감일이 오늘보다 앞이다. 시험: 마감이 어제인 것과 오늘 마감 시각이 지난 것은 없고, 시각이 없는 오늘 마감은 있다.
  - 마감 모름(DIFF-260): 고정공지면 고정이 풀릴 때까지, 아니면 게시일(없으면 `fetched_at`)부터 60일 안에만 있다.
  - 한국어·문화는 유학생 재학생에게만 있다(PLAN-407, DIFF-291).
  - 대표가 아닌 공지의 식별자로 물으면 그 공지의 `rep_id`로 대표를 찾는다. 사용자 기록이 가리키는 공지도 같다. 같은 사람의 기록이 한 대표로 겹치면 하나로 센다(4-1절).
  - `apply_end`는 저장된 글자(`"2026-10-30"`, `"2026-10-30T18:00"`) 그대로, `apply_start`는 앞의 날짜만 보낸다(6-1절, collect 8-2절).
  - `notice_facts` 줄이 없는 공지(AI 추출 실패·아직 없음, 명단 글)도 프로그램이다. 모집 시작·마감과 `facts`의 칸은 빈 값이고 조건 목록은 빈 것으로 본다(5절). 시험: 그런 공지가 마감 모름으로 목록에 있다.
  - 조회 수·담은 인원은 `program_views`·`saved_programs`를 그때그때 센다(7절).
- 파일: `konnect/programs/query.py`, `tests/test_programs_query.py`
- 먼저 끝나야 할 것: S4, S22
- '오늘'로 거르는 마감·게시일 60일은 S7의 시간대 메모를 따른다(S1 2차 리뷰).
- S22에서 넘김: `program_views`·`saved_programs`에는 `program_id` 색인이 없다(기본 키 맨 앞이 `user_id`). 조회 수·담은 인원 세기가 느리면 여기서 더한다(S4의 `rep_id`와 같다).
- AI가 정함(뒤 작업이 따른다): 함수는 `read(conn, intl, ids=None, open_only=False)`이다. `intl`은 유학생 재학생이면 참이고, `ids`를 주면 그 공지들의 지금 대표만 준다. 마감이 지난 것도 빼지 않고 `closed`를 달아 준다(상세·plans·pick이 지난 것을 본다). `open_only`면 지난 것을 SQL에서 먼저 거르고 뺀다(1년치 공지의 `facts`를 다 읽지 않게, S23 리뷰). 조회 수·담은 인원은 `rep_id`로 묶어 한 번 센 표를 붙인다(줄마다 세면 공지 수의 제곱으로 는다, S23 리뷰). 줄에는 6-2절의 공지 칸(`saved`·`notify`·`verdict`·`reason` 빼고)과 `url`, `series_key`, `info_location`, `facts`(줄이 없으면 `None`), `is_pinned`, `fetched_at`이 있다. 마감 모름의 60일은 게시일 + 60일을 시각 없는 마감일처럼 본다(10/1 게시면 11/30까지). 색인은 더하지 않았다.

### [x] S24. 홈 목록 API (6-2)

- 완료 기준(시험):
  - `GET /api/programs`(재학생): `profile_ready`(학과·이수 학기·입학년도가 모두 있으면 참)와 `items`(마감이 지나지 않은 보이는 프로그램 전부와 내가 담은 것 전부). 줄마다 S19 판정과 S20 `reason`. 6-2절 칸이 모두 있다.
  - `closed`가 참인 줄은 `saved`가 참이다. 담지 않은 줄의 `notify`는 `null`.
  - 이수 학기 0(1학기 차)도 값이 있는 것으로 보아 `profile_ready`가 참이다.
  - 졸업생은 403 `students_only`(6-1절).
- 파일: `konnect/api/routers/programs.py`(`/api/me/plans`도 여기), `tests/test_api_programs.py`, `docs/repo-structure.md`(`routers/`의 `notices.py`를 `programs.py`로, 9절)
- 먼저 끝나야 할 것: S10, S20, S23
- S23에서 넘김: 목록은 `read(…, open_only=True)`와 내가 담은 것의 `read(…, ids=…)`를 합치고, 마감 전에 담은 것은 두 쪽에 다 있으므로 `id`로 겹친 줄을 뺀다. 원문 확인 필요(`notice_files`, `judge.needs_original`)와 내가 담았는지·`notify`는 `read`에 없다. 담은 것도 `program_id`를 `rep_id`로 이어 지금의 대표로 맞춘다(4-1절).
- S26에서 넘김: `routers/programs.py`와 `repo-structure.md`의 `programs.py`는 S26이 만들었다. 졸업생 403은 S26의 `_student_program`처럼 `users.role`로 가르고, 목록은 쓰지 않으므로 `FOR SHARE`는 걸지 않는다.
- AI가 정함(2026-10-20): 담은 것은 `query.my_saved(conn, user_id)`가 `{지금 대표: notify}`로 준다. 한 대표로 담은 줄이 겹치면 하나라도 알림을 켰으면 켠 것으로 본다. 원문 확인 필요의 파일은 `query.files(conn, ids)`가 준다(S25도 쓴다). 내 정보는 `profile.read_me`로 읽어 판정에 그대로 넘긴다.
- 알려진 한계(S24 리뷰): `my_saved`와 `read`가 서로 다른 문장이라, 그사이 collect가 담은 공지의 대표를 바꿔 확정하면 그 요청 한 번은 그 줄이 `saved: false`로 온다(지난 것이면 `closed`인데 담지 않은 줄). 드물고 다음 요청에서 바로잡혀 그대로 둔다.

### [x] S25. 상세 API와 조회 기록 (6-3, 4-8)

- 완료 기준(시험, 10절):
  - `GET /api/programs/{id}`(모두): 재학생은 6-2절 줄의 칸과 `url`, `needs_original`, `summary_table`, `conds`, `asks`, `alt`(S21), `tasks`. 졸업생은 6-3절 졸업생 모양이고 판정·담기·준비할 일 칸이 없다.
  - 처음 열면 `program_views`에 한 줄을 남긴다. 같은 사람이 두 번 열어도 조회 수는 1 늘고, 졸업생도 센다. 응답의 `views`는 이번 조회를 센 값이다.
  - 대표가 아닌 식별자면 대표 프로그램을 돌려준다(`id`가 주소와 다르다). 없는 식별자, 화면에서 뺀 공지, 보이지 않는 한국어·문화(내국인 재학생과 졸업생, 4-2절)는 404 `program_not_found`. 시험에 졸업생도 넣는다.
  - `tasks`: `no`는 collect의 순서, `done`은 담았고 끝냈으면서 저장한 할 일 글자가 지금 글자와 같을 때만 참, `is_deadline`은 마감일과 같은 날이면 참(4-8절).
  - `{id}`는 정수로 받는다(9절. 경로 시험은 S28·S29).
- 파일: `konnect/api/routers/programs.py`, `konnect/programs/query.py`, `tests/test_api_programs.py`
- 보안: 개인정보(조회 기록, programs 4-9절)
- 먼저 끝나야 할 것: S21, S24
- 졸업생(`student: null`)에게는 판정 함수를 부르지 않고 6-3절 졸업생 모양을 돌려준다(판정 함수는 재학생 값만 받는다, S18 리뷰).
- S23에서 넘김: `read(conn, intl, [id])`가 비면 404다. `{id}`가 bigint 범위(−2⁶³ ~ 2⁶³−1) 밖이면 422로 낸다. 그대로 넘기면 DB가 `bigint out of range`로 500을 낸다(S23 리뷰. S26·S27의 `{id}`도 같다). 조회 기록은 주소의 식별자가 아니라 `read`가 준 대표 `id`로 남긴다. `views`는 `read`가 부를 때 세므로, 기록을 남긴 뒤 다시 세야(또는 새로 남겼으면 1을 더해야) 응답이 이번 조회를 센다.
- S22에서 넘김: 첫 조회 기록은 `INSERT … ON CONFLICT DO NOTHING`으로 남긴다. 같은 사람이 상세를 거의 동시에 두 번 열면 기본 키 충돌로 500이 난다(S22 리뷰).
- S24에서 넘김: 판정 순서(`query.files` → `judge.needs_original` → `judge.judge`)는 S24 목록(`routers/programs.py`의 `programs`)에만 있다. 두 번째로 쓰는 이 작업이 그 순서를 함수 하나로 빼서 목록과 같이 쓴다(사본이 생기면 목록과 상세의 판정이 달라진다, S24 리뷰). 졸업생·재학생 가르기와 판정의 내 정보는 S24처럼 `profile.read_me`로 읽는다.
- S26에서 넘김: `{id}`는 `routers/programs.py`의 `ProgramId`(bigint 범위)로 받는다. 담았는지와 `tasks`의 `done`은 대표가 바뀌기 전 식별자로 남긴 줄까지 봐야 하므로 `query._mine`(같은 대표로 이어지는 줄)으로 읽는다.
- AI가 정함(2026-10-20, 개발자 확인): 판정 순서는 `routers/programs.py`의 `_judged(conn, me, found, mine)`이고 [(6-2절 줄, 판정, 판정 줄)]을 준다(`mine`은 `query.my_saved`, 줄에 `needs_original`도 있다). 목록과 상세가 쓰고 S27·S28도 쓴다. `alt`는 지원 불가일 때만 마감 전 프로그램을 모두 판정해 고른다. 조회 기록은 `query.view`가 남기고, 대표가 바뀌기 전 식별자로 연 줄이 있으면 처음이 아니다. 기록한 뒤 `query.views`로 다시 센다(새로 남겼을 때 1을 더하면 같은 사람이 거의 동시에 처음 열 때 한쪽이 1 적다, S25 리뷰). 탈퇴와 겹쳐 지운 뒤 기록이 들어가지 않게 상세는 `users` 줄을 `FOR SHARE`로 읽는다. `done`은 `query.checks`의 (순서, 글자) 쌍으로 본다(대표가 바뀌어 한 순서에 체크가 둘이어도 하나만 맞으면 참). 졸업생 응답은 6-3절 예시의 10칸이다(프론트가 `'tasks' in`으로 가른다).
- 2026-10-21 개발자 정함(S25 보안 리뷰, 결정 기록 `2026-10-21-detail-view-same-origin.md`): 상세는 `Sec-Fetch-Site`가 있으면 `same-origin`일 때만 조회 기록을 남긴다. 응답은 그대로 준다. GET은 다른 출처 막기를 거치지 않아, 10/28 뒤 다른 `*.kookmin.ac.kr` 페이지의 `<img>`가 로그인한 사람의 조회 기록을 만들 수 있다.
- 알아 둘 것: SQLAlchemy로 보낸 `INSERT`의 `rowcount`는 -1로 온다. 넣었는지 알아야 하면 `RETURNING`으로 본다(S25에서 찾음. S25는 넣었는지 보지 않고 다시 센다).

### [x] S26. 담기와 준비할 일 체크 (6-4, 6-5, 4-8)

- 완료 기준(시험, 10절):
  - `PUT /api/programs/{id}/save {"me_id", "notify"}`(`DELETE`는 쿼리 `?me_id=`. `me_id`가 세션의 사용자와 다르면 아무것도 읽기 전에 409 `account_changed`, 2026-10-26 개발자가 정함): 담지 않았으면 담고, 담았으면 알림 값만 바꾼다. 마감이 지난 것도 담는다. 응답 `saved`, `notify`, `saved_count`. `DELETE`는 담지 않았어도 같은 모양으로 답하고, 줄을 지우되 `task_checks`는 남긴다.
  - 같은 사람이 두 번 담아도 담은 인원은 1이다. `PUT {"notify": false}`는 담은 채 알림만 끈다. 해제 뒤 체크가 남는다.
  - `PUT /api/programs/{id}/tasks/{no} {"me_id", "done"}`(`me_id`가 다르면 409 `account_changed`): 응답은 보낸 값(`done`만). 담지 않았으면 409 `not_saved`, 그 순서의 할 일이 없으면 404 `task_not_found`. 끝낸 표시에 그때의 할 일 글자를 함께 두고, 풀면 줄을 지운다.
  - 졸업생 403 `students_only`, 없는 프로그램 404 `program_not_found`.
- 파일: `konnect/programs/query.py`, `konnect/api/routers/programs.py`, `tests/test_api_programs.py`
- 보안: 개인정보(담기·체크 기록)
- 먼저 끝나야 할 것: S22, S23
- S22에서 넘김(리뷰):
  - 기본 키가 (사람, 그때의 프로그램 식별자)라 대표가 바뀌면 옛 식별자로 남긴 줄이 그대로 있다(4-1절). '담았는지'(담기의 '담았으면 알림 값만 바꾼다', 체크의 409 `not_saved`)와 해제·알림 값 바꾸기·체크 풀기는 같은 대표로 이어지는 모든 `program_id`의 줄로 본다. 넣는 쪽(담기·체크)은 같은 대표의 줄이 있으면 그 줄을 고치고, 없을 때만 지금 식별자로 넣는다. 그래야 한 대표에 줄이 둘 생기지 않고, 이미 담은 것의 `saved_at`(notify가 '그날 담았는지'에 쓴다)도 바뀌지 않는다. 시험: 대표가 바뀐 뒤 담기는 줄을 늘리지 않고, 해제하면 옛 줄이 지워지고, 알림을 끄면 옛 줄의 `notify`가 거짓이고, 체크가 409가 아니고, 체크를 풀면 옛 줄의 체크도 지워진다.
  - 넣을 때는 `ON CONFLICT (user_id, program_id) DO UPDATE SET notify = …`로 쓴다. 별을 거의 동시에 두 번 누르면 기본 키 충돌로 500이 난다.
  - 담기·체크를 넣는 거래에서 `users` 줄을 `SELECT role … FOR SHARE`로 읽어 재학생인지 본다. 졸업생으로 바꾸는 거래(`forget_student_plans`)와 겹쳐 졸업생 계정에 기록이 남지 않게 하려는 것이다.

### [x] S27. 판정 물어보기 (6-6, 4-4)

- 완료 기준(시험, 10절):
  - `POST /api/programs/{id}/judge`(본문 `me_id`가 다르면 졸업생 확인보다 먼저 409 `account_changed`, 보낸 값에서 `me_id`는 뺀다): 보낸 값을 `validate_patch`(S13)로 검사해 저장된 내 정보 위에 얹고 판정한다. 응답 `verdict`, `reason`, `conds`, `asks`, `alt`. DB의 내 정보는 바꾸지 않는다(DEC-512).
  - 저장하지 않은 값으로 판정이 바뀌고 DB는 그대로다. 범위 밖 422, 동의하지 않은 칸 403 `consent_required`, 바꿀 수 없는 칸 403 `not_allowed`, 없는 프로그램 404.
  - 졸업생은 값을 검사하기 전에 403 `students_only`(6-1절 표, 10절 '졸업생').
- 파일: `konnect/api/routers/programs.py`, `tests/test_api_programs.py`
- 보안: 외부 입력
- 먼저 끝나야 할 것: S13, S25
- 판정에 쓸 내 정보에 보낸 값을 얹은 뒤 `student.grade`를 S10의 함수로 다시 계산한다(judge는 grade를 그대로 믿는다, S18 리뷰).
- S13에서 넘김: 본문은 `dict`로 받는다(`body: dict = Body()`). 아니면 본문 `5`·`null`이 `validate_patch`에서 500이 된다(S14 줄).
- S24에서 넘김(리뷰): 판정과 `alt`의 `judged`는 S25가 뺀 판정 함수로 만든다(S24 목록과 같은 순서: 파일 → `needs_original` → `judge`).
- 2026-10-21 개발자 정함(S27 리뷰): 보낸 `is_intl`은 판정에만 쓰고, 이 프로그램의 404와 `alt` 후보는 저장된 신분으로 4-2절대로 고른다. 그래야 대신 지원 카드가 늘 열린다(보낸 신분으로 고르면 내국인에게 404인 한국어·문화 카드가 나올 수 있다). 신분을 바꿔 저장하면 상세의 `alt`가 미리 보기와 다를 수 있다. 상세 항목 창에는 신분 칸이 없어 화면에서는 생기지 않는다. 오류 순서는 졸업생 403 → 404 → `validate_patch`(본문이 dict가 아니면 FastAPI가 먼저 422).

### [x] S28. 건수와 달력 API (6-7, 6-8)

- 완료 기준(시험, 10절):
  - `GET /api/programs/gain`: S21의 건수를 4-2절로 거른 프로그램(마감이 지난 것을 빼고, 한국어·문화는 유학생에게만)으로 센다.
  - `GET /api/me/plans`: 담은 프로그램 전부(마감이 지난 것 포함)와 그 준비할 일. 시작일이 없으면 `bar_start`가 마감 3일 전, 마감을 모르면 `bar_start`·`bar_end`가 `null`. 둘 다 날짜만이고 마감에 시각이 있어도 `bar_end`는 날짜만 보낸다(programs 6-8절). 할 일 날짜가 마감일과 같으면 `is_deadline`.
  - `/api/programs/gain`을 `{id}`보다 먼저 등록해 `{id}`로 잡히지 않는다.
  - 졸업생 403 `students_only`.
- 파일: `konnect/api/routers/programs.py`, `tests/test_api_programs.py`
- 먼저 끝나야 할 것: S21, S25, S26
- S24에서 넘김(리뷰): 건수의 `judged`와 달력의 담은 것은 S24 목록과 같게 만든다. 판정은 S25가 뺀 함수, 담은 것은 `query.my_saved`, 거르기는 `read(conn, intl, ids)`다. notify의 `saved_plans`·`verdicts`(programs 8절)도 같다. 그래야 목록·달력·알림의 판정과 알림 값이 같다.
- S26에서 넘김(리뷰): 담은 뒤 보이지 않게 된 프로그램(내국인으로 바꾼 사람의 한국어·문화, 나중에 "화면에서 뺌"이 된 공지)은 해제가 404라 `saved_programs` 줄이 남는다(6-1절대로). `saved_plans`와 plans가 `read`로 보이는지 거르지 않으면 화면에 없는 프로그램의 마감 알림이 나간다.
- AI가 정함(2026-10-21): plans의 `programs`는 식별자 순으로 준다. 6-8절은 순서를 정하지 않았는데, 화면이 같은 날 마감을 API 순서대로 두므로(결정 기록 `2026-10-19-plans-bar-end-date-only.md`) 다시 받을 때 순서가 바뀌지 않게 한다. 준비할 일 글자와 `done`·`is_deadline`은 상세와 같은 함수(`routers/programs.py`의 `_tasks`)로 만든다. 시작일이 마감보다 늦으면(AI 추출 오류) 시작일이 없는 것으로 보고 마감 3일 전부터 그린다(S28 리뷰. 거꾸로 된 막대는 `calendar.ts`가 그리지 못한다).

### [x] S29. 활동 고르기 찾기 (6-9)

- 완료 기준(시험, 10절):
  - `GET /api/programs/pick?q=&category=`(모두): 마감이 지난 것을 포함한 보이는 프로그램(카테고리·한국어·문화 거르기만)에서 `q`가 제목·부서에 그대로 들어 있는 것을 찾는다. `q`의 `%`·`_`도 글자 그대로 찾는다(LIKE를 쓰면 이스케이프한다). `category`는 키이고 아니면 422. 게시일이 늦은 순 50개.
  - 같은 `series_key`의 대표 공지 가운데 게시일이 가장 늦은 것 하나만, `series_key`가 빈 공지는 각각 하나.
  - `/api/programs/pick`을 `{id}`보다 먼저 등록해 `{id}`로 잡히지 않는다.
- 파일: `konnect/api/routers/programs.py`, `tests/test_api_programs.py`
- 보안: 외부 입력(검색어)
- 먼저 끝나야 할 것: S25
- `series_key`는 collect가 11/4까지 채운다(programs 2절). 그 전에는 빈 값이라 공지마다 하나다.
- 2026-10-21 개발자 정함: 묶음마다 하나를 고르는 일은 검색어·카테고리로 거른 뒤에 한다. '2025'로 찾으면 같은 묶음의 2026년 공지가 아니라 2025년 공지가 나온다. community는 어느 공지를 골라도 같은 묶음으로 합친다.
- AI가 정함(2026-10-21): 검색어는 홈 검색(3-2절)처럼 앞뒤 빈칸을 빼고 영문 대소문자를 가리지 않는다. LIKE 대신 `strpos`로 찾아 이스케이프가 없다. NUL이 든 검색어는 422다(PostgreSQL이 받지 않아 500이 된다). 게시일을 모르면 맨 뒤, 게시일이 같으면 식별자가 큰 것이 앞이다. `series_key`가 빈 글자(`''`)여도 묶지 못한 것으로 본다.

## 운영 일, 해지, 동문 정보

S30·S31·S33은 10/23, S32·S34 ①은 이사를 마치기 전(늦어도 11/5), 나머지는 11/5까지다('언제까지').

### [x] S30. 운영 일 줄과 시험 계정 지우기 (5-1, 2-2)

Supabase 기간(10/25부터 이사를 마칠 때까지)에는 개발 담당이 SQL 편집기에서 `ops_queue`에 한 줄을 넣고, 서비스가 운영 명령과 같은 함수로 처리한다. DB에 직접 접속하는 운영 명령은 쓰지 않는다(5-1절).

- 완료 기준(시험, 10절):
  - `GET /api/me`와 `/api/auth/*` 요청 때 `ops_queue` 줄을 처리하고 그 줄을 지운다. 실패하면 줄을 남기고 `error`를 적고 팀 Gmail로 알린다(S8 ①의 `send_team`, account 8절).
  - 처리 방법(AI가 정함. 5-1절은 적지 않았다): 운영 일은 이용자 요청의 거래와 따로 확정한다(요청이 되돌려져도 처리와 `error`가 남게). 두 요청이 같은 줄을 두 번 처리하지 않는다. `error`가 있는 줄은 다시 처리하지 않고 알림도 한 번만 보낸다(팀 Gmail의 하루 발송 한도, account 11절). 개발 담당이 원인을 고치고 `error`를 비우면 다시 처리한다. 요청과 따로 확정하는 일은 요청 거래의 첫 문장 전에 끝낸다(시험의 SAVEPOINT가 겹치지 않게. 운영에서는 연결이 달라 요청 거래의 잠금을 기다리며 멈출 수 있는데, 연결 하나로 도는 시험은 이것을 잡지 못한다. S1). `ops_queue.email`은 사람이 SQL 편집기로 넣으므로 처리 전에 `normalize_email`로 다시 정리한다(S6 보안 리뷰).
  - `purge-test-accounts`: `SIGNUP_OPEN_AT` 전에 만든 계정을 모두 `delete_user(delete_reviews=True)`로 지우고 `login_codes`를 비운다.
  - 시험: `ops_queue`에 `purge-test-accounts` 줄을 넣고 요청을 보내면 시험 계정이 지워지고 그 줄도 지워진다. 시험 계정의 리뷰·대화가 '탈퇴한 사용자'로도 남지 않는 것은 community의 `forget_user`(`delete_reviews=True`)가 맡고, community가 생기면 그 작업(S53)이 이 시험에 더한다.
- 10/25 할 일(개발 담당, 2-2절): Vercel의 `SIGNUP_TEST_EMAILS`를 비우고 다시 배포한 뒤, SQL 편집기에서 줄을 넣고 처리됐는지 본다(줄이 사라지고, `SELECT count(*) FROM users WHERE created_at < '2026-10-26T00:00:00+09:00'`이 0). 명단을 비우기 전에 지우면 그 사이 다시 가입한 시험 계정이 남는다(환경변수는 다시 배포해야 바뀐다, S30 보안 리뷰). `SIGNUP_OPEN_AT`이 2-2절 값(`2026-10-26T00:00:00+09:00`)과 다르면 지우지 않고 `error`에 `OpenAtChanged`를 적는다. 그때는 값을 2-2절 값으로 고친 뒤 `error`를 NULL로 비운다. 가입 여는 날을 바꾼 것이면 값을 되돌리지 않고 `ops.py`의 `OPEN_AT`을 바꾼다. 0시를 넘겨 처리돼도 10/26 전에 만든 계정만 지운다. 다만 0시와 처리 사이에 시험 계정이 남긴 줄(대화, 그 사이 탈퇴한 시험 계정의 숨긴 메시지 보관 줄)은 남을 수 있어, 0시 전에 처리됐는지 보고 `SELECT count(*) FROM report_holds;`, `SELECT count(*) FROM reviews WHERE user_id IS NULL;`, `SELECT count(*) FROM termination_records;`, `SELECT count(*) FROM objection_holds;`가 모두 0인지 본다(뒤의 둘은 10/24에 해지를 시험했으면 남는다). 0이 아니면 개발 담당이 정한다(S53 재리뷰 2). 팀 Gmail 보낸편지함·전체보관함·휴지통에 인증번호 메일이 없는지 본다. 접속 대장에 적는다.
  - 2-2절 (제안)은 줄을 넣은 뒤 명단을 비우는 순서다. 명세를 고치는 것은 명세 작업이다.
- 파일: `konnect/account/ops.py`(운영 일 함수), `konnect/api/routers/me.py`, `konnect/api/routers/auth.py`, `tests/test_account_ops.py`
- 보안: 개인정보 지우기
- 먼저 끝나야 할 것: S17
- S5 리뷰에서 넘어온 것: `error`와 팀 알림에는 예외 글(`str(exc)`)을 넣지 않고 오류 종류·SQLSTATE·제약 이름만 넣는다(`api/deps.py`의 `log_db_error`와 같게). DB 오류의 DETAIL에 이메일·이름 같은 값이 그대로 있다.

### [x] S31. 해지 판정 (4-7, 4-9, 4-8 1단계)

`account_warnings`, `termination_notices`, `objection_holds`를 7절 칸대로 만들고, `delete_user`에 해지 판정을 더한다. 이 작업과 S32가 머지되기 전에는 운영팀이 해지를 알리지 않는다(`termination_notices`에 줄을 넣지 않는다). 이 작업 전에 알리면 그 사람이 탈퇴할 때 해지 기록이 남지 않고, S32 전에 알리면 이의 기간이 끝난 다음 날 해지를 실행할 길이 없다(4-9절, 12절 질문 2).

- 완료 기준(시험, 10절):
  - `delete_user` 1단계: `termination_notices`에 그 사람의 줄이 있으면, 이의 없이 이의 기간(7일) 안에 탈퇴하면 `termination_records`(해지된 날 = 탈퇴한 날, 4-9절), 이의 기간이 지난 뒤 탈퇴하면 해지로 보지 않고(12절 질문 2), 이의를 냈고 결과 전이면 `objection_holds`에 정리한 이메일·사유·알린 일시·탈퇴한 일시를 두고, 그 줄 번호를 각 모듈의 `forget_user`에 `hold_id`로 넘긴다(account 8절). 4단계에서 `account_warnings`·`termination_notices`도 지운다.
  - 시험: 알림 뒤 이의 기간 안에 이의 없이 탈퇴하면 해지 기록이 생기고 해지된 날이 탈퇴한 날이다. 이의 기간이 지난 뒤 탈퇴하면 해지 기록이 생기지 않는다. 이의 중 탈퇴하면 `objection_holds` 줄이 생긴다.
  - 개발 DB에서 `alembic upgrade head`·`check`·`downgrade`가 된다.
- 파일: `konnect/core/tables/account.py`, `migrations/versions/…`, `konnect/account/delete.py`, `tests/test_account_delete.py`
- 개발자 확인: `backend/migrations/`
- 보안: 개인정보
- 먼저 끝나야 할 것: S17
- 10/21 사용자 정함: 이의 기간은 알린 날을 빼고 7일째 한국 날짜가 끝날 때까지다(약관 제10조 3항 '알린 날부터 7일'). 그래서 S32의 '이의 기간이 끝난 다음 날'은 알린 날 + 8일이다. 탈퇴하지 않은 사람의 해지(`delete_user(reason=TERMINATE)`)는 이의가 있어도 해지 기록(해지된 날 = 실행한 날)을 쓴다. 이의 중 탈퇴한 사람(`objection_holds`)은 `users` 줄이 없어 S32가 직접 기록한다(해지된 날 = `withdrawn_at`의 한국 날짜). `account_warnings.warned_at`·`termination_notices.notified_at`은 SQL 편집기로 넣으므로 DB 기본값 `now()`를 둔다.
- S31 리뷰에서 정함: `delete_user(reason=TERMINATE)`는 알림 줄이 없거나(`no_notice`), 이의 없이 이의 기간이 끝나지 않았으면(`objection_period`) `TerminateRefused`로 거래째 되돌린다(기록 없이 지워지면 바로 다시 가입된다). `objection_holds.email`에 `users.email`과 같은 CHECK를 건다(S5 '이의 기록 표의 이메일 칸').
- Supabase 적용: 10/22 끝남(개발 담당). 표 7판을 `alembic upgrade head`로 올렸다(판 `61c14cc54de9`). `konnect_app`의 읽기·쓰기·지우기 권한을 보고, Data API가 꺼진 것과 anon 키로 읽히지 않는 것을 봤다.
- S30에서 넘김: 시험 계정 지우기(`ops.purge_test_accounts`)는 `delete_user(reason="시험 계정 지우기")`를 부른다. 해지 판정은 이 사유를 건너뛴다. 그러지 않으면 시험 계정에 `termination_notices`가 있을 때 팀원 Gmail로 해지 기록이나 이의 보관 줄이 생긴다(S30 보안 리뷰). S31에서 반영: `delete.PURGE` 상수로 건너뛰고 `ops.py`도 그 상수를 쓴다.

### [x] S32. Supabase 기간의 운영 일: 해지, 이의 결과, 학과 고치기 (5-1)

`ops_queue`의 `terminate`, `objection-result`, `fix-department`. 운영 명령(S34)이 같은 함수를 부른다.

- 완료 기준(시험):
  - `terminate`: 알린 지 7일이 지났고 이의가 없거나 이의 검토 결과 해지면 `delete_user(reason='해지')`와 해지 기록. 이의가 없으면 운영팀이 이의 기간이 끝난 다음 날 넣는다(4-9절).
  - `objection-result`(`terminate`·`cancel`): 5-1절 표대로 탈퇴하지 않은 사람과 이의 중 탈퇴한 사람(`objection_holds`)을 나눠 처리한다.
  - S31에서 넘김: `delete_user`는 이의가 있으면 `terminate`와 `objection-result --terminate`를 가르지 못한다. 이의를 적었는데 결과 전에 `terminate`가 오면 S32가 거절한다. 보관 줄을 해지 기록으로 옮길 때 `delete.py`의 `_six_months_later`를 공개 이름으로 바꿔 같이 쓴다.
  - S31에서 넘김(S32 전에 개발자와 정한다, 명세 4-9절·5-1절에 없음): 이의 중 탈퇴한 사람은 해지 기록이 없어 같은 Gmail로 바로 다시 가입된다. 뒤에 `objection-result --terminate`가 나와도 새 계정은 남는다. 같은 이메일로 보관 줄이 여럿 생길 수 있어 `--email`로 하나가 정해지지 않는다. 리뷰어 안: `refuse_terminated`가 같은 이메일의 `objection_holds`도 보고 결과가 나올 때까지 거절한다.
  - S31에서 넘김(운영 절차, README에 적는다): 이의 메일은 받은 날 답장보다 먼저 `objection_at`을 적고 바뀐 줄이 1인지 본다(0이면 이미 탈퇴해 해지 기록이 생겼을 수 있다). `notified_at`을 손으로 적으면 `+09:00`을 붙인다(없으면 UTC로 읽혀 기간이 하루 어긋날 수 있다). 알림·경고의 `reason`은 해지 기록과 보관 줄에 그대로 옮겨지므로 실명 같은 개인정보를 쓰지 않는다.
  - `fix-department`: 졸업생의 학과를 고치고, 동문 정보 제공 동의를 끄고(S12의 동의 기록 함수로 `consents`에 거둠 줄을 쌓는다), 연차·이전 경력을 지우고, `alumni_share_reask`를 켠다. 그 뒤 `GET /api/me`의 `alumni_share_reask`가 참이다.
  - `fix-department`는 파기 요청 목록(S33)에 올리지 않는다. 예전 학과에 준 제공 기록이 있으면 그 자리에서 제공 기록의 받는 주소로 파기 요청 메일(제목은 '[Konnect 파기]'로 시작)을 보내고 그 제공 기록을 지운다. 메일을 보내지 못하면 학과도 고치지 않고 멈춘다(5-1절, DEC-236).
- 파일: `konnect/account/ops.py`, `tests/test_account_ops.py`
- 보안: 개인정보
- 먼저 끝나야 할 것: S30, S31, S33
- 10/18 사용자 정함: 10/26 전으로 당기지 않는다. S34 ①이 이 작업에 기대므로 이사를 마치기 전(늦어도 11/5)까지 한다. 11/6까지 학과를 '경영정보학부'로 미리 채우므로 다른 학과 졸업생이 10/26부터 학과를 고쳐 달라는 메일을 보낼 수 있다(3-3절, DIFF-164). 그 전에 온 요청은 이 작업이 머지된 뒤 처리하고, 팀 Gmail 답장으로 늦어진다고 알린다.
- S16에서 넘김: `fix-department`도 `users` 줄을 `SELECT … FOR UPDATE`로 잠근 뒤 동의를 읽고 쓴다. 잠그지 않으면 같이 온 `PUT /api/me/consents/alumni_share`의 동의 줄이 거둠 줄 뒤에 쌓여 예전 학과 이름으로 켜진 채 남는다(4-10절). S16은 지금과 같은 답이면 줄을 쌓지 않는다.
- S33에서 넘김: `ops.ACTIONS`의 함수는 `delete_user`가 돌려준 파기 요청 줄을 돌려준다(계정을 지우지 않으면 `None`). `run_queue`가 확정한 뒤 모아 알린다. `terminate`·`objection-result --terminate`가 돌려주지 않으면 파기 요청 알림이 가지 않는다.
- S30에서 넘김: `run_queue`는 실패한 줄마다 팀 알림을 한 통 보내고, 보내지 못하면 서버 기록에만 남기고 다시 보내지 않는다(`error`가 있는 줄은 다시 처리하지 않는다). 하루 발송 한도(account 11절)에 걸린 날 `terminate` 실패를 모르면 '이의 기간이 끝난 다음 날 해지'(4-9절)를 놓친다. 이 작업에서 알림을 다시 보낼 표시를 둘지, 한 요청의 실패를 한 통으로 묶을지 정한다(S30 보안 리뷰).
- 정한 것(10/21 개발자 확인):
  - 이의 중 탈퇴한 사람의 다시 가입은 막지 않는다(4-8절 PLAN-435). 막으면 공개할 약관 제4조 3·4항과 처리방침(보관 줄의 이메일은 결과를 알리는 데만 쓴다)을 어긴다(S32 리뷰). `objection-result`는 보관 줄을 계정보다 먼저 본다. 보관 줄이 둘 이상이거나 같은 이메일의 계정이 있으면 `Refused("ambiguous")`로 거절한다. 이메일로는 어느 건의 결과인지 가르지 못하고, 해지 기록이 다시 만든 계정의 로그인과 탈퇴를 막기 때문이다(S32 재리뷰). 해지 기록은 이메일 칸에 서버 비밀 키가 들어 SQL로 넣을 수 없으므로, 개발 담당은 README '운영 일'의 순서(거둠은 SQL로 줄 지우기, 해지는 새 계정을 먼저 해지)로 처리한다(S32 재리뷰 2).
  - 이의를 냈어도 해지는 이의 기간(알린 날을 빼고 7일)이 끝난 뒤에만 한다(약관 제10조 3항, 5-1절 표). `delete_user`의 판정과 보관 줄 갈래가 `delete.in_objection_period`로 기간 안의 해지를 모두 거절한다(S32 리뷰).
  - `terminate`는 이의가 있으면 거절해 `objection-result`로만 해지한다. 검토하지 않은 이의를 실수로 해지하지 않게 한다. 5-1절 표의 `terminate` 칸('이의 검토 결과 해지가 맞으면')과 다르다(S32 재리뷰).
  - S30 실패 알림: 코드는 그대로 두고 README '운영 일'에 줄을 넣은 뒤 지워졌는지 보는 절차를 적었다.
  - `fix-department`의 파기 요청 메일 문구는 `ops.FIX_BODY`다. 새 학과가 지금 학과와 같으면 거절한다(맞는 학과에 파기를 요청하지 않게, AI가 정함). 동의를 거둬 올린 처리 전 파기 요청 줄은 메일을 보내는 학과 것만 메일이 대신하므로 지운다(S32 리뷰). 예전 학과 밖에 준 기록도 동의가 꺼지므로 같이 파기를 요청한다(처리방침 제5조, S32 재리뷰).
- 한계:
  - `fix-department`의 받는 주소가 둘 이상이고 두 번째 메일이 실패하면 거래를 되돌리므로, 다시 돌릴 때 첫 주소에 같은 요청이 한 번 더 간다.
  - 메일을 보낸 뒤 확정이 실패하면(DB 끊김, 함수 시간 초과) `error`가 빈 채로 되돌려져 다음 요청이 같은 메일을 다시 보낸다. SMTP를 기다리는 동안(소켓 동작마다 10초) 그 사람의 `users` 줄 잠금과 처리를 일으킨 요청도 기다린다. Supabase 기간에는 제공 기록이 없어(DIFF-203) 메일이 나가지 않는다. 이사 뒤에도 `ops_queue`를 쓰면 줄마다 따로 확정할지 S34에서 정한다(S32 리뷰). 함수가 강제로 끝나는 일이 되풀이되면 요청마다 같은 메일을 다시 보내 팀 Gmail 하루 발송 한도를 다 쓰고, 그날 인증번호 메일도 막힌다(S32 재리뷰 2).
  - 보관 줄 갈래는 같은 이메일의 계정이 없는 것을 본 뒤 해지 기록을 넣는다. 그 순간 확정 전이던 가입 완료가 함께 확정되면 해지 기록이 있는 새 계정이 남아 다음 로그인부터 403 `terminated`다. 틈은 몇 ms라 막지 않았다. 막으려면 가입 완료와 보관 줄 처리가 이메일 단위 advisory lock을 같이 잡아야 한다(S32 재리뷰 2).

### [x] S33. 파기 요청 목록 (5-3, 4-8 2단계, 4-10)

`alumni_provisions`, `alumni_provision_batches`, `destruction_requests`, `alumni_files`를 7절 칸대로 만든다. 동문 정보는 이사 뒤에만 준다(DIFF-203).

- 완료 기준(시험, 10절):
  - `delete_user` 2단계: 그 사람의 동문 정보를 준 학과가 있으면 학과마다 파기 요청 목록에 한 줄(학과, 이름, 학번, 올린 날)을 올리고, 그 사람의 제공 기록은 이 줄만 남긴다. 거래가 끝난 뒤 팀 Gmail로 알림 한 통(제목 "[Konnect 파기] 동문 정보 파기 요청 1건(기한 ○월 ○일)", 기한은 올린 날 + 5일). 같은 사람·같은 학과로 처리 전 줄이 있으면 줄을 더 만들지 않는다.
  - `alumni_share`를 거둘 때(S16)도 같은 목록에 올린다(DIFF-161).
  - 시험: `alumni_share`를 거두면 제공 기록이 있을 때 파기 요청 목록에 한 줄과 알림 메일 한 통. 탈퇴하면 제공 기록이 파기 요청 목록 한 줄로 바뀐다.
  - 개발 DB에서 `alembic upgrade head`·`check`·`downgrade`가 된다.
- 파일: `konnect/core/tables/account.py`, `migrations/versions/…`, `konnect/account/delete.py`, `konnect/account/ops.py`, `tests/test_account_delete.py`, `tests/test_account_ops.py`
- 개발자 확인: `backend/migrations/`
- 보안: 개인정보
- 먼저 끝나야 할 것: S16, S17
- S16에서 넘김(S16 리뷰, 10/21 사용자 정함): `consents`에 `user_id` 인덱스가 없어 `profile._agreed`(`read_me`·`public_profile`)가 표 전체를 훑는다. S16은 지금과 같은 답이면 줄을 쌓지 않지만, 동의·거두기를 번갈아 보내면 줄이 는다. 이 작업의 마이그레이션에 `consents (user_id, kind, id)` 인덱스를 더하고(10/26 전에 `alembic upgrade head`로 적용하려고), `_agreed`는 kind마다 마지막 줄만 읽게 바꾼다(`DISTINCT ON (user_id, kind) … ORDER BY id DESC`). 인덱스만 두면 그 사람의 줄을 전부 읽어, 줄을 부풀린 사람이 실린 `public_profile`(11/6부터 다른 사람의 화면)이 계속 느려진다(S16 재리뷰). 번갈아 보내는 횟수 제한은 명세에 없어 남는다. 거두기 갈래는 `api/routers/me.py`의 `put_consent`다.
- 10/21 사용자 정함(S33): `_agreed`는 `DISTINCT ON`이 아니라 사람·kind마다 마지막 줄 하나를 읽는 하위 질의(`ORDER BY id DESC LIMIT 1`)로 읽는다. PostgreSQL 17에는 인덱스를 건너뛰며 읽는 기능(skip scan)이 없어 `DISTINCT ON`도 그 사람의 줄을 전부 읽는다.
- 10/21 사용자 정함(S33 리뷰. 5-3절은 '거래가 끝난 뒤'만 적었다): `delete_user`와 `request_destruction`은 올린 파기 요청 줄을 돌려주고, 부른 쪽이 확정한 뒤 `alert_destruction`으로 한 통 보낸다. API(탈퇴·처음부터·`alumni_share` 거두기)는 응답 뒤 작업(`BackgroundTasks`)으로, `run_queue`는 자기 거래를 확정한 뒤 보낸다. 제목의 'N건'은 그 요청에서 올린 줄 수다. 보내지 못하면 서버 기록에만 남긴다(줄은 남고 책임자가 매일 `destruction-list`로 본다). `destruction_requests`의 `user_id`는 탈퇴할 때 비운다.
- 10/21 사용자 정함(S33 리뷰): 파기 요청의 이름·학번은 탈퇴 때의 값이 아니라 그 학과에 준 때의 값이다. 준 뒤 이름·입학년도를 바꾸면 학과가 받은 명단에서 그 사람을 찾지 못한다. 그래서 `alumni_provisions`에 `name`·`student_no`를 두고(account 7절에 더함) 파기 요청 줄에 옮긴다. 준 사이에 바꿔 값이 여럿이면 모두 적는다. 이름·학번 없이 이메일만 준 기록은 파기를 요청할 길이 없어 두 표 모두 빈 값을 받지 않는다(S33 보안 재리뷰). 받는 주소(`sent_to`)는 두 표 모두 '@kookmin.ac.kr' CHECK를 걸고(DEC-245), 같은 사람·같은 학과의 처리 전 줄은 부분 고유 인덱스(`user_id`가 있을 때)로 DB도 하나로 막는다.
- 10/21 사용자 정함(S33 DB 재리뷰): 처리 전 파기 요청 줄이 있는 사람·학과로는 동문 정보를 내보내지 않는다(S35에 넘김). 그러지 않으면 거둠 → 학과에 요청 → 다시 동의 → 다시 받음 → 탈퇴일 때, 처리 전 줄 때문에 새 줄이 없고 제공 기록은 지워져 다시 준 정보가 파기 요청 없이 학과에 남는다. 다시 동의한 사람은 그 줄이 처리된 뒤(5일 안) 다음 내보내기에 들어간다.
- Supabase 적용: 10/22 끝남(개발 담당). 표 7판을 `alembic upgrade head`로 올렸다(판 `61c14cc54de9`). `konnect_app`의 읽기·쓰기·지우기 권한을 보고, Data API가 꺼진 것과 anon 키로 읽히지 않는 것을 봤다.

### [x] S34. 운영 명령 (5-1)

이사(10/28~) 뒤 교수님 서버에서 `backend` 폴더의 `uv run --env-file <자기 운영 파일> python -m konnect.account.ops <명령>`. 운영 파일은 사람마다 따로 둔 env 파일이고 자기 DB 계정(`OPS_DATABASE_URL`)만 든다. `AUTH_SECRET`과 서비스 `.env`는 쓰지 않는다. 사람은 `--email`로 찾고 4-1절대로 정리해 비교한다.

- 언제: ①은 이사를 마치기 전에 머지한다. 이사 뒤에는 `ops_queue`가 아니라 이 명령으로 하므로, 늦으면 해지·이의 결과·학과 고치기를 할 길이 빈다(account 2절 이사 행, 5-1절).
- 완료 기준(시험, 개발용 DB와 가짜 메일로 명령마다 한 번):
  - `AUTH_SECRET`과 서비스 `DATABASE_URL` 없이 명령이 돈다.
  - ① `warn`, `notify-termination`, `record-objection`, `terminate`, `objection-result`, `fix-department`. 해지·이의 결과·학과 고치기는 S32와 같은 함수다.
  - ② `destruction-list`(줄마다 기한, 함께 기한 지난 동문 파일·6개월 지난 해지 기록·지난 인증 기록 지우기), `destruction-done --id`, `service-end`, `notice-mail --subject --body-file`(한 사람씩 따로 보낸다).
  - 명령마다 5-1절 표의 '필요한 값'만 읽고, 없으면 그 값을 말하고 멈춘다.
- 파일: `konnect/account/ops.py`, `tests/test_account_ops.py`
- 보안: 개인정보, 비밀값
- 먼저 끝나야 할 것: S32, S33
- S32에서 넘김: 해지·이의 결과·학과 고치기는 `ops.terminate`·`objection_result`·`fix_department`를 그대로 부른다. `--terminate`·`--cancel`과 `--department`는 `args`의 `{"result": …}`·`{"department": …}`로 넘긴다. 거절은 `Refused`(영문 코드)다.
- S32에서 넘김(S32 재리뷰 2, 10/21 개발자 정함): `objection-result`는 보관 줄이 둘 이상이거나 같은 이메일의 계정이 있으면 `ambiguous`로 거절하고, 지금은 README 순서로 손으로 푼다. 이 작업에서 `--hold-id`(또는 계정을 고르는 값)로 대상을 고르게 할지 정한다. 새 계정이 있는데 보관 줄을 해지하면 그 계정의 로그인이 막히므로 그때도 거절한다.
- S6에서 넘김: 이사 때 Vercel과 교수님 서버에서 `email_hash("konnectsample01")` 결과가 같은지 맞춰 본다(EMAIL_HASH_KEY를 제대로 옮겼는지, S6 보안 리뷰).
- S33에서 넘김: `destruction-done`이 지울 '그 요청에 해당하는 제공 기록'은 그 줄의 `added_at` 전에 준 그 학과 기록이다(DIFF-162). 처리 전 줄이 있는 사람·학과로는 내보내지 않으므로(S35, 10/21 사용자 정함) 그 줄을 올린 뒤에 준 기록은 없다.
- S33에서 넘김(S33 리뷰): `destruction-done`은 줄의 `user_id`가 있으면 `users` 줄을 먼저 `FOR UPDATE`로 잠근 뒤 줄과 제공 기록을 지운다. `delete_user`는 `users` → 제공 기록 → 파기 요청 줄 순서라, 거꾸로 잠그면 같은 사람의 탈퇴와 교착한다. `terminate`·`objection-result --terminate`·`service-end`는 `delete_user`·`request_destruction`이 돌려준 줄을 거래를 확정한 뒤 `alert_destruction`으로 알린다(`delete_user`는 줄만 올린다). `service-end`도 `users` 줄을 잠근 뒤 `request_destruction`을 부른다.
- S30에서 넘김: 이사 뒤에도 `GET /api/me`·`/api/auth/*`가 `ops_queue`를 서비스 권한으로 처리한다(끄는 설정이 없다). `ops_*` 계정에 `ops_queue` 쓰기 권한이 있으면 자기 운영 파일에 없는 값(`EMAIL_HASH_KEY`, SMTP)이 드는 일까지 서비스가 대신해 '명령마다 필요한 값만'(5-1절)을 비켜 간다. 이사 때 `ops_queue` 처리를 끌지, `ops_*` 계정에서 쓰기 권한을 뺄지 정한다. `error`가 남은 줄의 이메일도 pg_dump로 함께 옮겨지므로 옮기기 전에 지운다(S30 보안 리뷰).
- ① 정한 것(10/22 사용자 정함):
  - 이사 뒤 `ops_queue`: 처리를 끄는 설정은 만들지 않고, 이사 작업이 `ops_*` 계정에 `ops_queue` 권한을 주지 않는다. pg_dump로 옮기기 전에 `ops_queue`를 `error` 줄까지 비운다. 이사 뒤에는 줄이 들어오지 않으므로 줄마다 따로 확정할지(S32 한계)도 다루지 않는다. '이 목록에 넣지 않은 것'의 base 행에 넘겼다.
  - `objection-result --hold-id`는 만들지 않는다. `ambiguous`는 README '운영 일' 순서로 손으로 푼다.
  - `objection-result --cancel`은 줄만 지워 필요한 값이 없다(5-1절 표의 '(`--terminate`일 때)'가 세 값 모두에 걸린다고 읽었다).
  - `record-objection`은 이의 기간이 지난 이의를 `objection_period_over`로 거절한다. 적으면 그 뒤 탈퇴가 해지 판정에서 보관 줄로 남는다(4-9절은 해지로 보지 않아 모두 지운다). 받은 일시는 `--at`(시간대 필수, 없으면 지금)으로 받고 기간도 그 일시로 본다(S34 리뷰).
- ① AI가 정함(S34 리뷰): `notify-termination`은 이미 알린 사람을 거절한다(덮어쓰면 이의 기간이 다시 시작된다). `OPS_DATABASE_URL`의 사용자가 `konnect_app`·`konnect_owner`·`postgres`(Supabase 연결 묶음은 `postgres.<번호>`)이거나, 비었거나, 주소에 쿼리가 붙으면 멈춘다(psycopg는 쿼리의 `user`로 덮어쓴다, S34 재리뷰). `ops_N`만 받지 않는 것은 개발 DB와 CI의 `konnect` 계정으로도 돌게 하려는 것이다. `--reason`은 빈 글을 받지 않는다. `--email`이 PowerShell 기록 파일에 남지 않게 README에 기록 끄기를 적었다(명세가 `--email`을 정했다). 운영 파일의 `EMAIL_HASH_KEY`가 서비스 값과 같은지는 README대로 사람이 맞춰 본다.
- ① 남은 것(S34 재리뷰): 교수님 서버에 PowerShell Transcription·ScriptBlock 기록 정책이 켜져 있으면 `--email`이 그 기록에 남는다. 이사 때 서버에서 확인한다.
- S36에서 넘긴 것 반영: `PHOTO_DIR`를 해지 쪽 필요한 값(`ops.TERMINATING`)에 넣고, 시작할 때 `profile.photo_dir()`로 폴더를 본다(틀리면 DB에 붙기 전에 멈춘다).
- ①은 `feat/s34-1-ops-commands`에서 했다. 남은 것은 ②다.
- S35에서 넘김: `destruction-list`는 `konnect.account.alumni.drop_expired(conn)`를 불러 7일 지난 동문 파일을 지운다(필요한 값 `ALUMNI_FILE_DIR`, 시작할 때 `alumni.file_dir()`로 본다. 값이 비면 `drop_expired`는 아무것도 하지 않는다). `drop_expired`는 `SELECT … FOR UPDATE`를 쓰므로 운영 계정에 `alumni_files`의 SELECT·DELETE와 함께 UPDATE 권한도 준다(S35 재리뷰).
- S53에서 넘김: `destruction-list`는 `konnect.community.forget.purge_expired(conn)`도 부른다(필요한 값 없음). `purge_expired`는 줄을 `FOR UPDATE`로 잠근 뒤 지우므로 운영 계정에 `report_holds`의 SELECT·DELETE, `chat_requests`·`reviews`의 SELECT·UPDATE·DELETE, `reports`의 SELECT 권한을 준다. `objection-result`(S32 함수)가 부르는 `release_hold`도 같은 `reviews` 권한을 쓴다. `terminate`·`objection-result`의 해지가 부르는 `forget_user`는 `report_holds` INSERT, `chat_messages`의 SELECT·UPDATE(`FOR UPDATE`)도 쓴다. 빠지면 그 명령이 권한 오류로 되돌려진다(S53 DB 리뷰·재리뷰).
- ② 정한 것(10/23 사용자 정함): `notice-mail`은 사람 번호 순서로 보내고, 한 통이라도 보내지 못하면(Ctrl+C도) 거기서 멈춘 뒤 멈춘 사람 번호와 이어 보낼 `--after-id`(마지막으로 보낸 사람 번호)를 보인다. 처음부터 다시 돌리면 받은 사람이 또 받는다. `destruction-done`은 `--department` 확인을 두지 않고 지운 줄의 학과·이름·학번을 보인다. 번호를 잘못 넣으면 보고 알아채 그 학과에 손으로 요청한다(S34 ② 리뷰). `service-end`에는 확인 인자(`--yes`)를 두지 않는다(명세에 없다). 잘못 돌렸으면 `destruction-done`이 아니라 SQL로 그때 올린 `destruction_requests` 줄만 지운다. `destruction-done`은 제공 기록까지 지워 그 사람이 나중에 탈퇴해도 파기 요청이 빠진다. 받기 전 파일을 지운 학과는 다시 내보낸다(S34 ② 재리뷰, README).
- ② AI가 정함: `destruction-list`는 5-1절 표대로 `ALUMNI_FILE_DIR`이 없으면 멈추고, 시작할 때 `alumni.file_dir()`로 폴더를 본다. 목록을 먼저 보이고 지우기는 그 뒤에 한다. 지우기가 실패하거나 잠금을 기다려도 기한은 보게 하려는 것이다. 동문 파일은 확정 전에 지워지므로 맨 끝이다(S34 ② 리뷰). `drop_expired`가 지우지 못한 파일 이름은 따로 모으지 않는다. 그 기록(`log.error`)이 운영 명령 화면(stderr)에 그대로 나온다(S35에서 넘긴 것). '지난 인증 기록'은 `login_codes`(`codes.drop_expired_codes`)다. 세션은 넣지 않았다(서비스 요청이 지운다). 기한 날까지는 '기한 지남'을 붙이지 않는다. `notice-mail`은 주소만 읽고 거래를 확정한 뒤 보낸다(보내는 몇 분 동안 거래를 쥐지 않게). 그래서 `COMMANDS`의 함수는 확정한 뒤 부를 함수를 돌려줄 수 있다. 본문 파일은 빈 글만 막고 그대로 보낸다(BOM은 뺀다. 서버의 PowerShell 5.1이 붙여 저장한다). `--email`은 `BY_EMAIL`의 명령에만 붙는다(S35 ③의 `alumni-export`도 이 갈래다). 줄 하나의 기한 글은 알림 메일과 같은 `delete.due_line`이다.
- ② 이사 작업에 넘김(운영 계정 권한. `FOR UPDATE`는 그 표의 UPDATE 권한도, WHERE가 있는 DELETE·UPDATE는 SELECT 권한도 든다): `destruction-list`는 `destruction_requests` SELECT, `termination_records` SELECT·DELETE, `login_codes` SELECT·UPDATE·DELETE. `destruction-done`은 `users` SELECT·UPDATE, `destruction_requests` SELECT·UPDATE·DELETE, `alumni_provisions` SELECT·DELETE. `service-end`는 `users` SELECT·UPDATE, `alumni_provisions` SELECT, `destruction_requests` SELECT·INSERT, `alumni_files` SELECT·DELETE(`drop_pending`). `notice-mail`은 `users` SELECT.
- ② 알려진 한계: `notice-mail`은 인증번호 메일과 같은 팀 Gmail 하루 발송 한도를 써서, 이용자가 많으면 그날 인증번호 메일이 막힐 수 있다(README에 밤에 보내라고 적었다). 한 통마다 SMTP에 새로 붙는다. Gmail이 짧은 시간에 많은 연결을 막으면 멈추고 이어 보낸다. 멈춘 사람은 실제로 받았을 수 있어(Ctrl+C, 보낸 뒤 응답 시간 초과) 이어 보내면 두 번 받을 수 있다. 주소를 읽은 뒤 보내는 몇 분 사이에 탈퇴한 사람도 받는다. `service-end`의 알림은 모든 줄을 한 통에 담는다.
- ② 남은 것(S34 ② 리뷰): 교수님 서버에 PowerShell Transcription 기록 정책이 켜져 있으면 `destruction-list`·`destruction-done`의 출력(학과·이름·학번)도 그 기록에 남는다. ①의 `--email`과 함께 이사 때 서버에서 확인한다.

### [ ] S35. 동문 정보 파일 (5-2, 6-12, 4-10) (①·② 끝남)

교수님 서버에서만 한다. 11/6 홈커밍 전에 만든다(DIFF-206, DEC-994).

- 완료 기준(시험, 가짜 7-Zip):
  - `alumni-export --department --to`: `--to`가 '@kookmin.ac.kr'로 끝나지 않으면 아무것도 하지 않고 거절한다. 한 DB 거래에서 그 학과로 `alumni_share`에 동의한 졸업생의 4-10절 항목을 읽어, CSV를 표준 입력으로 7-Zip에 넘겨 AES 256비트 `.7z`를 `ALUMNI_FILE_DIR`에 만든다. 암호 없는 파일은 디스크에 생기지 않는다. 사람별 제공 기록과 묶음 기록을 받는 주소와 함께 남기고, 한 번 쓰는 링크와 무작위 12자 암호를 화면에 한 번 보인다.
  - `GET`·`POST /api/alumni-files/{token}`: 로그인 없이. `GET`은 내려받기 버튼만 주고, `POST`가 200이면 `.7z`를 내려주고(`Content-Disposition: attachment`) 파일과 링크를 지운다(6-12절, 10/22 바뀜). 이미 내려받았거나 7일이 지났으면 404와 "이미 내려받았거나 기한이 지난 링크예요".
  - 7일 지난 파일은 내려받기 요청 때와 `destruction-list` 때, 교수님 서버의 1분 반복 작업(notify `push.tick`) 때 지운다(10/22 바뀜).
  - 첫 `alumni-export` 전에 밀린 학과 고치기 요청(S32)을 모두 처리한다. 학과가 잘못 적힌 졸업생의 정보가 다른 학과로 나가지 않게 하려는 것이다(4-10절 '받는 곳은 그 졸업생의 학과 하나', DEC-173). 이 순서를 `README.md`의 운영 순서에 적는다.
  - `.env.example`에 `ALUMNI_FILE_DIR`, `SEVEN_ZIP`.
  - 링크의 앞부분은 `APP_URL`로 만든다(base 8절). account 5-1절 표의 `alumni-export` '필요한 값'에는 `APP_URL`이 없으므로, 운영 파일에 더할지 이 작업에서 정한다.
- 파일: `konnect/account/ops.py`, `konnect/api/routers/`(내려받기), `tests/test_account_alumni_files.py`, `.env.example`
- 보안: 개인정보, 로그인 없는 경로
- 먼저 끝나야 할 것: S33, S34
- S33에서 넘김(S33 리뷰): 한 거래에서 대상 졸업생의 `users` 줄을 먼저 `FOR SHARE`로 잠근 뒤 `alumni_share` 동의를 다시 읽고 제공 기록을 넣는다. 잠그지 않으면 동의를 읽은 뒤 확정된 거두기가 제공 기록을 보지 못해, 거둔 사람의 정보가 파기 요청 없이 학과에 남는다(4-10절 DEC-224). `alumni_provisions.name`·`student_no`에 준 값(학번은 입학년도 끝 두 자리)을 넣고, `sent_to`는 소문자로 넣는다(CHECK).
- S33에서 넘김(S33 보안 재리뷰): 온보딩을 마친(이름·입학년도가 있는) 졸업생만 내보낸다. 가입 때 `alumni_share`에 동의하고 온보딩 전인 사람은 이메일만 나가 파기를 요청할 길이 없다(제공 기록의 이름·학번은 NOT NULL). 그 사람·그 학과로 처리 전 `destruction_requests` 줄이 있으면 내보내지 않는다(10/21 사용자 정함, S33 DB 재리뷰. 내보내기 질의에 NOT EXISTS). `sent_to` CHECK는 학교 도메인만 막으므로, 학교 도메인의 개인 주소를 막으려면 학과마다 누리집 공식 주소와 견준다(5-2절은 끝부분만 적었다. 명세 질문).
- S13에서 넘김: 이름과 경력의 '기타' 칸은 `=`·`+`·`-`·`@`로 시작할 수 있다. CSV에 넣을 때 그런 값과 탭·CR로 시작하는 값 앞에 `'`를 붙여 학과 직원이 엑셀로 열 때 수식으로 실행되지 않게 한다.
- 10/22 사용자 정함: ①(내려받기)과 ②(만들기, `alumni-export`)로 나눈다. ②는 `ops.py`의 `main()`에 `--email` 없는 명령 갈래가 필요해 같은 곳을 고치는 S34 ② 머지를 본 뒤 한다. 링크 앞부분은 운영 파일의 `APP_URL`이다(5-1절 표의 '필요한 값'에 더한다). `--to`는 '@kookmin.ac.kr' 끝만 보고, 학과 공식 주소인지는 운영자가 누리집에서 본다(README 운영 순서에 적는다).
- ①에서 한 것: `konnect/account/alumni.py`의 `is_live`·`take`·`drop_expired`·`file_dir`·`token_hash`와 `api/routers/alumni_files.py`. 줄의 `path`는 `ALUMNI_FILE_DIR` 안의 파일 이름이고 `alumni.NAME`(`[0-9a-f]{32}\.7z`) 모양이 아니면 읽지도 지우지도 않는다(서비스 `.env` 같은 폴더 밖 파일과 `CON.7z` 같은 장치 이름을 가리키지 않게, S35 보안 리뷰). 서비스도 그 폴더를 본다(`.env.example`). 내려받으면 확정 전에 파일을 지우고, 읽은 뒤 지우지 못하거나 줄은 있는데 파일이 폴더에 없으면 500으로 되돌려 링크가 남는다(설정을 고치면 같은 링크로 받는다, S35 재리뷰). 7일은 `created_at`부터 7×24시간이다. 404는 JSON이 아니라 글이다(학과 직원이 브라우저로 연다). 지우지 못한 7일 지난 파일은 줄을 남겨 다음에 다시 지우고 그 줄은 내주지 않는다. 이름 모양이 아닌 7일 지난 줄은 기록하고 줄만 지운다. 줄 없이 폴더에 남은 `NAME` 모양 파일도 수정 시각이 7일 지났으면 지운다(줄이 있는 이름은 줄의 `created_at`으로 본다). `ALUMNI_FILE_DIR` 값이 틀리거나, `NOTIFY_JOBS=true`인데 비면 앱이 켜지지 않는다. 값이 비면 `drop_expired`는 아무것도 하지 않는다(Vercel·개발 PC). 버튼은 누르면 잠겨 두 번째 `POST`의 404가 화면을 덮지 않는다.
- (10/22 사용자 정함, S35 리뷰) `GET`은 내려받기 버튼만 주고 `POST`가 파일을 준다(6-12절). 메일 보안 검사(Safe Links 등)·메신저 미리보기가 `GET`으로 먼저 열면 학과가 받기 전에 링크가 사라졌다. 7일 지우기는 내려받기 요청과 `destruction-list`에 더해 notify의 1분 반복 작업(`push.tick` 끝, 앞의 일이 실패해도 돈다)에서도 한다(S35 재리뷰 뒤 다시 정함). 처리방침이 '늦어도 만든 날부터 7일'이라 아무도 링크를 열지 않고 `destruction-list`를 며칠 돌리지 않아도 지워야 한다.
- 알려진 한계(S35 리뷰): 토큰이 주소에 있어 IIS·uvicorn 접속 기록에 남는다(파일에는 암호가 있다). 다운로드 관리자(IDM 등)가 브라우저 요청을 끊고 `POST`를 다시 보내면 두 번째는 404일 수 있다(확인하지 못함). 카카오톡·Teams 같은 앱 안 브라우저는 파일 받기를 브라우저에 넘기며 `POST`를 다시 보내거나 받기에 실패할 수 있어, 버튼을 누른 뒤 링크가 사라질 수 있다(확인하지 못함). 요청 횟수 제한이 없어 토큰의 무작위성만이 막는다. `drop_expired`는 지우지 못한 이름을 돌려주지 않고 기록만 남긴다(`destruction-list`에 보일지는 S34 ②에서 정한다).
- ②로 넘김: 토큰은 `secrets.token_urlsafe(32)`(128비트 이상)로 만들고 해시는 `alumni.token_hash`, 폴더는 `alumni.file_dir()`이다. 파일 이름은 `secrets.token_hex(16) + ".7z"`로 만든다(`alumni.NAME`이 이 모양만 받는다). `alumni_files.path`에 이름만 넣는다. 7z를 만든 뒤 DB 거래가 실패하면 그 파일을 바로 지운다(줄 없는 파일은 `drop_expired`가 수정 시각으로 7일 뒤에야 지운다). 운영 명령도 시작할 때 `file_dir()`로 폴더를 본다. README 운영 순서에 적을 것: `ALUMNI_FILE_DIR`에 서비스 계정(IIS·uvicorn)과 운영자 Windows 계정 모두 '수정' 권한을 주고 하위 파일이 물려받게 한다(아니면 내려받기가 늘 500). 운영 파일과 교수님 서버 서비스 `.env`의 `ALUMNI_FILE_DIR`이 같은 폴더인지 이사 때 본다(다른 폴더면 내려받기가 500이고 7일 지우기가 '폴더에 없다' 오류를 남긴다). 서버의 '이전 버전'(VSS)·백업이 `ALUMNI_FILE_DIR`을 담으면 지운 파일이 7일을 넘겨 남으므로 그 폴더를 백업에서 빼는지 이사 때 본다(S35 보안 재리뷰). 링크 메일에 '링크를 다른 곳에 붙여 넣지 마세요'와 'PC 브라우저에서 여세요'(앱 안 브라우저 한계)를 적는다.
- ②로 넘김(10/22 사용자 정함, S35 보안 재리뷰): 파기 요청(`request_destruction`, 탈퇴·해지·동의 거두기)과 `fix-department`가 같은 거래에서 그 학과의 받기 전 `alumni_files` 줄과 파일을 지운다(`alumni.py`에 함수 하나). 받기 전에 동의가 없어졌거나 파기 메일이 먼저 나간 파일을 학과가 받지 않게 하려는 것이다(4-10절 DEC-224 '빠짐없이'). 묶음 번호가 없어 그 학과의 받기 전 파일 전부를 지우고, 운영팀에는 다시 내보내라고 알린다. `delete.py`·`ops.py`를 고치므로 ②(`ops.py`를 고치는 때)에 한다. 파일은 ②가 생겨야 만들어지므로 그 전에는 새는 길이 없다.
- 10/22 사용자 정함(② 시작 때): ②를 다시 나눈다. ②는 `alumni.py`의 `export`·`drop_pending`과 파기 요청·학과 고치기 연결이고, ③은 `ops.py` `main()`의 `alumni-export` 명령, 운영 파일의 `APP_URL`, README 운영 순서다. S34 ②가 작업 중이라 같은 `main()`을 고치지 않으려는 것이다. ③은 S34 ② 머지 뒤에 한다.
- ②에서 한 것: `alumni.export(conn, department, to)`는 `--to`를 다듬고 소문자로 바꿔 제공 기록 CHECK와 같은 모양(`alumni.TO`)만 받고, 학과 이름은 `departments.py`에 있어야 한다(`ExportRefused("bad_to"|"bad_department")`). 그 학과 졸업생의 `users` 줄을 `FOR SHARE`로 잠근 뒤 사람마다 `read_me`로 동의를 다시 읽고(동의하지 않은 경력 칸은 비어 있다), 온보딩을 마쳤고 이름·입학년도가 있고 그 학과로 처리 전 파기 요청 줄이 없는 사람만 넣는다. 보낼 사람이 없으면 아무것도 만들지 않고 `None`이다. 묶음 기록(`fields`는 `alumni.HEADER`), 사람별 제공 기록, `alumni_files` 줄을 넣은 뒤 맨 끝에 CSV를 표준 입력으로 `SEVEN_ZIP`에 넘겨 `-t7z -mhe=on -p<암호> -si<학과>.csv`로 만든다. 7-Zip이 실패하면 남은 파일을 지우고, 암호가 든 명령 줄을 잇지 않은 `RuntimeError`로 멈춘다. `{token, password, count, name}`을 돌려준다. `drop_pending(conn, departments)`는 그 학과들의 `alumni_files` 줄을 지우고, `ALUMNI_FILE_DIR`이 있으면 파일도 지운 뒤 지운 학과를 돌려준다. `request_destruction`이 새 줄을 올린 학과로 부르고(줄의 `file_dropped`), `alert_destruction`은 그 줄 끝에 '(받기 전 동문 파일을 지웠다. 다시 내보낸다)'를 붙인다. `fix_department`는 제공 기록이 있는 학과로 부르고 기록(log)만 남긴다.
- ② 정한 것(10/22 사용자 정함): CSV 칸은 이름, 학과, 학번, 지금 상태, 업종, 직무, 연차, 이전 업종, 이전 직무, 구글 이메일 순서다. '기타'는 적은 글을 넣고, 직무 둘은 '·'로 잇는다. 엑셀이 한글을 읽게 UTF-8 BOM을 붙인다. 운영 파일에 `ALUMNI_FILE_DIR`이 없어도 링크 줄은 지운다(남은 파일은 `drop_expired`가 수정 시각으로 7일에 지운다). 암호는 명세대로 `-p<암호>`로 넘긴다.
- ② AI가 정함: 암호 12자는 전화로도 알리므로 헷갈리는 0·O·1·l·I를 뺀 글자로 만든다(`alumni.LETTERS`). `SEVEN_ZIP`은 절대 경로의 파일만 받는다(상대 이름이면 Windows가 지금 폴더를 먼저 찾는다). 받는 학과 졸업생을 `users.department`로 골라 잠근다. 동의 줄의 학과는 학과 고치기 때 거둠 줄로 끊기므로 지금 학과와 같다.
- ② 알려진 한계: 7-Zip이 도는 동안 서버 관리자 계정은 프로세스 목록에서 암호를 볼 수 있다. `drop_pending`이 파일을 지운 뒤 거래가 되돌려지면 줄만 돌아와 그 링크는 500이다(실패한 일을 다시 한 뒤 다시 내보낸다). 받기 전 파일을 지운 학과는 `fix-department`에서 기록(log)으로만 남는다. 동시에 거두는 경우의 잠금 순서는 시험으로 재현하지 않았다. CSV 수식 막기(`'` 붙이기)는 학과 직원이 엑셀에서 저장한 뒤 다시 열면 풀릴 수 있다(OWASP CSV Injection, S35 리뷰).
- ③으로 넘김: `alumni-export --department --to` 명령은 `alumni.file_dir()`·`alumni.seven_zip()`으로 먼저 보고, `export`가 돌려준 값으로 링크(`APP_URL` + `/api/alumni-files/<token>`)와 암호를 화면에 한 번 보인다. 확정이 실패하면 `file_dir() / name`을 바로 지운다. `fix-department`가 받기 전 파일을 지운 학과를 화면에 보인다. account 5-1절 표의 `alumni-export` '필요한 값'에 `APP_URL`을 더한다(명세 고치기). README 운영 순서에 첫 `alumni-export` 전에 밀린 학과 고치기를 처리할 것, `--to`가 학과 공식 주소인지 누리집에서 볼 것, 파일을 지웠다는 알림을 받으면 다시 내보낼 것, 위 '②로 넘김'의 폴더 권한·같은 폴더·백업·링크 메일 문구를 적는다.

### [x] S36. 프로필 사진 (6-10, 3-8)

2026-11-06 0시에 켜진다(account 2절 11/5).

- 완료 기준(시험):
  - `PUT /api/me/photo`: 본문은 그림 그대로(multipart를 쓰지 않는다). 파일 앞 바이트로 JPEG·PNG를 확인하고(아니면 400 `bad_image`), 5MB를 넘으면 413 `too_large`. 응답 `{"photo_url": "/api/users/{id}/photo?v=…"}`(주소 앞부분 없이).
  - `DELETE /api/me/photo` → `{"photo_url": null}`. `GET /api/users/{id}/photo`는 그림, 사진이 없으면 404.
  - 2026-11-06 전에는 셋 다 403 `not_yet`(AI가 정함: 6-10절 표가 API를 가르지 않는다).
  - (10/26 사용자 정함) `PUT`·`DELETE`는 쿼리 `me_id`(필수 정수)를 받는다. 세션의 사용자와 다르면 409 `account_changed`, 빠졌거나 정수가 아니면 422이고, 이 확인이 `not_yet`과 본문 읽기보다 먼저다(결정 기록 `2026-10-26-photo-me-id.md`, `me.py`의 `_same_account`·`_photo_body`). `image_body`는 참여 인증 사진(S54)도 쓰므로 그 안에는 넣지 않았다. 시험: 다른 번호는 그림·그림 아님·5MB 넘는 본문 모두 409이고 파일·`photo_url`이 그대로, 번호 없음·글자·참거짓·1.5는 422, 11/6 전에도 409·422가 403보다 먼저, 로그인 없으면 번호가 없어도 401.
  - 파일은 `PHOTO_DIR`에 두고, `delete_user`가 사진 파일을 지운다(4-8절 4단계).
  - `.env.example`에 `PHOTO_DIR`.
  - (F43 보안 리뷰) 화면은 사진을 다시 그려 EXIF(찍은 위치 등)를 빼지만(시안과-다른-것 79번), API를 바로 부르면 원본이 저장되어 남에게 보인다. 서버에서도 뺄지 정한다. 사진 응답은 확인한 형식의 `Content-Type`으로 고정하고 `X-Content-Type-Options: nosniff`를 붙인다(앞 바이트 검사만으로는 그림에 섞은 HTML을 막지 못한다).
  - 사진 응답의 캐시를 정한다. S1은 `/api` 응답에 모두 `Cache-Control: no-store`를 붙이므로, `?v=`로 주소가 바뀌는 사진을 캐시하려면 이 응답만 따로 정한다(사진도 개인정보다). S1 미들웨어(`api/main.py`)는 경로가 붙인 `Cache-Control`도 덮어쓰므로 미들웨어부터 고친다(S1 리뷰).
- 파일: `konnect/api/routers/me.py`, `konnect/account/delete.py`, `konnect/account/profile.py`, `konnect/api/main.py`, `tests/test_api_me.py`, `tests/test_api_common.py`, `.env.example`
- 보안: 외부 입력(파일), 개인정보
- 먼저 끝나야 할 것: S17
- 정한 것(10/21 사용자 정함): EXIF는 서버에서 빼지 않는다. 화면이 다시 그려 빼고(시안과-다른-것 79번), 원본이 남는 것은 본인이 API를 바로 부를 때뿐이다. 사진 응답도 다른 `/api` 응답처럼 `no-store`다(미들웨어를 고치지 않는다). 화면이 1024px JPEG로 줄여 올리므로 200명 규모에서는 다시 받아도 된다고 봤다(결정 기록 `2026-10-22-profile-photo-handling.md`).
- 리뷰에서 고친 것(10/22 사용자 확인): 본문을 읽기 전에 로그인 확인의 거래를 확정해 DB 연결을 돌려준다(느린 업로드로 연결 묶음이 바닥나지 않게). 파일 이름 가운데 값을 짐작할 수 없게 하고 GET은 `v`가 맞을 때만 준다(사람 번호를 차례로 넣어 모든 사진을 받지 못하게). GET은 파일을 통째로 읽고 바로 닫는다(Windows는 열린 파일을 지우지 못한다). `delete_user`는 `PHOTO_DIR`의 `{사람 번호}.*`를 모두 지운다(지우지 못하고 남은 옛 사진). `PHOTO_DIR`이 없는 폴더면 멈춘다. 11/6 전 `photo_url`은 날짜로도 가린다. `Cross-Origin-Resource-Policy: same-origin`을 붙인다. 재리뷰: `PHOTO_DIR` 값이 있으면 앱을 켤 때 폴더를 본다(틀리면 사진이 없는 사람의 탈퇴·해지까지 모두 500이다). 본문 전에 확정하는 줄을 시험으로 지킨다.
- 알려진 한계(S36 보안 리뷰): 앞 바이트만 보므로 API를 바로 부르는 회원은 너비·높이를 아주 크게 적은 그림(압축 폭탄)이나 그림이 아닌 5MB를 올릴 수 있다. 그런 사진을 보는 사람의 브라우저가 느려지거나 멈출 수 있지만, 올리려면 회원이 API를 바로 불러야 하고 그 계정은 해지할 수 있어 막지 않았다. 막으려면 PNG IHDR·JPEG SOF의 크기를 읽어 400으로 거른다. 본문 읽기에는 시간 상한이 없다. 느린 업로드는 DB 연결을 쥐지 않고 소켓 하나와 메모리 5MB까지만 쥔다(막으려면 오류 코드를 새로 정한다). 사진 GET은 파일을 통째로 메모리에 올린다(화면이 올리는 사진은 100~300KB, 200명 규모).
- 넘김: S54는 본문 받기·검사에 `routers/me.py`의 `image_body`를 쓰고, `PUT /api/reviews/{id}/proof`도 `api/main.py` `BodyLimit`(S37, 64KB)에서 뺀다. 지금은 `PUT /api/me/photo`만 뺀다. `image_body`는 본문을 받기 전에 그때까지의 거래를 확정하므로, S54는 리뷰 줄 잠금과 `not_mine`·`already_verified` 검사를 본문을 받은 뒤 경로 안에서 한다. 운영 명령 설정 파일(S34)에도 `PHOTO_DIR`이 있어야 해지가 사진을 지운다(5-1절 표). 운영 명령도 시작할 때 `PHOTO_DIR` 값이 있으면 `profile.photo_dir()`로 폴더를 본다(틀리면 해지가 모두 멈춘다). 교수님 서버에는 `PHOTO_DIR` 폴더를 웹 폴더 밖에 미리 만든다(서버가 만들지 않는다).

## community·notify 바닥

community·notify가 쓰는 programs 함수와 두 모듈의 테이블이다. 테이블은 개발 DB에 10/23, Supabase에 10/25까지 만든다(base 6-4절, community 7절, notify 7절). 10/26 0시 전이라 Supabase 적용은 '개발자 확인' 줄의 첫 방법(개발 담당이 직접 `alembic upgrade head`)이다.

### [x] S38. programs가 다른 모듈에 주는 함수 (programs 8절)

community·notify는 `notices`의 `rep_id`·`series_key`·`posted_at`·`fetched_at` 말고는 programs 테이블을 직접 읽지 않고 이 함수로 받는다(programs 8절).

- 완료 기준(시험):
  - ① `brief(conn, ids)`: 식별자마다 `id`, `title`, `category`(키), `dept`, `posted_at`, `apply_end`(6-1절 모양, 모르면 `None`), `closed`(4-2절), `saved_count`.
  - ① `visible_ids(conn, user, ids)`: 사람 번호 `user`에게 보이는 것만 준다(화면에서 뺀 공지, 내국인·졸업생에게 한국어·문화를 뺀다, 4-1·4-2절). 거르기는 S23의 `read`와 같은 규칙을 써서 목록과 어긋나지 않게 한다.
  - ② `verdicts(conn, user, ids)`: 식별자마다 6-2절 `verdict`와 같은 값. S24·S25의 판정 함수를 그대로 부른다(S28의 'S24에서 넘김').
  - ② `saved_plans(conn, user_id)`: 담은 것 전부(마감이 지난 것 포함, 지금의 대표 식별자)를 8절 줄 모양으로. 대표 찾기·마감 지남·할 일 글자 맞추기는 `my_saved`·S26과 같은 함수로 한 번만 한다.
  - 시험: 졸업생에게 한국어·문화가, 모두에게 화면에서 뺀 공지가 `visible_ids`에서 빠진다. 대표가 바뀐 뒤에도 담은 것이 지금 대표 하나로 나온다. `verdicts`가 상세 API의 판정과 같다.
- 파일: `konnect/programs/query.py`, `tests/test_programs_query.py`
- 먼저 끝나야 할 것: ① S23, ② S25, S26
- ①은 community(S41)가, ②는 notify(S57 ②)가 기다린다.
- S29에서 넘김(보안 리뷰): `visible_ids`는 `query._shown`(S29가 `read`에서 뺀 보이는 공지 조건)을 쓰고, 신분은 pick처럼 졸업생이면 유학생이 아닌 것으로 본다. 그래야 pick 목록과 기준이 어긋나지 않는다. pick에서 거르는 것은 보여 주기일 뿐이므로 community의 `PUT /api/me/activities`는 받은 식별자를 `visible_ids`로 다시 걸러 404를 낸다(화면을 거치지 않고 아무 식별자나 보낼 수 있다).

### [x] S39. community 테이블 (community 7절)

7절 표의 테이블을 만든다. `career_checks`는 경력 확인(11/6 뒤)을 만들 때 더한다(3-17절). `review_proofs`는 11/6부터 쓰지만 10/26부터는 DB에 직접 접속하지 않으므로 지금 만든다('개발자 확인' 줄).

- 완료 기준(시험):
  - 칸은 7절 표대로다. `program_id`는 `notices.id`, 사람 칸은 `users.id`를 가리킨다. 계정 쪽 연쇄 삭제는 걸지 않는다(탈퇴는 S53의 `forget_user`가 `users` 줄보다 먼저 지운다, S22와 같다). 리뷰·대화에 딸린 줄(`chat_messages.request_id`, `review_helpful`·`review_proofs`의 `review_id`)은 `ON DELETE CASCADE`, `reports`의 `review_id`·`request_id`는 `ON DELETE SET NULL`이다. 10/21 사용자 정함: 5절 운영 문장의 `DELETE FROM reviews`가 도움이 됐어요·인증 사진에 막히지 않게 리뷰에 딸린 둘도 함께 지운다. `reviews.hold_id`(`objection_holds.id`)와 `chat_requests`의 `*_read_id`(`chat_messages.id`)는 번호만 두고 가리키지 않는다(같은 날 정함, 결정 기록 `2026-10-21-community-delete-cascade.md`).
  - 값 검사: `reviews.score` 1~5, `chat_requests.status`·`from_state`·`to_state`, `chat_messages.side`, `reports.kind`는 7절의 값만 받는다.
  - 색인은 자주 읽는 쪽(리뷰의 `program_id`·`user_id`, 대화 요청의 `from_user`·`to_user`, 글의 `request_id`)만 둔다. 더 필요한지는 10/24 QA에서 잰다.
  - 시험(`test_tables_community.py`): 대화 요청을 지우면 그 글이 함께 지워지고, 신고 줄은 남되 번호 칸이 빈다. 개발 DB에서 `alembic upgrade head`·`check`·`downgrade`가 된다.
- 파일: `konnect/core/tables/community.py`, `migrations/versions/…`, `tests/test_tables_community.py`
- 개발자 확인: `backend/migrations/`
- 먼저 끝나야 할 것: S22
- Supabase: 10/25까지 S40과 함께 적용하고, anon 키로 읽히지 않는 것을 본 뒤 `[x]`로 바꾼다(S22와 같다).
- Supabase 적용: 10/22 끝남(개발 담당). 표 7판을 `alembic upgrade head`로 올렸다(판 `61c14cc54de9`). `konnect_app`의 읽기·쓰기·지우기 권한을 보고, Data API가 꺼진 것과 anon 키로 읽히지 않는 것을 봤다.

### [x] S40. notify 테이블 (notify 7절)

- 완료 기준(시험):
  - `alerts`, `push_subs`, `chat_viewing`을 7절 표대로 만든다. 세 테이블의 `user_id`는 계정이 지워지면 함께 지운다(`ON DELETE CASCADE`). `alerts.msg_id`(`chat_messages.id`)와 `chat_viewing.request_id`(`chat_requests.id`)도 그 줄이 지워지면 함께 지운다. `push_subs.endpoint`는 유일하다. 색인은 `push_subs(user_id)`, `chat_viewing(until)`.
  - 만든 때·누른 때 칸을 두지 않는다(7절, account PLAN-445).
  - 시험(`test_tables_notify.py`): 글을 지우면 그 `msg:` 알림 줄이 없다. 같은 `endpoint`를 두 번 넣을 수 없다. `upgrade head`·`check`·`downgrade`가 된다.
- 파일: `konnect/core/tables/notify.py`, `migrations/versions/…`, `tests/test_tables_notify.py`
- 개발자 확인: `backend/migrations/`
- 먼저 끝나야 할 것: S39
- Supabase: S39와 같다.
- Supabase 적용: 10/22 끝남(개발 담당). 표 7판을 `alembic upgrade head`로 올렸다(판 `61c14cc54de9`). `konnect_app`의 읽기·쓰기·지우기 권한을 보고, Data API가 꺼진 것과 anon 키로 읽히지 않는 것을 봤다.

## community 줄

community 명세(`docs/planning/spec/community.md`)의 서버다. 규칙은 새 폴더 `backend/konnect/community/`에, API는 `api/routers/`의 `reviews.py`·`chat.py`·`community.py`에 둔다(9절). 시험은 시험 안에서 만든 가짜 공지·가짜 계정, 가짜 SMTP를 쓰고, notify 함수는 가짜로 바꿔 부른 횟수만 센다(10절).

- 여러 작업에 걸친 규칙:
  - 사람 칸은 account `public_profile`로 만든다(4-1절, 6-1절 `person`). 익명 요청을 받은 사람에게 주는 응답에는 보낸 사람의 `id`·이름·학과·학번·사진을 넣지 않는다(`{"anon": true}`). 탈퇴한 사람은 `null`이다.
  - 프로그램 칸은 programs `brief`, 보이는지는 `visible_ids`다(S38). 보이지 않는 프로그램의 화면 API는 404 `program_not_found`다.
  - `/api/me/…` 경로는 account `me.py`보다 먼저 등록하고, `/api/programs/{id}/…`는 programs 라우터와 겹치지 않게 `{id}`를 정수로 받는다(9절).
  - 수(점수, 리뷰 수, 평균, 응답 정보)는 저장하지 않고 읽을 때 센다(7절).

### [x] S41. 묶음과 참여한 활동 (4-2, 6-10)

- 완료 기준(시험):
  - `groups.py`: 프로그램 식별자로 지금의 대표(`rep_id`)를, 대표의 `series_key`로 묶음을 찾는다. 묶음을 이름으로 보일 때는 보는 사람의 `visible_ids`로 거른 대표 가운데 게시일이 가장 늦은 것이다(4-2절, pick과 같은 순서, 2026-10-21 개발자 정함). `series_key`를 처음부터 읽으므로 11/4 묶기(collect) 뒤에 따로 할 일이 없다(2절 11/4).
  - 참여한 활동 = 고른 것(`activity_picks`) + 리뷰를 쓴 것(숨긴 리뷰 포함) + 받은 대화 요청(기타 질문과 차단으로 숨긴 요청 빼고)이고 같은 묶음은 하나다(4-2절). 묶음의 사람(3-7절 목록의 줄, 6-2절 `people_count`)도 여기서 고른다. 보는 사람 자신과 탈퇴한 사람은 없다.
  - `GET /api/me/activities`, `PUT /api/me/activities`(6-10절). 보이지 않는 프로그램이 있으면 404.
  - (10/26 추가, 결정 기록 `2026-10-26-activities-me-id.md`) `PUT /api/me/activities {"me_id", "program_ids"}`: `me_id`가 세션의 사용자와 다르면 아무것도 바꾸지 않고 409 `account_changed`다. 이 확인이 `users` 줄을 잠그기 전이고 보이지 않는 프로그램의 404보다 먼저다. `me_id`가 빠졌거나 정수가 아니면 422. 시험(`test_api_community.py`): 다른 계정의 번호면 보이지 않는 프로그램을 같이 보내도 409이고 두 계정의 고른 것이 그대로이며, `me_id`가 없거나 `"번호"`·`true`·`null`·번호에 0.5를 더한 값·`5.0` 꼴이면 422이고 저장되지 않는다. 로그인이 없으면 번호가 없어도 401.
  - 시험(10절 '참여한 활동'): 셋이 합쳐지고 같은 묶음은 하나다. 같은 `series_key`의 다른 해 공지는 같은 묶음이다. 같은 묶음에 더 늦은 한국어·문화 대표가 있어도 내국인에게는 보이는 대표의 이름이 나온다.
- 파일: `konnect/community/groups.py`, `konnect/api/routers/community.py`, `konnect/api/main.py`, `tests/test_community_groups.py`, `tests/test_api_community.py`, `docs/repo-structure.md`(`community/` 폴더, 라우터 목록)
- 먼저 끝나야 할 것: S38 ①, S39
- S38에서 넘김(리뷰): `brief`는 받은 식별자마다가 아니라 지금 대표마다 한 줄이고(`id`는 대표), 화면에서 뺀 공지는 줄이 없다. 그래서 적어 둔 옛 식별자로 결과를 찾지 말고 대표로 맞춘 뒤 찾고, 줄이 없는 프로그램은 보이지 않는 것으로 다룬다. `PUT /api/me/activities` 본문의 식별자는 `ProgramId`와 같은 범위와 개수 상한을 둔다(PostgreSQL bigint 밖의 정수는 `visible_ids`에서 500).

### [x] S42. 리뷰 쓰기·고치기·지우기와 리뷰 하나 (4-3, 6-4, 6-5)

- 완료 기준(시험):
  - `POST /api/reviews`, `PATCH /api/reviews/{id}`, `DELETE /api/reviews/{id}`, `GET /api/reviews/{id}`(6-4·6-5절 모양과 오류 표).
  - 한 묶음에 한 사람 하나: 두 번째는 409 `review_exists`와 그 리뷰 번호·`hidden`. 값이 4-3절 범위 밖이면 422. 남의 리뷰를 고치거나 지우면 403 `not_mine`, 숨긴 리뷰를 고치면 403 `hidden_review`.
  - 다 채운 리뷰: 팁을 비우면 `complete`만 거짓이 되고, 다시 채워도 `completed_at`은 처음 그대로다.
  - 조회수: 쓴 사람 밖의 사람이 열 때마다 1 늘고, 누가 열었는지 남기지 않는다. 남의 숨긴 리뷰와 지운 리뷰는 404 `review_not_found`다.
  - 지우기: 리뷰와 도움이 됐어요를 지운다. 처리 전 신고(`reports.done_at`이 빈 값)가 있으면 `deleted_at`만 적어 모두에게 지운 것처럼 다룬다(화면·수·'한 활동에 하나'). 시험: 처리 끝남을 적고 5절 문장을 돌리면 리뷰가 없고, 신고 줄은 `review_id`가 빈 채 남는다.
  - (10/31 추가, 결정 기록 `2026-10-31-review-me-id.md`) `DELETE /api/reviews/{id}`는 쿼리 `me_id`(필수 정수)를 받는다(`SameAccount`). 세션의 사용자와 다르면 리뷰를 보기 전에 409 `account_changed`이고 리뷰가 그대로다(404·403 `not_mine`보다 먼저). `me_id`가 없거나 정수가 아니면 422, 로그인이 없으면 번호가 없어도 401. 시험(10절 '지우기·도움이 됐어요·신고의 `me_id`').
  - (10/31 추가, 결정 기록 `2026-10-31-review-me-id.md`) `POST /api/reviews`·`PATCH /api/reviews/{id}`는 본문 `me_id`(필수 정수)를 받는다(`New`·`Edit`의 칸). 세션의 사용자와 다르면 프로그램·리뷰를 보기 전에 409 `account_changed`이고 리뷰가 그대로다(404·403 `not_mine`보다 먼저, 없는 프로그램도 같다). `me_id`가 없거나 정수가 아니면 422, 로그인이 없으면 번호가 없어도 401. 시험(10절 '쓰기·고치기·증빙 사진의 `me_id`'): `tests/test_api_reviews.py`. 이미 있는 시험은 요청에 `me_id`만 더했다.
- 파일: `konnect/community/reviews.py`, `konnect/api/routers/reviews.py`, `konnect/api/main.py`, `tests/test_community_reviews.py`, `tests/test_api_reviews.py`
- 먼저 끝나야 할 것: S41

### [x] S43. 참여 리뷰 목록, 상세 요약, 내 리뷰, 도움이 됐어요 (6-2, 6-3, 6-6, 6-8)

- 완료 기준(시험):
  - `GET /api/programs/{id}/experience`(6-2절. `people_count`는 S41 묶음의 사람 수라 리뷰가 없어도 0이 아닐 수 있다. `tip`은 3-1절의 팁 한 줄), `GET /api/programs/{id}/reviews`(6-3절. 묶음의 리뷰 전부를 3-2절 순서로, `my_review_id`·`my_review_hidden`), `GET /api/me/reviews`(6-8절. 숨긴 것도 `hidden: true`).
  - `PUT`·`DELETE /api/reviews/{id}/helpful`(6-6절): 두 번 눌러도 1, 취소하면 0. 자기 리뷰는 403 `own_review`, 숨긴 리뷰는 403 `hidden_review`.
  - 시험(10절 '숨김'): 숨긴 리뷰는 남의 목록·평균·수에 없다. 숨긴 리뷰뿐인 묶음에서는 `my_review_hidden`이 참이다.
  - (10/31 추가, 결정 기록 `2026-10-31-review-me-id.md`) `PUT`·`DELETE …/helpful`도 쿼리 `me_id`(필수 정수)를 받는다(`SameAccount`). 세션의 사용자와 다르면 리뷰를 보기 전에 409 `account_changed`이고 도움이 됐어요 줄이 그대로다(403 `own_review`·404보다 먼저). `me_id`가 없거나 정수가 아니면 422, 로그인이 없으면 번호가 없어도 401. 시험(10절 '지우기·도움이 됐어요·신고의 `me_id`').
- 파일: `konnect/community/reviews.py`, `konnect/api/routers/reviews.py`, 시험
- 먼저 끝나야 할 것: S42
- S42에서 넘김(리뷰): 리뷰의 프로그램이 쓴 사람에게 보이지 않게 되면(화면에서 뺀 공지, 유학생이 졸업생이 되어 한국어·문화) S42의 `GET /api/reviews/{id}`가 쓴 사람에게도 404 `program_not_found`여서, 화면에서 그 리뷰를 열어 지울 길이 없다(`DELETE`는 보이는지 보지 않는다). `GET /api/me/reviews`에 그런 리뷰를 넣을지와 함께 정한다. → 넣지 않는다(10/21 사용자 결정). 4-2절대로 보이지 않는 프로그램은 빼고, 지울 길이 없는 것은 community 11절 알려진 한계에 적었다.

### [x] S44. 신고 (4-9, 6-7)

- 완료 기준(시험):
  - `reports.py`의 신고 함수 하나를 리뷰(`POST /api/reviews/{id}/report`)와 대화(S47의 `…/report`)가 같이 쓴다. `reports`에 한 줄을 넣고 팀 Gmail로 4-9절 제목·본문의 메일 한 통을 보낸다(account `mail.send_team`). 메일을 보내지 못해도 204다.
  - 같은 사람이 같은 대상을 처리 전에 다시 신고하면 줄·메일을 더 만들지 않는다.
  - 시험(10절 '신고'): 메일 제목·본문에 리뷰·대화 내용과 이름이 없다.
  - (10/31 추가, 결정 기록 `2026-10-31-review-me-id.md`) `POST /api/reviews/{id}/report`도 쿼리 `me_id`(필수 정수)를 받는다(`SameAccount`). 세션의 사용자와 다르면 리뷰를 보기 전에 409 `account_changed`이고 신고 줄·신고 메일이 그대로다(내 리뷰라 204이던 요청도 409). `me_id`가 없거나 정수가 아니면 422, 로그인이 없으면 번호가 없어도 401. 시험(10절 '지우기·도움이 됐어요·신고의 `me_id`').
- 파일: `konnect/community/reports.py`, `konnect/api/routers/reviews.py`, `tests/test_community_reports.py`, `tests/test_api_reviews.py`
- 보안: 바깥으로 보내는 메일(내용·이름을 넣지 않는다)
- 먼저 끝나야 할 것: S42
- 10/21 개발자 정함(리뷰): 같은 사람이 24시간에 5건을 넘게 신고하면 줄만 넣고 메일은 보내지 않는다(팀 Gmail 하루 한도). 내 리뷰 신고는 줄·메일 없이 204. 연달아 누름은 `users` 줄 잠금으로 막는다(마이그레이션 없음). AI가 정함: 보이지 않는 프로그램의 리뷰는 404 `program_not_found`.
- S39에서 넘김: `reports`에 (신고한 사람, 대상) 처리 전 유일 제약이 없다. 연달아 두 번 눌러도 줄·메일이 하나이게 하려면 확인과 넣기 사이를 잠그거나 부분 유일 색인(`WHERE done_at IS NULL`)을 더한다(마이그레이션이면 '개발자 확인'). `reports.review_id`·`request_id`·`activity_picks.program_id` 색인은 10/24 QA에서 잰다(S39 리뷰 낮음).

### [x] S45. 대화 요청과 건 상태 (4-4 '건 상태', 6-13)

- 완료 기준(시험):
  - `chat.py`의 건 상태 함수 하나(보내는 사람, 받는 사람, 묶음 또는 기타 질문 → `none`·`pending`·`declined`·`connected`·`blocked`)를 선배 목록·사람 프로필·대화 요청 창의 칩·채팅이 같이 쓴다(4-4절).
  - `POST /api/chat`(6-13절): 졸업생이 보내면 403 `alumni_cannot_request`, 자기에게 400 `self`, 받는 사람의 참여한 활동이 아닌 주제 400 `bad_topic`, 같은 건에 끝나지 않은 요청이 있으면 409 `already_requested`(익명이어도), 내가 차단한 사람 409 `blocked_by_me`. 첫 질문은 첫 글로 저장한다.
  - (10/27 추가, 결정 기록 `2026-10-27-chat-send-me-id.md`) `POST /api/chat {"me_id", …}`: `me_id`가 세션의 사용자와 다르면 아무것도 읽거나 저장하지 않고 409 `account_changed`다. 이 확인이 403·400·404 검사보다 먼저이고 notify도 부르지 않는다. `me_id`가 빠졌거나 정수가 아니면 422. 시험(community 10절, `test_api_chat.py`): 다른 계정의 번호면 자기에게 보내는 요청도 409이고 요청이 저장되지 않으며 notify 호출이 없고, `me_id`가 없거나 `"번호"`·`true`·`null`·번호에 0.5를 더한 값·`5.0` 꼴이면 422이고 저장되지 않는다. 로그인이 없으면 번호가 없어도 401.
  - 나를 차단한 사람에게 보내면(실명은 사람 단위 차단, 익명은 그 선배의 `anon_only` 차단) 똑같이 201 `pending`이고 `silent`로 둔다. 보낸 쪽에는 24시간 동안 `pending`, 그 뒤 `declined`다(12절 질문 3·4). 시험은 `chat_blocks` 줄을 직접 넣는다(차단 API는 S48).
  - notify: 저장한 뒤 `request_received`를 한 번 부르고, `silent`면 부르지 않는다. 첫 질문에는 `message_sent`를 부르지 않는다.
  - 시험(10절 '대화 요청'): 다른 활동이면 같은 선배에게도 된다. 보낸 쪽이 나간 뒤에는 같은 건으로 다시 되고 새 방이 생긴다.
- 파일: `konnect/community/chat.py`, `konnect/api/routers/chat.py`, `konnect/api/main.py`, `tests/test_community_chat.py`, `tests/test_api_chat.py`
- 보안: 개인정보(익명 요청의 보낸 사람)
- 먼저 끝나야 할 것: S41, S56
- S56에서 넘김: notify의 대화 함수는 보내지 않고 보낼 알림(dict)을 돌려준다(10/22 사용자 정함, 8-1절의 `-> None`과 다르다). 경로는 `background.add_task(push.deliver, alerts.request_received(...))`로 확정·응답 뒤에 보낸다(리뷰 신고 메일과 같다). 거래 안에서 보내면 알림 서버를 기다리는 동안 잡은 줄을 놓지 않고, 되돌려진 요청의 알림이 나간다(S56 리뷰).
  - → S45가 먼저 머지돼 S56 PR에서 이었다: `chat.ask`가 (번호, 알림)을 주고 `POST /api/chat`이 `background.add_task(push.deliver, …)`로 보낸다. S45의 자리 함수(`request_received`가 아무것도 하지 않음)는 지웠다.

### [x] S46. 대화방과 채팅 목록 (6-14, 6-15, 6-16, 4-4 '읽음'·'글', 4-11)

- 완료 기준(시험):
  - ① `GET /api/chat/{id}?me_id=&after=`(6-15절): `after` 뒤 글만 담고 나머지 칸은 늘 준다. 받을 때마다 내 읽은 위치를 옮긴다. 쿼리 `me_id`(필수 정수, `SameAccount`)가 세션의 사용자와 다르면 방을 보기 전에 409 `account_changed`이고 읽은 위치도 `chat_viewing`도 옮기지 않는다(2026-11-01 개발자가 정함, `test_api_chat.py`의 `test_room_other_account_is_409_and_reads_nothing`). 숨긴 글은 `text`가 빈 값이다. 내가 나간 방·낄 수 없는 방은 404 `room_not_found`. 열 때와 `after`로 물을 때마다 notify `chat_viewing`을 부른다(4-11절).
  - ① `POST /api/chat/{id}/messages`(6-16절): 수락됐고 두 사람 모두 방에 있을 때만, 아니면 409 `room_closed`. 저장한 뒤 notify `message_sent`를 부른다(`from_senior`는 글쓴이가 요청을 받은 쪽인지).
  - (10/27 추가, 결정 기록 `2026-10-27-chat-send-me-id.md`) `POST /api/chat/{id}/messages {"me_id", "text"}`: `me_id`가 세션의 사용자와 다르면 아무것도 읽거나 저장하지 않고 409 `account_changed`다. 이 확인이 404 `room_not_found`·409 `room_closed`보다 먼저이고 notify도 부르지 않는다. `me_id`가 빠졌거나 정수가 아니면 422. 시험은 위 `POST /api/chat`과 같다(닫힌 방·없는 방이어도 409, 글이 저장되지 않음).
  - ② `GET /api/chat`(6-14절): `rooms`·`received`·`sent`, 묶음마다 마지막 글이 최근인 순, `unread`, `ended`, 보낸 쪽 `status`(차단으로 숨긴 요청은 24시간 뒤 `declined`).
  - ② notify가 부르는 `chat_alert_items(conn, user_id, msg_ids)`(8-2절): `asks`(`silent` 빼고), `accepted`(내가 끝낸 대화 빼고), `messages`(지금도 볼 수 있는 대화의 글과 `read`).
  - 시험(10절 '익명'): 받는 사람에게 주는 채팅 목록·대화방·`chat_alert_items`·notify에 넘기는 `name` 어디에도 보낸 사람의 `id`·이름·학과·학번·사진이 없다.
- 파일: `konnect/community/chat.py`, `konnect/api/routers/chat.py`, 시험
- 보안: 개인정보(익명 요청의 보낸 사람)
- 먼저 끝나야 할 것: S45
- S56에서 넘김: `message_sent`도 보낼 알림을 돌려주고, 받는 사람이 그 대화방을 보고 있으면 `None`이다. 경로가 `background.add_task(push.deliver, …)`로 보낸다(`deliver`는 `None`이면 아무것도 하지 않는다). `GET /api/chat/{id}`는 `chat_viewing`을 다른 쓰기(읽은 위치 옮기기)보다 먼저 부른다. 덮어쓰기가 다른 요청이 지우려고 잡은 자기 지난 줄을 기다릴 수 있어, 그 전에 방 줄을 잡고 있으면 순서가 엇갈려 교착이 날 수 있다. 탈퇴한 사람의 이름은 `alerts.WITHDRAWN`을 쓴다(notify가 이 이름에는 ' 선배'를 붙이지 않는다).
- 10/22 ②를 ①보다 먼저 했다(S56이 머지 전이라 ①이 부를 `chat_viewing`·`message_sent`가 main에 없다, 사용자 정함). ①은 S56의 모양(알림을 돌려받아 경로가 `background.add_task(push.deliver, …)`)을 따른다.
- 10/22 ②에서 문서에 없어 AI가 정함:
  - 대화 주제(`program`, `topic`)는 보는 사람에게 보이는 묶음의 이름이고, 보이는 대표가 없으면(유학생 때 받은 한국어·문화 질문을 졸업 뒤에 봄) 적힌 공지의 지금 대표다(S45 알림 제목과 같은 쪽). 화면에서 뺀 공지뿐이면 `program`이 `null`, `topic`이 '기타 질문'이다.
  - 상대가 탈퇴했으면 익명으로 온 질문이어도 `peer`는 `null`, 이름은 '탈퇴한 사용자'다(10절 '탈퇴'). `ended`는 탈퇴가 나감보다 먼저다(3-11절 아래 줄 ①·②).
  - `chat_alert_items`: `asks`의 첫 질문이 숨긴 글이면 `text`가 빈 값이고, `messages`에서 내가 쓴 글은 뺀다. 세 줄의 `at`은 한국 시간이고 순서는 대화 번호·글 번호 순이다(정렬은 S57 ①).
  - '탈퇴한 사용자'는 S56의 `alerts.WITHDRAWN`을 쓴다(S56 주석대로 community가 notify 것을 쓴다).
  - 글이 모두 지워진 방(운영팀이 글을 `DELETE`로 지움 5절 3번, 탈퇴 때 숨긴 글을 `report_holds`로 옮김 4-10절)은 마지막 글이 요청 시각의 숨긴 빈 글로 보이고 방은 그대로 있다. `asks`의 첫 질문도 빈 값이다(S46 리뷰, 그 전에는 목록·알림함이 500).
    - → S53에서 바뀜(10/22 사용자 정함): 탈퇴 때 숨긴 글은 `report_holds`에 옮겨 적기만 하고 방의 글은 그대로 둔다. 글이 모두 지워진 방은 운영팀의 `DELETE`로만 생긴다.
- S46 리뷰에서 넘김(10/22 사용자 정함): `GET /api/chat`의 `sent`가 받는 사람의 이름·학과·학번을 준다. 그래서 S50 ②의 '열 수 있는 사람' 제한이 `chat.ask`에 걸리기 전에는 아무 번호로 기타 질문을 보내 가입자 정보를 모을 수 있다(S50 'S45 리뷰에서 넘김'이 실제가 된다). 그대로 머지하고 S50 ②를 10/26 0시 전에 끝낸다.
- 10/22 ①에서 문서에 없어 AI가 정함:
  - 내가 거절한 받은 요청의 방은 404 `room_not_found`다(3-10절 '어디에도 없다', 채팅 목록과 같다). 되돌리기(`undo-decline`)는 S47이 따로 찾는다.
  - 읽은 위치는 이번에 준 글 가운데 마지막 번호로 옮기고 줄이지 않는다(두 요청이 겹쳐도). 준 글이 없으면 그대로다.
  - `can_thank`의 '마지막 글'은 숨긴 글도 센다. 받은 쪽은 늘 거짓이다.
  - 글은 앞뒤 공백을 빼고 1~1,000자이고 NUL은 422다(`POST /api/chat`의 질문과 같다).
  - 글 보내기는 두 사람 `users` 줄(FOR KEY SHARE, 번호 순) → 방 줄(FOR NO KEY UPDATE) 순서로 잠근다. 그새 상대가 나가거나 탈퇴했으면 409 `room_closed`이고 알림이 가지 않는다. 같은 방의 글은 줄을 서서 글 번호 순서대로 확정된다(어긋나면 `after`로 묻는 화면이 늦게 확정된 앞 번호 글을 건너뛴다, S46 리뷰). 대화방 보기도 내 `users` 줄을 먼저 잠가 그새 탈퇴했으면 401이다.
- 남은 것(①리뷰): 글 보내기에 횟수 제한이 없다. 한쪽이 연달아 보내면 상대가 방을 보고 있지 않을 때 글마다 휴대폰 알림이 간다. 명세(4-4 '글', 6-16절)에 제한이 없고 받는 쪽은 차단·나가기(S47·S48)로 끊는다. 두려면 명세에서 정한다.

### [x] S47. 수락·거절·도움이 됐어요·나가기와 대화 지우기 (6-17, 4-4)

- 완료 기준(시험):
  - `POST /api/chat/{id}/accept`(저장한 뒤 notify `request_accepted`), `…/decline`, `…/undo-decline`(거절 뒤 60초 안, 지나면 409 `too_late`), `…/thanks`(보낸 쪽만, 마지막 글이 상대 글일 때 한 번, 아니면 409 `cannot_thank`), `…/leave`, `…/report`(S44의 함수). 한쪽만 되는 동작을 다른 쪽이 부르면 404다(6-17절).
  - 나가기: 나간 쪽 `*_state`를 `left`로 적고 상대에게는 `ended: "left"`. 두 쪽이 다 차면 방과 글을 그 자리에서 지운다. 처리 전 신고가 있으면 두었다가 처리 끝남을 적은 뒤 5절 문장으로 지운다(2-1절, DEC-208).
  - 시험(10절 '나가기와 지우기', '거절', '도움이 됐어요(대화)').
  - (10/29 추가) `…/accept`·`…/decline`·`…/undo-decline`·`…/thanks`도 같은 쿼리 `me_id`(필수 정수)를 받는다(`SameAccount`). 새 계정이 그 방의 실제 상대이면 `me_id` 없이 통과하던 길을 막는다. 시험은 일곱 동작을 한 목록으로 돌리고, 실제 상대로 로그인한 쪽의 다른 번호가 409이며 맞는 번호는 통과하는 것을 본다.
  - (10/29 추가) `…/leave`·`…/block`·`…/report`는 쿼리 `me_id`(필수 정수)를 받는다(`me.py`의 `SameAccount`를 쓴다). 세션의 사용자와 다르면 방을 보기 전에 409 `account_changed`이고 방 상태·차단 기록·신고 줄·신고 메일이 그대로다. 이 확인이 404·409 `not_allowed`보다 먼저다. `me_id`가 없거나 정수가 아니면 422, 로그인이 없으면 번호가 없어도 401. 시험(10절 '차단·나가기·신고의 `me_id`').
- 파일: `konnect/community/chat.py`, `konnect/api/routers/chat.py`, 시험
- 먼저 끝나야 할 것: S46 ①, S44
- 10/26 0시 전에 끝나야 한다(2-1절).
- S46에서 넘김(리뷰): 수락할 때 `status`와 함께 `decided_at`을 적는다. `chat_alert_items`의 `accepted` 시각이 이 칸이고, 비어 있으면 그 사람의 알림함이 500이다.
- S44에서 넘김: `…/report`는 방을 확인한 뒤 `reports.add(conn, user_id, "chat", 대화 번호)`를 부르고, 새 번호가 오면 `background.add_task(reports.alert, "chat", 대화 번호, 신고 번호)`로 확정한 뒤 메일을 보낸다(리뷰 신고 `routers/reviews.py`와 같다). 같은 사람의 처리 전 신고와 하루 5건을 넘은 신고는 `add`가 `None`을 준다. `add`가 `users` 줄 → 방 줄(FOR KEY SHARE) 순서로 잠그므로, 방 확인은 잠그지 않고 읽는다(방을 먼저 잠그면 `users` 줄과 순서가 엇갈려 교착이 난다). 나가기·차단은 방 줄을 `FOR UPDATE`로 잠근 뒤 처리 전 신고를 보고, `users` 줄도 잠근다면 그것을 먼저 잠근다(S44 리뷰).
- S56에서 넘김: `request_accepted`도 보낼 알림을 돌려주므로 `background.add_task(push.deliver, …)`로 보낸다(S45 'S56에서 넘김'). 방과 글을 지우면 `alerts.msg_id`의 연쇄 삭제가 `alerts`를 훑는다(그 칸에 색인이 없다). `alerts`는 30일치라 작아 두었다. 느려지면 색인을 더한다(마이그레이션이라 개발자 확인, S56 DB 리뷰).
- S50 보안 재리뷰에서 넘김(10/22): ① 대기 중·미수락 방(`silent` 포함)의 `…/leave`는 409 `not_allowed`이고 그 뒤 같은 건으로 다시 요청하면 409 `already_requested`라는 시험을 둔다. 나갈 수 있으면 차단당한 사람이 나가고 다시 요청하기를 되풀이해 선배의 수락률을 한도 없이 깎는다(4-5절, `silent`는 24시간 뒤 거절로 센다). ② (정할 것) 두 쪽이 다 나가 방을 지우면 그 대화의 수락·도움이 됐어요·날 수가 응답 정보와 도움 받은 후배 수에서 빠지는데, 거절 줄은 남아 수락률이 시간이 갈수록 낮아진다. 선배가 먼저 나간 뒤 후배가 나가면 되돌릴 수 없다던 도움이 됐어요도 사실상 사라진다.
- S46에서 넘김: `accept`의 6-15절 응답에 `chat.room`을 쓰면 그 안에서 `chat_viewing`을 부른다. 방 줄을 `FOR UPDATE`로 잡은 채 부르면 S46 'S56에서 넘김'의 교착이 날 수 있으므로, 방 줄을 잡기 전에 `chat_viewing`을 부르거나 방 모양만 만드는 갈래를 둔다. 방 찾기는 `_room_row`(거절한 받은 요청은 404)라 `undo-decline`은 따로 찾는다.
  - → 방 모양만 만드는 `_view`를 두고 `accept`는 `chat_viewing`을 부르지 않는다(화면이 3초 뒤 물을 때 적힌다). 수락·거절·되돌리기는 `_received`로 찾는다(거절한 방도 찾고, 보낸 쪽·`silent`·내가 끝낸 방은 404).
- 10/22 사용자 정함: 위 'S50 보안 재리뷰에서 넘김' ②는 명세대로 두 쪽이 다 나가면 방과 글을 지우고, 그 대화의 수락·첫 답·도움이 됐어요가 점수·응답 정보·도움 받은 후배 수에서 빠지는 것은 community 11절 알려진 한계에 적었다(마이그레이션 없음).
- 10/22 문서에 없어 AI가 정함:
  - 이미 대기 중인 방의 `undo-decline`(두 번 누름)은 200 `pending`이다. 수락된 방은 409 `too_late`다. 되돌리면 `decided_at`을 비운다.
  - `…/report`는 내가 볼 수 있는 방이면 상태와 관계없이 받는다(받은 대기 중 요청의 첫 질문 포함).
  - 대화방 보기(`GET /api/chat/{id}`)도 방 줄을 `FOR KEY SHARE`로 잡는다. 나가기가 방을 지우며 보는 중 줄을 연쇄로 지우므로, 둘 다 방 줄 → 보는 중 줄 순서여야 교착이 나지 않고 지워진 방을 가리키는 보는 중 줄(외래 키 500)이 생기지 않는다.
  - 도움이 됐어요는 방 줄을 `FOR NO KEY UPDATE`로 잡고 `can_thank`와 같은 조건(`_can_thank`)을 본다.
- 남은 것(리뷰):
  - 잠금 세기를 확인하는 시험이 없다(시험이 한 연결에서 차례로 부른다). 나가기를 `FOR NO KEY UPDATE`로 낮추면 신고 넣기(FOR KEY SHARE)와 부딪히지 않아, 처리 전 신고를 확인한 뒤 들어온 신고의 대화가 지워진다. 코드 주석에 적어 두었다.
  - 온보딩 전(이름 없음)인 사람이 API로 직접 수락하면 알림 제목이 'None 선배가…'다. 글 보내기(S46)도 같다. 화면은 온보딩을 마쳐야 쓰고, S50 ②가 받을 수 있는 사람을 줄인다.
  - `reports.request_id`에 색인이 없고 `chat_viewing`의 기본 키는 (`user_id`, `request_id`)라, 방을 지울 때 두 표를 훑는다. 둘 다 작아 두었다(색인은 마이그레이션이라 개발자 확인, S39 'reports 색인은 10/24 QA에서 잰다'와 함께 본다).

### [x] S48. 차단 (4-4 '차단', 12절 질문 3·4)

- 완료 기준(시험):
  - `POST /api/chat/{id}/block`, 실명 방(또는 내가 보낸 요청의 방): 사람 단위 차단(`anon_only` 거짓). 두 사람 사이의 실명 방에서 차단한 쪽 `*_state`를 `blocked`로 적는다. 실명 대기 중 요청과 상대가 보낸 미수락 요청은 지우지 않고, 두 사람 모두에게 보이지 않게 된 내가 보낸 미수락 요청만 지운다(아래 'S50 보안 리뷰에서 넘김'과 리뷰). 익명 요청·대화방은 어느 방향이든 건드리지 않는다.
  - 익명으로 온 질문의 방: `anon_only` 참으로 적고 그 방만 `blocked`. 그 방이 뒤에 지워져도 차단은 남는다.
  - 대기 중·미수락 방은 409 `not_allowed`. 두 쪽이 다 차면 S47대로 지운다.
  - 시험(10절 '차단'): 차단당한 사람의 뒤 요청은 차단한 쪽 목록과 알림 호출에 없다(경험 나누기·summary는 S51이 같은 시험을 더한다). 랭킹에는 둘 다 있다.
- 파일: `konnect/community/chat.py`, `konnect/api/routers/chat.py`, 시험
- 보안: 개인정보(익명으로 보낸 사람이 드러나지 않게)
- 먼저 끝나야 할 것: S47
- 10/26 0시 전에 끝나야 한다(2-1절).
- S45 리뷰에서 넘김: `chat.ask`는 두 사람의 `users` 줄을 번호 순으로 잠근 뒤 `chat_blocks`를 잠그지 않고 읽어 `silent`를 정한다. 차단도 두 사람 줄을 같은 순서로 잠근 뒤 `chat_blocks`에 넣는다. 그러지 않으면 차단과 동시에 온 요청이 `silent` 없이 들어가 알림까지 간다(4-4절).
- S50 보안 리뷰에서 넘김(10/22 사용자 정함): 사람 단위 차단 때 두 사람 사이의 실명 대기 중·미수락 요청을 지우지 않는다. 지우면 상대의 선배 목록·사람 프로필에서 '수락 대기 중'·'미수락'이 '대화 요청'으로 돌아가 차단이 드러난다(거절·탈퇴로는 생기지 않는 변화). 차단당한 사람이 차단한 사람에게 보낸 대기 중 요청은 `status: declined`, `silent: true`로 바꿔 차단한 쪽 응답·집계·알림에서 빼고 보낸 쪽에는 4-4절 24시간 규칙대로 보인다. (AI 제안, 정할 것, S50 보안 재리뷰) ① 미수락 요청은 그대로 둔다. `silent`로 바꾸면 보낸 지 24시간 안의 미수락이 '수락 대기 중'으로 돌아가기 때문이다. ② 반대 방향(차단한 사람이 보낸 대기 중 요청)은 `silent`로 바꾸지 않는다. `resp`는 받는 사람(`to_user`)의 거절로 세므로 차단당한 사람의 수락률이 거절한 적 없이 떨어진다. 지우면 차단당한 사람의 받은 요청에서 사라져 드러나므로 어떻게 할지 정한다. 시험: 차단한 쪽이 보낸 요청은 상대 수락률에 없다. ③ `silent`가 된 요청은 `groups._auto`에서 빠져, 그 요청으로만 묶음에 들던 차단한 사람이 상대의 선배 목록에서 사라진다(거절로는 생기지 않는 변화). 요청을 지워도 같으므로 함께 정한다. 명세 4-4절 (제안)·10절 '차단'과 원문 DIFF-093('대기 중·미수락 요청도 지운다'), 기획서 PLAN-351('지워지고')의 문장을 이 작업에서 맞춘다(원문-목록 맞추기 필요).
  - → 10/22 사용자 정함: ① 그대로 둔다. ② 차단한 쪽 `from_state`만 `blocked`로 적고 상대에게는 받은 대기 중 요청으로 둔다. 상대가 수락하면 상대에게는 나간 방이고 알림은 없다(`accept`). ③ 그대로 두고 community 11절 한계에 적었다(②의 수락 직후 '나감'도 함께). 명세 4-4·6-17·10·11절, DIFF-093, PLAN-351(AI사본)을 고쳤다.
- 10/22 문서에 없어 AI가 정함: 끝난 방(상대가 나감·탈퇴·나를 차단)의 차단도 409 `not_allowed`다. 메뉴에 차단이 없고(DIFF-046), 탈퇴한 상대는 차단할 사람이 없다(S53이 탈퇴한 쪽을 `withdrawn`으로 적는 것에 기댄다). 차단한 쪽 미수락 요청(내가 보낸 것)도 `from_state`를 `blocked`로 적어 내 목록에서 뺀다.
- 리뷰(python·fastapi Sonnet, security Opus)에서 고침: 차단한 사람이 보낸 대기 중 요청이 상대의 받은 요청·대화방에서 `ended: "left"`라 차단이 드러났다 → 수락된 방에만 `ended`를 준다. 차단 전에 거절한 실명 요청을 60초 안에 되돌리면 차단한 사람과의 방이 다시 열렸다 → 409 `too_late`.
- 리뷰에서 10/22 사용자 정함: 두 사람 모두에게 보이지 않게 된 거절된 요청(차단한 사람이 보낸 미수락, 차단 뒤 상대가 거절한 요청)은 줄째 지운다(4-4절 '지우기', 5절 문장도 고침). 내가 보낸 익명 방에서 한 차단이 실명 방과 같은 때 '나감'이 되어 익명으로 보낸 사람이 드러나는 것은 11절 한계로 적었다.
- 재리뷰(fastapi Sonnet, security Opus)에서 10/22 사용자 정함: 차단 뒤 상대가 거절한 내 요청을 그 자리에서 지우면 상대의 '되돌리기'가 404라 차단이 드러난다 → 거절할 때는 지우지 않고, 차단할 때도 거절한 지 60초 안이면 둔다(남는 줄은 11절 한계, 5절 문장도 고침). 거절과 신고가 겹쳐 신고된 대화가 지워지던 경로도 함께 없어졌다. 상대 번호만 빈 방의 차단도 409로 막는다(S53 전 500 막기).
- 재리뷰 2(security Opus)에서 10/22 사용자 정함: 남는 거절 줄은 S53 `purge_expired`가 날마다 지운다(S53에 넘김). 확인 창 문구는 '실명 대화방이 모두 지워지고'로 고치고(명세 3-12절·DIFF-088·AI사본) 화면은 F56에 넘겼다. 내 익명 방 차단의 익명 노출 한계는 그대로 둔다.
- 리뷰에서 고치지 않음: 탈퇴가 `chat_blocks` 외래 키로 막히는 것은 S53 완료 기준('차단(한 것·받은 것) 지운다')이 고친다. `chat_blocks`에 같은 줄이 겹칠 수 있으나 `exists`로 읽어 결과가 같다.
- 남은 것: 차단과 동시에 온 요청·글의 잠금 순서는 시험이 한 연결에서 차례로 불러 확인하지 못했다(코드 주석에 적음).

### [x] S49. 점수와 랭킹 (4-7, 6-19)

- 완료 기준(시험):
  - ① `rank.py`: 시즌(한국 시간, 이름 '2026-2학기', 남은 날·진행)과 사람마다 이번 시즌 여섯 항목의 수와 점수(4-7절 '점수'·'시즌'·'숨긴 게시물과 점수'). 졸업생만인 항목은 지금 졸업생에게만 센다. 한 묶음에 다 채운 리뷰가 둘이면 가장 이른 하나만, 빠른 응답은 첫 질문 뒤 24시간 안의 첫 답만 센다. 숨긴 리뷰·메시지는 세지 않고 숨김을 풀면 다시 센다. 지난 시즌의 일은 세지 않는다.
  - ② 등수와 자리 순서(같은 점수는 같은 등수, 보는 사람 먼저, 그다음 먼저 가입한 순), 1점 이상만, 칭호(도움 5개, 리뷰 2개, 응답 만족 5·2개 경계, 추천인이 두 쪽보다 클 때만), 등수 1의 `helped`, 다음 목표, 어제보다(어제 0점이면 0). `GET /api/rank?role=`(6-19절, `role`이 둘이 아니면 422).
  - 시험(10절 '랭킹'): 같은 점수인 사람이 많아도 등수 10 이하인 내 줄은 `podium`이나 `list`에 있다. 0점은 시상대·목록·인원에 없다.
- 파일: `konnect/community/rank.py`, `konnect/api/routers/community.py`, `tests/test_community_rank.py`, `tests/test_api_community.py`
- 먼저 끝나야 할 것: S41(점수는 테이블 줄로 세므로 리뷰·대화 API를 기다리지 않는다. 시험은 줄을 직접 넣는다)
- S42에서 넘김(리뷰): 다 채운 리뷰를 지우고 같은 묶음에 다시 쓰면 `completed_at`이 새로 생겨 새 시즌에 리뷰 점수를 다시 받는다(4-3절 '새 시즌에 또 점수를 받지 않게'를 비켜 간다). 쓴 리뷰와 받은 도움이 됐어요를 잃는 일이라 S42에서는 막지 않았다. → 막지 않는다(10/21 사용자 결정). 지운 리뷰는 DB에 남지 않아 막으려면 새 칸(마이그레이션)이 필요하다(community 11절).

### [x] S50. 선배 목록과 사람 프로필 (4-5, 6-11, 6-12) (① 끝남)

- 완료 기준(시험):
  - ① 응답 정보(답한 대화의 날 수 가운데 값, 수락률, 데이터가 없으면 `null`)와 묶음별 도움 받은 후배 수(4-5절). `GET /api/programs/{id}/seniors`(6-11절): S41 묶음의 사람을 도움 받은 후배 수가 많은 순(같으면 먼저 가입한 순)으로, 재학생에게는 S45 건 상태, 졸업생에게는 `status`·`request_id`가 `null`.
  - ② `GET /api/people/{user_id}`와 `/topics`(6-12절): 이번 시즌 `stats`·`score`(S49), 보이는 프로그램만의 참여한 활동, 최근 리뷰 2개, `button`, `connected`. `career_line`은 2026-11-06 전에는 늘 `null`.
  - ② 열 수 있는 사람만 준다(보이는 프로그램의 선배 목록, 이번 시즌 랭킹, 보이는 리뷰를 쓴 사람, 내가 보낸 요청의 받는 사람). 그 밖과 나 자신은 404 `person_not_found`. `request_id`·`program_id`는 6-12절 조건일 때만 쓰고, 아니면 없는 것처럼 답한다.
  - 시험(10절 '선배 목록', '사람 프로필', '응답 정보', '익명'의 둘째 문장).
- 파일: `konnect/community/share.py`, `konnect/api/routers/community.py`, 시험
- 보안: 개인정보(번호를 바꿔 가며 다른 이용자 정보를 모으지 못하게, 익명)
- 먼저 끝나야 할 것: S45, S49 ①
- S45에서 넘김(10/21 사용자 정함): `POST /api/chat`의 기타 질문(익명 포함)은 지금 아무 이용자 번호에나 보낼 수 있다. ②의 '열 수 있는 사람' 함수를 만들면 `chat.ask`에도 같은 제한을 걸고, 그 밖은 404 `person_not_found`로 답한다. 수락률은 `silent` 요청을 빼고 센다(DB에는 `status='declined'`로 들어 있다, 4-5절).
- S45 리뷰에서 넘김(10/22 사용자 정함): 위 제한이 없으면 번호를 바꿔 가며 201·404로 가입자를 알아내고, S46 `GET /api/chat`의 `sent`로 받는 사람의 이름·학과·학번을 모을 수 있다(6-12절). 그래서 ②는 10/26 0시 전에 끝나야 한다(위 날짜 표).
- 10/22 ①에서 문서에 없어 AI가 정함: 답한 대화가 짝수 개면 날 수의 가운데 값은 가운데 두 값의 평균을 올린다(1일·2일 → 2일, 날 수를 올림으로 세는 것과 같은 쪽). 첫 답은 랭킹의 응답과 같이 받은 쪽의 숨기지 않은 첫 글이다(10절 '숨긴 메시지는 응답에 세지 않는다'). 선배 목록의 참여 시기·리뷰는 그 사람의 이 묶음 리뷰 가운데 숨기지 않은 가장 최근 것이고, 숨긴 리뷰뿐이면 둘 다 `null`이다.
- 10/22 ① 보안 리뷰 뒤 사용자 정함: 위 S45 넘김의 '수락률은 `silent` 요청을 빼고 센다'를 바꾼다. `silent` 요청은 보낸 쪽에 미수락으로 보이는 24시간 뒤부터 거절로 센다. 빼면 '미수락인데 수락률이 그대로'로 차단이 드러난다. 차단당한 사람이 낮출 수 있는 수락률은 같은 건에 다시 요청할 수 없어 받는 사람의 참여한 활동 수 + 1(기타 질문)번까지다. 명세 4-5절을 고쳤다.
- 10/22 ②에서 문서에 없어 AI가 정함(개발자 확인): `request_id`로 열면 버튼과 `connected`는 그 방 주제의 건 상태다(3-8절 '그 활동 건의 상태'. 끝난 방에서 열었는데 같은 건에 새 요청이 있으면 그 상태). `program_id`와 `request_id`가 함께 오면 `request_id`가 먼저이고, 둘 다 조건에 맞지 않으면 랭킹에서 연 것이다. 최근 리뷰의 `program_title`은 보는 사람에게 보이는 묶음 이름(4-2절)이고 보이지 않는 묶음의 리뷰는 빼고 2개를 채운다. '내가 보낸 요청의 받는 사람'에는 내가 나간 방과 차단으로 숨긴 요청도 든다. 졸업생이 `/topics`를 불러도 재학생과 같은 답이다.
- 10/22 ②에서 S45 넘김을 했다: `chat.ask`도 열 수 있는 사람(`share.openable`)이 아니면 404 `person_not_found`다. 그래서 받는 사람에게 참여한 활동이 없던 `test_api_chat.py`의 시험 셋에 활동 한 줄을 더했다(단언은 그대로, 개발자 확인).
- 10/22 ② 리뷰 뒤 사용자 정함: '이번 시즌 랭킹'은 1점 이상 전원이 아니라 보는 사람의 랭킹 화면(그 사람 신분 탭의 자리 10번째까지)에 나오는 사람이다. 1점 이상 전원이면 추천인만 받은 졸업생처럼 어느 화면에도 나오지 않는 사람을 번호로 모은다. 프로필 `stats`가 보이지 않는 프로그램의 리뷰도 세어 유학생임을 짐작할 수 있는 것은 받아들인다. 명세 6-12·10·11절을 고쳤다.
- F53에서 넘김(10/22): 선배 목록 응답의 `program.id`와 `/topics`의 칩 `program_id`는 4-2절대로 같은 묶음 대표 번호(보는 사람에게 보이는 대표 가운데 게시일이 가장 늦은 것)여야 한다. 대화 요청 창은 선배 목록에서 열 때 `program.id`와 똑같은 칩을 미리 고르므로, 지난 공지 상세에서 들어와 주소의 번호를 그대로 주면 아무것도 골라지지 않는다(3-9절 PLAN-751). → S50 ②에서 맞춤: `/topics`가 선배 목록과 같은 `groups.names`로 대표를 고른다(`test_topics_chip_is_seniors_program`).

### [x] S51. 경험 나누기, summary, 지난 학기 기록 (4-6, 4-7 '지난 학기 기록', 6-18, 6-20, 6-21)

- 완료 기준(시험):
  - ① `GET /api/share`(6-18절): 답을 기다리는 후배(4-6절, 오래 기다린 순, `fast_until`은 졸업생이고 아직 답하지 않았고 24시간 안일 때만), 리뷰를 기다리는 활동(`saved_count`·리뷰 수), 내가 쓴 리뷰(조회수·도움돼요·받은 질문), `has_activities`, `my_rank`(S49의 `me`), `career_check: false`.
  - ① `GET /api/community/summary`(6-21절, 3-18절). `request_count`는 채팅 요청 탭 줄 수와 같다.
  - ② 새 시즌이 된 뒤 랭킹·경험 나누기·기록·summary 요청이 처음 올 때, 지난 시즌 1점 이상인 사람의 기록을 한 거래에서 `rank_history`에 넣고 `rank_seasons`에 적는다. 두 요청이 겹쳐도 한 번이다(시즌이 기본 키). `GET /api/me/rank-history`(6-20절).
  - 시험(10절 '답을 기다리는 후배', 'summary', '기록'): 차단으로 숨긴 요청은 경험 나누기·summary에 없다.
- 파일: `konnect/community/share.py`, `konnect/community/rank.py`, `konnect/api/routers/community.py`, 시험
- 먼저 끝나야 할 것: S48, S49 ②
- S49에서 넘김: 랭킹 `me.waiting`은 `community/share.py`의 `waiting(conn, user_id)`(4-6절 조건의 수)다. 답을 기다리는 후배 목록은 같은 조건으로 만들어 두 수가 같게 한다(10/21 사용자 결정). 지금은 숨긴 글도 마지막 글로 본다. 4-6절이 정하지 않았으니 목록을 만들 때 정하고 `waiting`도 같이 고친다(S49 리뷰).

- S48에서 넘김: 차단으로 지운 거절된 요청(내가 보낸 미수락)은 받은 쪽 '받은 질문' 수에서 빠진다(community 11절 한계). 같은 수를 세는 경험 나누기도 그대로 둔다.
- 10/22 ①에서 문서에 없어 AI가 정함:
  - 위 'S49에서 넘김'의 마지막 글은 숨긴 글도 그대로 본다(`waiting`은 고치지 않음). 도움이 됐어요(`chat._can_thank`, 숨긴 글도 마지막 글)와 같은 기준이라, 끝나지 않은 수락된 방은 '답을 기다리는 후배'와 '도움이 됐어요를 누를 수 있음' 가운데 하나다. 목록과 수는 같은 조건(`share._waiting`)을 쓴다.
  - `fast_until`의 '아직 답하지 않음'은 숨기지 않은 내 글이 없는 것이다. 랭킹의 응답·빠른 응답처럼 숨긴 답은 답이 아니므로, 운영팀이 내 답을 숨겼어도 24시간 안에 다시 답하면 +2점이다.
  - `from_review`·리뷰를 기다리는 활동의 '내 리뷰'는 지우지 않은 내 리뷰(숨긴 것 포함)다. 숨긴 리뷰가 있는 묶음은 새로 쓸 수 없다(`POST /api/reviews` 409).
  - 내가 쓴 리뷰(`done`)는 내 리뷰(6-8절)와 같은 줄이다(숨긴 것 포함, 처음 쓴 때가 늦은 순). 그래서 summary의 `my_reviews`와 수가 같다. 리뷰를 기다리는 활동은 참여한 활동 순서(게시일이 늦은 순)이고, 리뷰 수는 참여 리뷰(6-3절)의 `review_count`와 같다.
  - summary는 채팅 목록(`chat.listing`)을 만들어 센다. `request_count` = `received` + `sent`, `chat_dot` = 받은 대기 중 요청이 있거나 `rooms`에 안 읽은 글이 있음.
  - 익명 칸 `Anon`을 `routers/chat.py`에서 `routers/community.py`로 옮겼다(chat이 community를 가져오므로 경험 나누기가 쓰려면 이쪽에 있어야 한다).
- 10/22 ②에서 한 것: `rank.close_last(conn, now)`가 바로 앞 시즌을 닫고 `GET /api/rank`·`GET /api/me/rank-history`·`GET /api/share`·`GET /api/community/summary`가 앞에서 부른다(4-7절 '랭킹·경험 나누기·기록·summary 요청'). ①이 먼저 머지되어 share·summary는 ②에서 이었다(`test_share_and_summary_close_last_season`). 문서에 없어 AI가 정함: 바로 앞 시즌만 닫아서 한 시즌 내내 요청이 없으면 그 앞 시즌 기록은 빠진다(코드 주석). 신분은 기록할 때의 `users.role`이다. community 자료형(`schema.ts`)은 F42 ③에서 다시 만든다.
### [x] S52. 추천인 찾기와 저장 (4-8, 6-22, 3-19, account 6-6)

- 완료 기준(시험):
  - `POST /api/referrers/search`(본문 `me_id`, `adm_year`, `name`. `me_id`가 세션의 사용자와 다르면 아무것도 읽거나 쓰기 전에 409 `account_changed`, 2026-10-26 개발자가 정함): 온보딩을 마친 졸업생 가운데 입학년도와 이름(앞뒤 공백을 뺀 그대로)이 같은 사람, 나 자신 빼고. 졸업생만 부른다(그 밖은 403 `alumni_only`). 찾을 때마다 그날(한국 시간) 수를 1 올리고 10을 넘으면 429 `search_limit`. 응답에 `left`.
  - `referral.save_referral(conn, user_id, referrer_id)`: 온보딩을 마친 졸업생이 아니거나 나 자신이면 `BadReferrer`. 한 사람에 한 번이다.
  - S15에 잇기: 온보딩이 `validate_patch` 뒤, `users`를 쓰기 전에 `save_referral`을 부르고 `BadReferrer`면 400 `bad_referrer`. `referrer_id`가 정수(`true` 빼고)도 `null`도 아니면 422다(S15 리뷰에서 넘어온 것). 지금의 'null이 아니면 모두 400'을 바꾸므로, 이미 있는 S15 시험을 고쳐야 하면 AGENTS.md '멈추고 개발자에게 넘길 때'대로 한다.
  - 시험(10절 '추천인'): 졸업생이 아닌 사람·온보딩 전 사람·나 자신은 찾기에 없다. 하루 11번째는 429이고 다음 날 다시 된다.
  - 리뷰에서 더함: 찾기 횟수·추천인 줄이 생기므로 탈퇴·'처음부터'·시험 계정 지우기가 외래 키 오류(500)로 막히지 않게 `referral.forget_user(conn, user_id)`(찾기 횟수, 내가 적은·나를 적은 추천인)를 S41이 `FORGET`에 이어 둔 `community/forget.py`의 `forget_user`가 부르게 했다.
- 파일: `konnect/community/referral.py`, `konnect/community/forget.py`, `konnect/api/routers/community.py`, `konnect/api/routers/me.py`, `docs/repo-structure.md`, `tests/test_community_referral.py`, `tests/test_api_me.py`
- 보안: 외부 입력, 개인정보(이름으로 가입 여부와 학과·학번이 드러난다. DIFF-133은 알고 정했다)
- 먼저 끝나야 할 것: S39, S15
- 10/26 0시 전에 끝나야 한다(2-1절, DEC-205). community 줄과 따로 S39 뒤 아무 때나 한다.
- 정한 것(10/21 개발자 확인): 온보딩의 400 `bad_referrer`와 200 차이로 번호가 온보딩한 졸업생인지 드러나는 것은 따로 막지 않는다(`bad_referrer`를 찾기 횟수에 합치지 않는다). 200이면 그 계정은 온보딩이 끝나 한 계정이 알아내는 '있음'이 하나이고 드러나는 것도 이름·학과 없는 한 비트라서다. 찾기 횟수는 한 문장(`ON CONFLICT DO UPDATE … WHERE count < 10`)으로 올려 요청이 겹쳐도 10을 넘지 않는다.
- 넘김: `tests/test_api_me.py`의 `test_onboarding_referrer_rejected`(S15)는 그대로 통과하지만 주석("함수가 생기기 전에는 모두 거절")이 낡았다. 이미 있는 시험이라 이 작업에서 고치지 않았다.

### [x] S53. 탈퇴·해지 때 community 지우기 (4-10, account 4-8, 5-1)

- 완료 기준(시험):
  - `forget.py`의 `forget_user(conn, user_id, delete_reviews, hold_id)`(4-10절):
    - 리뷰: 숨긴 리뷰는 지운다(`hold_id`가 있으면 `user_id`를 비우고 `hold_id`를 적어 둔다). 숨기지 않은 리뷰는 `user_id`를 비우고, `delete_reviews`면 지운다. 지울 리뷰에 처리 전 신고가 있으면 `deleted_at`만 적는다.
    - 대화: 대기 중·미수락 요청(양쪽 방향)은 지운다. 수락된 방은 상대가 이미 나갔으면 지우고, 아니면 내 쪽을 비우고 `withdrawn`으로 적는다. 내가 쓴 숨긴 메시지와 그 대화의 신고 기록은 이메일·만료(6개월)와 함께 `report_holds`로 옮긴다.
    - 차단(한 것·받은 것), 내가 한 신고(처리 전 포함), 내가 누른 도움이 됐어요, 고른 활동, 추천인(내가 적은 것·나를 적은 것), 찾기 횟수, 기록을 지운다. 남은 참여 인증 사진은 S54가 더한다.
  - `release_hold(conn, hold_id)`, `purge_expired(conn)`(4-10절).
  - account에 잇기: `account/delete.py`의 `FORGET`에 더한다(`users` 줄보다 먼저. 숨긴 메시지 보관에 이메일을 쓴다). `release_hold`는 S32 `objection-result`가 두 갈래 모두에서, `purge_expired`는 S34 ② `destruction-list`가 부른다. S30의 시험 계정 지우기 시험에 리뷰·대화가 '탈퇴한 사용자'로도 남지 않는 것을 더한다(S30 'community가 생기면'). 이 작업과 S30·S32·S34 가운데 나중에 하는 쪽이 잇는다.
  - 시험(10절 '탈퇴'): 상대에게 `ended: "withdrawn"`과 `peer: null`. `hold_id`가 있으면 숨긴 리뷰가 남고 `release_hold` 뒤 없다. 가짜 모듈이 아니라 진짜 community 모듈로 탈퇴를 시험한다(S17 'S22에서 넘김'과 같은 까닭).
- 파일: `konnect/community/forget.py`, `konnect/account/delete.py`, `tests/test_community_forget.py`, `tests/test_account_delete.py`
- 보안: 개인정보 지우기
- 먼저 끝나야 할 것: S48, S17
- S32에서 넘김: `release_hold`를 만들면 `ops.objection_result`의 보관 줄 갈래(`terminate`·`cancel` 모두)에서 보관 줄을 지우기 전에 같은 거래로 부른다. S32는 함수가 없어 부르지 않는다. README '운영 일'은 `ambiguous`일 때 보관 줄을 SQL로 지우게 하므로, 그 절차도 `release_hold`를 거치게 고친다(S32 재리뷰 2).
- 10/26 0시 전에 끝나야 한다(2-1절, account 2-1절 탈퇴).
- S44에서 넘김: 지울 리뷰·대화는 줄을 `FOR UPDATE`로 잠근 뒤 처리 전 신고를 본다. 잠그지 않으면 그사이 남의 신고(`reports.add`가 대상 줄을 FOR KEY SHARE로 잠근다)가 확정돼 처리 전 신고가 있는 리뷰가 지워진다. 지금은 신고한 적 있는 사람이 탈퇴하면 `reports.reporter_id` 외래 키 오류다(이 작업의 '내가 한 신고 지우기'가 고친다).
- S52에서 넘김: `forget.py`의 `forget_user`는 S52의 `referral.forget_user`(찾기 횟수·추천인 줄 지우기)를 이미 부른다. 이 작업은 그 호출을 그대로 두고 나머지를 더한다(추천인 지우기를 `forget.py`로 옮기려면 `referral.forget_user`를 같이 지운다. `tests/test_community_referral.py`의 탈퇴 시험은 `delete_user`와 API를 거치므로 그대로 둔다).
- S39에서 넘김: 사람 칸에는 연쇄 삭제도 SET NULL도 없어, 남겨 두는 줄에 그 사람 번호가 있으면 `users` 줄 지우기가 FK 오류로 막혀 탈퇴가 안 된다. 처리 전 신고 때문에 `deleted_at`만 적는 리뷰도 `user_id`를 비우고, 상대가 나갔지만 처리 전 신고가 있어 남기는 방도 내 쪽(`from_user`·`to_user`)을 비우고 `withdrawn`으로 적는다. 시험에 두 경우를 넣는다(S39 리뷰).
- S41에서 넘김(리뷰): S41의 `PUT /api/me/activities`가 `activity_picks`를 쓰기 시작해, 고른 사람의 탈퇴가 FK 오류로 막히지 않게 `forget.py`의 `forget_user`를 먼저 만들고 `FORGET`에 이었다. 지금은 고른 활동만 지운다. 이 작업은 나머지를 그 함수에 더한다(시험은 `test_community_forget.py`).
- S42에서 넘김(리뷰): S42부터 리뷰가 생겨, 이 작업 전에는 리뷰를 쓴 사람의 탈퇴와 처음부터(`POST /api/me/restart`)가 FK 오류로 500이다. 10/25 시험 계정 지우기(`purge-test-accounts`)는 `ops_queue` 줄 하나로 모두 되돌려, 리뷰를 쓴 시험 계정이 하나만 있어도 한 계정도 지우지 못하고 `error`를 적는다. 10/25 시험 계정 지우기 전에 머지한다.
- S45에서 넘김(리뷰): S45부터 대화 요청이 생겨, 이 작업 전에는 요청을 보냈거나 받은 사람의 탈퇴·처음부터·10/25 시험 계정 지우기가 `chat_requests.from_user`·`to_user` 외래 키 오류로 500이다(S42의 리뷰와 같다). 처음부터(온보딩 전)는 남이 기타 질문을 보낸 것만으로도 막힌다.
- S46에서 넘김(리뷰): 대화방 보기(`chat.room`)는 '보는 중' 줄(`chat_viewing`. 지난 줄 지우기가 남의 지난 줄도 잠근다) → 방 줄 순서로 잠근다. `forget_user`가 방 줄을 고치게 되면 `account/delete.py`의 `FORGET`에서 notify를 community보다 먼저 불러 순서를 맞춘다. 그러지 않으면 상대의 탈퇴와 겹친 대화방 보기가 교착으로 500이 될 수 있다.
  - → S47에서 바뀜(DB 리뷰): 위 순서는 쓰지 않는다. 대화방 보기는 이제 방 줄(FOR KEY SHARE) → 보는 중 줄 → 방 줄 UPDATE 순서이고, 나가기는 방 줄(FOR UPDATE) → 보는 중 줄(방을 지울 때 연쇄) 순서다. notify를 먼저 부르면 '보는 중 줄 → 방 줄'이 되어 나가기와 엇갈리고, community를 먼저 불러도 방 줄을 UPDATE(FOR NO KEY UPDATE)만 하면 대화방 보기의 FOR KEY SHARE와 부딪히지 않아 엇갈린다. 그래서 `forget_user`는 그 사람의 방 줄을 번호 순으로 `FOR UPDATE`로 맨 먼저(그 사람의 신고 줄 지우기보다도 먼저. 나가기는 방 줄 → 방 지우기의 `reports.request_id` SET NULL 연쇄 순서다) 잠근 뒤 고치거나 지우고, `FORGET`은 지금 순서(community → notify, 마지막에 users 연쇄)를 둔다.

- S48에서 넘김(10/22 사용자 정함): `purge_expired`가 community 5절의 대화 지우기 문장(두 사람 모두에게 없는 대화, 거절한 지 60초 지난 것)을 같이 돌린다. 차단 뒤 상대가 거절한 요청은 되돌리기 때문에 바로 지우지 않아, 이것이 없으면 처리방침 제4조와 달리 계속 남는다(community 11절). 탈퇴 때 '상대가 이미 나갔으면 지운다'의 나감에는 `blocked`도 들고, `from_state`가 찬 거절 줄(차단한 사람이 보낸 미수락)도 지운다.
  - → 반영: `purge_expired`와 탈퇴의 방 지우기는 S48의 `chat._drop_unseen`을 같이 쓴다.
- 10/22 사용자 정함: 숨긴 메시지를 `report_holds`로 '옮긴다'는 옮겨 적는 것이다. 방이 남으면 상대에게 계속 숨긴 메시지로 보인다(4-10절에 적음, S46 'AI가 정함'의 '글이 모두 지워진 방'도 고침).
- 10/22 문서에 없어 AI가 정함:
  - 보관 줄은 대화마다 하나이고 `data`는 `{request_id, messages: [{id, text, at}], reports: [{id, reporter_id, created_at, done_at}]}`다. 내가 한 신고는 먼저 지워 들어가지 않는다.
  - 대기 중·미수락 요청은 처리 전 신고가 있어도 4-10절 문장대로 지운다(신고 줄은 대화 번호가 빈 채 남는다). 남기면 받은 쪽에 탈퇴한 사람의 대기 중 요청이 보여 4-4절 '탈퇴'와 어긋난다.
    - → 리뷰에서 바뀜(10/22 사용자 정함): 신고된 대화가 처리 전에 사라져 처리방침 제7조 6항과 어긋난다. 상대 쪽 state를 `left`로 닫아 두 사람 모두에게서 없애고, `_drop_unseen`이 처리 전 신고가 있는 줄만 처리 끝남 뒤까지 남긴다(4-10절에 적음).
  - 남기는 방은 내 쪽이 이미 `left`·`blocked`였어도 `withdrawn`으로 적는다(상대 화면은 사람이 비면 어차피 '탈퇴').
  - `release_hold`도 처리 전 신고가 있는 리뷰는 `deleted_at`만 적는다(4-3절). `purge_expired`는 `expires_at`이 오늘(한국 날짜) 이하인 줄을 지운다(해지 기록과 같다).
  - S30 시험은 고치지 않고 진짜 모듈로 시험 계정 지우기를 보는 시험(`test_purge_leaves_no_community_rows`)을 더했다. README '운영 일'의 `ambiguous` 순서에 보관 줄을 SQL로 지우기 전 그 리뷰를 지우는 두 문장을 더했다.
- 리뷰(python·database·security Opus)에서 고침: 위 대기 중 요청 말고도, `purge_expired`가 지우기를 미룬 리뷰도 5절 문장으로 지운다(신고한 사람이 탈퇴해 신고가 지워지면 처리 끝남을 적을 일이 없어 남는다). 탈퇴 첫머리에 내 리뷰를 모두 잠근다(그사이 운영팀이 숨긴 리뷰가 사람만 비고 남지 않게). `_drop_unseen`은 번호 순으로 잠근 뒤 지운다(표 전체를 보는 `purge_expired`와 탈퇴가 엇갈려 교착하지 않게). 시험 계정 지우기는 그 계정의 `report_holds` 줄도 지운다.
- 리뷰에서 고치지 않음:
  - 서로의 리뷰에 도움이 됐어요를 누른 두 사람이 같은 때에 리뷰를 지우며 탈퇴하면 교착으로 한쪽이 500이다. 되돌려지므로 다시 하면 된다.
  - 이 경로가 쓰는 외래 키 칸(`reports.reporter_id`·`review_id`·`request_id`, `chat_blocks.user_id`·`blocked_id`, `review_helpful.user_id`, `rank_history.user_id`, `reviews.hold_id`, `alerts.msg_id`)에 인덱스가 없다. 파일럿 규모에서는 문제없고 마이그레이션이 필요해 개발자가 정한다.
  - 신고만 되고 숨기기 전에 탈퇴한 사람의 이메일은 보관하지 않는다(community 11절, 10/22 사용자 정함).
  - `hold_id`만 남은 리뷰를 지우는 안전망은 두지 않는다. README '운영 일'의 SQL 순서로 갈음한다.
- 재리뷰(python·database·security Opus)에서 고침(10/22 사용자 정함):
  - 신고 때문에 남긴 대기 중 요청이 받은 사람의 답을 기다리는 후배(`share._waiting`, S51)에 계속 셈해졌다 → 대기 중 조건에 `to_state`가 빈 것을 더했다(채팅 목록과 같은 기준).
  - 시험 계정 지우기 전에 탈퇴해 본 시험 계정의 리뷰·대화·보관 줄이 남았다 → 지우기가 끝에 가입을 연 시각 전에 생긴 `reviews`·`chat_requests`와, 그 전에 만든 `report_holds`(만료가 연 날의 6개월 뒤보다 이른 줄)를 지운다(account 5-1절 '남김없이').
  - 내 처리 전 신고 때문에 지우기를 미룬 남의 리뷰는 탈퇴 때 바로 지운다(처리방침 제7조 '지체 없이'). 리뷰 잠금을 신고 지우기 앞으로 옮겨 `purge_expired`와 같은 순서(방 → 리뷰 → 신고)로 잠근다.
  - 숨긴 메시지를 읽기 전에 내가 쓴 글을 모두 `FOR UPDATE`로 잠근다(그사이 운영팀이 숨긴 글이 보관에서 빠지지 않게).
- 재리뷰 2(python·database·security Opus)에서 고침(10/22 사용자 정함):
  - 내가 신고한 리뷰는 미뤘는지와 관계없이 잠근다. 쓴 사람이 같은 때 지우며 확정하지 않은 리뷰를 지나쳐 하루까지 남지 않게.
  - 시험 계정 지우기의 대화 일괄 삭제는 뺐다(두 사람 모두 시험 계정이라 둘째 사람의 `forget_user`가 지운다). 남아야 할 줄(연 시각의 리뷰, 10/26 탈퇴의 보관 줄) 시험을 더했다. `OPEN_AT`은 한국 자정이어야 한다(주석).
  - 운영팀이 '탈퇴한 사용자' 리뷰를 숨기면 아무도 보거나 지울 수 없어 남는다 → community 5절 3번에 숨기지 말고 지우라고 적었다. SQL 문장은 한 번에 하나씩 실행한다(묶으면 탈퇴와 교착, 5절·README).
  - S30 '10/25 할 일'에 0시 전 처리와 남은 줄 확인을 더했다.
- 남은 것: `purge_expired`는 S34 ②가 잇는다(S34에 넘김). 그 전(Supabase 기간)에는 README '운영 일'대로 5절 문장을 손으로 돌린다.
### [x] S54. 참여 인증 사진 (4-3 '참여 인증', 6-9, 5절)

2026-11-06 0시에 켜진다(2절 11/5).

- 완료 기준(시험):
  - `PUT /api/reviews/{id}/proof`: 본문은 그림 그대로, 앞 바이트로 JPEG·PNG를 확인한다(아니면 400 `bad_image`). 5MB를 넘으면 413 `too_large`, 2026-11-06 전 403 `not_yet`, 남의 리뷰 403 `not_mine`, 배지를 받은 리뷰 409 `already_verified`. `PROOF_DIR`(웹 폴더 밖)에 리뷰 번호로 두고 다시 올리면 바꾼다. 받는 방식과 검사는 S36(프로필 사진)과 같은 함수를 쓴다.
  - 운영 명령 `python -m konnect.community.ops proofs`, `verify --review <번호>`, `reject-proof --review <번호>`(5절): 배지를 붙이든 아니든 사진을 바로 지운다.
  - 리뷰를 지우거나 탈퇴하면(S53) 남은 사진을 지운다.
  - `.env.example`에 `PROOF_DIR`.
  - (10/31 추가, 결정 기록 `2026-10-31-review-me-id.md`) `PUT /api/reviews/{id}/proof`는 쿼리 `me_id`(필수 정수)를 받는다(`SameAccount`). 본문이 그림이라 본문에 싣지 못한다. 세션의 사용자와 다르면 409 `account_changed`이고, 403 `not_yet`과 본문 읽기(5MB)보다 먼저라 파일·줄이 생기지 않는다. `me_id`가 없거나 정수가 아니면 422, 로그인이 없으면 번호가 없어도 401. 시험: `tests/test_api_review_proof.py`.
- 파일: `konnect/community/reviews.py`, `konnect/community/ops.py`, `konnect/community/forget.py`, `konnect/api/routers/reviews.py`, 시험, `.env.example`
- 보안: 외부 입력(파일), 개인정보
- 먼저 끝나야 할 것: S53, S36
- 10/22 S53이 머지 전이라 둘로 나눔(사용자 정함): ①은 탈퇴를 뺀 전부(올리기, 리뷰 지우기, 운영 명령, `.env.example`), ②는 S53 뒤 `forget.py`에서 탈퇴 때 남은 사진 줄과 파일을 지운다(이름을 지운 리뷰에 사진이 남지 않게).
- S39에서 넘김: `review_proofs.review_id`는 `ON DELETE CASCADE`라 운영팀이 5절 문장으로 리뷰를 `DELETE`하면 줄만 사라지고 `PROOF_DIR`의 사진 파일은 남는다(줄이 없어 `proofs`로도 못 찾는다). 5절 문장 앞에 사진을 지우는 운영 명령을 두거나, `proofs`가 줄 없는 파일도 지우게 한다(S39 리뷰).
  - ①에서 10/22 사용자 정함: `proofs`가 줄 없는 파일 가운데 1시간 지난 것을 지운다(올리는 중인 파일은 두려고). 열려 있어 지우지 못한 파일, 되돌려진 올리기의 파일도 같이 거둔다. 운영 명령의 운영 파일 검사는 `account/ops.py`의 `check_env`를 같이 쓴다.
- 10/22 ①에서 문서에 없어 AI가 정함:
  - 숨긴 리뷰는 403 `hidden_review`, 보이지 않게 된 프로그램의 리뷰는 404 `program_not_found`(리뷰 고치기와 같다).
  - 지우기를 미룬 리뷰(처리 전 신고)도 사진은 그때 바로 지운다.
  - 파일 이름은 `proof-{리뷰 번호}.{짐작할 수 없는 값}.{jpg|png}`이고, 다시 올리면 새 파일을 쓰고 옛 파일은 확정한 뒤 지운다(덮어쓰다 실패하지 않게).
  - 사진이 없는 리뷰의 `verify`·`reject-proof`는 `no_proof`로 거절한다(번호를 잘못 적어 다른 리뷰에 배지를 붙이지 않게).
  - 이사 작업에 넘김: 사람 계정(`ops_N`)에 `reviews`의 SELECT와 칸 단위 `UPDATE (verified)`(`FOR UPDATE`도 이것으로 된다), `review_proofs`의 SELECT·DELETE 권한이 있어야 운영 명령이 돈다.
- 10/22 ① 리뷰(python·fastapi Sonnet, security Opus)에서 고침(사용자 정함):
  - `proofs`가 폴더의 모든 파일을 지우던 것(PROOF_DIR를 PHOTO_DIR로 잘못 적으면 프로필 사진이 지워짐, 보안 높음): 이름에 `proof-`를 붙이고 `reviews.PROOF_NAME`에 맞는 파일만 쓰고 지운다(`proof_file`, `alumni._file`과 같다). 두 폴더가 같아도 탈퇴의 `{사람 번호}.*` 지우기와 겹치지 않는다.
  - 운영 파일의 PROOF_DIR가 서비스와 다르면 `verify`가 사진을 못 지우고 "끝났다"던 것: 파일이 없으면 거래 안에서 `no_file`로 거절하고, `proofs` 목록에 '파일 없음'을 붙인다.
  - README '운영 명령'에 community 운영 명령, 사진 보는 방법(브라우저, 썸네일 안 씀), `DELETE` 뒤 `proofs`를 적고, community 5절·6-9절·11절과 base 6-1절을 맞췄다.
- ① 리뷰에서 고치지 않음: 한 사람의 사진 수 상한(community 11절 한계, 사용자 정함), `verify`가 운영자가 본 파일인지 확인하는 `--path`, 숨긴 리뷰의 `verify`(운영자 판단), 응답 뒤 지우기 실패의 로그(프로필 사진과 같음), 운영 파일의 DB 주소가 다른 DB면 `proofs`가 확인 전 사진을 지우는 것(지우는 쪽이라 새지 않고 다시 올리면 된다).
- ②에 넘김(① 리뷰, 2026-11-06 0시 전에 머지해야 4-10절을 어기지 않는다):
  - 잠금 순서: 그 사람의 `reviews` 줄을 먼저 잠그거나 고친 뒤 `review_proofs`를 지운다(`put_proof`가 리뷰 줄을 잡고 사진 줄을 넣는다. 거꾸로면 이름을 지운 리뷰에 새 사진이 남는다).
  - 숨긴 리뷰, `hold_id`로 남기는 리뷰, `deleted_at` 리뷰, `delete_reviews`로 지우는 리뷰의 사진도 지운다(CASCADE는 줄만 지운다).
  - 파일은 확정 뒤에 지운다. `delete_user`는 확정 뒤 지울 파일을 돌려주는 길이 없다(부르는 곳: withdraw, restart, ops_queue, 운영 명령 `terminate`·`objection-result`, `purge-test-accounts`).
  - 운영 명령: `account/ops.py` `TERMINATING`과 README 표에 `PROOF_DIR`. `objection-result --cancel`도 S53 뒤 `release_hold`가 리뷰를 지우면 PROOF_DIR가 필요하다.
- 10/22 ① 재리뷰(security Opus)에서 고침(사용자 정함): `proofs`가 1시간 안이라 둔 줄 없는 파일 수를 알린다(README에 '1시간 뒤 다시'). `IMAGE_PUT`은 `\Z`, `PROOF_NAME`은 `[0-9]`. 11절 한계에 다시 올리기를 더했다. ② 빠짐을 막는 xfail 시험은 두지 않는다(시험으로는 공개를 막지 못한다. 이 작업을 [ ]로 두고 11/5 줄에서 본다).
- S53에서 넘김(보안 재리뷰): 리뷰를 지우는 `forget.py`의 세 경로(`forget_user`·`release_hold`·`purge_expired`)는 모두 `_delete_unreported`를 거친다. 사진 파일 지우기는 그 함수와 '탈퇴한 사용자'로 남는 리뷰 쪽 둘 다에 둔다. `objection-result --cancel`·`destruction-list`의 필요한 값에 `PROOF_DIR`를 넣는다(지금은 `--cancel`이 필요한 값 없이 돈다). 시험 계정 지우기(`account/ops.py`의 `purge_test_accounts`)도 연 시각 전 리뷰를 일괄로 지우지만 10/25 한 번이라 사진이 없다(DB 재리뷰 2).
- 10/23 ②에서 한 것: `forget_user`가 그 사람의 리뷰 줄을 잠근 뒤(`put_proof`와 같은 순서) 그 사람 리뷰 전부(남는 리뷰, `hold_id`로 두는 숨긴 리뷰, 지우는 리뷰, `deleted_at` 리뷰)의 `review_proofs`를 지우고 파일 이름을 돌려준다. `delete_user`는 `(파기 요청 줄, 사진 파일 이름)`을 돌려주고, 부른 곳(탈퇴·처음부터는 응답 뒤 작업, `run_queue`·운영 명령 `main`은 확정 뒤)이 `forget.unlink_proofs`로 파일을 지운다. `unlink_proofs`는 예외를 내지 않고 기록만 남긴다(남은 파일은 `proofs`가 거둔다). `account/ops.py` `TERMINATING`·README 표·account 5-1절 표에 `PROOF_DIR`, `main`이 `photo_dir()` 다음에 `proof_dir()`을 DB에 붙기 전에 본다.
- 10/23 ②에서 위 메모와 다르게 정함(AI가 정함, 사용자에게 알림): 탈퇴 때 사진을 모두 지우므로 `release_hold`·`purge_expired`가 지우는 리뷰에는 사진이 없다. 그래서 `_delete_unreported`에는 사진 지우기를 두지 않고, `objection-result --cancel`·`destruction-list`의 필요한 값에도 `PROOF_DIR`를 넣지 않는다. 운영팀이 5절 문장으로 지운 리뷰의 파일은 그대로 `proofs`가 거둔다.

## notify 줄

notify 명세(`docs/planning/spec/notify.md`)의 서버다. 규칙은 새 폴더 `backend/konnect/notify/`의 `alerts.py`·`push.py`에, API는 `api/routers/notify.py`에 둔다(9절). 휴대폰 알림 보내기는 가짜 함수로 바꿔 보낸 횟수와 내용만 센다(10절).

### [x] S55. 구독과 휴대폰 알림 보내기 (5-1, 5-2, 6-4, 6-5, 8-2)

- 완료 기준(시험):
  - `pywebpush`를 `uv add`로 넣기 전에 Python 3.14에서 설치되는지 본다. 안 되면 멈추고 개발자에게 넘긴다(9절).
  - `.env.example`에 `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`, `NOTIFY_JOBS=false`(가짜 값만). 서버 키는 개발 담당이 한 번 만들어 Vercel과 교수님 서버에 같은 값을 쓴다(9절).
  - `PUT /api/push/subs`(6-5절): `https://`이고 알려진 알림 서버 호스트(5-1절)가 아니면 400 `bad_endpoint`. 같은 주소면 키를 바꾸고 지금 계정으로 옮긴다. `GET /api/push/key`(6-4절): `deadline_push`는 `since(NOV6)`이다.
  - `push.py`의 보내기(5-2절): TTL 1일, 구독 하나에 5초까지, 내용 `{"title", "body", "path", "tag"}`. 404·410이면 그 구독을 지우고, 그 밖의 실패는 받는 사람 번호와 상태 코드만 기록한다(알림 글을 남기지 않는다).
  - account에 잇기: 로그아웃(S17)이 받은 `push_endpoint`로 `remove_endpoint`를 부른다. `forget_user(conn, user_id)`(5-4절)를 `account/delete.py`의 `FORGET`에 더한다.
  - S17 리뷰에서 넘어온 것: `push_endpoint`의 길이 상한을 정한다. 세션이 있을 때 그 사람의 줄로 좁히자는 리뷰와 명세 8-2절('누구의 것이든 지운다', 로그인이 풀린 기기의 `syncPush(null)`가 세션 없이 부른다)이 다르므로 코드를 쓰기 전에 개발자와 정한다.
  - S40에서 넘김(DB 리뷰): `push_subs.endpoint`는 길이 제한 없는 글에 유일 색인이 있어, 아주 긴 주소(약 2.7KB 넘음)는 400이 아니라 500이 된다. `PUT /api/push/subs`의 `endpoint`에도 위 길이 상한을 둔다.
  - 시험(10절 '구독', '보내기', '`remove_endpoint`', '`GET /api/push/key`', '지우기'의 앞 문장).
  - (10/30 추가) `PUT /api/push/subs`는 본문에 `me_id`(필수 정수)를 더 받는다. 세션의 사용자와 다르면 주소·키를 보기 전에 409 `account_changed`이고 어느 계정의 구독도 바뀌지 않는다(`bad_endpoint` 400보다 먼저). `me_id`가 없거나 정수가 아니면 422, 로그인이 없으면 번호가 없어도 401. 시험(10절 '구독의 `me_id`'). 결정 기록 `2026-10-30-alerts-push-me-id.md`.
- 파일: `backend/pyproject.toml`, `backend/uv.lock`, `konnect/notify/push.py`, `konnect/notify/alerts.py`, `konnect/api/routers/notify.py`, `konnect/api/routers/auth.py`, `konnect/api/main.py`, `konnect/account/delete.py`, `tests/test_notify.py`, `tests/test_api_notify.py`, `.env.example`, `docs/repo-structure.md`(`notify/` 폴더, 라우터 목록)
- 보안: 외부 입력(서버가 그 주소로 요청을 보낸다), 비밀값(VAPID 개인 키)
- 먼저 끝나야 할 것: S40, S17
- 10/26 0시 전에 끝나야 한다(로그아웃 때 구독 끊기, notify 2절, DEC-203).
- 남은 것(S55 리뷰): ① `timeout=5`가 전체 상한이 아니고 `send`가 부른 쪽 거래 안에서 돈다 → S56에 넘김. ② `push.py`가 `requests`를 직접 불러오지만 `pyproject.toml`에는 없다. pywebpush가 꼭 깔고 `requests_session`이 그 형을 받아서 더하지 않았다(라이브러리는 pywebpush만 더한다, 머리말). ③ 같은 주소의 저장과 로그아웃이 겹칠 때 구독이 지워지는지는 줄을 그 자리에서 고치는 것으로 막았고, 연결 둘로 겹쳐 보는 시험은 없다.

### [x] S56. 대화 휴대폰 알림과 보는 중 (4-3, 3-8, 8-1)

- 완료 기준(시험):
  - `alerts.py`의 `request_received`, `request_accepted`, `message_sent`, `chat_viewing`(8-1절 모양). community(S45~S47)가 부른다.
  - `chat_viewing`: (그 사람, 그 대화) 줄 하나를 '지금 + 8초'로 덮어쓰고, 같은 문장에서 시각이 지난 줄을 모두 지운다.
  - `message_sent`: 받는 사람의 그 대화 줄이 아직 지나지 않았으면 아무것도 하지 않는다. 아니면 `msg:{글 번호}` 줄을 만들고 모든 구독에 휴대폰 알림(S55)을 보낸다.
  - 제목·내용은 3-8절 표(익명이면 '익명 후배가 …', '탈퇴한 사용자'에는 ' 선배'를 붙이지 않는다). 내용이 100자를 넘으면 '…'. `tag`는 `chat:{대화 요청 번호}`, `path`는 `chat/{번호}`.
  - 보내기가 실패해도 부른 쪽 요청은 성공이다.
  - S55 리뷰에서 넘김: `push.send`는 부른 쪽 DB 거래 안에서 구독마다 차례로 보내고, `timeout=5`는 연결과 읽기에 따로 걸려 구독 하나에 5초를 넘을 수 있다(5개면 수십 초). 응답 뒤(`BackgroundTasks`)로 뺄지 정한다.
    - → 응답 뒤로 뺀다(10/22 사용자 정함, S56 리뷰). 네 함수 가운데 셋은 보낼 알림을 돌려주고(`message_sent`는 보고 있으면 `None`), 부른 경로가 `background.add_task(push.deliver, …)`로 확정 뒤에 보낸다. `push.deliver`는 따로 연 거래로 구독을 읽고 404·410 구독을 지운다. 구독 하나에 5초를 넘을 수 있는 것은 그대로지만 응답과 잡은 줄을 붙잡지 않는다.
    - → 한 번 부를 때 전체 시간에도 상한(5초)을 두고, 넘으면 남은 구독은 건너뛰고 기록만 남긴다(10/22 사용자 정함, PR #243). #243은 '응답 뒤로 빼지 않고 요청 안에서, 함수 모양과 S45는 그대로'라고 적었지만 위 결정을 모르고 쓴 것이라, 10/22 사용자가 응답 뒤 보내기는 두고 상한만 더하기로 다시 정했다. 구독을 보내기 전마다 지난 시간을 보고, 보내는 중인 구독은 끊지 않는다(구독 하나의 `timeout=5`는 그대로, AI가 정함). 그래서 마지막 구독 하나만큼 상한을 넘을 수 있다.
  - 정한 것(S56 리뷰, AI가 정함): 지난 보는 중 줄 지우기는 '같은 문장'이 아니라 덮어쓰기 뒤의 문장이고, 다른 요청이 잡은 줄은 `FOR UPDATE SKIP LOCKED`로 건너뛴다(S7 `_free`와 같다). 한 문장(CTE)이면 PostgreSQL이 순서를 정하지 않아 두 사람이 서로의 지난 줄을 잡고 기다려 교착이 났다(실험 스키마에서 30번 중 6번, 고친 뒤 0번).
  - S40에서 넘김(리뷰): `alerts`에는 `msg:` 키와 `msg_id`를 묶는 CHECK가 없다. `message_sent`가 `msg_id`를 빠뜨리면 그 줄은 글이 지워져도 남으므로(5-4절), 시험에서 만든 줄의 `msg_id`가 글 번호인지 본다.
  - 시험(10절 '`message_sent`', '보고 있는 대화', '`request_received`·`request_accepted`').
- 파일: `konnect/notify/alerts.py`, `tests/test_notify.py`
- 먼저 끝나야 할 것: S55
- S55가 `pywebpush` 설치 때문에 막히면, 이 작업을 보내기 없이(알림 줄과 보는 중만) 먼저 하고 보내기는 S55가 붙인다. community S45가 이 함수를 기다리기 때문이다.
- S45에서 넘김(10/21 사용자 정함): S45는 `alerts.py`에 빈 `request_received(conn, to_user, request_id, name, anon, topic, text)`(`shortcut:` 주석)를 두고 부른다. 이 작업은 본문을 채우고 주석을 지운다. `name`은 익명이면 '익명 후배'이고 `topic`은 묶음 이름 또는 '기타 질문'이다. 온보딩 전 사람이 API로 직접 보내면 `name`이 `None`일 수 있다(API가 온보딩을 마쳤는지 보지 않는다, S45 리뷰).
  - → 온보딩 전(이름 없음)에는 `POST /api/chat`을 403 `onboarding_required`로 받지 않는다(10/22 사용자 정함, S56 리뷰). 익명도 같다. 화면은 온보딩을 마쳐야 쓰므로 보통 쓰는 사람에게는 달라지는 것이 없다. community 6-13절의 오류 목록에 없는 코드라 명세에 넘긴다. 이름이 온보딩 때 채워지므로 `onboarded_at`이 아니라 `name`으로 본다(시험 도구의 사람은 `onboarded_at`이 비어 있다).
- 남은 것(S56 재리뷰): ① 전체 5초 상한은 구독을 보내기 전에만 재서, 보내는 중인 구독 하나만큼 넘을 수 있다(requests의 `timeout=5`는 연결·읽기에 따로 걸려 최악 15초 넘게). 그동안 `deliver`의 거래가 DB 연결과 404·410으로 지운 줄을 잡는다. 줄이려면 `timeout=min(TIMEOUT, 남은 시간)`을 주고 `timeout == 5`를 보는 기존 시험 둘(`test_send`, `test_send_with_real_pywebpush`)을 고쳐야 해서 두었다. ② `send`가 구독을 순서 없이 읽어, 상한에 걸리면 어느 기기가 빠질지 정해져 있지 않다. 한 사람에 5개까지라 걸리는 일이 드물고 `id` 순서도 최근에 쓴 순이 아니라 두었다.

### [x] S57. 알림함 API (4-1, 4-2, 3-2, 6-2, 6-3)

- 완료 기준(시험):
  - ① `GET /api/alerts`의 대화 셋(새 메시지·새 질문·대화 연결)과 `POST /api/alerts/read`(6-3절). 대화 셋은 community `chat_alert_items`(S46 ②)가 준 그대로이고 문구는 3-2절 표다. 졸업생은 새 메시지·새 질문만. 온 시각이 30일 안인 것만, 늦은 순, 같으면 표의 순서, 그다음 `key` 순. 읽음은 `alerts` 줄의 `read`이고, 새 메시지는 community가 준 `read`도 본다. `key` 모양이 틀리면 422, 줄이 없는 `msg:` 키는 204이고 줄을 만들지 않는다. 누른 시각을 남기지 않는다.
  - ② 재학생의 programs 셋(마감 알림·준비할 일·새 프로그램, 4-2절)을 S38의 함수로 만든다. 마감 표시는 base 7절 마감 글과 같은 규칙의 Python 함수다(9절). '다음 준비'는 끝내지 않은 가장 빠른 할 일이고 할 일이 없으면 "공지 원문에서 준비할 것을 확인해 주세요". 온 시각은 오늘 0시, 오늘 담았으면 담은 때. 새 프로그램은 대표 공지, 게시일 오늘·어제, 지원 가능, 담지 않음, 마감 전이고 온 시각은 `fetched_at`이다.
  - 시험(10절 '종류', '마감 알림', '준비할 일', '새 프로그램', '대화', '정렬', '읽음').
  - (10/30 추가) `POST /api/alerts/read`도 본문에 `me_id`(필수 정수)를 받는다. 다르면 목록을 만들거나 줄을 적기 전에 409 `account_changed`이고 `alerts` 줄이 그대로다. 없거나 정수가 아니면 422, 로그인이 없으면 번호가 없어도 401. 시험(10절 '읽음의 `me_id`'). 결정 기록 `2026-10-30-alerts-push-me-id.md`.
- 파일: `konnect/notify/alerts.py`, `konnect/api/routers/notify.py`, `tests/test_notify.py`, `tests/test_api_notify.py`
- 먼저 끝나야 할 것: ① S56, S46 ②, ② S38 ②
- S40에서 넘김(DB 리뷰): `alerts.key`는 길이 제한 없는 글이고 기본 키다. 6-3절의 `key` 모양 검사는 숫자 자릿수를 제한해 아주 긴 값이 422로 끝나게 한다(500이 되지 않게).
- S38에서 넘김: `verdicts`의 키와 `saved_plans`의 `id`는 `brief`처럼 지금 대표이고, 보이지 않는 것은 없다. 졸업생과 없는 사람 번호(탈퇴)는 `verdicts`가 빈 dict다. 한 대표로 담은 줄이 겹치면 `notify`는 하나라도 켰으면 참, `saved_at`은 먼저 담은 때다(AI가 정함).
- 10/21 사용자 정함: ②를 ①보다 먼저 하므로 ②는 `alerts.py`의 함수만 만든다. `program_alerts(conn, user_id)`는 6-2절 줄에서 `read`만 뺀 목록이고(졸업생과 없는 사람은 빈 목록, 순서는 정하지 않음), 마감 표시는 `until_text(day, today)`다. S55도 `notify/` 새 파일들을 만들고 있어 겹치는 파일을 줄이려는 것이다.
- 남은 것(①): `GET /api/alerts`는 `program_alerts`와 대화 셋을 합친 뒤 `alerts` 줄로 `read`를 달고, 30일·정렬을 한다. `routers/notify.py`·`main.py`·`test_api_notify.py`도 ①이다.
- 10/22 ①에서 문서에 없어 AI가 정함(`alerts.alert_list`·`mark_read`):
  - `POST /api/alerts/read`에서 `msg:`이 아닌 키가 지금 목록에 없으면 온 시각(`at`)을 몰라 줄을 만들지 않고 204다. 아무 키로 `alerts` 줄을 쌓지 못하게도 한다. 그래서 읽음을 적을 때 목록을 한 번 다시 만든다(`GET`과 같은 일).
  - 재학생 때 보낸 요청이 수락됐어도 졸업생에게는 대화 연결을 주지 않는다(`users.role`로 거른다. 3-2절 '졸업생은 새 메시지·새 질문만').
  - 30일은 온 시각이 '지금 − 30일' 이상인 것이 보이고, 반복 작업(S58)이 지우는 경계와 같은 `alerts.KEEP` 하나를 쓴다(`push.KEEP`은 지움). 같은 시각·같은 종류의 `key` 순은 글자 순이다.

### [x] S58. 반복 작업과 마감 휴대폰 알림 (5-3, 2-1)

마감 휴대폰 알림은 2026-11-06부터 보낸다(2절 11/5). 반복 작업은 교수님 서버(10/28 이사 뒤)에서만 돈다.

- 완료 기준(시험):
  - FastAPI가 켜질 때(lifespan) `NOTIFY_JOBS`가 참이면 1분마다 깨는 작업을 시작하고, 거짓이면 시작하지 않는다.
  - 하루 한 번 `at`이 30일 지난 `alerts` 줄과 시각이 지난 `chat_viewing` 줄을 지운다.
  - 2026-11-06부터 날마다 한국 시간 오전 9시 뒤에, 그날 남은 날이 7이나 1인 마감 알림 줄이 있는 재학생에게 보낸다(그날 담은 것 빼고). `due:{식별자}:{n}` 줄의 `pushed`를 거짓일 때만 참으로 바꾸는 쿼리로 한 번만 보낸다. 날짜는 코드에 둔다(설정이 아니다).
  - 시험(10절 '반복 작업', '마감 반복 작업', '지우기'의 뒤 문장).
- 파일: `konnect/notify/push.py`, `konnect/api/main.py`, `tests/test_notify.py`
- 먼저 끝나야 할 것: S57 ②
- S56에서 넘김(S56 재리뷰): `push.deliver`는 거래 하나를 연 채 구독마다 보내, 그동안 연결이 'idle in transaction'으로 잡히고 404·410으로 지운 구독 줄도 잠긴 채다. 대화 알림은 한 사람의 구독(5개까지)이라 두었다. 마감 휴대폰 알림은 여러 사람에게 보내므로 구독을 읽는 거래를 닫은 뒤 보내고, 404·410 지우기만 짧은 거래로 따로 한다(`deliver`도 같이 고친다).
- 교수님 서버 `.env`의 `NOTIFY_JOBS=true`·같은 VAPID 키와 이사 때 `push_subs` 비우기는 base 이사 작업이다(notify 5-4절, '이 목록에 넣지 않은 것').
- 남은 것(S58): ① 마감 휴대폰 알림은 9시 뒤 프로세스마다 하루 한 번 훑는다(AI가 정함, 1분마다 재학생 모두의 `program_alerts`를 만들면 무겁다). 그 뒤에 알림을 켠 사람은 그날 휴대폰 알림이 없고, 서버를 다시 켜면 그때 받는다. ② S56에 넘김: S56이 `alerts.py`에 `BODY_MAX`(100자)를 둔다. 둘 중 나중에 머지하는 쪽이 `push.BODY_MAX` 하나로 합친다. S56의 `alerts.py`가 `push`를 불러오고 `push.py`도 `alerts`를 불러오므로 둘 다 `from konnect.notify import <모듈>` 모양을 지킨다(함수를 바로 불러오면 순환 import 오류). → 10/22 S46 ②에서 합쳤다: 머지된 S56의 `alerts.py`는 `push`를 불러오지 않아 순환이 없고, `push.py`가 이미 불러오는 `alerts.BODY_MAX`를 쓴다(`push.BODY_MAX`는 지움). ③ base 이사 작업에 넘김: 교수님 서버의 FastAPI를 프로세스 여럿으로 띄우면 `NOTIFY_JOBS=true`는 하나에만 둔다. 둘 이상이어도 `pushed`로 한 번만 가지만 훑기·지우기가 프로세스 수만큼 돈다(S58 FastAPI 리뷰). ④ 사람별로 실패하면 1분 뒤 다시 훑되 하루 5번까지다(S58 재리뷰, 계속 실패하는 사람 때문에 매분 모두를 훑지 않게). 그래서 사람별 실패가 5분 넘게 이어지면 그 사람은 그날 휴대폰 알림이 없다. DB에 아예 못 붙으면 횟수에 세지 않아 DB가 돌아온 뒤 그날 안에 보낸다. ⑤ FastAPI를 끌 때 훑는 중이면 스레드가 끝날 때까지 기다리고, 그사이 강제로 끄면 보냄 표시만 하고 못 보낸 알림은 다시 가지 않는다(11절, 리뷰에서 `threading.Event`로 멈추는 안이 나왔으나 훑기는 하루 한 번 9시 몇 초라 넣지 않음).

## 11/6까지: 시안 v2 #371~#373 반영

- 근거: `docs/planning/spec/v2-1106.md`(제목 옆 괄호는 그 절)와 결정 기록 `2026-11-02-v2-port-before-homecoming.md`. 화면은 `front.md`의 같은 이름 절이다. 모듈 명세와 부딪히면 `v2-1106.md`가 먼저다.
- 레인(밤샘 자동 실행): 레인마다 작업 폴더 하나에서 위부터 차례로 한다. 레인 안의 다음 작업은 앞 작업 브랜치 위에서 딴다(같은 파일을 건드린다). PR까지 만들고 머지는 사람이 한다(main 머지 = Vercel 운영 배포). 막히면 묻지 않고 그 작업 폴더의 `BLOCKED.md`에 적고 다음 작업으로 간다.
  - 레인 1(서버 Board): S63 → S64 → S65 → S66
  - 레인 2(서버 학회): S60 → S61 → S62 → S67
  - 두 레인 모두 S59가 머지된 main에서 시작한다. 테이블이 이미 있으므로 이 작업들은 `backend/migrations/`를 건드리지 않는다. 테이블을 더 바꿔야 하면 멈추고 `BLOCKED.md`에 적는다.
- 리뷰: 전역 리뷰 규칙(PR당 최대 2번, 고친다·안 고친다·넘긴다). '보안' 줄이 있는 작업은 security-reviewer를 더하고 `xhigh`다.
- v2 때문에 바뀌는 기존 시험의 기대값은 고치거나 지워도 된다. PR 본문 '무엇을 바꿨나'에 고친 시험을 적는다(결정 기록 2026-11-02 '영향').

### [x] S59. v2 반영 마이그레이션 하나 (2절)

- 완료 기준(시험): `alembic upgrade head`와 `alembic check`가 통과하고 `core/tables`가 같은 칸이다. `tests/test_tables_v2.py`: 학회 여섯 값 밖 거절, 한 줄 소개 41자·희망 진로 31자 거절, 행사에 `author_id`가 있거나 채용에 `target`이 없으면 거절, `program_id`와 `board_post_id`가 둘 다 있으면 거절, `users` 줄을 지우면 그 사람의 글·반응·피드백이 함께 지워짐, 글을 지우면 `chat_requests.board_post_id`가 빈 값.
- 파일: `migrations/versions/20261102_*_v2_port.py`, `konnect/core/tables/account.py`(`users` 세 칸, `feedback`), `konnect/core/tables/community.py`(`board_posts`, `board_reactions`, `grad_credits`, `chat_requests.board_post_id`), `tests/test_tables_v2.py`
- 개발자 확인: 자기 전에 메인 세션이 한다(밤샘 레인이 아니다). 개발 DB는 개발자가 `!` 한 줄로 올리고 내리지 않는다(머지할 판이다). Supabase는 머리말의 SQL 방법. 둘 다 끝난 뒤 머지한다.

### [x] S60. 학회·한 줄 소개·희망 진로 (3-1, 4)

- 완료 기준(시험):
  - 재학생·졸업생 온보딩에 `society`가 없거나 여섯 값이 아니면 422, 있으면 저장된다.
  - `PATCH /api/me`: `society`(빈 값 422), `intro` 41자 422, `wish` 31자 422, 빈 글은 빈 값으로, 앞뒤 공백 지움, `me_id`가 다르면 409이고 그대로.
  - `GET /api/me`가 세 칸을 준다.
  - `GET /api/people/{id}`가 세 칸을 준다. 학회를 고른 사람(연락처에 나오는 사람)은 다른 조건 없이 열린다. 학회가 빈 값이고 다른 조건도 없으면 지금처럼 404.
- 파일: `konnect/account/profile.py`(`validate_patch`), 온보딩 코드, `api/routers/me.py`, `api/routers/community.py`(사람 프로필), `tests/test_api_me.py`, `tests/test_api_community.py`
- 보안: 공개 범위가 바뀐다(사람 프로필을 여는 조건).
- 정한 것(S60, AI가 정함): 한 줄 소개·희망 진로의 글자는 이름과 같은 검사다(줄바꿈·글자 방향 바꾸기 같은 제어·서식 문자는 422, 남에게 보이므로). 세 칸은 `public_profile`에 더해 사람 프로필의 바깥 칸(`career_line` 옆)으로 준다. 졸업생의 희망 진로도 저장된 그대로 주고 카드에 보일지는 화면이 정한다. 연락처 목록에 나오는 사람을 열면 `chat.ask`·`topics`도 같은 `openable`이라 그 사람에게 대화 요청을 보낼 수 있다(3-6절과 같은 방향).
- 남은 것: 3-1절 끝의 '버튼은 보는 사람의 신분과 관계없이'는 3-6절이라 S65 ①이 한다(이 작업에서 졸업생이 보면 지금처럼 `none`).

### [x] S61. 학회별 랭킹 (3-2, 4)

- 완료 기준(시험): 두 신분 회원의 점수를 더함, 0점 회원도 인원에 듦, 무소속·빈 값은 빠짐, 다섯 학회 모두 줄에 듦(회원 없으면 0점), 같은 점수는 같은 등수이고 자리는 가나다순, `helped` 합, `me`(위 학회까지 남은 점수, 1등이면 `goal_*`가 `null`이고 `progress` 100, 무소속이면 `null`들), 숨긴 리뷰는 빠짐. `GET /api/rank?role=`의 옛 시험은 새 모양으로 바꾸거나 지운다. 지난 학기 기록(`close_last`, `GET /api/me/rank-history`) 시험은 그대로 통과한다.
- 파일: `konnect/community/rank.py`, `api/routers/community.py`, `tests/test_community_rank.py`, `tests/test_api_community.py`
- 정한 것(S61, AI가 정함): 같은 점수의 자리는 v2 `localeCompare(…, 'ko')`와 같게 한글(한사랑)이 먼저이고 로마자는 대소문자 없이 글자 순이다(Node ICU로 확인). 진행 막대는 v2 `Math.round`대로 반올림이다(4절 예시 80 ÷ 120 → 67). `me.waiting`은 경험 나누기·summary와 같은 `waiting` 값이다(S60부터 재학생도 연락처에서 요청을 받을 수 있어 0이 아닐 수 있고, 신분과 관계없이 세는 것은 S65 ①과 같다). `GET /api/rank`는 `role`을 받지 않는다(와도 무시한다). 개인 순위(`_table`·`_me`)는 경험 나누기 `my_rank`(v2 `rankGoal`)와 사람 프로필 열기에 남기고, 개인 랭킹 화면에만 쓰던 칭호(`title`)·어제보다(`move`)는 지웠다. 차단 시험(`test_api_chat.py`의 `test_block_keeps_rank`)도 학회 점수로 바꿨다.
- 남은 것(S61): 개인 랭킹 화면이 없어져 사람 프로필을 여는 조건 가운데 '랭킹 화면의 자리 10번째까지'(`share.openable`)는 보이는 화면이 없다. 지울지는 사람이 정한다(공개 범위를 좁히는 일이라 이 작업에서 바꾸지 않았다). 응답 모양이 바뀌어 F78과 같이 머지한다.

### [x] S62. 연락처 목록 (3-3, 4)

- 완료 기준(시험): 신분별로 주고, 온보딩을 안 마쳤거나 학회가 빈 값인 사람과 탈퇴한 사람은 빠짐, 내 줄은 `me: true`, `role`이 둘이 아니면 422, 로그인이 없으면 401.
- 파일: `konnect/community/`(새 함수), `api/routers/community.py`, `tests/test_api_community.py`
- 보안: 가입자 목록을 보인다. 학회가 빈 값인 사람이 새지 않는지 본다.
- 정한 것(S62, AI가 정함): 새 함수는 사람 프로필을 여는 조건(`openable`)과 같은 파일의 `share.contacts`다. 대상 조건도 `openable`의 연락처 조건과 같다(온보딩을 마쳤고 `society`가 빈 값이 아님, 무소속 포함). `person`은 다른 목록과 같은 `public_profile`에서 만들어 사진은 2026-11-06부터다. 보는 사람은 신분·온보딩·학회와 관계없이 같은 목록을 받고(4절 '누가: 모두'), 로그인을 확인한 뒤 탈퇴가 먼저 확정됐으면 401이다. 새 주소라 F79보다 먼저 머지해도 지금 화면이 깨지지 않는다.

### [x] S63. Board 목록·상세·글쓰기 (3-4, 4)

- 완료 기준(시험): 탭별 종류, 늦게 올린 것이 먼저, 마감일이 지난 행사는 목록에서 빠지고 상세는 열림, 숨긴 글은 목록에서 빠지고 상세 404, 재학생은 목록 403이고 볼 수 없는 글 404·볼 수 있는 글 200. 글쓰기: 졸업생만(재학생 403), 행사 422, 세부가 표 밖이면 422, 채용은 `target` 필수·다른 종류는 `target`이 있으면 422, 길이, `me_id` 409. `mine`, `author` 모양, `request`는 이 작업에서 늘 `null`(S65가 채운다).
- 파일: `konnect/community/board.py`(새 파일), `api/routers/board.py`(새 라우터, `api/main.py`에 붙임), `tests/test_api_board.py`
- 보안: 외부 입력과 공개 범위(재학생이 볼 수 있는 글).

### [x] S64. 반응과 홈 슬라이드 (3-4 반응, 3-5)

- 완료 기준(시험): 두 번 눌러도 반응 하나, 취소, 볼 수 없는 글 404, `me_id` 409. 슬라이드: 행사·채용을 번갈아 5개, 한쪽이 모자라면 남은 쪽으로 채움, 졸업생 대상 채용·지난 행사·숨긴 글은 빠짐.
- 파일: `konnect/community/board.py`, `api/routers/board.py`, `tests/test_api_board.py`
- 먼저 끝나야 할 것: S63

### [x] S65. 대화 요청 누구나와 채용 문의 (3-6)

- 완료 기준(시험) ①(누구나 누구에게나, PR 하나): 졸업생→재학생·졸업생→졸업생·재학생→재학생 요청이 201, 익명도 누구나, 나 자신은 지금처럼 400 `self`. 사람 프로필 `button.kind`는 졸업생이 봐도 요청 상태대로, 선배 목록도 졸업생에게 버튼 칸. 새 질문 알림은 받은 사람에게, 대화 연결 알림은 보낸 사람에게(신분 무관). `waiting`은 신분과 관계없이 받은 대기 중 요청 수. 점수는 그대로(재학생이 답해도 응답 점수 없음). 지금의 `alumni_cannot_request` 시험은 v2 때문에 바꾸거나 지운다.
- 완료 기준(시험) ②(채용 문의, PR 하나): 졸업생이 졸업생 대상 채용에 201, 재학생이 재학생 대상 채용에 201, 내 글이면 400 `self`, `anon` 참이면 400 `bad_topic`, `program_id`와 같이 오면 400, 볼 수 없는 글 404 `post_not_found`, 1500자는 되고 1501자는 422(글 요청이 아니면 지금처럼 500자), 끝나지 않은 요청이 있으면 409 `already_requested`. `GET /api/chat`과 대화방에 `board_post` 칸, 글 상세의 `request` 칸. 
- 확인할 것(①): 대화 코드에 '보낸 사람은 재학생, 받는 사람은 졸업생'이라고 가정한 곳(점수의 응답·응답 만족, 답 기다리는 후배 수, 선배 목록, 알림, 차단, 탈퇴)을 찾아, 새 방향의 요청에서 틀린 값이 나오지 않는지 시험을 하나씩 더한다. 고칠 곳이 명세에 없는 동작이면 `BLOCKED.md`에 적는다.
- 파일: `konnect/community/chat.py`, `api/routers/chat.py`, `api/routers/community.py`, `konnect/notify/alerts.py`, `konnect/community/board.py`, `tests/test_api_chat.py`, `tests/test_api_community.py`, `tests/test_notify.py`
- 먼저 끝나야 할 것: S64
- 보안: 대화 요청 권한이 넓어진다(누구나 누구에게나, 익명 포함).
- ②에서 문서에 없어 AI가 정함: 채용 문의는 글마다 따로인 건이고 같은 사람의 기타 질문과 섞지 않는다(`chat.status`). 볼 수 있는 채용 글의 글쓴이에게 보내므로 사람 프로필을 열 수 있는지(6-12절)는 보지 않는다. 볼 수 없는 글의 글쓴이가 드러나지 않게 404 `post_not_found`를 `self`·`bad_topic`(받는 사람이 글쓴이가 아님)보다 먼저 본다. `board_post`와 알림의 주제('채용 · {제목}', v2 `topic`)는 보는 사람이 지금 볼 수 있는 글만이고, 숨긴 글은 지운 글처럼 기타 질문으로 보인다. 글 상세의 `request`는 건 상태가 `none`(내가 나갔거나 상대가 끝낸 방, 내가 차단해 닫은 방)이면 `null`이라 다시 문의할 수 있다.

### [x] S66. 졸업 정보와 Board 운영 명령 (3-7, 5)

- 완료 기준(시험): `GET /api/board/credits`는 올해 것만, 학회 순서(SOCIETIES)와 넣은 순서, 없으면 `groups` 빈 목록, 재학생 403. 운영 명령 `board-event`(필수 칸 검사), `board-hide`·`board-unhide`, `credits-add`·`credits-clear`.
- 파일: `konnect/community/board.py`, `konnect/community/ops.py`, `api/routers/board.py`, `tests/test_api_board.py`, `tests/test_community_ops.py`
- 먼저 끝나야 할 것: S65
- 문서에 없어 AI가 정함: `board-event`의 필수 칸은 제목·세부·주최·일시·본문이고 앞뒤 공백을 지운 빈 글은 거절한다. `--due`는 v2 b5(매주 정규 모임)처럼 뺄 수 있다. 글자 수는 DB 제약이 막는다. `board-hide`는 이미 숨긴 글이면 처음 숨긴 때를 두고, 없는 글 번호는 두 명령 모두 거절한다. `credits-add`는 이름을 한 줄씩 넣어 적은 순서가 번호 순서가 되고, 이름은 화면에 다시 찍지 않는다. Board 명령은 PROOF_DIR가 없어도 돈다. `total`은 올해 이름 수다.

### [x] S67. 피드백·문의와 답 알림 (3-8, 5)

- 완료 기준(시험): 저장되고 팀 메일 제목이 '[Konnect] 문의 {번호}번 접수'이며 본문에 내용·이름이 없음(가짜 메일), 메일이 실패해도 201, 하루(한국 날짜) 20번을 넘으면 429 `too_many`, `kind`·길이 422, `me_id` 409. `feedback-reply` 운영 명령 뒤 보낸 사람(재학생·졸업생)의 `GET /api/alerts`에 `feedback:{번호}` 알림, `POST /api/alerts/read`가 그 키를 받음, 30일 규칙.
- 파일: `konnect/account/feedback.py`(새 파일), `konnect/account/ops.py`, `konnect/notify/alerts.py`, `api/routers/me.py` 또는 새 라우터, `tests/test_api_feedback.py`, `tests/test_notify.py`
- 먼저 끝나야 할 것: S62
- 보안: 외부 입력(글)과 메일.
- 정한 것(S67, AI가 정함): 주소는 새 라우터 없이 `api/routers/me.py`에 둔다. `me_id`는 4절대로 쿼리이고 칸 검사 뒤에 본다(로그인 401, 칸 모양 422, `me_id` 409). 글은 리뷰 글처럼 앞뒤 공백을 빼고 1~1000자, 줄바꿈은 받고 NUL은 422다. 하루는 한국 0시부터 세고, `users` 줄을 잠가 겹친 요청도 20번까지다. 넘긴 요청은 저장도 메일도 없다. 답 알림의 `kind`는 `feedback`, 이름표는 '피드백·문의'(v2에 없어 기능 이름), `link`는 `null`(갈 곳이 없다, 알림 응답의 `link`가 문자열·`null`이 된다)이고, 같은 시각이면 3-2절 표의 종류 뒤다. `answer`와 `answered_at`이 둘 다 있을 때만 알림이고, 휴대폰 알림은 보내지 않는다(3-8절은 알림함만). Supabase 기간에 SQL 편집기로 답할 때도 `answered_at = now()`를 같이 적어야 알림이 생긴다. `feedback-reply`는 앞뒤 공백을 빼고 빈 답은 거절하며, 다시 적으면 답과 시각을 바꾸고 그 알림의 읽음 줄을 지워 새 알림이 된다(S67 리뷰, 옛 시각의 줄을 두면 반복 작업이 그 시각으로 지운 뒤 안 읽음으로 돌아간다).
- 남은 것(S67): 화면 알림함(`Alerts.tsx`)이 새 `kind`의 그림과 `link`가 `null`인 줄 누르기를 다뤄야 하는데 맡은 프론트 작업이 없다(F81은 버튼과 창만). `npm run gen:api` 뒤에는 `navigate(a.link)`가 자료형 오류가 된다.

## 이 목록에 넣지 않은 것

| 것 | 어디서 |
|---|---|
| 화면, 가짜 응답, `src/api/types.ts` 만들기 | `front.md` |
| 공지를 테이블에 넣기(적재) | `collect-process.md` P9 |
| base의 나머지(base 3-4~3-7절: 교수님 서버 배포와 그때의 `frontend/public/web.config`·`deploy/iis/web.config`, `deploy.ps1`·`install-services.ps1`·`konnect-api.xml`, 백업, 접속 기록 지우기, 10/28 이사). front.md가 `public/web.config`를 이 목록으로 넘겼다. `deploy/db-roles.sql`은 지금 Supabase용이라, 이사 작업이 교수님 서버용(관리자 계정으로 역할 만들기, 기본 권한 `FOR ROLE konnect_owner`, 사람 계정 `ops_*`와 그 기록 설정)을 더한다(S3 리뷰). 이사 때 notify `push_subs`를 비우고, 서버 `.env`에 Vercel과 같은 VAPID 키와 `NOTIFY_JOBS=true`를 넣는다(notify 2절 10/28, 5-4절). `ops_*`에는 `ops_queue` 권한을 주지 않고, 운영 명령이 쓰는 표의 권한(`delete_user`가 지우는 표 모두, `users`를 `FOR UPDATE`로 잠그는 UPDATE, S34 'S53에서 넘김'의 권한)을 준다. pg_dump로 옮기기 전에 `ops_queue`를 `error` 줄까지 비운다(S34, 10/22 사용자 정함) | base 명세는 머지됐다(#94). 다음 PR에서 이 파일에 이어 붙인다 |
| 졸업생 경력 확인(`career_checks`, `POST /api/me/career-check`) | 11/6 뒤 만들 때 정한다(community 3-17절) |
| 졸업생으로 바꾸기(`forget_student_plans`를 부르는 곳). 같은 거래에서 역할을 바꾸는 UPDATE를 `forget_student_plans`보다 먼저 한다(S26의 `FOR SHARE`와 짝, S22 리뷰). community 몫(보낸 대기 중 요청과 후배로 있는 대화방, 그 시즌의 점수, 추천인, 지난 학기 기록 표시)도 그때 정한다 | 2027년 2월 졸업 전(account 3-16절, community 2절) |
| 첫 적재 데이터 보기(programs 11절) | 10/26 전, 개발 밖 |

## 위험

- 10/23까지 5일에 바닥과 account 줄, 판정 함수, 테이블, 운영 일·해지·파기 요청 목록이 몰려 있다(PR 25개 남짓). 같은 날까지 채점(P7)과 적재(P9)도 해야 한다. 한 줄로는 어렵다. DB 없이 짤 수 있는 S6, S8 ①, S13, S18~S21은 지금 다른 작업 폴더에서 나란히 한다. 그래도 늦으면 시험 발송에 꼭 필요한 S1~S3, S5~S9, S11을 먼저 마치고 나머지를 10/24 QA 전까지로 미루는 안이 있다. account 2절의 10/23 완료 기준을 바꾸는 일이므로 그때 사용자가 정한다. 미루면 front F42 ①도 하루 밀린다.
- 10/21 community·notify를 더해 10/24까지 할 PR이 서버만 25개쯤(①·②를 따로 세면) 늘었다. 화면도 front.md에 25개쯤 늘었다. 같은 날까지 account·programs의 남은 작업과 채점·적재(P7·P9)도 있다. 늦으면 10/26 0시에 꼭 있어야 하는 것(S39·S40, S47·S48·S52·S53·S55와 그 앞 작업)을 먼저 하고, 랭킹·경험 나누기·알림함(S49~S51, S57) 등을 10/27 시연 전까지로 미루는 안이 있다. community·notify 2절의 10/24 완료 기준을 바꾸는 일이므로 그때 사용자가 정한다.
- community 대화는 3초마다, 채팅 목록은 10초마다 묻는다(community 4-11절). Vercel의 FastAPI가 요청마다 켜지면 대화방이 느릴 수 있다. 10/24 QA에서 보고 느리면 알린다.
- `pywebpush`가 Python 3.14에서 설치되지 않으면 S55에서 멈추고 개발자에게 넘긴다(notify 9절). 그동안 대화 휴대폰 알림(S56)과 로그아웃 때 구독 끊기도 함께 밀린다.
- `collect-process.md` P6~P9와 같은 사람이 한다. S4(공지 테이블, 10/22)가 늦으면 P9 적재와 S23부터가 함께 밀리고, 10/24 QA에 보일 공지가 없다.
- Vercel의 Python 3.14·`uv.lock` 지원과 FastAPI 입구 모양은 올려 보기 전에는 모른다(S3). 10/21에 막히면 결정 기록 `2026-10-15-pilot-on-vercel-supabase.md`의 버린 안을 다시 본다.
- S31·S32가 머지되기 전에는 해지를 알릴 수 없고 경고만 할 수 있다(S31 머리말). S32는 이사를 마치기 전까지라, 파일럿 첫 주에 해지할 일이 생기면 기다려야 한다.
- Gmail이 IMAP으로 지운 사본을 전체보관함에 남기는지는 10/23 시험 발송에서야 안다(S8 ②, DEC-992).
- Vercel의 FastAPI는 요청마다 켜질 수 있어 사본 지우기 재시도(S8 ②)와 운영 일 줄(S30)이 요청 시간에 더해진다. 10/23 시험 발송과 10/24 QA 때 응답이 느리면 알린다.

## 11/6까지: 시안 v2 11/3 다듬기(#386·#400·#406) 반영

- 근거: `docs/planning/spec/v2-1106.md` 10절. 어제 레인(S60~S67) 위에 잇는다.
- 레인(밤샘 자동 실행): 레인 1은 S66 뒤에 S69, 레인 2는 S67 뒤에 S68. 레인 안의 다음 작업은 앞 작업 브랜치 위에서 딴다. PR까지 만들고 머지는 사람이 한다.

### [x] S68. 첫 리뷰 보너스 (10-1)

- 완료 기준(시험): 묶음에 리뷰가 없던 활동에 다 채운 리뷰를 쓰면 그 사람 점수가 15점(10+5)이고, 그 뒤 다른 사람이 다 채운 리뷰는 10점이다. 같은 사람의 같은 묶음 둘째 리뷰는 지금처럼 0점. 첫 리뷰를 숨기거나 지우면 다음으로 다 채운 리뷰가 15점이 된다. 덜 채운 리뷰(팁이나 참여 시기가 빈 것)는 첫 리뷰를 차지하지 않는다. 첫 리뷰의 `completed_at`이 시즌 밖이면 5점도 세지 않는다. 학회별 랭킹 합산(S61)과 지난 시즌 기록(`close_last`)에도 들어간다. 사람 프로필 `stats`에 `first_review`가 있다.
- 파일: `konnect/community/rank.py`와 그 시험(`tests/test_community_rank.py` 또는 지금 랭킹 시험 파일)
- 먼저 끝나야 할 것: S61(레인 2에서는 S67 브랜치 위에서 딴다)

### [x] S69. Board 반응은 대상인 사람만 (10-2)

- 완료 기준(시험): 졸업생이 대상 `student` 채용에 `PUT`·`DELETE …/reaction`을 하면 403 `not_target`이고 `board_reactions`가 그대로다. 대상 `anyone` 채용·행사·경조사·모임은 졸업생도 200이다. 재학생은 대상 `student`·`anyone` 채용과 행사에 200이고, 대상 `alumni` 채용은 지금처럼 404 `post_not_found`다. `me_id`가 다르면 409이고 DB 그대로다.
- 파일: `konnect/community/board.py`, `api/routers/board.py`, `tests/test_api_board.py`
- 먼저 끝나야 할 것: S64(레인 1에서는 S66 브랜치 위에서 딴다)

## 11/6까지: 시안 v2 11/4 다듬기(#424) 반영

- 근거: `docs/planning/spec/v2-1106.md` 11절. 11/3 다듬기(S68·S69)가 머지된 main 위에서 시작한다.
- S70(마이그레이션)은 밤샘 레인이 아니라 메인 세션이 먼저 하고(Opus + xhigh 권함), 개발 DB와 Supabase 적용이 끝난 뒤 머지한다. 그 뒤에 S71~S74를 레인 하나(S71 → S72 → S73 → S74)로 돌린다. 레인 안의 다음 작업은 앞 작업 브랜치 위에서 딴다. PR까지 만들고 머지는 사람이 한다.

### [x] S70. v2 둘째 마이그레이션 (11-1)

- 완료 기준(시험): `alembic upgrade head`와 `alembic check`가 통과하고 `core/tables`가 같은 칸이다. `tests/test_tables_v2b.py`: `chat_messages.kind`가 세 값 밖이면 거절, 기본값 `text`, `reports.reason`이 여섯 값 밖이면 거절, `reports.detail` 301자 거절, 대화방(`chat_requests`)을 지우면 그 글과 `chat_images` 줄이 함께 지워짐, 기존 글·신고 줄은 `kind = 'text'`와 빈 `reason`으로 그대로 읽힘.
- 파일: `migrations/versions/20261104_*_v2_chat_media.py`, `konnect/core/tables/community.py`(`chat_messages.kind`, `chat_images`, `reports.reason`·`detail`), `tests/test_tables_v2b.py`
- 개발자 확인: 메인 세션이 한다. 개발 DB는 개발자가 `!` 한 줄로 올리고(내리지 않는다), Supabase는 머리말의 SQL 방법. 둘 다 끝난 뒤 머지한다.
- 먼저 끝나야 할 것: S59(머지됨)

### [x] S71. 대화방 링크·사진 보내기 (11-2)

- 완료 기준(시험): `kind: "link"`에 `https://`·`http://`로 시작하는 한 줄 주소는 201이고 `javascript:`·공백 있는 글·501자는 400 `bad_link`. 사진: JPEG 바이트는 201(`kind: "image"`, `text: ""`, `image_url`), 첫 바이트가 JPEG가 아니면 400 `bad_image`, 1MB 초과는 413, 한 사람이 같은 날 31번째는 429 `too_many`(한국 날짜), 닫힌 방은 409 `room_closed`, 다른 `me_id`는 409이고 DB 그대로. 사진 주소는 그 방의 두 사람만 200(`image/jpeg`)이고 제3자는 404 `room_not_found`, 숨긴 글은 404 `image_not_found`이며 방 응답의 `image_url`이 `null`. `GET /api/chat`의 `last_kind`. 사진·링크만 보낸 답은 응답·빠른 응답 점수를 주지 않는다. 휴대폰 알림 본문이 '사진을 보냈어요'·'링크를 보냈어요'. 대화방을 지우면 사진 줄도 사라진다. 숨긴 사진 글을 쓴 사람이 탈퇴하면 `report_holds.data`의 그 글에 `kind`와 사진(base64)이 남아, 상대도 나가 방이 지워져도 6개월 남는다(11-1절, community 4-10절. S70 리뷰에서 넘김).
- 파일: `konnect/community/chat.py`(또는 지금 글 보내기 파일), `api/routers/chat.py`, `konnect/notify/`(알림 본문), `konnect/community/forget.py`(`_hold_messages`), `tests/test_api_chat.py`, `tests/test_community_forget.py`
- 먼저 끝나야 할 것: S70

### [x] S72. 신고 사유 (11-3)

- 완료 기준(시험): `POST /api/chat/{id}/report`에 `reason: "other"`와 `detail` 1~300자는 204이고 `reports.reason`·`detail`이 저장됨. `other`인데 `detail`이 비었거나 301자, `other`가 아닌데 `detail`이 있거나, `reason`이 여섯 값 밖이면 422이고 줄·메일 없음. 본문이 없는 옛 요청은 204이고 `reason`이 빈 값. 같은 사람이 처리 전에 다시 신고하면 줄·메일이 더 생기지 않고 처음 사유가 남음. 메일 제목·본문에 사유가 없음. 리뷰 신고는 그대로. 숨긴 글을 쓴 사람이 탈퇴해 만든 `report_holds.data`의 신고 기록에 `reason`·`detail`이 있어, 그 뒤 신고한 사람이 탈퇴해 신고 줄이 지워져도 남는다(community 4-10절. S70 리뷰에서 넘김).
- 파일: `konnect/community/chat.py`(신고), `api/routers/chat.py`, `konnect/community/forget.py`(`_hold_messages`), `tests/test_api_chat.py`, `tests/test_community_forget.py`
- 먼저 끝나야 할 것: S71(같은 레인)

### [x] S73. 사람 프로필에 쓴 리뷰 전체와 문의한 활동 (11-4)

- 완료 기준(시험): `GET /api/people/{id}`가 `reviews`(그 사람의 보이는 리뷰 전체, 숨긴 리뷰와 보이지 않는 프로그램의 리뷰 제외, 처음 쓴 때가 늦은 순)를 준다. 내가 받은 익명 아닌 대화 요청의 보낸 사람은 열리고(`asked`에 그 요청들의 활동, 같은 활동은 한 번, 기타 질문 제외), 익명 요청의 보낸 사람 번호는 404 `person_not_found`다. 차단했거나 차단받은 사람도 404. 이미 열리던 사람(선배 목록·랭킹·리뷰 쓴 사람·내가 보낸 요청의 받는 사람)은 그대로 열리고 `recent_reviews`·`stats` 값이 바뀌지 않는다. 기존 시험의 기대값은 고치지 않고 칸만 더한다.
- 파일: `konnect/community/people.py`(또는 지금 사람 프로필 파일), `api/routers/people.py`, `tests/test_api_people.py`
- 먼저 끝나야 할 것: S72(같은 레인), S65

### [x] S74. 홈 슬라이드 종류 (11-5)

- 완료 기준(시험): `GET /api/board/picks?cat=event`는 볼 수 있는 행사 앞의 5개만, `cat=job`은 대상이 `student`·`anyone`인 채용 앞의 5개만, `cat=all`과 생략은 지금 값. 지난 행사·숨긴 글은 어느 값에서도 빠짐. 다른 `cat`은 422. 졸업생이 불러도 같은 규칙(대상 `alumni` 채용은 재학생에게 안 보이는 규칙 그대로).
- 파일: `konnect/community/board.py`, `api/routers/board.py`, `tests/test_api_board.py`
- 먼저 끝나야 할 것: S73(같은 레인), S64

## 11/6까지: 시안 v2 11/5 다듬기(#444) 반영

- 근거: `docs/planning/spec/v2-1106.md` 12절. 메인 세션이 차례로 한다(S75 → S76 → S77).

### [x] S75. v2 셋째 마이그레이션: Board 제약 넓히기 (12-1)

- 완료 기준(시험): `alembic upgrade head`와 `alembic check`가 통과하고 `core/tables`가 같은 제약이다. `tests/test_tables_v2c.py`: `mixer` 글을 넣을 수 있음, 졸업생이 쓴 행사(대상 있음)를 넣을 수 있음, 운영팀 행사(쓴 사람·대상 빈 값)를 넣을 수 있음, 쓴 사람 없는 `job`·`mixer`는 거절, 대상 없는 `job`은 거절, 대상 있는 `occasion`·`meetup`·`mixer`는 거절, 다섯 밖의 `cat`은 거절.
- 파일: `migrations/versions/20261105_*_v2_board_mixer.py`, `konnect/core/tables/community.py`, `tests/test_tables_v2c.py`
- 개발자 확인: 개발 DB는 개발자가 `!` 한 줄로 올리고(내리지 않는다), Supabase는 머리말의 SQL 방법. 둘 다 끝난 뒤 머지한다.
- 먼저 끝나야 할 것: S70(머지됨)

### [x] S76. Board 종류: 선후배 모임, 졸업생 행사, 슬라이드 (12-2)

- 완료 기준(시험): 졸업생이 `event`(세부 네 값, 대상 필수)와 `mixer`(세부 여섯 값, 대상 없음)를 올린다. 틀린 세부·대상은 422이고 줄이 없다. `tab=konnect`에 `mixer`가 들고 `tab=news`에는 들지 않는다. 재학생은 선후배 모임과 대상이 빈 값·`student`·`anyone`인 행사를 열고, 대상 `alumni` 행사는 404다. 대상 `student` 행사에 졸업생이 반응하면 403 `not_target`. 학회 모임은 내 학회가 다르면 누르기가 403 `society_only`이고 줄이 없으며, 이미 누른 줄은 취소할 수 있다. `누구나` 모임은 누구나 누른다. `picks`의 `all`은 행사·채용·모임을 번갈아 5개이고 대상 `alumni` 행사가 빠진다. `cat=mixer`는 모임 앞의 5개다. 다른 `cat`은 422다.
- 파일: `konnect/community/board.py`, `api/routers/board.py`, `tests/test_api_board.py`
- 먼저 끝나야 할 것: S75

### [x] S77. 참여자 명단 API (12-3)

- 완료 기준(시험): 행사·선후배 모임·졸업생 모임은 글을 볼 수 있는 사람이면 200이고 대상이 아닌 사람과 다른 학회 사람도 받는다. 채용·경조사는 쓴 사람만 200이고 그 밖은 403 `not_author`다. 볼 수 없는 글·숨긴 글은 404 `post_not_found`, 로그인이 없으면 401이다. 내 줄이 맨 위이고 이름 그대로이며 나머지는 먼저 누른 순서에 `첫 글자○○`다. 응답 어디에도 다른 사람의 원래 이름·번호·학과·사진이 없다(키 목록을 비교한다). 탈퇴한 사람은 빠진다.
- 파일: `konnect/community/board.py`, `api/routers/board.py`, `tests/test_api_board.py`
- 먼저 끝나야 할 것: S76

### [x] S78. Board 내 글 고치기·지우기 API (13)

- 완료 기준(시험): `PATCH /api/board/{id}`는 쓴 사람이 세 칸(`title`·`schedule`·`body`)을 보내면 200으로 고친 글을 주고 `created_at`·반응 수·`reacted`는 그대로다. 제목 0자·41자, 일시 41자, 내용 0자·1001자, NUL, 공백만, `cat`·`sub`·`target`이 섞인 본문은 422이고 줄이 그대로다. 남의 글과 운영팀 행사는 볼 수 있어도 403 `not_author`이고 줄이 그대로다. 없는 글·숨긴 글(쓴 사람이 불러도)·재학생이 볼 수 없는 글은 404 `post_not_found`다. `DELETE /api/board/{id}`는 쓴 사람이면 204이고 `board_reactions`가 함께 사라지며 그 글로 보낸 `chat_requests`는 남고 `board_post_id`만 비고, 이어서 `GET /api/board/{id}`가 404, `GET /api/chat`의 `board_post`가 `null`이다. 같은 지우기를 한 번 더 보내면 404다. 두 요청 모두 `me_id`가 다르면 아무것도 하기 전에 409 `account_changed`이고 DB가 그대로이며, `me_id`가 빠지면 422, 로그인이 없으면 401이다. 목록·슬라이드·참여자 명단에서 지운 글이 빠진다.
- 파일: `konnect/community/board.py`, `api/routers/board.py`, `tests/test_api_board.py`. DB 구조는 바꾸지 않는다(바꿔야 하면 멈추고 개발자에게). 권한(쓴 사람 확인)과 `me_id`라서 Codex 리뷰는 `xhigh`.
- 먼저 끝나야 할 것: S77
