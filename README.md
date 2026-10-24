# konnect

## 처음 시작하기 (Windows)

1. 아래 두 가지는 직접 설치한다. 설치했으면 건너뛴다.
   - [Git](https://git-scm.com/downloads/win)
   - [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/): 설치 후 재부팅하고, 처음 실행할 때 약관에 동의한다.
2. 저장소를 받는다.
   ```
   git clone https://github.com/firebim/konnect.git
   cd konnect
   ```
3. Docker Desktop을 켠다.
4. 설치 스크립트를 실행한다. 처음 1번 실행하고, 라이브러리가 바뀌면 다시 실행한다.
   ```
   powershell -ExecutionPolicy Bypass -File .\setup.ps1
   ```
   스크립트가 하는 일:
   - uv가 없으면 설치한다.
   - Python 3.14와 백엔드 라이브러리를 설치한다 (`uv sync`).
   - Node.js가 없으면 Node 26을 설치한다. 다른 버전이 있으면 바꾸지 않고 안내만 한다.
   - 프론트 라이브러리를 설치한다 (`npm ci`, `package-lock.json`이 생긴 뒤부터).
   - `.env`가 없으면 `.env.example`을 복사해서 만든다. 개발 PC는 만든 `.env`의 `COOKIE_SECURE`를 0으로 적는다(서버는 빈 값 그대로 둔다).
   - 개발용 PostgreSQL을 띄운다 (`docker compose up -d`).

   마지막에 "직접 해야 할 일"이 나오면 그대로 하고 다시 실행한다. 여러 번 실행해도 된다.

## 자주 쓰는 명령

| 할 일 | 명령 |
|---|---|
| 개발용 DB 켜기 / 끄기 | `docker compose up -d` / `docker compose down` |
| 백엔드 라이브러리 추가 | `backend` 폴더에서 `uv add <이름>`. `pyproject.toml`과 `uv.lock`을 함께 커밋한다 |
| 백엔드 테스트 | 개발용 DB를 켜고 `backend` 폴더에서 `uv run --env-file ../.env pytest`. 먼저 아래 '테이블 만들기·맞추기'를 한다. PR을 올리면 GitHub도 같은 테스트를 돌린다 |
| 테이블 만들기·맞추기 | `backend` 폴더에서 `uv run --env-file ../.env alembic upgrade head`. 다른 사람의 테이블 변경을 받은 뒤에도 한다 |
| 테이블 확인 | `backend` 폴더에서 `uv run --env-file ../.env alembic check`. 테이블 모델(`konnect/core/tables/`)과 마이그레이션의 표·칸·자료형·기본값·제약 이름이 다르면 실패한다. CHECK 안의 조건과 기본 키 변경은 잡지 못해 시험(`tests/test_tables_<모듈>.py`)으로 본다. GitHub도 PR마다 돌린다 |
| 테이블 바꾸기 | `konnect/core/tables/<모듈>.py`를 고친 뒤 `backend` 폴더에서 `uv run --env-file ../.env alembic revision --autogenerate -m "<짧은 영어>"`. 만든 `migrations/versions/` 파일은 사람이 읽고 고친다. `backend/migrations/`를 바꾸는 일은 개발자 확인이 필요하다(AGENTS.md) |
| API 실행 | 개발용 DB를 켜고 `backend` 폴더에서 `uv run --env-file ../.env uvicorn konnect.api.main:app --reload --host 127.0.0.1`. `http://127.0.0.1:8000/docs`에서 눌러 본다 |

개발용 DB는 PC마다 따로 돈다(`127.0.0.1:5432`). 다른 PC의 DB 데이터는 보이지 않는다.

마이그레이션(base 명세 6-4절):

- 마이그레이션은 머지된 순서로 한 줄로 잇는다. 두 PR이 같은 판 뒤에 마이그레이션을 만들면 머리가 둘이 되어 `alembic upgrade head`가 실패한다. 각 PR의 검사는 따로 통과하므로, 마이그레이션이 있는 PR은 머지 바로 전에 `main`을 다시 합쳐 GitHub 검사를 본다. 머리가 둘이면 나중에 머지하는 PR이 자기 파일의 `down_revision`을 먼저 머지된 판으로 고친다(rebase하지 않는다).
- Supabase에 테이블을 만들 때(개발 담당만, 10/26 전):
  1. `.env`에 `MIGRATION_DATABASE_URL=postgresql+psycopg://postgres:<비밀번호>@<호스트>:5432/postgres?sslmode=require`를 넣는다. Supabase 소유 계정의 직접 연결 주소다. 비밀번호의 `@`·`:`·`/` 같은 글자는 퍼센트 인코딩한다(`@`는 `%40`). 직접 연결이 IPv6만 되어 막히면(무료 요금제) 세션 방식 연결 묶음(포트 5432, 계정 이름 `postgres.<프로젝트 번호>`)을 쓰고, 거래 방식(포트 6543)은 쓰지 않는다.
  2. `backend` 폴더에서 `uv run --env-file ../.env alembic -x target=<호스트> upgrade head`. `127.0.0.1`이 아닌 DB는 `-x target`이 주소의 호스트와 같고 `sslmode`가 `require`·`verify-ca`·`verify-full`일 때만 돈다. `.env`에 줄이 남아 있어도 평소 명령은 멈춘다. 바깥 DB에는 `downgrade`가 돌지 않는다.
  3. 끝나면 그 줄을 `.env`에서 지운다(`pytest`는 줄이 있으면 스스로 멈춘다).
- 10/26부터는 Supabase에 직접 붙지 않는다. `alembic upgrade <Supabase의 지금 판>:head --sql`로 뽑은 SQL을 SQL 편집기에서 돌린다(`docs/planning/tasks/server.md` '개발자 확인').

Vercel·Supabase에 올리기(개발 담당만, 이사를 마칠 때까지. base 명세 3-3절, `server.md` S3):

1. Supabase 프로젝트는 지역 'Northeast Asia (Seoul)'로 만든다(나중에 못 바꾼다). Data API는 만들 때 Postgres 연결만 고르거나, 만든 뒤 Data API 화면에서 'Enable Data API'를 끈다. 그 화면에서 꺼진 것을 본다(표가 없을 때는 켜져 있어도 데이터가 안 나오므로 anon 키로는 7번에서 본다). Database Settings에서 'Enforce SSL on incoming connections'를 켠다. `sslmode`를 빠뜨린 주소도 암호화 없이 붙지 못한다.
2. SQL 편집기에서 `deploy/db-roles.sql` 내용을 돌린다. `konnect_app` 비밀번호는 SQL 편집기에 치지 않는다. 그 편집기의 `postgres` 계정은 `ALTER ROLE` 같은 구조 바꾸기 문장을 DB 기록에 남겨서 평문 비밀번호가 기록에 남는다. 대신 개발용 DB를 켠 폴더에서 `docker compose exec db psql "postgresql://postgres.<프로젝트 번호>@<연결 묶음 호스트>:5432/postgres?sslmode=require"`로 붙어 `\password konnect_app`을 친다. psql이 PC에서 해시로 바꿔 보낸다.
3. SQL 편집기에서 `create extension if not exists pgaudit;`와 `alter role postgres set pgaudit.log to 'read, write, ddl, role';`를 돌린다. SQL 편집기(`postgres`)의 읽기·쓰기·구조 바꾸기와 권한 바꾸기를 남긴다(base 명세 3-7절). `konnect_app`에는 켜지 않는다. 실제로 남는지는 7번에서 본다.
4. Vercel 프로젝트는 저장소 최상위를 루트로 가져온다. `vercel.json`의 `services`가 `frontend/`(화면)와 `backend/`(FastAPI, 입구 `konnect.api.main:app`)를 따로 빌드하고 `/api/*`만 FastAPI로 보낸다. 배포는 `main`만 한다(`git.deploymentEnabled`). Settings의 Deployment Protection이 Standard Protection인지 본다. 운영 주소 밖의 배포 주소(지난 배포 포함)는 Vercel 로그인 없이 열리지 않는다.
5. Vercel 환경변수는 Production에만 넣는다. 미리보기 배포가 운영 DB에 붙지 않게 하려는 것이다.
   - `DATABASE_URL=postgresql+psycopg://konnect_app.<프로젝트 번호>:<비밀번호>@<연결 묶음 호스트>:6543/postgres?sslmode=require`(거래 방식 연결 묶음). `sslmode=require`가 없으면 암호화 없이 붙을 수 있다. 비밀번호 글자는 위 마이그레이션처럼 퍼센트 인코딩한다. `konnect_app` 비밀번호는 Vercel 환경변수에만 둔다. 이 계정은 비밀번호만으로 어디서나 연결 묶음에 붙고 pgaudit도 꺼져 있다.
   - `APP_URL=https://<프로젝트>.vercel.app`(끝에 `/` 없이).
   - account 항목(`AUTH_SECRET`, `EMAIL_HASH_KEY`, `SMTP_*`, `MAIL_FROM`, `IMAP_HOST`, `TEAM_GMAIL`)은 그것을 쓰는 API가 머지되면 넣는다(10/23 시험 발송 전).
   - 가입 막기(account 2-2절)는 `SIGNUP_OPEN_AT=2026-10-26T00:00:00+09:00`, `SIGNUP_TEST_EMAILS`(시험할 팀원 Gmail을 쉼표로)다. `.env.example`의 `2000-01-01…` 값을 넣으면 가입 막기가 오류 없이 풀린다.
   - 넣지 않는다: `MIGRATION_DATABASE_URL`(소유 계정), `CRAWLER_CONTACT`·`KONNECT_DATA_DIR`·`LLM_*`(수집·가공만 쓴다), `COOKIE_SECURE`(비어 있어야 서버로 본다).
6. 화면 빌드의 Node는 Vercel 기본값 24를 그대로 둔다. Vercel에는 26이 없다(결정 기록 `2026-10-19-vercel-build-node24.md`). 저장소의 26 고정(`.nvmrc`, CI)은 그대로다.
7. 확인:
   - 휴대폰 LTE로 `https://<프로젝트>.vercel.app/api/health`가 `"db": 1`이다. FastAPI가 서울에서 도는지는 응답 머리 `x-vercel-id`(`<거친 엣지 지역>::<함수 지역>::<id>`)에서 id 바로 앞 칸이 `icn1`인지, 또는 배포 화면 Functions의 지역으로 본다. 맨 앞 칸은 거친 엣지라 한국에서 부르면 늘 `icn1`이다.
   - 깊은 주소(예: `/programs/1`)에서 새로고침해도 화면이 열리고, `/docs`는 화면의 '찾을 수 없음'이다.
   - 표가 생긴 뒤(공지 테이블 적용 때) SQL 편집기에서 `select p, has_table_privilege('konnect_app', 'notices', p) from unnest(array['select', 'insert', 'update', 'delete']) p;`와 `select has_sequence_privilege('konnect_app', pg_get_serial_sequence('notices', 'id'), 'usage');`가 모두 참이다.
   - 같은 때 anon 키로 `https://<프로젝트 번호>.supabase.co/rest/v1/notices`를 불러 줄이 나오지 않는다(`server.md` '개발자 확인').
   - 같은 때 SQL 편집기에서 `select count(*) from notices;`를 돌리고, Logs의 Postgres 기록에서 `AUDIT`과 `-- source: dashboard`가 든 줄을 찾는다. 결과는 어느 쪽이든 처리방침 제9조의 확인 필요 칸에 적고, 남지 않으면 base 명세 11절대로 제9조를 고친다(account, base 명세 2-1절).

운영 일(개발 담당만, 10/25부터 이사를 마칠 때까지. account 명세 5-1절, `server.md` S30·S32). SQL 편집기에서 하고 볼 때마다 접속 대장에 적는다:

- 해지·이의 결과·학과 고치기는 `ops_queue`에 한 줄을 넣는다. 서비스가 다음 `GET /api/me`·`/api/auth/*` 요청 때 처리하고 줄을 지운다.
  - `insert into ops_queue (action, email, args) values ('terminate', '<Gmail>', '{}');`
  - `objection-result`의 `args`는 `{"result": "terminate"}`(해지 사유가 인정됨) 또는 `{"result": "cancel"}`(해지를 거둠)이다.
  - `fix-department`의 `args`는 `{"department": "<새 학과>"}`이고 학과 이름은 `backend/konnect/core/departments.py` 그대로 쓴다.
- 요청·이의 메일은 보낸 주소를 아래 `<Gmail>`처럼 정리한 값이 넣을 주소와 같은지 본다. 다르면 본인인지 먼저 확인한다(처리방침 제8조).
- 넣은 뒤 사이트를 한 번 열고 `select id, action, error from ops_queue;`로 줄이 지워졌는지 본다. 실패 알림 메일은 팀 Gmail 하루 발송 한도에 걸리면 가지 않는다. `error`가 있으면(예: `Refused: objection_pending`) 원인을 고친 뒤 `error`를 NULL로 비운다. 할 일이 없어진 줄은 이메일이 남지 않게 `delete from ops_queue where id = <번호>;`로 지운다.
- 해지는 이의 기간(알린 날을 빼고 7일)이 끝난 다음 날 넣는다. 넣기 전에 팀 Gmail에 아직 적지 않은 이의 메일이 없는지 본다. 이의를 적은 사람은 `terminate`가 거절하므로 `objection-result`로 하고, 이것도 이의 기간이 끝난 뒤에만 해지된다(약관 제10조 3항).
- `objection-result`를 넣기 전에 결과를 그 Gmail로 알린다(약관 제10조 4항). 탈퇴한 사람의 보관 줄은 처리하면 지워져 주소가 남지 않는다.
- `error`가 `Refused: no_user`면 주소를 다시 보고, `objection_holds`에서 그 주소를 찾는다. 처리하는 사이에 탈퇴했을 수 있다.
- 이의 중 탈퇴한 사람은 같은 Gmail로 바로 다시 가입할 수 있다(약관 제4조 4항). `objection-result`는 그 보관 줄(`objection_holds`)을 먼저 처리하고, 보관 줄이 둘 이상이거나 같은 Gmail의 계정이 있으면 `Refused: ambiguous`로 멈춘다. 이때:
  - 해지 기록(`termination_records`)과 계정(`users`)은 SQL로 넣거나 지우지 않는다. 해지 기록의 이메일 칸은 서버 비밀 키로 만들어 SQL 편집기에서 만들 수 없고, 키를 SQL에 넣으면 감사 기록에 남는다. 계정은 서비스의 탈퇴·해지로만 지운다.
  - 거두는 결과는 SQL로 지운다. 보관 줄은 `delete from objection_holds where id = <번호>;`, 계정의 해지 알림은 `delete from termination_notices where user_id = <번호>;`이다.
  - 보관 줄을 SQL로 지울 때는(아래 두 경우도 같다) 먼저 그 줄로 둔 숨긴 리뷰를 `objection-result`처럼 지운다(community 명세 4-10절). 처리 전 신고가 있는 리뷰는 `update reviews set deleted_at = now(), hold_id = null where hold_id = <번호> and exists (select 1 from reports p where p.review_id = reviews.id and p.done_at is null);`로 지우기를 미루고, 나머지는 `delete from reviews where hold_id = <번호>;`로 지운다.
  - 보관 줄의 결과가 해지면 같은 Gmail의 계정에 해지 알림부터 하고(약관 제4조 3항, 제10조 3항), 그 계정이 해지되거나 탈퇴한 뒤 `objection-result`를 다시 넣는다. 계정 쪽도 이의 결과가 해지라 서로 막히면 보관 줄을 지우고 계정 쪽을 처리한다. 계정 해지 기록의 6개월이 더 늦게 끝난다.
  - 해지할 보관 줄이 둘이면 먼저 탈퇴한 줄을 지우고 남은 줄을 처리한다. 나중 줄의 6개월이 더 늦게 끝난다.
- SQL 편집기에서는 문장을 한 번에 하나씩 실행한다. 여러 문장을 한 번에 실행하면 한 거래가 되어 서비스의 탈퇴와 교착할 수 있다(community 명세 5절).
- 날마다 한 번 community 명세 5절의 지우기 두 문장(`DELETE FROM chat_requests r …`, `DELETE FROM reviews v …`)을 돌린다. 두 사람 모두에게 없는 대화(차단 뒤 상대가 거절한 요청 등)와, 지우기를 미뤘지만 처리 전 신고가 없어진 리뷰를 지운다. 이사 뒤에는 `destruction-list`가 한다(`server.md` S53·S34).
- 해지 알림(`termination_notices`)을 손으로 적을 때:
  - `notified_at`에 `+09:00`을 붙인다. 없으면 UTC로 읽혀 기간이 하루 어긋날 수 있다.
  - 알림·경고의 `reason`은 해지 기록과 보관 줄에 그대로 옮겨지므로 실명 같은 개인정보를 쓰지 않는다.
  - 이의 메일을 받으면 답장보다 먼저 `update termination_notices set objection_at = now() where user_id = (select id from users where email = '<Gmail>');`을 돌리고 바뀐 줄이 1인지 본다. 여기서 `<Gmail>`은 @ 앞부분을 소문자로 바꾸고 '+'부터 지운 뒤 점(.)을 빼고 `@gmail.com`을 붙인 주소다(예: `Hong.Gil+a@gmail.com` → `honggil@gmail.com`, 4-1절, `users.email`). 0이면 주소를 다시 보고, `users`와 `objection_holds`에서 그 주소를 찾는다. 이미 탈퇴했으면 해지 기록이나 보관 줄이 생겼을 수 있다.

운영 명령(이사 뒤 교수님 서버, 팀원 각자. account 명세 5-1절, `server.md` S34). 이사 뒤에는 `ops_queue`를 쓰지 않는다:

- 운영 파일은 저장소 밖(예: `$HOME\konnect-ops.env`)에 자기 것만 두고 `OPS_DATABASE_URL=postgresql+psycopg://ops_<번호>:<비밀번호>@<DB 주소>/konnect`(뒤에 `?`를 붙이지 않는다)와 아래 표의 필요한 값만 넣는다. 서비스 `.env`·`AUTH_SECRET`·서비스 계정(`konnect_app`)은 쓰지 않는다(서비스 계정이면 명령이 멈춘다).
- `EMAIL_HASH_KEY`를 넣으면 `backend` 폴더에서 `uv run --env-file $HOME\konnect-ops.env python -c "from konnect.account.email import email_hash; print(email_hash('konnectsample01'))"`의 결과가 서비스(Vercel)에서 돌린 결과와 같은지 본다. 다르면 해지 기록이 맞지 않아 6개월 다시 가입 거절이 걸리지 않는다(4-9절).
- 그 PowerShell 창에서 먼저 `Set-PSReadLineOption -HistorySaveStyle SaveNothing`을 돌린다. 끄지 않으면 `--email`의 주소가 명령 기록 파일에 기한 없이 남는다. 이 설정은 입력만 끈다. 서버에 PowerShell Transcription 정책이 켜져 있으면 `destruction-list`·`destruction-done`이 화면에 보인 이름·학번도 기록에 남으므로 이사 때 그 정책을 확인한다.
- `backend` 폴더에서 `uv run --env-file $HOME\konnect-ops.env python -m konnect.account.ops <명령>`(Windows PowerShell은 `~`를 풀지 않는다). 인자는 `<명령> --help`로 본다. 필요한 값이 없거나 거절되면(`하지 않았다: Refused: <코드>`) 아무것도 바꾸지 않고 멈춘다. 코드의 뜻과 푸는 순서는 위 '운영 일'과 같다.

| 명령 | 필요한 값(`OPS_DATABASE_URL` 밖) |
|---|---|
| `warn --email --reason`, `notify-termination --email --reason` | 없음. `--reason`은 해지 기록에 옮겨지므로 실명을 쓰지 않는다 |
| `record-objection --email [--at 2026-11-02T23:50+09:00]` | 없음. 이의 메일을 받은 일시를 적는다(없으면 지금). 이의 기간이 지난 이의는 거절한다 |
| `terminate --email`, `objection-result --email --terminate` | `EMAIL_HASH_KEY`(Vercel과 같은 값), `SMTP_HOST`·`SMTP_USER`·`SMTP_PASSWORD`·`MAIL_FROM`·`TEAM_GMAIL`, `PHOTO_DIR`(서비스와 같은 사진 폴더. 틀리면 멈춘다), `PROOF_DIR`(서비스와 같은 참여 인증 사진 폴더. 11/6 전에도 넣는다. 틀리면 멈춘다) |
| `objection-result --email --cancel` | 없음 |
| `fix-department --email --department` | `SMTP_HOST`·`SMTP_USER`·`SMTP_PASSWORD`·`MAIL_FROM` |
| `destruction-list` | `ALUMNI_FILE_DIR`(서비스와 같은 폴더. 틀리면 멈춘다). 개인정보 보호책임자가 날마다 돌린다. 줄마다 기한(올린 날 + 5일)이 나오고, `← 기한 지남`이 붙은 줄은 바로 학과에 요청한다. 7일 지난 동문 파일, 6개월 지난 해지 기록, 지난 인증 기록, community의 기한 지난 줄도 함께 지운다. 지우지 못한 동문 파일은 화면에 기록이 나온다 |
| `destruction-done --id <번호>` | 없음. 학과에 파기를 요청한 뒤 돌린다. 그 줄과, 그 줄을 올리기 전에 그 학과에 준 제공 기록을 지운다. 화면에 나온 줄이 지우려던 줄이 아니면 그 학과에 그 사람의 파기를 바로 손으로 요청한다(줄과 제공 기록은 이미 지워졌다) |
| `service-end` | `SMTP_HOST`·`SMTP_USER`·`SMTP_PASSWORD`·`MAIL_FROM`·`TEAM_GMAIL`. 서비스를 끝낼 때 제공 기록이 있는 모든 사람을 파기 요청 목록에 올린다. 잘못 돌렸으면 `destruction-done`으로 되돌리지 않는다(제공 기록까지 지워져 나중 파기 요청이 빠진다). SQL로 그때 올린 `destruction_requests` 줄만 지우고, 알림에 '받기 전 동문 파일을 지웠다'가 붙은 학과는 다시 내보낸다 |
| `notice-mail --subject <제목> --body-file <UTF-8 글 파일> [--after-id <번호>]` | `SMTP_HOST`·`SMTP_USER`·`SMTP_PASSWORD`·`MAIL_FROM`. 모든 이용자에게 한 통씩 따로 보낸다. 인증번호 메일과 같은 팀 Gmail 하루 발송 한도를 써서 그날 인증번호 메일이 막힐 수 있다. 이용자가 적은 밤에 보낸다. 중간에 멈추면 화면에 나온 `--after-id`를 붙여 다시 돌린다. 붙이지 않으면 이미 받은 사람이 또 받는다. 멈춘 사람(화면의 번호)은 받았을 수도 있어 두 번 받을 수 있다. 실패 종류가 받는 주소 거절(`SMTPRecipientsRefused`)일 때만 그 번호를 `--after-id`로 주어 건너뛰고, 건너뛴 번호를 적어 두었다가 따로 보낸다. 다른 실패(하루 한도, 로그인)는 원인을 고친 뒤 같은 `--after-id`로 다시 돌린다 |

참여 인증 사진(2026-11-06부터, community 명세 5절, `server.md` S54). 같은 운영 파일에 `PROOF_DIR`(서비스 `.env`와 같은 폴더)를 더하고 `backend` 폴더에서 `uv run --env-file $HOME\konnect-ops.env python -m konnect.community.ops <명령>`:

- `proofs`: 사진이 올라온 리뷰 번호와 파일 경로를 보여 준다. 줄에 `(파일 없음)`이 붙으면 운영 파일의 `PROOF_DIR`가 서비스와 다른 것이다. 줄 없는 사진 파일(`proof-`로 시작, 올린 지 1시간 지난 것)은 이때 지운다. 그래서 community 명세 5절 문장으로 리뷰를 `DELETE`했으면 이어서 `proofs`를 돌린다. '1시간 안이라 둔 파일 N개'가 나오면 1시간 뒤 한 번 더 돌린다.
- `verify --review <번호>`(배지를 붙임), `reject-proof --review <번호>`(배지 없음): 어느 쪽이든 사진을 바로 지운다. 사진을 보는 즉시 둘 중 하나를 한다. `Refused: no_file`이면 아무것도 바꾸지 않은 것이니 `PROOF_DIR`를 고친 뒤 다시 한다.
- 사진은 사용자가 올린 파일이다(서버는 앞 바이트만 본다). 기본 그림 보기 프로그램 대신 브라우저 창에 끌어 놓아 보고, 탐색기 미리 보기(썸네일)는 쓰지 않는다(썸네일 캐시에 사본이 남는다). 다른 곳으로 복사하지 않는다.

## 버전

| 도구 | 버전 | 고정한 파일 |
|---|---|---|
| Python | 3.14 | `backend/.python-version`, `backend/pyproject.toml` |
| Node.js | 26 (Vercel 빌드만 24) | `frontend/.nvmrc` |
| PostgreSQL | 17 | `docker-compose.yml` (운영 서버도 같은 버전) |

## 작업 방식

- `main`에는 직접 push할 수 없다. 브랜치를 만들어 작업하고 PR을 올린다.
- PR은 승인 없이 머지할 수 있다. 머지는 squash 방식만 쓴다(PR 하나가 `main`의 커밋 하나가 된다).
- 머지한 브랜치는 자동으로 지워진다.
- AI(Claude Code, Codex)가 따르는 규칙은 [AGENTS.md](AGENTS.md)에 있다.

## 문서

- [docs/repo-structure.md](docs/repo-structure.md): 폴더 구조와 이유
- [docs/decisions/](docs/decisions/): 팀이 내린 결정과 이유
- [docs/recon/](docs/recon/): 공지 사이트 정찰 결과
