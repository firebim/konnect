# base 명세

앱의 바닥을 정한다. 프론트·API·DB의 최소 실행 기반, 개발 환경과 CI, 단계별 실행 위치(Vercel·Supabase에서 교수님 서버로 이사)와 서버 배포·백업·접속 기록, API 공통 규칙과 자료형 생성, 테이블 마이그레이션, 화면 주소 모양, 공통 화면 부품과 표시 규칙(카테고리 값과 색, 날짜·D-day, 창, 토스트, 흐린 버튼, 어두운 화면, 움직임)이다. 맡는 일과 경계는 `모듈-지도.md`를 따른다.

- **상태**: 다시 쓴 초안(2026-10-18). 옛 명세(10/12. 10/19 교수님 서버 빈 뼈대와 10/26 백업, `/admin`·`/hot`·`/privacy.html` 주소, 옛 원본 기획서와 대조표 번호)를 새 원문(AI사본, `시안과-다른-것.md`, `docs/intent.md`, 10/15 뒤 결정 기록)으로 바꿨다. 이미 있는 `backend/`, `frontend/`, `deploy/`, `.github/workflows/ci.yml`, `docker-compose.yml`, `setup.ps1`, `README.md`를 읽고 맞췄다.
- **읽는 법**: 줄 끝 괄호는 `원문-목록.md`의 번호다. 다른 모듈의 번호도 함께 인용한다. `(제안)`은 원문에 없어 이 명세가 정한 것이다. 원문끼리 다르면 `docs/decisions/2026-10-17-spec-source-precedence.md`의 순서로 고르고 '○○보다 나중인 ○○을 따름'으로 적는다. 원문으로 정해지지 않아 사용자에게 물어 정한 것은 12절 '정한 질문'에 있다. 화면 문구는 따옴표 안을 그대로 쓴다. 따로 적지 않은 색·크기는 시안을 따른다.
- **참고 문서**(원문 아님): 시안 `docs/prototypes/konnect_ui.html`(근거는 `시안 konnect_ui.html:줄`), 색·크기 값 `docs/prototypes/design.md`(10/10 판이라 시안과 다르면 시안을 따른다), 처리방침 본문 `docs/planning/약관-처리방침.md`, 가공 작업 목록 `docs/planning/tasks/collect-process.md`, 프론트 작업 목록 `docs/planning/tasks/front.md`(바닥 F1~F8이 이 명세의 부품을 만든다).
- **다른 모듈이 맡는 것**:
  - shell: 주소를 화면에 잇기, 메뉴와 아이콘, 위쪽 줄, 창 목록, 뒤로 가기와 스크롤, 찾을 수 없는 화면(PLAN-845, PLAN-846, PLAN-848, PLAN-849, PLAN-853, PLAN-854, PLAN-855, DIFF-059, DIFF-060). 라우터와 각 주소의 `loader`도 shell이다.
  - collect: 공지 테이블의 칸(collect 8절), 크롤러 실행과 작업 스케줄러 등록(STR-004, STR-036), 10/27까지 개발 담당 PC에서 수집하고 이사 때 원본 폴더를 옮기는 일, 가공한 공지만 Supabase에 넣는 일(DEC-285).
  - account: 로그인 쿠키, 가입 막기, 운영 명령, 프로필 사진·동문 정보 파일, 약관·처리방침 본문(이사 때 고칠 곳 포함).
  - programs: 카테고리 이름을 키로 바꾸는 표 `CATEGORY_KEYS`(programs 5절), D-day 자리의 '마감 확인 필요'·'지남'을 언제 보이는지(DIFF-261, DIFF-275), 홈·상세·달력의 불러오는 중 문구(DIFF-269).
  - community·notify: 각자의 테이블과 화면, 휴대폰 알림의 서비스 워커·manifest와 정기로 보내는 알림.
  - base는 이 일들에 쓰는 실행 기반·부품·함수를 준다(8절).

## 1. 범위와 원칙

- base가 맡는 일은 프론트·API·DB 최소 실행 기반, 개발 환경·CI·서버 배포·백업, API 자료형 생성, 주소 모양, 공통 화면 부품과 표시 규칙이다(`모듈-지도.md`). 스택과 버전(React + TypeScript·Vite, FastAPI, PostgreSQL 17, Python 3.14, Node 26)은 공통 요구를 따른다(STR-003, AGT-012).
- 실행 위치는 세 단계다(3절). 개발 PC, 10/27 시연 서버(화면과 FastAPI는 Vercel, DB는 Supabase), 10/28부터 옮겨 가는 교수님 서버('11/6 서버')다(DEC-281, PLAN-460, DEC-283).
- (제안) 코드는 Vercel·Supabase만의 기능에 기대지 않는다. Supabase는 PostgreSQL로만 쓰고 Supabase 로그인·파일 저장·자동 API는 쓰지 않는다(DEC-286). 그래서 이사할 때 바뀌는 것은 설정 값과 배포 파일뿐이다.
- 새 원문에 없어 지운 옛 내용:
  - 운영진 화면 `/admin`. 관리자 화면을 만들지 않는다(INT-012). 옛 명세 4절의 `/admin`은 운영진 확인 화면을 두지 않는 결정에 맞춰 지운다(DEC-347, DEC-306).
  - HOT 화면 `/hot`. HOT 화면은 없다(INT-028).
  - 정적 파일 `/privacy.html`. 처리방침은 첫 화면·로그인 화면·마이페이지에서 여는 약관 본문 창이다(account 3-4절, DIFF-119).
  - 10/19 교수님 서버 빈 뼈대 배포와 10/26 백업. 10/28 뒤로 밀렸다(DEC-297, 3-4절과 3-6절).
  - 카카오 로그인과 졸업생 확인(account 1절, PLAN-385, DEC-306).
- 코드 폴더 이름(DEC-548): (제안) 백엔드는 `backend/konnect/<모듈>/`(account, programs, community, notify)에 둔다. collect만 이미 머지된 `crawler/`·`extract/`를 그대로 쓴다. 이름을 바꾸면 머지된 코드와 테스트, `docs/repo-structure.md`를 모두 고쳐야 하는데 얻는 것이 없다. 프론트 화면은 처음부터 `src/features/<모듈>/`(account, programs, community, notify, shell)에 둔다(DEC-506, STR-014).
- (제안) 원칙
  - 화면과 API는 늘 같은 주소(같은 출처)에서 낸다. 그래서 CORS 설정을 두지 않는다.
  - '오늘'과 시각은 한국 시간(UTC+9)으로 센다.
  - 서버 프로그램은 요청 본문, 이메일, 인증번호, 학점 같은 개인정보를 실행 기록에 쓰지 않는다.
  - 처리방침에 없는 곳으로 이용자 정보(접속 IP 포함)를 보내는 외부 도구를 쓰지 않는다. 이용 통계 도구를 쓰지 않는 것(DEC-201)과 같은 이유로 오류 수집 서비스와 글꼴 CDN도 쓰지 않는다.

## 2. 일정과 완료 기준

| 언제까지 | 할 일 | 완료 기준 |
|---|---|---|
| 10/20 | (제안) 빈 뼈대(React 화면 1개, FastAPI `/api/health`, DB 값 하나 읽기)를 만든다(STR-031). 백엔드에 FastAPI·uvicorn·SQLAlchemy·Alembic, 프론트에 Vite 프로젝트와 Vitest(프론트 작업 목록 F1에서 넣고, 같은 PR에서 `ci.yml`에 `frontend` 일을, AGENTS.md '테스트 먼저' 줄에 프론트 명령 `npx vitest run <시험 파일>`을 더하고 `docs/repo-structure.md`의 frontend 구조를 고친다. DEC-1042), CI에 프론트 작업과 마이그레이션 검사(5-5절) | 개발 PC에서 `npm run dev`로 연 화면이 `/api/health`의 `{"status": "ok", "db": 1}`을 보인다. PR의 CI(백엔드·프론트·gitleaks)가 통과한다 |
| 10/21 | (제안) Supabase 프로젝트(서울)와 Vercel 프로젝트(`icn1`)를 만들고 빈 뼈대를 Vercel에 올린다(3-3절). 교수님께 설치 부탁 목록(3-4절)을 보낸다(DEC-298) | 휴대폰 LTE로 Vercel 주소가 열리고 화면이 Supabase에서 읽은 1을 보인다. `/api/health` 응답 머리 `x-vercel-id`에 `icn1`이 있다 |
| 10/22~10/23 | 공지 테이블(collect 8절)의 마이그레이션은 10/22까지 만든다(DEC-1067, collect 1절, 참고 문서 `server.md` S4). 이 날짜는 그 결정 기록에 맞췄다(DEC-1071). (제안) account·programs 테이블은 10/23이다(account 2절, programs 2절) | 개발 DB, CI, Supabase에서 `alembic upgrade head`가 되고 `alembic check`가 차이 없음으로 끝난다 |
| 10/25 | (제안) 2-1절의 할 일. community·notify 테이블까지 11/6까지 쓸 테이블을 모두 Supabase에 만든다(6-4절) | 2-1절 목록을 모두 확인했다. Supabase에 6-4절 표의 테이블이 모두 있다 |
| 10/26 0시 | 실제 가입 열기(PLAN-899, account). 10/26에 제출하는 주소는 Vercel 주소다(DEC-282) | Vercel 주소로 가입된다 |
| 10/27 | 2-2절의 할 일과 시연 | 2-2절 목록을 모두 확인했다 |
| 10/28~10/31 | 교수님 서버로 이사(3-5절). 10/28부터 옮긴다(DEC-283). (제안) 11/2 리허설 전에 끝낸다 | 3-5절 완료 기준 |
| 3-5절 4번 확인(옮긴 것을 확인)을 마친 날부터 7일 안 | Supabase의 이용자 정보 지우기(INT-033, 3-5절 8번) | Supabase 프로젝트가 없다 |
| 11/2 | 리허설에서 200명 동시 접속을 시험한다(DEC-284). (제안) 이사를 마친 뒤 리허설 전에 같은 시험을 한 번 먼저 한다(10절) | 10절 부하 시험 기준 |
| 11/6 | 시연은 교수님 서버에서 한다(DEC-283). (제안) '2026-11-06부터' 기능은 날짜로 저절로 켠다(5-2절 `since`) | 각 모듈의 '2026-11-06부터' 기능이 켜진다(account 2절, programs 2절) |

- 빈 뼈대를 교수님 서버에 배포하고 휴대폰 LTE로 접속되는지 확인한다(STR-032). STR-032(10/09)보다 나중인 DEC-297(10/15)을 따라 교수님 서버 배포는 10/28 뒤로 밀고, 그 전에는 같은 확인을 Vercel에서 한다(위 10/21).
- 빈 뼈대를 올린 뒤로는 기능을 만들 때마다 서버에 올린다(STR-033). (제안) 이사 전에는 Vercel, 이사 뒤에는 교수님 서버다.

### 2-1. 처음 실제 가입(10/26) 전에 할 일

처음 실제 가입을 받는 날부터 이용자 정보가 Supabase에 저장된다(INT-032). DEC-272(결정 기록)는 10/27부터라고 하지만, 같은 날(10/17) main에 들어간 기획 문서 INT-032를 결정 기록보다 먼저 따라(같은 날이면 기획 문서 먼저) 10/26 첫 실제 가입부터다. 같은 날의 DEC-962도 Supabase 기간을 10/26 첫 실제 가입부터로 적었다. 개발·운영의 보안 조치는 결정 기록 `2026-10-17-terms-privacy-choices.md` 영향과 `2026-10-17-terms-review-followups.md` 영향의 '개발·운영 할 일'을 따른다(INT-063). 아래는 그중 base가 하는 것이다. 처리방침·화면 쪽은 account다.

- Supabase 프로젝트는 만들 때 지역을 'Northeast Asia (Seoul)'(`ap-northeast-2`)로 고른다. 만든 뒤에는 바꿀 수 없다(DEC-199). Vercel의 FastAPI는 `vercel.json`의 `regions`를 `["icn1"]`로 둔다(DEC-200). 둘 다 서울 지역이다(DEC-156).
- Supabase의 자동 API(Data API)를 끄거나 모든 표에 RLS를 켠다. 자동 API는 쓰지 않는다(DEC-223). (제안) 10/21 Supabase 프로젝트를 만들 때 설정에서 Data API를 끄고 꺼진 것을 확인한다. 끄면 RLS는 붙이지 않는다. 끌 수 없을 때만 `deploy/supabase-rls.sql`(Supabase에만 쓰는 파일)을 만들어, 10/25 테이블을 다 만든 뒤 SQL 편집기에서 한 번 돌린다. 이 파일은 `public`의 모든 표에 RLS를 켜고 서비스 계정 `konnect_app`(6-4절)에만 모두 허용하는 정책을 둔다(정책이 없으면 서비스 계정도 아무것도 읽지 못한다). Supabase 기간에 표를 더하면(6-4절의 `--sql`) 같은 파일을 다시 돌린다. 교수님 서버에는 자동 API가 없어 돌리지 않는다.
- 서비스 프로그램은 따로 만든 DB 계정으로 접속하고, 기록 설정(pgaudit 등)은 관리 화면 SQL 편집기가 쓰는 계정에만 켠다(DEC-985). 계정은 6-4절 'DB 계정'이다.
- 관리 화면 조회가 무료 요금제의 DB 기록에 실제로 남는지 확인하고 날마다 내보내는 방법을 정한다(DEC-986, INT-094). 결과는 처리방침 제9조의 확인 필요 칸에 반영한다(account).
- 개발 담당의 Supabase 계정에 2단계 인증을 켜고 조직 멤버는 개발 담당만 둔다. 접속 대장 양식(일시, 목적, 조회 대상)을 만든다(DEC-987, INT-085).
- Supabase 관리 화면에서 AI 도우미에 데이터나 구조를 보내는 조직 설정이 꺼져 있는지 확인한다(DEC-988).
- Vercel은 무료(Hobby) 요금제로 간다(DEC-154, DEC-973). Hobby는 팀 협업 기능이 없으므로 Vercel에는 개발 담당 한 사람만 들어간다(DEC-978). 비밀값은 Vercel 환경변수 화면에 넣고 저장소에 넣지 않는다(DEC-296). 이용 통계 도구(Vercel Analytics 등)는 쓰지 않는다(DEC-201).
- 팀 Gmail은 그대로 쓴다(DEC-155). 메일은 데이터베이스와 따로, 문의·신고를 처리하는 팀원에게만 '계정 액세스 권한 위임'으로 연다(DEC-965, INT-086).
- 데이터를 받는 날부터 Supabase·Vercel·팀 Gmail은 팀원마다 따로 계정을 쓰고 2단계 인증을 켜며(DEC-212), DB에 직접 접속하는 사람을 최소로 한다(DEC-213). (제안) Supabase 기간에는 Supabase·Vercel에 계정을 가진 사람이 개발 담당 한 사람뿐이고(DEC-966), 팀 Gmail은 위임받은 팀원이 자기 구글 계정으로 연다. 그래서 DEC-212의 '팀원마다 따로 계정'을 채운다.
- 접근 권한을 주거나 바꾸거나 거둔 기록은 3년 보관한다(DEC-216). (제안) 기록은 저장소 밖 '권한 대장' 파일 하나(날짜, 누구에게, 무엇을, 주거나 거둠)이고 개인정보 보호책임자가 갖는다. 10/26 첫 줄은 Supabase·Vercel 계정과 팀 Gmail 위임이다.

### 2-2. 10/28 이사 전에 할 일

- 위탁 문서: 옮기는 날(10/28)부터 서버 관리 업무를 지도교수님께 맡기는 위탁으로 처리한다(DEC-159, INT-067). 이사 전에 지도교수님과 위탁 내용(서버 관리 목적 밖 처리 금지, 안전조치, 다른 곳에 다시 맡기지 않기, 관리·감독, 손해배상)을 적은 문서나 메일을 주고받는다(INT-068, DEC-160). 개인정보 보호 수칙 안내(수탁자 교육)도 넣는다(DEC-161).
- 교수님께 부탁할 설치(IIS 확장 URL Rewrite·ARR, PostgreSQL 17, FastAPI 서비스 등록)는 10/28 전에 끝나도록 미리 부탁한다(DEC-298). 서버에 Python 3.13을 까는 일(collect의 글자 읽기용)도 허락 목록에 더한다(DEC-671). 목록은 3-4절이다.
- 서버에서 수집하기 위한 서버 준비(배포 키, git·uv, 저장소, `.env`)는 10/28 이사 전까지 한다(DEC-712).
- 교수님 서버에서 Supabase로 접속되는지(학교 방화벽)는 아직 확인하지 못했다(DEC-712). Supabase 프로젝트를 만든 뒤 확인하고, 막히면 다시 정한다(DEC-300). (제안) 10/24까지 서버의 PowerShell에서 `Test-NetConnection <Supabase 직접 연결 주소> -Port 5432`로 연결되는지 본다. PostgreSQL 설치(10/27까지) 전이라 `psql` 없이 한다. 이사의 데이터 옮기기가 이 연결을 쓴다(3-5절).
- 옮기는 접속 방법이 「개인정보의 안전성 확보조치 기준」 제6조 제2항(안전한 인증)을 채우는지 이사 전에 확인한다(INT-088, DEC-971).
- 원격 접속: 교수님 서버에도 팀원마다 계정을 따로 쓰고, 밖에서 들어올 때는 학교 VPN이나 2단계 인증 같은 안전한 인증을 쓴다. 방법은 교수님과 정한다(INT-072, INT-073, DEC-254).
- 팀원 접속기록(3-7절)과 서버 접속 기록 14일(3-7절) 설정을 마친다(INT-064, INT-089).
- 교수님 서버에 빈 뼈대를 배포하고 휴대폰 LTE로 접속되는지 확인하는 일(STR-032)은 DEC-297대로 10/28 뒤로 밀렸으므로 이사 전 할 일이 아니라 이사 순서의 첫 단계다(3-5절 1번).
- Windows Update 자동 재부팅을 11/6 전후로 미룬다(DEC-074). (제안) 교수님께 10/28~11/7 자동 재부팅을 멈춰 달라고 설치 부탁과 함께 부탁한다.

## 3. 실행 위치와 배포

### 3-1. 단계별 실행 위치

| | 개발 PC | 10/26~이사(Vercel·Supabase) | 이사 뒤(교수님 서버) |
|---|---|---|---|
| 화면 | (제안) Vite 개발 서버 `http://127.0.0.1:5173/` | Vercel이 정적 파일을 낸다(DEC-281). 주소 `https://<프로젝트>.vercel.app/` | IIS가 Vite로 빌드한 정적 파일을 그대로 낸다(DEC-069). 주소 `https://kitri.kookmin.ac.kr/konnect/` |
| API | (제안) `uvicorn`을 `127.0.0.1:8000`에서 | Vercel의 FastAPI(DEC-281). 요청이 올 때만 켜진다(DEC-288) | FastAPI를 Windows 서비스로 등록하고 IIS가 `/api`를 넘긴다(DEC-069) |
| DB | Docker의 PostgreSQL 17, `127.0.0.1:5432`(DEC-005, DEC-015) | Supabase(PostgreSQL 17)(DEC-281). 연결은 Supabase의 연결 묶음(pooler) 주소(DEC-292) | 서버에 직접 설치한 PostgreSQL 17(DEC-016, DEC-069) |
| 수집 | (제안) fixtures로만 시험 | 개발 담당 PC가 수집하고 가공한 공지만 Supabase에 넣는다(collect, DEC-285) | 서버의 작업 스케줄러가 정기 실행한다(DEC-069, collect) |
| 정기 실행 | 없음 | (제안) 없음. Vercel에는 정해진 시각에 저절로 도는 작업이 없다(DEC-250) | (제안) 작업 스케줄러: 수집(collect), DB 백업(3-6절), 접속 기록 지우기(3-7절). FastAPI 안의 반복 일(notify)은 서비스와 함께 돈다 |
| 파일(사진 등) | (제안) 개발 폴더 | 없음. 10/27 서버에는 파일을 둘 곳이 없어 사진 기능은 2026-11-06에 켠다(INT-009) | (제안) 서버 폴더(웹 폴더 밖, account·community가 정함) |
| 실행 기록 | (제안) 터미널에만 | (제안) Vercel 1시간, Supabase 1일 남는다(참고 문서 처리방침 제2조). DB 기록은 날마다 내보낸다(DEC-968, 3-7절) | IIS·uvicorn 접속 기록 14일(DEC-961), 사람 DB 계정 기록 1년(DEC-215)(3-7절) |
| 백업 | 없음 | (제안) 따로 없음(3-6절) | 매일 DB 백업(STR-022, 3-6절) |

- 운영 서버에는 Docker를 들이지 않는다(DEC-093). Docker는 개발용 PostgreSQL과 Airflow 실습에만 쓰고 운영에는 쓰지 않는다(DEC-005). 앱(프론트, 백엔드, 크롤러)은 개발과 운영 모두 Docker 없이 실행한다(DEC-016).
- 11/6까지는 Linux 가상머신이나 컨테이너 없이 Windows 위에서 직접 운영한다(DEC-068, DEC-098). 운영 서버에 Airflow를 두려면 Linux를 들여야 해서 관리할 층이 늘고 11/6 홈커밍 무중단에 위험이 된다(DEC-901).

### 3-2. 개발 PC

- 처음이거나 라이브러리가 바뀐 뒤에는 저장소 최상위에서 `powershell -ExecutionPolicy Bypass -File .\setup.ps1`을 실행한다. Python은 `backend` 폴더에서 `uv run <명령>`으로 실행한다. 개발용 DB는 `docker compose up -d`로 켜고 `docker compose down`으로 끈다. `down -v`는 데이터를 지우므로 사용자가 명시적으로 요청할 때만 쓴다(AGT-013).
- `docker-compose.yml`은 PostgreSQL 17만 띄우고 포트가 `127.0.0.1:5432`라 각자 PC 안에서만 접속된다(DEC-015). 비밀번호 `konnect-dev`는 개발 전용이고 운영 DB에는 다른 비밀번호를 `.env`에만 둔다(DEC-019, DEC-005). 지금 저장소가 이 모양이다.
- (제안) 실행: API는 `backend`에서 `uv run --env-file ../.env uvicorn konnect.api.main:app --reload --host 127.0.0.1`, 화면은 `frontend`에서 `npm run dev`. Vite 개발 서버가 `{앞부분}api/`로 가는 요청을 앞부분을 떼고 `http://127.0.0.1:8000/api/...`로 넘긴다(같은 출처라 로그인 쿠키가 그대로 간다).
- Vite 개발 서버는 `127.0.0.1`에서 연다(`vite.config.ts`의 `server.host`, PR #90). 기본값 `localhost`는 이 PC에서 IPv6 `::1`에만 열려 `http://127.0.0.1:5173`이 열리지 않기 때문이다. 3-1절 표와 9절 `APP_URL`의 `http://127.0.0.1:5173`이 이 주소다.
- (제안) 백엔드 API가 생기기 전에는 `frontend/.env.local`의 `VITE_USE_MOCKS=true`로 가짜 응답(5-3절)을 쓴다.

### 3-3. Vercel·Supabase(10/26부터 이사를 마칠 때까지)

- 10/27 시연까지는 화면과 FastAPI를 Vercel에, DB를 Supabase(PostgreSQL 17)에 둔다(DEC-281). '11/6 서버'는 10/28부터 옮겨 가는 교수님 서버를 말한다(PLAN-460).
- 화면 주소 앞부분이 Vercel은 `/`다(DEC-293, 4절). Vercel의 새로고침 규칙과 `/api` 연결 규칙은 `vercel.json`에 둔다(DEC-294).
- Vercel에서 화면을 빌드할 때는 Vercel 기본값 Node 24를 쓴다. 저장소의 Node 26 고정(`.nvmrc`, 개발 PC, CI, 교수님 서버의 `deploy.ps1`)은 바꾸지 않는다(DEC-1126). Vercel은 `.nvmrc`를 읽지 않고 공식 문서가 빌드에 쓸 Node를 24.x(기본값)와 22.x로만 적기 때문이다(결정 기록 `2026-10-19-vercel-build-node24.md`).
  - `frontend/package.json`에 `engines.node`를 26으로 적지 않는다. 적으면 Vercel 빌드가 깨진다(DEC-1127).
  - 화면에 Node 26에서만 되는 빌드 도구나 설정을 넣으면 Vercel 빌드가 깨진다. 넣기 전에 위 결정 기록을 본다(DEC-1128).
  - 이사 뒤 교수님 서버의 빌드는 Node 26이다. Vercel이 26을 지원하게 되면 위 결정 기록을 대체한다(DEC-1129).
- (제안) Vercel 프로젝트 하나에서 화면과 FastAPI를 같은 주소로 낸다. `vercel.json`에는 아래만 둔다.
  - `regions: ["icn1"]`(DEC-200)
  - `/api/(.*)`는 FastAPI 함수로, 그 밖의 파일이 없는 주소는 `/index.html`로(새로고침해도 화면이 열린다). 빌드 결과에 있는 파일(`assets/`, notify의 `sw.js`·`manifest.webmanifest`, 아이콘)은 이 규칙에 잡히지 않고 파일 그대로 나간다(notify 8절). Vercel은 파일이 있으면 규칙보다 파일을 먼저 내는 것으로 알려져 있고, 만들 때 공식 문서로 확인한다. 아니면 규칙에서 점(.)이 든 주소를 뺀다.
  - 화면 빌드 명령(`frontend`에서 `npm ci`와 `npm run build`)과 결과 폴더 `frontend/dist`
  - FastAPI 함수의 입구 파일과 Python 3.14·`uv.lock` 버전으로 설치하는 방법은 만들 때 Vercel 공식 문서로 확인한다. 저장소 최상위에 파일이나 폴더가 늘면 `docs/repo-structure.md`를 같은 PR에서 고친다(AGT-019).
- Vercel의 FastAPI는 요청이 올 때만 켜진다(DEC-288). DB 연결은 Supabase가 주는 연결 묶음(pooler) 주소를 쓴다. FastAPI가 요청마다 새로 켜져 접속 수가 늘기 때문이다(DEC-292). (제안) Vercel에서는 연결을 오래 들고 있지 않고(요청마다 열고 닫음), 연결 묶음의 트랜잭션 방식에서 깨지는 psycopg의 자동 준비 문장을 끈다(`prepare_threshold=None`). 둘 다 `backend/konnect/core/db.py` 한 곳에서 한다(5-2절).
- 테이블은 `backend/migrations/`(Alembic)로만 만든다. Supabase 화면에서 테이블을 만들거나 고치지 않는다(DEC-287). 마이그레이션 방법은 6-4절이다.
- Vercel을 지나는 이용자 정보는 10/26 시행일부터 이사를 마칠 때까지(늦어도 11/5)의 가입자 정보다(DEC-974). 10/26부터 실제 이용자 개인정보([선택] 동의를 한 사람은 학점·소득분위 등 포함)가 Supabase에 저장된다(DEC-272, 시작일은 2-1절대로 10/26).
- Supabase 기간에 이용자 정보를 보는 방법은 3-7절이다.

### 3-4. 교수님 서버(10/28부터)

#### 서버와 구성

- 운영 서버는 교수님 컴퓨터 한 대(Windows Server 2022 Standard, IIS 10, Xeon E-2314 4코어, RAM 16GB, GPU 없음)이고, 학교가 `kitri.kookmin.ac.kr` 주소, 방화벽, 인증서를 준다. 개발자는 2명이고 11/6 시연까지 약 4주다(DEC-067).
- 화면은 Vite로 빌드한 정적 파일을 IIS가 그대로 내보내고, FastAPI는 Windows 서비스로 등록해 IIS가 `/api`를 넘기며, 크롤러는 Windows 작업 스케줄러로 정기 실행하고, PostgreSQL 17은 서버에 직접 설치한다(DEC-069). 크롤러를 IIS 안에서 돌리지 않는 것과 등록 설정은 collect다(STR-024, STR-036).
- IIS가 정적 파일 서빙과 `/api` 전달을 모두 맡고, IIS 확장인 URL Rewrite와 ARR을 쓴다. nginx는 쓰지 않는다(DEC-041). 두 확장은 관리자 권한이 필요해 교수님께 설치를 부탁한다(DEC-043, DEC-073). (제안) ARR의 프록시 켜기(서버 단위 설정)도 같이 부탁한다.
- 서버의 FastAPI(uvicorn)는 WinSW로 Windows 서비스에 등록한다(DEC-501). WinSW 설정 XML 파일은 `deploy/`에 둔다(DEC-502). 파일 이름은 `deploy/konnect-api.xml`이다(STR-022).
- (제안) FastAPI는 `127.0.0.1:8000`에서만 듣고, PostgreSQL도 `127.0.0.1`에서만 접속을 받는다. 바깥 요청은 IIS를 거쳐서만 들어온다.
- (제안) uvicorn은 작업자(worker) 하나로 돈다. FastAPI 안에서 반복하는 일(notify)이 두 번 돌지 않게 하려는 것이다. 11/2 부하 시험(10절)에서 느리면, 작업자를 늘리기 전에 그 반복 일을 작업 스케줄러로 뺀다.
- 서버의 Python은 환경변수 `PYTHONUTF8=1`로 실행한다(DEC-072). Windows 서버에서는 한글 깨짐을 막으려고 이 값을 설정한다(STR-021). (제안) 시스템 환경변수로 둔다. 그래야 Windows 서비스와 작업 스케줄러로 도는 Python에도 적용된다.
- FastAPI 서비스와 (제안) 정기 작업은 저장소를 가진 서버 접속 계정(`alumni`, 관리자 아님) 하나로 돈다(서비스는 10/29 사용자 정함). 저장소·uv·`.env`가 그 계정의 사용자 폴더에 있어 따로 읽기 권한을 맞추지 않는다. 서버의 `.env`(저장소 최상위)는 이 계정과 관리자만 읽을 수 있게 한다.
- (제안) 서버에서도 저장소 최상위에서 `setup.ps1`을 돌려 uv, Python, Node, 라이브러리를 맞춘다. 마지막의 Docker 설치 안내는 무시한다(DEC-093). Node 26은 서버에서 화면을 빌드하는 데 필요하다.

#### web.config 두 자리

- `/api`를 FastAPI로 넘기는 규칙은 `deploy/iis/web.config`에 둔다(DEC-042). IIS가 모르는 주소를 `index.html`로 넘기도록 `web.config`를 둔다. 없으면 새로고침 때 404가 난다(DEC-065). 그 파일은 `frontend/public/web.config`다(STR-006).
- IIS가 `.webmanifest`를 내보내도록 `frontend/public/web.config`에 MIME 설정을 더한다(DEC-588). (제안) `<remove fileExtension=".webmanifest"/>` 다음 `<mimeMap fileExtension=".webmanifest" mimeType="application/manifest+json"/>`다.
- (제안) IIS는 폴더마다 web.config를 하나만 읽는다. 하위 경로 배포(4절)에서는 두 규칙이 같은 폴더(`C:\inetpub\wwwroot\konnect\`)에 걸리므로 두 파일을 이렇게 둔다.
  - `C:\inetpub\wwwroot\konnect\web.config` = 빌드 결과에 들어 있는 `public/web.config`. `api/`로 시작하는 주소와 파일이 있는 주소(`sw.js`, `manifest.webmanifest` 등)는 `index.html`로 넘기지 않는다.
  - `C:\inetpub\wwwroot\konnect\api\web.config` = `deploy/iis/web.config`. `/konnect/api/<나머지>`를 `http://127.0.0.1:8000/api/<나머지>`로 넘긴다. FastAPI는 하위 경로를 몰라도 된다.
- (제안) 교수님 서버에 http로 들어온 요청은 https의 같은 주소로 넘기는 규칙(IIS URL Rewrite)을 둔다. http로 연 화면이 보내는 `Origin`은 `http://kitri.kookmin.ac.kr`라 `APP_URL`의 출처(`https://kitri.kookmin.ac.kr`)와 달라 모든 POST가 403 `cross_site`가 되기 때문이다(6-1절). 규칙을 사이트 단위에 둘지 `/konnect` 폴더의 web.config에 둘지는 학교가 건 인증서·바인딩을 보고 정한다. 실제 `deploy/` 파일을 바꾸는 것은 개발자 확인이 필요하다(AGT-010).
- `deploy/`의 Windows 전용 스크립트는 CI가 검사하지 않으므로 서버에서 직접 확인한다(DEC-013). (제안) `deploy/`를 고친 PR은 본문 '확인한 것'에 서버에서 돌려 본 결과(10절 '서버에서 손으로')를 적는다.

#### deploy 폴더

- `deploy/`에는 `iis/web.config`(`/api` 요청을 FastAPI로 넘기는 규칙, URL Rewrite + ARR), `deploy.ps1`(코드 받기 → 빌드 → 재시작을 한 번에), `install-services.ps1`(FastAPI를 Windows 서비스로 등록, 최초 1회), `konnect-api.xml`(WinSW 서비스 설정), `backup-db.ps1`(매일 DB 백업, 작업 스케줄러로 실행)을 둔다(STR-022). 크롤러의 `crawler-task.xml`은 collect다(STR-036). 지금은 `iis/web.config`, `deploy.ps1`, `install-services.ps1`, `konnect-api.xml`, `crawler-task.xml`, `cleanup-task.xml`, `cleanup-api-task.xml`, `db-roles.sql`이 있다.
- `deploy/install-services.ps1`은 WinSW로 서비스를 등록한다(최초 1회, 관리자 권한)(DEC-503). WinSW 서비스 등록은 `deploy/`를 바꾸는 일이라 개발자 확인이 필요하고, CI가 검사하지 않으므로 서버에서 직접 돌려 본다(DEC-504). `deploy/`를 바꿀 때는 개발자 확인이 필요하다(AGT-010).
- (제안) 더하는 파일: `db-roles.sql`(6-4절 DB 계정, DB마다 한 번 손으로), Supabase의 Data API를 끌 수 없을 때만 `supabase-rls.sql`(2-1절), 정기 작업 등록 XML(`backup-task.xml`). `docs/repo-structure.md`의 deploy 절도 같은 PR에서 고친다(AGT-019).
- `konnect-api.xml`(WinSW v2.12.0)은 `uv run --no-sync --env-file ..\.env uvicorn konnect.api.main:app --host 127.0.0.1 --port 8000`을 `backend` 폴더에서 돌리고(가상환경은 `deploy.ps1`이 맞춘다), 멈추면 10초 뒤 다시 켜며, 표준 출력·오류를 날짜별 파일로 나눠 `logpath`(`C:\konnect-logs\api`)에 남긴다. WinSW는 지난 기록을 지우지 않는다.
- `install-services.ps1`은 교수님이 관리자 창에서 `-User alumni`로 한 번 돌린다. WinSW를 받아 체크섬을 확인하고, 서비스를 그 계정으로 등록하고(LocalSystem으로 등록되면 지운다), 그 계정에 이 서비스 하나의 켜기·끄기 권한만 준다.
- `deploy.ps1` 순서: `git pull --ff-only` → `frontend`에서 `npm ci`와 `$env:VITE_BASE = '/konnect/'`를 둔 `npm run build`, `deploy/iis/web.config`를 빌드 결과의 `api\`에 복사 → FastAPI 서비스 멈춤(도는 서비스가 쥔 `.venv` 파일을 `uv sync`가 바꾸지 못한다) → `backend`에서 `uv sync --locked`와 `alembic upgrade head`(6-4절) → 빌드 결과를 `C:\inetpub\wwwroot\konnect\`에 그대로 맞춰 복사 → 서비스 켜기와 `/api/health` 확인. 서비스를 멈춘 뒤 실패하면 새 코드를 옛 DB 구조로 켜지 않도록 서비스는 멈춘 채로 둔다. 관리자 창 없이 서비스 계정으로 돌린다.
- 서버에 이 저장소만 읽을 수 있는 배포 키(GitHub deploy key, 쓰기 권한 없음)를 두고 `git pull`로 코드를 받는다(DEC-532). 배포 키는 GitHub 저장소 설정에 넣는다. AI는 저장소 설정을 바꾸지 않으므로 개발자가 직접 넣는다(DEC-533). 배포 키의 개인 키 파일은 서버에만 두고 저장소, 메신저, 문서에 올리지 않는다(DEC-534). 배포 키가 새면 GitHub에서 그 키를 지우고 새로 만든다(DEC-535).

#### 교수님께 부탁할 일

(제안) 아래는 관리자 권한이 필요하다. 한꺼번에 10/21에 부탁하고 10/27까지 끝나게 한다(DEC-298). 원문대로 모두 교수님께 부탁한다(DEC-043, DEC-298).

- IIS 확장 URL Rewrite·ARR 설치(DEC-073). (제안) ARR 프록시 켜기도 함께
- PostgreSQL 17 설치(DEC-298)
- FastAPI 서비스 등록(`install-services.ps1`)(DEC-298, DEC-503)
- Python 3.13 설치(collect의 글자 읽기용)(DEC-671)
- (제안) git, Node 26, 7-Zip(백업 암호화와 account의 동문 정보 파일), 시스템 환경변수 `PYTHONUTF8=1`, 원본 폴더 `D:\konnect-data`(collect), 서비스용 Windows 계정, 작업 스케줄러 등록(수집·백업·접속 기록 지우기)
- (제안) 학교가 준 HTTPS 인증서를 IIS 사이트에 걸기. 휴대폰 알림(notify)은 HTTPS 주소에서만 된다
- 백업을 복사해 둘 학교 안 다른 컴퓨터나 저장 장치(교수님 연구실, 3-6절)(DEC-1083, DEC-1085). (제안) 서버에서 그곳으로 복사하는 길(공유 폴더 등)
- 팀원마다 Windows 계정과 밖에서 들어올 때의 안전한 인증(INT-072, INT-073)
- Windows Update 자동 재부팅 미루기(DEC-074)

### 3-5. 이사(10/28~)

- 10/27 시연에 쌓인 가입 정보·리뷰 등 이용자 데이터는 교수님 서버로 옮길 때 함께 옮겨 11/6에도 쓴다(DEC-270, INT-031, PLAN-443). 이사 뒤에도 Vercel 주소는 지우지 않고 교수님 서버 주소로 넘긴다. 10/26에 제출한 주소가 계속 열려야 한다(DEC-299).
- 옮기는 방법과 옮긴 뒤 Supabase 데이터를 언제 지울지는 10/28 이사 작업 때 정한다고 했다(DEC-276). 같은 날(10/17) main에 들어간 기획 문서가 이것을 정했으므로(같은 날이면 기획 문서 먼저) DEC-276의 미룸보다 그쪽을 따른다: 팀원 PC를 거치지 않고 서버끼리 옮기고(INT-070, DEC-252), 옮긴 것을 확인한 뒤 7일 안에 Supabase의 이용자 정보를 지운다(INT-033, PLAN-444, DEC-158).
- 이사의 데이터 옮기기도 개발 담당이 한다. DB에 직접 접속하므로 허용한 IP(학교 안 서버)에서 한 번만 하고 접속 대장에 남긴다. 끝나면 그 접속용 비밀번호를 바꾼다(DEC-971, INT-087, INT-088).
- (제안) 순서. 사용자가 적은 밤에 한다.
  1. 서버 세우기와 미리 확인: 2-2절 목록이 모두 끝났다. 10/28부터 교수님 서버에 빈 뼈대(그때의 `main`)를 배포하고 휴대폰 LTE로 `https://kitri.kookmin.ac.kr/konnect/`가 열리는지 확인한다(STR-032, DEC-297). Supabase를 멈추기(2번) 전에 해 두어 서비스가 멈추는 시간을 줄인다. `db-roles.sql`로 DB 계정을 만들었다. 이사 뒤에는 해지·이의 결과·학과 고치기를 `ops_queue`가 아니라 운영 명령으로 하므로(account 2절, 5-1절) 그 운영 명령(참고 문서 `server.md` S34 ①)이 `main`에 머지되어 있다. 서버 `.env`에 Vercel과 같은 값의 `EMAIL_HASH_KEY`(account 2절)와 VAPID 키 셋(notify 9절, 바꾸면 모든 구독이 끊긴다), `NOTIFY_JOBS=true`(notify 9절)가 있다.
  2. 멈추기: Supabase에서 서비스 DB 계정의 새 접속을 막고(`ALTER ROLE konnect_app NOLOGIN`) 열려 있는 그 계정의 연결을 끊는다(`pg_terminate_backend`). 그동안 Vercel의 API는 500을 내고 화면은 공통 토스트 "연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요"를 보인다(6-1절). 옮기는 동안 새로 쓰이는 데이터가 없다.
  3. 옮기기: 교수님 서버에서 `pg_dump`(17)로 Supabase 직접 연결 주소의 `public` 스키마를 소유자·권한 없이(`--no-owner --no-privileges`) 받아 `pg_restore`로 서버 DB의 소유 계정으로 넣는다. 권한은 `db-roles.sql`의 기본 권한으로 붙는다(6-4절). 다른 PC를 거치지 않는다(INT-070). 옮기는 동안만 Supabase의 네트워크 제한을 학교 서버 IP 하나로 켠다(무료 요금제에서 되는지 이사 전에 확인, INT-088과 함께). 접속 대장에 한 줄 남긴다(INT-087).
  4. 확인: 표마다 두 DB의 줄 수가 같고 `alembic current`가 마지막 판이다. 시험 계정으로 교수님 서버 주소에서 로그인해 홈·마이페이지가 열린다. `notices.id`를 비롯한 모든 번호가 그대로라 옮겨 온 이용자 데이터가 가리키는 공지가 깨지지 않는다(collect 8-1절). 확인한 뒤 서버 DB의 `push_subs`를 비운다. 휴대폰 알림 구독은 주소(사이트)마다 따로라 Vercel 주소의 구독을 쓸 수 없다(notify 5-4절).
  5. 수집: collect가 원본 폴더를 서버로 옮기고 서버에서 다시 가공해 (게시판 key, 글번호)로 덮어쓴다(collect).
  6. 넘기기: Vercel의 `vercel.json`을 모든 주소 `/<나머지>`를 `https://kitri.kookmin.ac.kr/konnect/<나머지>`로 넘기는 규칙 하나로 바꾼다. Vercel 환경변수의 비밀값(DB 주소, SMTP 등)은 되돌릴 때 다시 쓰므로 8번에서 지운다. 넘길 때 다루는 접속 IP는 처리방침에 미리 알린 범위('주소 넘겨주기', 접속 IP) 안에서 이사 때 다시 정한다(DEC-977). 넘기기는 되돌릴 수 있게 영구 넘기기(301·308)가 아닌 임시 넘기기로 한다.
  7. 마무리: 옮기기에 쓴 Supabase 접속 비밀번호를 바꾸고(INT-088), 개발 담당 PC의 Supabase 기간 DB 기록·접속 대장 파일을 학교 안 서버로 옮기고 PC에서 지운다(INT-090, DEC-969). 보호책임자가 해시값으로 파일이 바뀌지 않았는지 확인한다(DEC-970).
  8. 지우기: 옮긴 뒤 Supabase에 남겨 두는 7일 동안은 되돌리기가 필요할 때 말고는 Supabase에 접속하지 않는다(INT-091, DEC-972). 4번 확인을 마친 날부터 7일 안에 마지막 DB 기록을 내보낸 뒤 Supabase 프로젝트를 통째로 지운다(INT-033, DEC-158). 마지막 DB 기록도 날마다 내보낸 것처럼 7-Zip으로 암호를 걸어 학교 안 서버(7번과 같은 자리)에 두고 SHA256 해시값을 보호책임자에게 보낸다(DEC-969, DEC-970). 같은 날 Vercel 환경변수의 비밀값을 지운다. 지운 날을 처리방침 제6조에 적는 것은 account다.
- (제안) 되돌리기: 8번의 7일 안에 교수님 서버에 큰 문제가 나면 `vercel.json`을 넘기기 전 판으로 되돌리고(비밀값은 8번까지 Vercel에 남아 있다) 서비스 DB 계정 접속을 다시 열어(`ALTER ROLE konnect_app LOGIN`) Supabase로 돌아간다. 그사이 교수님 서버에만 쓰인 데이터는 손으로 옮기지 않으면 잃는다.
- (제안) 완료 기준: 위 4번 확인이 맞고, 휴대폰 LTE로 Vercel 주소를 열면 교수님 서버 주소로 넘어가며, 그 뒤 로그인해 쓸 수 있다. 서버의 작업 스케줄러에 수집·백업·접속 기록 지우기가 하루 한 번 이상 돈 기록이 있다.

### 3-6. 백업

- `deploy/backup-db.ps1`이 매일 DB를 백업하고 작업 스케줄러로 실행한다(STR-022). DB 백업 파일은 서버 밖 다른 장소에 암호화해서 보관한다(STR-029). 10/26 백업은 10/28 뒤로 밀렸다(DEC-297).
- 이사를 마친 날부터 백업은 학교 안 다른 컴퓨터(교수님 연구실의 다른 PC나 저장 장치)에 7-Zip으로 암호를 건 파일을 매일 복사해 둔다(DEC-1081, 12절 1). 이용자 정보가 학교 밖으로 나가지 않아 수탁자와 국외 이전이 늘지 않고, 서버가 고장 나도 남는다. 자리는 교수님께 부탁한다(DEC-1083, 3-4절). 받는 폴더는 설정 `BACKUP_DIR`(9절)이다(DEC-1085).
- 그 컴퓨터에는 최근 7개만 둔다(DEC-1082). 그래서 지운 정보도 백업에서는 7일 안에 사라진다. (제안) 매일 새벽 3시(수집이 돌지 않는 시각)에 `pg_dump -Fc`로 받아 7-Zip(AES 256비트)으로 암호를 건 파일을 만들고 그 컴퓨터로 복사한다. 암호 없는 덤프 파일은 바로 지우고, 암호를 건 파일도 복사를 마치면 서버에서 지운다. 백업이 하루 빠져도 7일보다 오래된 파일이 남지 않게, 그 컴퓨터에서는 최근 7개를 넘는 파일과 만든 지 6일이 지난 파일을 모두 지운다(하루 한 번 도는 작업이라 6일이어야 다음 실행 전에 7일을 넘기지 않는다). 작업이 돌지 않은 날은 지우기도 돌지 않는 것은 11절 한계다.
- 처리방침 제9조(안전성 확보조치)의 보관 위치에 '학교 안의 백업 장소'를, 제4조(처리 및 보유 기간)에 '지운 정보도 백업에서는 7일 안에 사라진다'를 이사 때 적는다(DEC-1084). 본문을 고치는 것은 account다(8절, 11절).
- (제안) 백업 암호는 서버 `.env`의 `BACKUP_PASSWORD`와, 개인정보 보호책임자가 따로 보관하는 한 벌에 둔다. 서버가 고장 나도 백업을 풀 수 있어야 하기 때문이다.
- (제안) 복원 시험은 서버 안에서만 한다. 백업을 서버의 임시 DB(`konnect_restore_test`)에 풀어 표마다 줄 수를 본 뒤 그 DB를 지운다. 이용자 정보는 팀원 기기에 내려받아 보관하지 않는다는 처리방침 제9조 때문에 개발 PC에 풀지 않는다.
- Supabase 기간(10/26~이사)에는 따로 백업하지 않는다. 덤프를 팀원 PC에 두면 처리방침 제9조에 어긋난다(DEC-1086). (제안) 무료 요금제는 내려받는 백업이 없는 것으로 알려져 있고(만들 때 확인), 가입자가 팀원·교수님·선배 한 분 정도이고 기간이 며칠이라 받아들인다(11절).

### 3-7. 접속 기록과 계정

#### Supabase 기간(10/26 첫 실제 가입부터 이사를 마칠 때까지, 늦어도 11/5)

- 개발 담당 한 사람만 데이터베이스의 이용자 정보를 본다(DEC-962). 2단계 인증을 켠 Supabase 관리 화면의 SQL 편집기로만 보고 표 보기는 쓰지 않는다. 다른 팀원은 데이터베이스의 이용자 정보를 보지 않는다(DEC-964, INT-076, INT-078, PLAN-901).
- 이 기간 Supabase 조직 멤버, 운영 DB 비밀번호(DATABASE_URL), Vercel 계정은 개발 담당만 갖는다(DEC-966, INT-085).
- SQL 편집기 조회는 DB 기록에 공용 계정으로 남으므로, 개발 담당이 볼 때마다 일시·목적·조회 대상을 접속 대장에 적는다(DEC-967, INT-077).
- Supabase가 DB 기록을 1일만 남기므로 이 기간에는 DB 기록을 날마다 내보낸다(DEC-968). 접속 대장과 함께 1년 보관한다(INT-066). 내보낸 기록과 접속 대장은 암호를 건 파일로 개발 담당 PC에 두었다가, 10/28 이사 때 학교 안 서버로 옮기고 PC에서 지운다. 1년 보관한 뒤 지운다(DEC-969).
- 기록되는 사람이 기록을 고칠 수 없게, 개발 담당은 날마다 내보낸 파일과 접속 대장의 해시값(파일 지문, 개인정보 없음)을 보호책임자에게 보낸다. 보호책임자는 이사 때 그 해시값으로 파일이 바뀌지 않았는지 확인하고 기록과 접속 대장을 점검한다(DEC-970). 팀원 접속기록은 고칠 수 없는 곳에 따로 모은다(DEC-217).
- (제안) 날마다 하는 일: 개발 담당이 같은 시각에 Supabase 관리 화면의 Postgres 기록에서 지난 24시간을 내려받아 7-Zip(AES 256비트)으로 암호를 걸고 원본을 지운다. 그 파일과 접속 대장 파일의 SHA256 해시값을 보호책임자에게 메시지로 보낸다. 하루라도 늦으면 그 사이 기록이 없어지므로 11절 한계로 둔다.
- (제안) 기록 설정: pgaudit를 켜고 관리 화면 SQL 편집기가 쓰는 계정에만 읽기·쓰기·구조 바꾸기를 남기게 한다(DEC-985). 서비스 DB 계정(`konnect_app`)에는 켜지 않는다. 실제로 남는지는 2-1절에서 확인한다(DEC-986).
- (제안) 개발 담당의 지금 PC는 10/27까지만 쓴다(INT-010). 이사 전에 PC가 바뀌면 암호 파일을 다음 개발 담당 PC로 옮기고 지금 PC에서 지운 뒤, 이사 때 학교 안 서버로 옮긴다.

#### 교수님 서버(이사 뒤)

- 교수님 서버 DB에서 사람이 쓰는 DB 계정(서비스 프로그램이 쓰는 계정 말고)에 PostgreSQL 기록 설정을 켜서 팀원 접속기록을 자동으로 남긴다(INT-064). 계정, 접속 일시, 접속한 곳, 실행한 작업과 대상을 남긴다(예: log_connections, 그 계정에만 log_statement = 'all', log_line_prefix에 계정·시각·접속지)(DEC-214). 팀원 접속기록은 1년 이상 보관하고 매달 한 번 점검한다(DEC-215). 1년 보관하고 개인정보 보호책임자가 매달 점검한다(INT-065).
- DEC-214는 '데이터를 받는 날부터'라고 하지만, 같은 결정 기록의 상태 줄이 Supabase 기간의 접속기록 방법을 `2026-10-17-terms-review-followups.md`로 대체했다고 한다. 그래서 Supabase 기간은 위 DEC-964·DEC-967·DEC-968의 방법이고, DEC-214의 DB 기록 설정은 교수님 서버부터다(INT-064와 같다).
- (제안) 사람 DB 계정은 팀원마다 하나이고, 이름은 실명이 아닌 번호(`ops_1`, `ops_2` …)다. 어느 팀원이 어느 계정인지는 저장소 밖 권한 대장(2-1절)에만 적는다(AGT-016). account의 운영 명령(`OPS_DATABASE_URL`)이 쓴다. 팀원의 Windows 계정은 관리자가 아니고, PostgreSQL 기록 폴더는 PostgreSQL 서비스 계정만 쓸 수 있게 해서 기록되는 사람이 기록을 고치지 못한다(DEC-217). 매달 점검할 때 그 달 기록 파일의 해시값을 권한 대장(2-1절)에 적는다.
- (제안) PostgreSQL 기록 파일 설정: `logging_collector = on`, `log_filename = 'postgresql-%Y-%m-%d.log'`, `log_rotation_age = 1d`(하루 한 파일), `log_rotation_size = 0`. 기록 폴더는 데이터 폴더의 `log`(기본값)다.
- 10/28 뒤 교수님 서버는 접속 기록(접속 IP, 시각, 요청 주소)을 14일 남기고 지운다(DEC-961). 개인정보 유출 시도를 찾기 위해서다(PLAN-898, INT-079). 이사 때 IIS·uvicorn 접속 기록을 14일 보관하고 자동으로 지우게 설정한다(DEC-993, INT-089).
- (제안) IIS 기록은 사이트별 W3C 기록(날짜별 파일)으로 켜고, 남기는 칸을 접속 IP·시각·요청 주소에 맞춰 `date`, `time`, `c-ip`, `cs-method`, `cs-uri-stem`, `sc-status`만 고른다(DEC-961). 쿼리 문자열(`cs-uri-query`), User-Agent, Referer, 쿠키, 사용자 이름은 남기지 않는다. 주소와 쿼리에는 개인정보를 넣지 않는다(6-1절). uvicorn 접속 기록은 WinSW가 날짜별 파일로 남긴다(3-4절). IIS 뒤라 uvicorn 기록의 접속 IP는 `127.0.0.1`이므로 실제 접속 IP와 시각은 IIS 기록으로 본다.
- (제안) 기록 지우기: 작업 스케줄러의 작업 둘이 매일 4시에 만든 지 정한 날 수가 지난 파일을 지운다. 폴더와 날 수는 XML 안의 명령에 고정하고, 하위 폴더로 들어가지 않는다.
  - `deploy/cleanup-task.xml`은 SYSTEM으로 IIS 기록(`C:\inetpub\logs\LogFiles\W3SVC<사이트 ID>`) 14일과 PostgreSQL 기록(데이터 폴더의 `log`) 366일을 지운다. 두 폴더는 서비스 계정이 지울 수 없고, 지울 수 있게 하면 기록되는 쪽이 기록을 고칠 수 있다(DEC-217). PostgreSQL 기록 폴더는 그 서비스 계정만 쓸 수 있게 둔 채 1년 보관(DEC-215) 뒤 지운다. 명령은 저장소의 스크립트가 아니라 XML에 둔다. 등록하면 작업 스케줄러가 사본을 가지므로 서비스 계정이 저장소를 고쳐도 SYSTEM으로 도는 명령은 바뀌지 않는다.
  - `deploy/cleanup-api-task.xml`은 서비스 계정으로 uvicorn 기록(`konnect-api.xml`의 `logpath`, `C:\konnect-logs\api`) 14일을 지운다. 서비스 계정이 고칠 수 있는 폴더라 SYSTEM으로 돌리면, 폴더를 연결 폴더로 바꿔 SYSTEM이 다른 곳의 파일을 지우게 할 수 있다.
  - 등록은 교수님이 관리자 창에서 한 번 한다(3-4절 '교수님께 부탁할 일'의 작업 스케줄러 등록). 하루 한 번 돌아서 파일은 정한 날 수보다 최대 하루 더 남는다.
- 법률가 확인에서 통신비밀보호법의 기록 보관 의무가 있다고 나오면 서버 접속 기록 보관을 3개월로 늘린다(DEC-983). (제안) 그때는 `cleanup-task.xml`의 IIS 날 수, `cleanup-api-task.xml`의 uvicorn 날 수와 처리방침 제4조를 함께 고친다.
- 원격 접속은 팀원마다 계정을 따로 쓰고 밖에서 들어올 때 안전한 인증을 쓴다(INT-072, INT-073, DEC-254). 이사를 마친 뒤 신고 확인 등은 DB 프로그램으로 본다(community).

## 4. 주소

- 하위 경로(예: `kitri.kookmin.ac.kr/konnect`)로 배포하면 경로를 같게 맞춘다. 하나라도 다르면 새로고침 때 404가 나거나 화면 파일을 못 찾는다(STR-010, DEC-064). 손으로 맞출 곳은 빌드할 때의 환경변수 `VITE_BASE`(`vite.config.ts`의 `base`)와 `public/web.config`의 rewrite 경로 두 곳이다. 라우터 `basename`(App.tsx)은 Vite가 주는 `import.meta.env.BASE_URL`이라 `VITE_BASE`를 따라간다(STR-045). 서브도메인(예: `konnect.kookmin.ac.kr`)이 나오면 두 곳을 함께 `/`로 바꾼다(STR-011).
- 화면 주소 앞부분이 Vercel은 `/`, 교수님 서버는 `/konnect/`다. `vite.config.ts`의 `base`를 환경변수로 고를 수 있게 한다(DEC-293).
  - `vite.config.ts`는 `base: process.env.VITE_BASE || '/'`이고, 값이 '/'로 시작하고 '/'로 끝나지 않으면 빌드·개발 서버·시험을 멈춘다(지금 코드, PR #90). '/konnect'처럼 끝의 '/'가 빠지면 `BASE_URL`이 '/konnect'가 되어 '{앞부분}api/'가 '/konnectapi/'로 깨지기 때문이다.
  - Vercel은 값을 주지 않는다. 교수님 서버의 `deploy.ps1`은 PowerShell에서 `$env:VITE_BASE = '/konnect/'`를 두고 빌드한다. Git Bash에서 빌드하면 '/konnect/'가 'C:/Program Files/Git/konnect/'로 바뀌므로 `MSYS_NO_PATHCONV=1`을 함께 준다. Vite는 설정 파일을 `.env`보다 먼저 읽으므로 `.env` 파일의 `VITE_BASE`는 쓰이지 않고, 빌드하는 창의 환경변수로만 준다(5-4절).
  - 라우터 `basename`은 값을 따로 적지 않고 `import.meta.env.BASE_URL`을 쓴다. Vercel의 새로고침 규칙은 `vercel.json`이라 `public/web.config`를 쓰지 않는다(DEC-294).
- (제안) 아래 주소는 모두 앞부분 뒤에 붙는다(예: 교수님 서버의 프로그램 상세는 `https://kitri.kookmin.ac.kr/konnect/programs/41230`). 다른 모듈은 이 주소로 화면을 가리키고, 주소를 화면에 잇는 일은 shell이 한다. 창은 주소를 바꾸지 않는다(7-4절).

| 화면 | 주소 | 정하는 곳 |
|---|---|---|
| 스플래시 겸 로그인 | `/login` | account 3절 |
| 약관 동의와 온보딩 | `/join`(단계는 주소를 바꾸지 않는다) | account 3절 |
| 홈(재학생) | `/` | programs 3절 |
| 홈의 관심 탭 | `/?tab=saved` | programs 3-3절 |
| 프로그램 상세 | `/programs/<프로그램 식별자>` | programs 4-1절 |
| 달력 | `/calendar` | programs 3절 |
| 마이페이지(아래 메뉴에는 없고 위쪽 사람 아이콘으로 들어가는 상위 화면, shell) | `/me` | account 3절 |
| (제안) 프로그램의 참여 리뷰 | `/programs/<프로그램 식별자>/reviews` | community |
| (제안) 선배에게 질문하기 | `/programs/<프로그램 식별자>/seniors` | community |
| (제안) 리뷰 하나 | `/reviews/<리뷰 번호>` | community |
| (제안) 리뷰 쓰기·수정 | `/reviews/new?program=<프로그램 식별자>`, `/reviews/<리뷰 번호>/edit` | community |
| (제안) 내 리뷰 | `/me/reviews` | community |
| (제안) 채팅 목록과 요청 탭 | `/chat`, `/chat?tab=req` | community |
| (제안) 대화방 | `/chat/<대화 요청 번호>` | community |
| (제안) 경험 나누기(졸업생의 첫 탭 Home) | `/share` | community |
| (제안) 랭킹 | `/ranking` | community |
| (제안) 알림함 | `/alerts` | notify |

- (제안) 졸업생 아래 메뉴의 Home은 경험 나누기다(PLAN-846). 재학생도 마이페이지의 경험 나누기 입구로 같은 화면에 가므로 경험 나누기에 따로 `/share`를 둔다. 랭킹은 `/ranking`이다(shell과 같은 이름. community의 `/rank` 대신).
- 앱을 열 때 갈 곳은 `시안과-다른-것.md` 27번이고 shell이 맡는다(shell 4-2절): 온보딩까지 마친 사람이 `/`나 `/login`·`/join`으로 열면 첫 탭(재학생 `/`, 졸업생 `/share`)으로 가고, 그 밖의 화면 주소(휴대폰 알림·공유 링크·새로고침)로 열면 스플래시 뒤 그 화면을 그대로 보인다. (제안) 졸업생에게 없는 화면(`/`, `/calendar`)으로 열면 첫 탭이다(account 8절, shell 4-2절).
- (제안) 주소 안의 번호: 프로그램 식별자는 programs(대표 공지의 `notices.id`), 리뷰 번호는 `reviews.id`, 대화 요청 번호는 `chat_requests.id`다(community).
- (제안) 창으로 띄우는 것(사람 프로필, 대화 요청, 내 정보 항목, 점수 기준, 약관 본문·개인정보 처리방침, 경력 확인, 카카오톡 공유, 참여한 활동 추가, 확인 창, 달력 날짜별·그 달 전체 일정)은 주소가 없다(PLAN-849).
- (제안) 표에 없는 주소는 찾을 수 없는 화면이다(shell, DIFF-059). 옛 명세의 `/hot`, `/admin`, `/privacy.html`, `/join?reverify=1`은 없다(1절).
- (제안) 화면이 아닌 주소:
  - API는 `/api/...`다(6-1절). account의 `/api/users/{id}/photo`(프로필 사진)와 `/api/alumni-files/{token}`(동문 정보 파일, 교수님 서버에서만)도 같다.
  - 휴대폰 알림의 `manifest.webmanifest`와 서비스 워커는 `frontend/public/`에 두고 앞부분 바로 아래에서 낸다(notify).
- (제안) 11/6 홈커밍 현장 QR(account 1절)에는 이사를 마친 뒤의 교수님 서버 첫 화면 주소 `https://kitri.kookmin.ac.kr/konnect/`를 넣는다.

## 5. 저장소와 실행 기반

### 5-1. 저장소

- 최상위는 `frontend/`, `backend/`(API + 크롤러 + AI 추출), `ocr/`(포스터 글자 읽기, collect 6-3절, STR-046), `deploy/`(교수님 서버 배포용), `docs/`, `.github/workflows/ci.yml`(PR마다 백엔드 테스트·프론트 hooks 검사와 빌드와 시험·lock 파일 누락·비밀값 커밋 검사, Linux), `docker-compose.yml`(개발용 PostgreSQL만), `.env.example`(설정 항목 견본, 실제 비밀번호 커밋 금지), `.gitattributes`(Windows와 노트북이 섞여 있어 줄바꿈 규칙), `setup.ps1`(개발 환경 준비: uv, Python, Node, 라이브러리, .env, 개발 DB), `README.md`(처음 받은 사람이 실행까지 가는 순서)다(STR-005). 지금 저장소가 이 모양이다.
- (제안) 이 명세가 더하는 최상위 파일은 `vercel.json` 하나다(3-3절). 더하면 `docs/repo-structure.md`의 전체 구조와 `README.md`의 '자주 쓰는 명령'을 같은 PR에서 고친다(AGT-019).

### 5-2. 백엔드

- 백엔드 구조: `.python-version`(Python 3.14, uv가 없으면 직접 받음), `pyproject.toml`(uv로 관리, Python 버전과 패키지 버전 고정)·`uv.lock`, `konnect/core`(공통: 설정, DB 연결, 테이블 모델), `api`(FastAPI: `main.py`, `routers`), `migrations`(DB 테이블 변경 기록, Alembic), `tests`다(STR-015). 지금은 `core`·`api/routers`·`migrations`에 빈 자리만 있고, `crawler`·`extract`와 테스트가 머지돼 있다. `pyproject.toml`에는 테스트에서 `import konnect`를 하는 설정이 이미 있다.
- API와 크롤러는 Python 프로젝트 하나에 두고 공지 테이블 모델을 `core/`에 한 번만 정의한다. 실행만 나뉜다: API `uvicorn konnect.api.main:app`, 크롤러 `python -m konnect.crawler.run`(STR-017).
- (제안) 라이브러리는 `backend`에서 `uv add fastapi uvicorn sqlalchemy alembic`로 넣는다(AGT-014). DB 드라이버 `psycopg`와 시험용 `httpx`는 이미 있다. 설정 라이브러리는 넣지 않고 `os.environ`으로 읽는다.
- (제안) `core`에 두는 것:
  - `core/db.py`: `DATABASE_URL`로 SQLAlchemy 엔진 하나를 만든다. Vercel(환경변수 `VERCEL`이 있음)에서는 연결을 묶어 두지 않고 요청마다 열고 닫으며, 어디서나 psycopg의 자동 준비 문장을 끈다(3-3절). FastAPI 의존성 `get_conn()`은 요청 하나에 DB 거래 하나(`engine.begin()`)를 열어 SQLAlchemy `Connection`을 주고, 오류 없이 끝나면 확정한다.
  - `core/time.py`: `now()`(한국 시간 UTC+9가 붙은 지금 시각)와 `today()`. 서버 코드는 '지금'을 이 함수로만 얻는다. 시험은 이 함수를 바꿔 날짜를 고정한다. Windows에는 시간대 자료가 없어 `zoneinfo` 대신 `timezone(timedelta(hours=9))`를 쓴다(한국은 서머타임이 없어 `tzdata` 없이 된다, notify와 같다). 다른 모듈도 한국 시간이 필요하면 이 함수를 쓴다. `since(날짜)`는 한국 날짜로 오늘이 그 날이거나 그 뒤인지다. '2026-11-06부터' 켜는 기능(account 2절, programs 2절 등)은 상수 `NOV6 = date(2026, 11, 6)`와 `since(NOV6)`로만 가른다. 프론트도 `date.ts`의 `NOV6 = '2026-11-06'`과 `since(NOV6)`로 같은 날에 켠다. 시험은 `today()`를 바꿔 본다.
  - `core/tables/`: 테이블 모델(6-4절).
- (제안) `api/main.py`는 FastAPI 앱 하나를 만들고 모듈마다 `api/routers/<모듈>.py`의 라우터를 붙인다. STR-015의 라우터 이름(notices·reviews·alumni·auth)은 코드 폴더를 모듈 이름에 맞추는 DEC-548의 결정(1절)에 따라 account·programs·community·notify로 바꾼다. 모든 경로는 `/api`로 시작한다(6-1절). 공통 오류 함수 `api_error`는 `api/errors.py`에 둔다(6-1절).
- (제안) 모듈 규칙은 `backend/konnect/<모듈>/`(1절)에 두고 라우터는 그 함수를 부른다. 폴더가 늘면 `docs/repo-structure.md`를 같은 PR에서 고친다(AGT-019).

### 5-3. 프론트

- 프론트는 React + TypeScript로 만들고 Vite로 빌드하며, 빌드 결과는 정적 파일이고 IIS가 그대로 내보낸다(DEC-062). 서버 쪽 렌더링(SSR)이 필요한 기능은 만들지 않고, 데이터는 브라우저에서 FastAPI `/api`로 받아온다(DEC-063).
- 프론트 구조(STR-006, `docs/repo-structure.md` 지금 판): `README.md`(실행·빌드·시험·서버 연결 방법), `.nvmrc`(Node 메이저 26), `package.json`(명령, 6-3절의 `gen:api`)·`package-lock.json`, `vite.config.ts`(하위 경로 `base`는 환경변수 `VITE_BASE`, 개발 서버의 `api/` 넘기기, 시험 환경), `tsconfig.json`(`src`는 `tsconfig.app.json`, `vite.config.ts`는 `tsconfig.node.json`), `index.html`(화면 틀), `.env.example`(`VITE_USE_MOCKS`. 내 PC의 값은 `.env.local`, STR-041), `public/web.config`(IIS: 모르는 주소는 `index.html`로), `src/main.tsx`(시작점), `App.tsx`(주소별 화면 연결, `basename` = 하위 경로), 시험은 시험할 파일 옆의 `<이름>.test.ts(x)`(예: `App.test.tsx`, STR-042), `api/types.ts`(주고받는 데이터 형태, 백엔드가 생기면 자동 생성)·`client.ts`(서버 호출 모음), `mocks/`(`index.ts`와 account의 `profile`·`profile-alumni`·`signup`·`departments`, programs의 `notices`·`notices-locked`·`program`·`program-alumni`·`judge`·`gain`·`plans`·`pick` `.json`, STR-044), `features/<모듈>/`, `components/`(여러 모듈이 같이 쓰는 부품: 창, Toast, Loading 등), `lib/date.ts`(날짜를 '3월 9일(월)' 형식으로 바꾸는 함수)·`category.ts`(카테고리 키와 이름 `CATEGORIES`), `styles/`(시안에서 옮긴 CSS: `tokens.css`는 시안의 색 변수(밝은·어두운 화면), `base.css`는 앱 바탕·움직임 줄이기·공통 부품 모양)다. 뼈대(Vite·Vitest 설정, `App.tsx`·`App.test.tsx`, CI `frontend` 일)는 PR #90으로 들어왔다.
- 프론트 화면 코드는 `pages/`를 쓰지 않고 처음부터 `src/features/<모듈>/`(account, programs, community, notify, shell)에 둔다(DEC-506). 시안의 화면이 이미 10개를 넘어서다(STR-014). 여러 모듈이 같이 쓰는 프론트 부품은 `src/components/`에 둔다(DEC-507).
- 프론트 시험은 Vitest로 하고, 화면은 Testing Library(`@testing-library/react`, `@testing-library/user-event`)와 `jsdom`으로 그려서 누른다(DEC-1038). 시험 도구는 이 넷과 `@testing-library/react`가 함께 요구하는 `@testing-library/dom`만 `npm install -D`로 넣는다(DEC-1039). 시험 도구를 더 넣을 때(예: 브라우저를 띄우는 시험)는 새 결정 기록을 쓴다(DEC-1047). 옛 명세 5절의 '프론트에 아직 시험 도구가 없다'는 이 결정 기록(`2026-10-18-frontend-vitest.md`)에 맞춰 고쳤다(DEC-1045).
- hooks 규칙 검사는 `npm install -D`로 넣은 oxlint 하나로 하고, `.oxlintrc.json`에서 `react/rules-of-hooks`와 `react/exhaustive-deps` 두 규칙만 오류로 켠다(DEC-1073, PR #93). `.oxlintrc.json`은 `plugins`를 `["react"]`로 적고 `categories.correctness`를 꺼서 켜진 규칙이 둘뿐이다(DEC-1075). 규칙을 더 켤 때는 새 결정 기록을 쓰고 `.oxlintrc.json`에 규칙만 더하지 않는다(DEC-1078). oxlint가 원본 `eslint-plugin-react-hooks`와 다르게 잡아서 막히면 그 결정 기록을 다시 보고(DEC-1076), 원본 7판에만 있는 규칙(React Compiler 규칙 등)이 필요해지면 새 결정 기록을 쓰고 ESLint로 옮긴다(DEC-1077).
- (제안) 그 밖의 라이브러리: `react`, `react-dom`, `react-router`(shell), 개발용 `typescript`, `vite`, `@vitejs/plugin-react`, `openapi-typescript`(6-3절), 글꼴 `@fontsource-variable/noto-sans-kr`(7-1절, DEC-1099). 상태 관리·화면 부품·날짜 라이브러리는 넣지 않는다. `frontend`에서 `npm install`로 넣고 `package.json`·`package-lock.json`을 함께 커밋한다(AGT-014).
- `package.json`의 명령: 지금 `dev`(`vite`), `build`(`tsc -b && vite build`, 자료형 검사를 함께 한다), `test`(`vitest run`)(PR #90), `lint`(`oxlint`, PR #93)가 있다. (제안) 백엔드가 생기면 `gen:api`(6-3절)를 더한다.
- (제안) `src/api/client.ts`: 서버 호출은 모두 `api(방법, 경로, {body, query})` 하나를 거친다. 경로는 `/api` 뒤를 `/`로 시작해 쓰고, 주소는 `import.meta.env.BASE_URL` 뒤에 `api`와 경로를 붙인다. GET의 값은 `query`(객체)로 넘기고 `client.ts`가 `URLSearchParams`로 붙이며, 값이 `null`·`undefined`인 칸은 뺀다. 예: 교수님 서버에서 `api('GET', '/programs', {query: {tab: 'saved'}})`는 `/konnect/api/programs?tab=saved`다. 같은 출처라 로그인 쿠키가 그대로 가고, 본문은 JSON이며, 204는 빈 값(`null`)이다. `body`가 `Blob`·`File`·`FormData`면 JSON으로 바꾸지 않고 그대로 보내고 Content-Type은 직접 붙이지 않는다. 브라우저(`FormData`)나 파일 형식(`Blob`·`File`의 `type`)이 정한다(예: account 6-10절 사진 올리기 `api('PUT', '/me/photo', {body: 파일})`). 응답이 2xx가 아니면 `ApiError{status, code, detail}`을 던진다. `code`는 6-1절의 `detail.code`(없으면 빈 값), `detail`은 받은 `detail` 그대로(그 밖에 더 오는 칸, 422의 목록)다. 본문이 JSON이 아닌 500대는 `code`가 빈 값이다. 서버에 닿지 못하거나 15초 안에 답이 없으면 `status: 0`이다. 204가 아닌 2xx인데 본문이 JSON이 아니면(IIS·Vercel의 주소 바꾸기 순서가 틀려 `index.html`이 200으로 오는 경우) 그것도 `status: 0`의 `ApiError`다. 경로는 `^(/[A-Za-z0-9_-]+)+$` 모양만 받고, 아니면 요청을 보내지 않고 오류를 던진다. 주소 칸의 `..%2F` 같은 값으로 다른 API를 부르지 못하게 하려는 것이다(2026-10-18 사용자 결정, 프론트 리뷰).
- (제안) 401도 다른 오류처럼 늘 `ApiError`만 던지고, `client.ts`는 따로 하는 일이 없다. 401 `not_logged_in`의 처리는 부른 자리에 따라 셋이다.
  - 주소의 `loader` 안: shell이 모든 주소의 `loader`를 함수 하나(예: `guard(loader)`)로 감싸 `replace('/login')`으로 바꾼다(shell 4-2절).
  - 그 밖에 화면에서 누른 일: 6-1절 `toastApiError`가 토스트 없이 shell이 `onUnauthorized(fn)`로 맡긴 함수(로그인 화면으로 바꿔 쓰기)를 부른다.
  - 점 묻기처럼 뒤에서 하는 호출: 아무것도 하지 않는다. 다음 화면 이동 때 `guard`가 잡는다.
  - account `fetchMe()`는 `ApiError` 401 `not_logged_in`을 받아 `null`로 바꾸고, 맨 위 `loader`가 갈래를 고른다(`/join` 갈래 1이 깨지지 않는다). `no_signup` 등 다른 401은 그대로 `ApiError`이고 부른 쪽(예: `joinLoader`의 `GET /api/signup`)이 받는다.
- (제안) 가짜 응답: `VITE_USE_MOCKS=true`면 `client.ts`가 `src/mocks/index.ts`를 불러, 서버 대신 요청(방법·경로)에 이은 `mocks/*.json`을 돌려준다. 파일 이름과 내용은 그 API를 주는 모듈 명세의 6-1절을 따른다(STR-043, account 6-1절, programs 6-1절). 바꾸는 요청의 응답과 주소 뒤 `?mock=`로 상황을 바꾸는 방법은 참고 문서 프론트 작업 목록 F2다. 가짜 응답의 이름·이메일은 가짜다(AGT-016).
- (제안) 로고·그림은 `docs/assets/`에서 `frontend/src/assets/`로 복사해 쓴다.

### 5-4. 개발 환경

- 3-2절과 같다(AGT-013). (제안) `setup.ps1`은 이미 `package-lock.json`이 생기면 `npm ci`를 하므로 고치지 않는다. `README.md`의 '자주 쓰는 명령'에 화면·API 실행(3-2절)과 마이그레이션(6-4절) 명령을 더한다.
- (제안) `.env.example`은 두 곳이고 이름과 가짜 값만 둔다(AGT-015). 저장소 최상위 `.env.example`에는 백엔드·배포 항목(9절의 `DATABASE_URL`, `MIGRATION_DATABASE_URL`, `APP_URL`, `BACKUP_PASSWORD`, `BACKUP_DIR`와 각 모듈의 항목), `frontend/.env.example`에는 `VITE_USE_MOCKS=false` 하나다. `VITE_BASE`는 `deploy.ps1`이 빌드할 때 주고, `PYTHONUTF8`는 서버의 시스템 환경변수라 두 파일 어디에도 두지 않는다.

### 5-5. CI

- PR마다 GitHub가 자동 검사(CI)를 돌린다. CI(`.github/workflows/ci.yml`)는 GitHub Linux 러너(`ubuntu-latest`)에서 돌리고 테스트용 DB는 서비스 컨테이너로 PostgreSQL 17을 띄운다(DEC-010). CI의 PostgreSQL은 `docker-compose.yml`, 운영 서버와 같은 메이저 버전(17)으로 유지하고 한쪽만 올리지 않는다(DEC-012). 지금 `ci.yml`이 이 모양이고 백엔드 테스트, `frontend`, gitleaks 세 작업이 있다(`frontend`는 PR #90).
- (제안) 더하는 것:
  - 백엔드 작업: `uv run pytest` 앞에 `uv run alembic upgrade head`와 `uv run alembic check`(6-4절). 마이그레이션이 깨졌거나 테이블 모델과 마이그레이션이 다르면 실패한다.
  - 프론트 작업(PR #90으로 들어옴): CI는 PR마다 `npm ci`, `npm run build`, `npm test`를 돌린다(DEC-1041). `actions/setup-node`에 `node-version-file: frontend/.nvmrc`를 주고 `frontend`에서 돈다. hooks 규칙 검사 `npm run lint`가 `npm run build` 앞에 돈다(DEC-1074, PR #93). `package-lock.json`이 없거나 `package.json`과 맞지 않으면 `npm ci`가 실패한다. CI의 `frontend` 일을 필수 검사로 등록하는 것은 GitHub 설정이라 개발자가 한다(DEC-1044). lint는 이미 있는 `frontend` 일에 더했으므로 GitHub 설정은 바꾸지 않는다(DEC-1079).
  - 경로 필터는 넣지 않는다(지금 `ci.yml`의 주석대로).
- (제안) CI의 테스트는 학교 사이트와 llm-x에 요청하지 않는다(AGENTS.md 개발 방식). `deploy/`는 CI가 검사하지 않는다(DEC-013).

## 6. API 약속과 테이블

### 6-1. 공통

- (제안) 주소는 모두 `{앞부분}/api/...`이다. 앞부분은 Vercel `/`, 교수님 서버 `/konnect`다(account 6-1절, 4절). FastAPI의 경로는 모두 `/api`로 시작하고, Vercel은 `/api/*`를, IIS는 `/konnect/api/*`를 `/api/*`로 FastAPI에 넘긴다(3-3절, 3-4절).
- (제안) 요청·응답은 JSON(UTF-8). 날짜는 `2026-10-26`, 시각은 `2026-10-26T14:20:00+09:00`(account 6-1절). 시간대가 없는 `2026-10-30T18:00`은 한국 시각이다(programs 6-1절의 마감).
- (제안) 오류는 상태 코드와 `{"detail": {"code": "<영문 코드>", ...}}`이다(account 6-1절을 공통 규칙으로 올림). 화면은 `code`로 문구를 고른다. `code`는 영어 소문자와 밑줄이고, 모듈마다 자기 6절에 표로 적는다. 서버는 `api_error(상태, 코드, **더할 값)`(FastAPI `HTTPException(상태, {"code": 코드, ...})`를 만드는 함수 하나)로 낸다.
- 값 형식 오류는 422 `{"detail": [...]}`다. FastAPI 기본 모양에서 보낸 값(`input`)을 빼고 앞의 10개만 준다. 기본 422는 빠진 칸마다 본문 전체를 되돌려 줘서 로그인 없는 요청에도 본문의 몇 배로 답한다. 오류 응답은 ASCII로만 그린다(`ensure_ascii=True`, 짝 없는 서로게이트 글자가 실려도 500이 되지 않게). JSON 본문이 64KB를 넘으면 처리 전에 413 `too_large`다. `Content-Length`가 없으면 읽은 바이트로 센다. 사진(`PUT /api/me/photo`, `PUT /api/reviews/{id}/proof`)은 5MB다(account 6-10절, community 6-9절). 화면은 413을 그 밖의 4xx로 안내한다(아래). 10/21 개발자 확인, 참고 문서 `server.md` S37.
- (제안) 로그인이 필요한 API는 401 `not_logged_in`을 돌려줄 수 있다(account 6-1절). 로그인 쿠키는 account 4-4절이다.
- 다른 사이트에서 보낸 요청 막기: 10/28 뒤 `kitri.kookmin.ac.kr`은 다른 `*.kookmin.ac.kr`과 같은 사이트라, `SameSite=Lax` 로그인 쿠키가 그 페이지들이 보낸 POST에도 실린다. 본문 없는 POST는 물론, Content-Type 없이 보낸 본문도 FastAPI가 JSON으로 읽으므로 JSON 본문 POST(`/api/me/restart`·`/api/me/withdraw` 등)도 막히지 않는다. 그래서 서버는 GET·HEAD가 아닌 요청에서 `Sec-Fetch-Site`가 있으면 `same-origin`만 받고, 없으면 `Origin`이 있을 때 그 값이 `APP_URL`(9절)의 출처(스킴·호스트·포트)와 같을 때만 받는다. 아니면 403 `cross_site`다(DEC-1108). 둘 다 없으면 브라우저가 아닌 요청이라 받는다(DEC-1109). 프론트는 바꿀 것이 없다. 브라우저가 두 헤더를 붙인다(DEC-1113). 할 곳은 참고 문서 `server.md` S1이다(DEC-1114). `APP_URL` 값이 틀리면 `Sec-Fetch-Site`를 보내지 않는 기기(iOS 16.3 이하 Safari 등)의 POST가 모두 403이 되므로, 단계마다 9절 표의 값과 같은지 본다(DEC-1117). 값이 없으면 앱이 켜지지 않는다(9절, DEC-1110). 이 검사가 막지 못하는 것은 11절이다.
- `/api`의 응답은 오류 응답까지 모두 `Cache-Control: no-store`다. 공용 PC의 브라우저 캐시에 개인정보가 남지 않게 한다(DEC-1111, 참고 문서 `server.md` S1). 사진(`GET /api/users/{id}/photo`, 11/6)의 캐시는 그 작업(`server.md` S36)에서 이 응답만 따로 정한다(DEC-1112).
- (제안) 주소와 쿼리 문자열에는 개인정보(이메일, 이름, 인증번호, 학점 등)를 넣지 않고 본문으로 보낸다. 서버 접속 기록에 주소가 남기 때문이다(1절 원칙, 3-7절).
- 화면의 공통 오류 안내(DIFF-247, account 3절 첫머리):
  - 서버에 닿지 못하거나 500대 오류면 토스트 "연결이 원활하지 않아요. 잠시 뒤 다시 시도해 주세요"를 띄우고 화면은 그대로 둔다.
  - 401 `not_logged_in`이면 토스트 없이 `/login`으로 간다(shell). (제안) `toastApiError`가 토스트 대신 `onUnauthorized(fn)`로 맡긴 함수를 부른다. `loader` 안의 401은 shell의 `guard`가 처리한다(5-3절).
  - 422면 토스트 "입력한 값을 확인해 주세요".
  - 화면이 고르지 않은 그 밖의 4xx(400·403·404·409·429 등)는 토스트 "요청을 처리하지 못했어요. 다시 시도해 주세요"(DIFF-360). (제안) 처음 불러오기의 오류(404의 찾을 수 없는 화면 포함)는 7-8절과 shell 4-5절이다.
  - (제안) `detail.code`가 있으면 500대라도(예: account의 502 `mail_failed`) 부른 화면이 자기 명세의 표대로 먼저 문구를 고르고, 화면이 고르지 않은 것만 위의 공통 안내를 쓴다.
  - 저장하지 못하면 화면을 저장 전으로 되돌리고 토스트 "저장하지 못했어요. 다시 시도해 주세요"(DIFF-287). (제안) 저장 실패도 `toastApiError(err, SAVE_FAILED)`로 띄운다. 두 번째 값을 주면 401 `not_logged_in`은 위처럼 로그인 화면으로 가고, 그 밖의 오류는 모두 그 문구를 띄운다.
  - 화면을 처음 불러오다 실패하면 토스트 대신 그 자리 안내(7-8절, DIFF-298, DIFF-354).
  - (제안) 이 문구들은 `src/api/errors.ts`의 `toastApiError(err, 문구?)`와 상수 `SAVE_FAILED` 한 곳에 둔다. 각 모듈의 `code`별 문구는 그 모듈이 정한다.

### 6-2. `GET /api/health`

- 빈 뼈대의 FastAPI `/api/health`와 DB 값 하나 읽기(STR-031). (제안) 로그인 없이 부른다. DB에 `SELECT 1`을 보내 200 `{"status": "ok", "db": 1}`을 돌려준다. DB에 닿지 못하면 503 `{"detail": {"code": "db_unavailable"}}`. 빈 뼈대 화면은 이 값을 그대로 보이고, 배포 뒤 확인(10절)에도 쓴다.

### 6-3. API 자료형

- 백엔드가 생기기 전에는 `docs/planning/API_명세.md`를 기준으로 `types.ts`를 손으로 쓴다(STR-012). (제안) 그 파일은 저장소에 없으므로 손으로 쓸 때는 각 모듈 명세 6절의 응답 예시를 따른다. 그 기간을 짧게 하려고 각 모듈은 API 함수를 채우기 전에 응답 모델(Pydantic)부터 만든다.
- 백엔드가 생긴 뒤에는 FastAPI 모델을 기준으로 `types.ts`를 자동 생성하고 손으로 고치지 않는다. 데이터 모양의 기준은 FastAPI 모델 하나다(STR-013). `API_명세.md`는 백엔드가 생긴 뒤 FastAPI의 `/docs` 화면으로 대체한다(STR-026).
- (제안) `gen:api`는 `openapi-typescript http://127.0.0.1:8000/openapi.json -o src/api/schema.ts`다. `types.ts`는 직접 만들지 않고, 서버에서 만든 `schema.ts`에서 가져온다(F42 ①·②·③ 앞부분, 2026-10-22). 서버 모델이 화면보다 넓은 칸만 `types.ts`에서 좁힌다. STR-013 명령의 `localhost`를 `127.0.0.1`로 쓴다. Windows는 `localhost`를 IPv6로 먼저 찾아 오래 멈춘다(`.env.example`의 DB 주소 주석과 같은 이유). 만든 `types.ts`는 커밋하고, FastAPI 모델을 바꾼 PR에서 함께 다시 만든다. 모든 API는 응답 모델을 달아 `/openapi.json`에 모양이 나오게 한다.
- (제안) FastAPI의 `/docs`와 `/openapi.json`은 기본 주소(`/api` 밖) 그대로 둔다. Vercel과 IIS는 `/api`만 넘기므로 바깥에는 열리지 않고, 개발 PC에서만 `http://127.0.0.1:8000/docs`로 본다.

### 6-4. 테이블과 마이그레이션

- `migrations/`는 테이블 구조 변경 기록이고, 노트북 DB와 서버 DB를 똑같이 맞추는 데 쓴다(STR-020). 테이블은 `backend/migrations/`(Alembic)로만 만든다(DEC-287). `backend/migrations/`를 바꿀 때는 개발자 확인이 필요하다(AGT-010). 칸은 데이터를 주는 모듈의 명세가 정하고 base는 도구·파일·순서·실행만 정한다(`모듈-지도.md` 나누는 규칙).
- (제안) 테이블 모델: SQLAlchemy Core의 `Table`로 `backend/konnect/core/tables/<모듈>.py`(collect는 `notices.py`)에 적고, `core/tables/__init__.py`가 `MetaData` 하나에 모은다(STR-015, STR-017). 제약 이름 규칙(`naming_convention`)을 두어 마이그레이션이 늘 같은 이름을 만든다. 모듈 코드는 이 `Table`이나 SQL 글로 DB를 읽고 쓴다.
- (제안) 파일: `backend/alembic.ini`(`script_location = migrations`), `backend/migrations/env.py`(대상은 위 `MetaData`, 주소는 `MIGRATION_DATABASE_URL`이 있으면 그것, 없으면 `DATABASE_URL`), `backend/migrations/versions/<날짜>_<시각>_<짧은 영어>.py`(예: `20261022_1530_notice_tables.py`, `alembic.ini`의 `file_template`로 정한다).
- (제안) 명령(`backend` 폴더):
  - 새 마이그레이션: 모델을 고친 뒤 `uv run --env-file ../.env alembic revision --autogenerate -m "<짧은 영어>"`. 만든 파일은 사람이 읽고 고친다.
  - 적용: `uv run --env-file ../.env alembic upgrade head`. 개발 PC·CI·Supabase(10/26 전)·교수님 서버(`deploy.ps1`)가 같은 명령이다.
  - 확인: `uv run --env-file ../.env alembic check`(모델과 마이그레이션이 다르면 실패, CI도 돈다).
- (제안) 순서: 마이그레이션은 머지된 순서로 한 줄로 잇는다. 두 PR이 같은 판 뒤에 마이그레이션을 만들면 나중 PR이 `main`을 합친 뒤 자기 파일의 `down_revision`을 먼저 머지된 판으로 고친다(rebase하지 않는다). 머리가 둘이면 CI의 `alembic upgrade head`가 실패해 알 수 있다. 처음 판은 공지 테이블이고, 그 뒤는 외래 키 방향(모듈 지도의 순서) collect → account → programs → community → notify다.
- (제안) 10/26 전(이용자 정보가 없을 때)에 11/6까지 쓸 테이블을 Supabase에 모두 만든다. 아래 표의 날짜대로 나눠 만든다. 공지 테이블은 10/23 적재(collect 1절)에 쓰므로 10/22, account·programs 테이블은 10/23 시험 발송(account 2절)과 10/24 QA(programs 2절)에 쓰므로 10/23, community·notify 테이블은 10/25다. 매번 개발 담당 PC에서 `MIGRATION_DATABASE_URL`(Supabase 소유 계정의 직접 연결 주소)로 `upgrade head`를 하고, 끝나면 그 줄을 `.env`에서 지운다. 이사 때 옮기기(3-5절 3번)에 쓴 소유 계정 비밀번호는 3-5절 7번에서 바꾼다. Supabase 기간에는 테이블을 바꾸지 않는다. 꼭 바꿔야 하면 `alembic upgrade head --sql`로 뽑은 SQL을 개발 담당이 관리 화면 SQL 편집기에서 실행하고 접속 대장에 적는다(3-7절). Supabase 화면에서 테이블을 손으로 만들거나 고치지 않는 DEC-287과 직접 접속을 줄이는 DEC-964를 함께 지키려는 것이다.
- (제안) Supabase 기간에 칸을 더하고 제약을 넓히기만 하는 마이그레이션은 코드보다 먼저 Supabase에 올린다(예: 구글 로그인의 `users.google_sub`, 결정 `2026-10-25-google-oauth-login.md`). 코드가 먼저 올라가면 그 칸이 없어 그 칸을 쓰는 요청(이 경우 인증번호 가입까지)이 500이 된다(DEC-1296). 칸을 더하고 제약을 넓히기만 하면 그때 `main`의 옛 코드와도 함께 돈다(DEC-1297). Supabase는 올린 판(이 경우 `8c3e5a7f1d24`)에 남으므로 그 마이그레이션 파일과 테이블 모델은 그 기능을 쓰든 안 쓰든 `main`에 둔다. 없으면 다음 `alembic upgrade`가 "Can't locate revision"으로 멈춘다(DEC-1298).
- (제안) 10/22~10/23까지 만들 테이블(칸은 정하는 곳의 명세를 따른다):

| 정하는 곳 | 테이블 | 언제까지 |
|---|---|---|
| collect 8절 | `boards`, `crawl_runs`, `notices`, `notice_files`, `notice_facts` | 10/22(collect 1절, 참고 문서 `server.md` S4) |
| account 7절 | `users`, `consents`, `sessions`, `mail_cleanup`, `ops_queue`, `login_codes`, `account_warnings`, `termination_notices`, `termination_records`, `objection_holds`, `alumni_provisions`, `alumni_provision_batches`, `destruction_requests`, `alumni_files` | 10/23(account 2절) |
| programs 7절 | `saved_programs`, `program_views`, `task_checks` | 10/23(programs 2절) |
| community 명세 | 리뷰·대화·참여한 활동 등(그 명세의 테이블 절) | (제안) 개발 DB 10/23(programs 7절과 같은 때), Supabase 10/25 |
| notify 명세 | 휴대폰 알림 구독·읽음 등(그 명세의 테이블 절) | (제안) 개발 DB 10/23(programs 7절과 같은 때), Supabase 10/25 |

- 공지의 모집 시작·마감 칸 모양은 collect가 정한다(collect 8절). programs는 마감에 시각이 있는지 없는지를 가를 수 있어야 한다고 한다(programs 5절). (제안) 마이그레이션은 collect가 정한 자료형을 그대로 담고, 시각이 없는 마감을 23:59 같은 값으로 바꾸지 않는다(8절).
- (제안) 공지는 다시 적재해도 `notices.id`가 바뀌지 않아야 하므로(collect 8-1절) 테이블을 지우고 다시 만드는 마이그레이션을 쓰지 않는다. 칸을 바꿀 때는 칸을 더하고 옮긴 뒤 옛 칸을 지운다.
- (제안) DB 계정(DEC-985, INT-064):
  - 소유 계정: 테이블을 만들고 바꾼다(마이그레이션만 쓴다). Supabase는 `postgres`, 교수님 서버는 `konnect_owner`.
  - 서비스 계정 `konnect_app`: API와 크롤러가 `DATABASE_URL`로 쓴다. 표의 읽기·쓰기·지우기만 되고 구조는 못 바꾼다.
  - 사람 계정 `ops_1`, `ops_2` …: 교수님 서버에서만, 팀원마다 하나. 계정 이름에 실명을 쓰지 않고 팀원과의 짝은 저장소 밖 권한 대장에만 둔다(3-7절, AGT-016).
  - 계정과 권한(새 표도 저절로 `konnect_app`에 권한이 가게 하는 기본 권한 설정)은 `deploy/db-roles.sql`에 두고 DB마다 한 번 손으로 돌린다(Supabase는 10/26 전 SQL 편집기, 교수님 서버는 PostgreSQL을 설치한 뒤). 비밀번호는 파일에 넣지 않고 손으로 정한다. 개발 PC와 CI는 `docker-compose.yml`의 계정 하나로 다 한다.

## 7. 공통 화면 부품과 표시 규칙

부품은 `frontend/src/components/`, 함수는 `frontend/src/lib/`, CSS는 `frontend/src/styles/`에 둔다(DEC-507, STR-006). 문구는 그 화면의 데이터를 가진 모듈의 명세가 정하고, base는 모양과 움직임을 정한다.

### 7-1. 색과 밝은·어두운 화면

- 밝은·어두운 화면: 휴대폰 설정에 따라 밝은 화면과 어두운 화면을 모두 지원한다(PLAN-879). 시안의 색 변수(`:root`와 `prefers-color-scheme: dark`, 시안 konnect_ui.html:11-42)는 `frontend/src/styles/tokens.css`에 둔다(STR-006). (제안) 변수 이름은 시안 그대로 쓴다. 앱 안에 바꾸는 스위치는 두지 않는다(시안에도 없다). `index.html`에 `<meta name="color-scheme" content="light dark">`를 둔다.
- (제안) 어두운 화면에서는 가로형 로고의 회색 글자가 묻히므로 앱 아이콘과 'Konnect' 글자로 대신한다(시안 konnect_ui.html:2042-2043, 85-87). 로고를 두는 곳은 shell이다.
- 색만으로 알리지 않음: 상태는 색과 함께 글자나 기호(✓ ? ✕)로도 알린다(PLAN-861).
- 색의 뜻: 초록은 지원 가능·인증 완료, 주황은 확인 필요에 쓴다(PLAN-862). 빨강은 급하거나 위험하거나 안 되는 것(마감 3일 이내 D-day, 새 소식 점, 지원 불가와 그 이유, 미수락, 인증번호 오류, 삭제·차단·나가기·거절)에 쓴다(PLAN-863). 랭킹의 등수 변화는 오르면 빨간 ▲, 내리면 파란 ▼로 쓴다(PLAN-864).
  - (제안) 값(시안): 초록 `--ok`(시안 konnect_ui.html:21. 인증 성공 글자 '✓ 인증되었습니다.'만 밝은 화면에서 같은 빛깔의 짙은 초록 `#08805C`(흰 바탕 위 대비 4.9:1)로 둔다. 시안의 `#15B886`은 대비가 2.5:1이라 글자가 4.5:1 이상이어야 하는 WCAG 1.4.3에 못 미친다. 어두운 화면은 시안의 `--ok`(`#2DCB97`, 8.6:1) 그대로다. DIFF-383), 주황 알약 `#C26100`과 배지 `#B85600`/`#FFF1E0`(시안 konnect_ui.html:421, 1098), 빨강 `--urgent`(점·알약·위험 버튼)와 `--dday-fg` `#E02D3C`(D-day 글자)(시안 konnect_ui.html:19, 21), ▲ `--urgent`·▼ `--accent`(시안 konnect_ui.html:1034-1036). 어느 상태에 어느 색을 쓰는지는 그 상태를 가진 모듈이 정한다.
- 글꼴은 시안과 같은 Noto Sans KR(400·500·700·800)이고 기기 글꼴('Apple SD Gothic Neo', 'Malgun Gothic')을 뒤에 둔다(시안 konnect_ui.html:9, 57). 시안처럼 Google 글꼴 서버에서 받지 않고, 가변 글꼴 패키지 `@fontsource-variable/noto-sans-kr`(5.3.1, SIL OFL 1.1)를 `npm install`로 넣고(DEC-1099) `src/main.tsx`에서 그 CSS 하나를 불러와 우리 주소에서 낸다. 굵기 100~900을 한 파일이 내므로 시안의 굵기가 모두 된다(DEC-1100). `base.css`의 글꼴 순서는 'Noto Sans KR Variable', 'Apple SD Gothic Neo', 'Malgun Gothic', system-ui, sans-serif다(DEC-1101). 화면 모양은 시안과 같고 접속 IP가 처리방침에 없는 곳으로 가지 않는다(1절).
  - 글꼴 CSS(83.86KB, gzip 28.05KB)는 첫 화면 전에 받는다. 첫 화면이 느리면 글꼴 CSS를 따로 불러오는 방법을 정한다(DEC-1102). woff는 내지 않으므로 woff2를 읽지 못하는 아주 옛 브라우저는 기기 글꼴로 보인다(DEC-1103).
  - 빌드 결과에 `fonts.googleapis`·`fonts.gstatic` 주소가 없어야 한다(DEC-1104). 다른 글꼴을 쓸 때는 새 결정 기록을 쓴다(DEC-1105). 글꼴과 라이선스는 `frontend/README.md`에 한 줄로 적는다(DEC-1106).
- (제안) 버튼 공통 모양(시안 konnect_ui.html:99-103, 1216-1217): 큰 버튼 `cta`(높이 56px, 모서리 16px, 17px 굵게, 파란 바탕), 연한 버튼 `cta weak`(바탕 `--fill`), 위험 실행 버튼 `cta danger`(빨간 바탕 흰 글자), 빨간 글자의 연한 버튼 `cta weak danger`(바탕 `--fill`, 글자 `--urgent`), 글자 버튼 `text-btn`. 이 명세의 `cta danger`는 시안의 `.cta.danger-fill`이고, `cta weak danger`는 시안의 `.cta.weak.danger`와 같다. 프론트는 시안이 아니라 이 명세의 이름을 따른다. `cta weak danger`도 `danger`를 가지므로 `.cta.weak.danger`에 바탕(`--fill`)까지 적어 `cta danger`의 빨간 바탕을 받지 않게 한다.

### 7-2. 카테고리

- 카테고리(장학, 취업·인턴, 국제교류, 교내활동, 학사·전공, 한국어·문화)마다 정한 색을 이름표, 추천 카드, 달력 막대·점에 똑같이 쓴다(PLAN-868).
- (제안) API는 카테고리를 아래 키로 준다. 이 표는 programs 5절의 `CATEGORY_KEYS`(collect의 한국어 이름 → 키)와 같아야 하고, account의 관심 분야 값(account 4-6절)도 이 키를 쓴다. 색은 밝은·어두운 화면에서 같다(시안 konnect_ui.html:15-20).

| 순서 | 이름 | 키 | 바탕 `--f-키` | 글자 `--d-키` |
|---|---|---|---|---|
| 1 | 장학 | `sch` | `#FFE08A` | `#6E5200` |
| 2 | 취업·인턴 | `job` | `#FFC9A8` | `#8F3A0C` |
| 3 | 국제교류 | `intl` | `#B4DEB6` | `#1F5E23` |
| 4 | 교내활동 | `club` | `#B3D3F7` | `#003C7A` |
| 5 | 학사·전공 | `acad` | `#D5C8F2` | `#4E2C8C` |
| 6 | 한국어·문화 | `kor` | `#F9C3D7` | `#9A1248` |

- 프론트는 이 표를 `frontend/src/lib/category.ts`의 `CATEGORIES` 하나로 둔다(STR-006). (제안) 순서대로 키·이름을 담고, 순서는 시안의 카테고리 순서다(시안 konnect_ui.html:1478). 누구에게 한국어·문화를 보이는지는 programs·account다.
- (제안) 이름표 `CategoryTag`(시안 konnect_ui.html:885, 1487): 바탕 `--f-키` 위에 글자 `--d-키`로 이름을 쓴다. 12px, 굵기 700, 위아래 2px·좌우 8px, 모서리는 완전히 둥글다. 키가 없거나(카테고리를 아직 못 정함) 표에 없는 키면 아무것도 그리지 않는다(DIFF-262. 시안 konnect_ui.html:1486은 모르는 이름을 취업·인턴 색으로 그리지만 따르지 않는다). 달력 막대·점의 회색은 programs다(DIFF-262).

### 7-3. 날짜와 D-day

날짜를 화면 글로 바꾸는 함수는 `frontend/src/lib/date.ts` 한 곳에만 둔다(STR-006). collect는 날짜를 `YYYY-MM-DD`(시각이 있으면 `HH:MM`까지)로 저장하고 화면 형식으로 바꾸는 일은 base가 한다(collect 6-7절).

- 날짜 표기: 날짜는 '3월 9일(월)', 기간은 '3월 9일(월) ~ 3월 11일(수)'로 어디서나 같게 쓰고, 공지 원문에서 가져온 날짜도 같은 형식으로 바꿔 보여준다(PLAN-872). 가까운 날은 '오늘까지', '내일까지'로 쓴다(PLAN-873). 알림 시각은 '방금 전', 'N분 전', 'N시간 전', '어제', 'N일 전', 그보다 오래되면 날짜로 쓴다(PLAN-874).
- 함수(입력은 6-1절의 날짜·시각 글). (제안) 함수 이름과 나누는 방법은 이 명세가 정했다.
  - `today()`: 한국 시간의 오늘. 기기의 시간대와 관계없이 '오늘'·'내일'·D-day를 한국 날짜로 센다(DIFF-302).
  - `formatDate(날짜)`: '3월 9일(월)'(PLAN-872, 시안 konnect_ui.html:1271). 올해가 아닌 날짜는 앞에 연도를 붙인다(예: '2025년 9월 1일(월)')(DIFF-299. 시안은 공지 원문 속 날짜에만 붙인다, 시안 konnect_ui.html:1274).
  - `formatRange(시작, 끝)`: '3월 9일(월) ~ 3월 11일(수)'(PLAN-872). 모집 기간은 시작을 모르면 '~ 10월 30일(금)', 마감을 모르면 '10월 20일(화)부터'다(DIFF-272). (제안) 둘 다 모르면 빈 값을 돌려주고, 그 자리의 '모집 기간은 공지 원문에서 확인해 주세요'(DIFF-272)는 화면이 쓴다. 끝에 시각이 있으면 `formatDateTime`으로 쓴다.
  - `formatDateTime(시각)`: 날짜 뒤에 24시간제 시각을 붙인다(예: '10월 30일(금) 18:00')(DIFF-301).
  - `untilText(날짜)`: 오늘 '오늘까지', 내일 '내일까지'(PLAN-873). (제안) 지난 날 '지남', 그 밖에는 '3월 9일(월)까지'(시안 konnect_ui.html:1278).
  - `daysLeft(날짜)`: (제안) 그 날짜에서 오늘을 뺀 날 수(한국 날짜).
  - `relDay(날짜)`: '오늘', '내일', 'n일 뒤', 'n일 전'. 날짜별 일정 창의 제목 옆 글이다(programs 3-9절). (제안) 어제는 '1일 전'이다.
  - `relTime(시각)`: '방금 전', 'N분 전', 'N시간 전', '어제', 'N일 전', 그보다 오래되면 날짜(PLAN-874). (제안) 오늘 가운데 1분 미만 '방금 전', 60분 미만 'N분 전', 그 밖에는 'N시간 전'. 하루 전 날짜면 '어제', 7일 미만 'N일 전', 그보다 오래되면 `formatDate`(시안 konnect_ui.html:2360-2362. 시안 주석의 'M/D'가 아니라 시안 코드의 날짜 글을 따른다).
  - `clock(시각)`: (제안) '오전 9:05'(시안 konnect_ui.html:1819). 정오는 '오후 12:05', 자정은 '오전 12:05'다(시안과 같다). 대화 시각처럼 시안이 오전·오후로 쓴 곳에 쓴다(어디에 쓰는지는 community).
  - `chatTime(시각)`: (제안) 채팅 목록의 시각. 오늘이면 `clock`('오전 9:05'), 어제면 '어제', 그 전은 `formatDate`다(시안 konnect_ui.html:1822의 `listTime`, community 3절 첫머리). 날짜 글 함수를 한 곳에 두려고(STR-006) base에 둔다.
  - `since(날짜)`: (제안) 한국 날짜로 오늘이 그 날이거나 그 뒤인지. `NOV6`(`'2026-11-06'`)와 함께 5-2절의 백엔드 `since`와 같은 날에 기능을 켠다.
  - `normDates(글, 게시일)`: 공지 원문에서 가져온 날짜도 같은 형식으로 바꾼다(PLAN-872). 뒤에 요일 '(월)'이 붙어 있으면 그것까지 함께 바꿔 요일이 두 번 붙지 않게 한다(DIFF-300. 시안은 `2026.3.9(월)`이 '3월 9일(월)(월)'이 된다). (제안) 찾는 모양은 `2026.3.9`(뒤 점 있어도 됨. 점 뒤에 빈칸이 있는 공문 모양 `2026. 3. 9.`도)와 `(2026년 )3월 9일`이고 `formatDate`로 바꾼다(시안 konnect_ui.html:1275-1277). 뒤에 붙은 요일은 `(월)`, `(월요일)`, 전각 괄호 `（월）`을 모두 지운다(2026-10-18 사용자 결정, 프론트 리뷰). 연도가 없으면 게시일(`posted_at`)의 연도로 보고, 게시일보다 6개월 넘게 앞이면 다음 해, 6개월 넘게 뒤면 앞 해로 본다. 6개월은 월·일 숫자로 센다(게시일이 10월 12일이면 4월 12일은 그해, 4월 11일은 다음 해다. 게시일이 2027년 1월 5일이면 7월 5일은 그해, 7월 6일은 앞 해다. 게시일이 1~6월이면 다음 해로, 7~12월이면 앞 해로 가는 날이 없다). 게시일이 없으면 오늘을 기준으로 같게 센다(PR #104). 원문에 붙은 요일이 센 날짜의 요일과 다르면 그 날짜는 바꾸지 않고 원문 그대로 둔다. 연도가 있는 날짜도 같다(DIFF-363. 시안은 연도가 없으면 올해로 본다). 게시일은 부르는 쪽이 넘긴다(예: programs 상세의 공지 요약은 그 공지의 `posted_at`). 없는 날짜(2월 30일 등)는 그대로 둔다.
- D-day: 카테고리 옆에 둔다(PLAN-869). 목록·추천 카드에서는 마감 3일 이내를 빨간 글자로 쓰고, 마감 당일은 '오늘 마감' 표시로 한 번 더 강조한다(PLAN-870). 프로그램 상세의 D-day는 늘 빨간 글자이고, 마감 당일은 'D-DAY', 마감이 지났으면 '지남'으로 쓴다(PLAN-871).
- (제안) 부품 `DDay`는 마감(`apply_end`), 지났는지(`closed`, programs가 API로 준다), 자리(카드·상세)를 받는다. 남은 날 n은 `daysLeft`다. 마감이 지났는지는 programs의 규칙(시각이 있으면 시각까지, programs 4-2절)을 화면에서 다시 세지 않고 `closed`를 쓴다. 아래 표에서 위부터 먼저 맞는 줄 하나를 쓴다.

| 순서 | 경우 | 카드(목록·맞춤 추천·대신 지원) | 상세 |
|---|---|---|---|
| 1 | 마감 모름(`apply_end`가 없음, `closed`와 관계없이) | 회색 '마감 확인 필요'(DIFF-261, DIFF-283). 맞춤 추천의 파스텔 카드 위에서는 밝은·어두운 화면과 관계없이 `#4E5968`(DIFF-364) | 회색 16px '마감 확인 필요'(DIFF-284). 상세의 D-day는 늘 빨간 글자라는 PLAN-871(10/17)보다 나중인 DIFF-283(10/18, '마감 확인 필요'는 회색)을 따름 |
| 2 | `closed`이거나 n < 0 | 회색 '지남'(관심 탭에서만 보인다, DIFF-275) | 빨강(`--dday-fg`) 24px 굵게 '지남'(PLAN-871, DIFF-276) |
| 3 | n = 0 | '오늘 마감', 빨간 알약(`--urgent` 바탕, 흰 12px 글자, 좌우 8px)(PLAN-870, 시안 konnect_ui.html:1105, 2298) | 빨강 24px 굵게 'D-DAY'(PLAN-871) |
| 4 | 1 ≤ n ≤ 3 | 'D-n', 빨강(`--dday-fg`) 13px 굵게(PLAN-870, 시안 konnect_ui.html:1104) | 빨강 24px 굵게 'D-n'(PLAN-871) |
| 5 | n ≥ 4 | 'D-n', 회색(`--sub`) 13px 굵게(시안 konnect_ui.html:1103). 맞춤 추천의 파스텔 카드 위에서는 밝은·어두운 화면과 관계없이 `#4E5968`(DIFF-364) | 빨강(`--dday-fg`) 24px 굵게 'D-n'(PLAN-871, 시안 konnect_ui.html:411, 2648) |

- (제안) `closed`가 아닌데 n < 0인 것은 화면을 자정 너머 열어 둔 때라 '지남'으로 본다(2번 줄). 마감을 모르면 `closed`여도 1번 줄이다(DIFF-283의 관심 탭에만 남은 것).
- 맞춤 추천 카드의 회색 글자(1번 줄 '마감 확인 필요', 5번 줄 'D-n')를 `#4E5968`로 두는 것은 어두운 화면의 `--sub`(`#B0B8C1`)가 파스텔 카드 바탕(`--f-키`, 7-2절) 위에서 대비 1.3~1.6:1이라 읽기 어렵기 때문이다. `#4E5968`은 밝은 화면의 `--sub`와 같은 값이라 밝은 화면은 시안 그대로다(DIFF-364). 맞춤 추천은 마감이 지난 프로그램을 빼므로(programs) 2번 줄 '지남'은 이 카드에 없다. (제안) `DDay` 부품의 값은 그대로 두고 맞춤 추천 카드의 CSS가 그 안의 회색 D-day 글자색만 바꾼다. 빨간 글자(`--dday-fg`)와 '오늘 마감' 알약은 바꾸지 않는다.

- (제안) 지원 불가로 흐린 카드에서 투명도를 낮추는 것은 카드를 그리는 programs다.

### 7-4. 창

- 창: 대부분은 아래에서 올라오는 창이고, 폭 768px 이상에서는 화면 가운데 창이다(PLAN-850). 달력 일정은 뒤를 흐리게 한 가운데 카드다(PLAN-851). 열린 창 안에서 고를 때는 창이 다시 움직이지 않는다(PLAN-852).
- 창을 열 때 같은 주소로 브라우저 기록을 하나 더하고, 휴대폰 뒤로 버튼은 그 기록을 빼며 창만 닫는다. 이 일은 base의 창 부품 하나가 한다(DEC-560). 같은 주소로 기록을 더하면 React Router가 `loader`를 다시 부르고 화면을 맨 위로 옮기므로, 창을 열 때는 `preventScrollReset: true`를 쓴다(DEC-567). 창에서 다른 화면으로 갈 때는 창의 기록을 그 화면 주소로 바꿔 쓴다. 그 화면에서 뒤로 오면 창은 닫혀 있다(DEC-571).
- 창을 열고 닫을 때(같은 주소로 기록을 더하고 빼기) `loader`를 다시 부르지 않게 하는 것은 shell이다(DEC-568). (제안) '다시 시도'(7-8절)와 저장 뒤 다시 받기(React Router `revalidate()`)는 그때도 주소가 같으므로 '주소가 같으면 부르지 않는다'만으로 가르면 막힌다. 그래서 다시 받기는 모두 shell의 `refreshScreen()`으로 부르고, `shouldRevalidate`는 shell의 `shouldReload`가 다시 받기 중인지까지 보고 정한다(shell 4-4절). base 부품은 `revalidate()`를 직접 부르지 않는다.
- 창 위의 창: 창 안에서 다른 창을 열면 앞 창 위에 열고, 휴대폰 뒤로 버튼·바깥·Esc는 맨 위 창만 닫아 아래 창이 다시 보인다(DIFF-307. 예: 약관 및 정책 창 → 약관 본문 창·동의 거두기 확인 창, account 3-11절). 앞 창이 할 일을 마치고 넘어가는 창은 앞 창을 바꿔 연다(DIFF-307. 예: [선택] 동의 본문 창의 '동의' → 내 정보 항목 창, account 3-4절). (제안) 어느 쪽으로 열지는 그 창을 가진 모듈이 정한다.
- (제안) 부품 `Sheet`와 훅 `useSheet(이름)`(`src/components/Sheet.tsx`):
  - 기록의 상태에는 지금 열린 창의 목록과 앱이 뜬 때의 값 `{sheets: [{name, args}, ...], load}`을 넣는다. 맨 뒤가 맨 위 창이다. 창은 이 목록에 자기 이름이 있고 `load`가 지금 값과 같을 때 열려 있다.
  - `useSheet(이름)`은 `{open, args, show, swap, close, goTo}`를 준다. `open`은 열려 있는지, `args`는 `show`에 넘긴 값이다.
  - `<Sheet name title variant locked onClose>{내용}</Sheet>`: `name`은 `useSheet`의 이름, `title`은 제목 글(20px 굵게 그리고 `aria-label`로도 쓴다. `blur`·`pop`은 제목을 내용이 그리고 `title`은 `aria-label`로만 쓴다), `variant`는 기본·`blur`·`pop`, 내용은 그 모듈이 그린다. 열려 있는지는 기록 상태로 정하므로 따로 받지 않는다.
  - `onClose(이유)`: 창이 닫히는 모든 길에서 한 번 불린다. 이유는 `'back'`(휴대폰·브라우저 뒤로), `'scrim'`(바깥), `'esc'`, `'close'`(모듈이 `close()`를 부름, 예: '완료'·'취소'), `'swap'`, `'goTo'`다. 닫을 때 저장하는 창(account 3-10절)은 이것을 받아 이유에 따라 저장한다.
  - `locked`가 참인 동안은 바깥·Esc로 닫히지 않는다(7-5절의 처리 중). 휴대폰 뒤로는 막을 수 없어 닫히고 `onClose('back')`이 불린다.
  - `show(값)`: 지금 주소로 기록을 하나 더하고 목록 맨 뒤에 `{name: 이름, args: 값}`을 더한다(`preventScrollReset: true`). 이미 창이 열려 있으면 그 위에 연다.
  - `swap(이름, 값)`: 맨 위 창을 다른 창으로 바꾼다. 기록을 더하지 않고 지금 기록의 상태를 바꿔 쓴다.
  - `close()`: 맨 위 창이 더한 기록을 뺀다(브라우저 뒤로 한 번). 휴대폰 뒤로 버튼과 같은 길이다.
  - `goTo(주소)`: 창의 기록을 그 주소로 바꿔 쓴다(DEC-571). 창이 겹친 채로 쓰면 아래 창의 기록이 남아 뒤로 오면 아래 창이 열려 있으므로, 다른 화면으로 가는 버튼은 겹치지 않은 창에만 둔다.
- (제안) 모양(시안 konnect_ui.html:1184-1190, 1228):
  - 768px 미만: 화면 아래에 붙고 폭은 최대 600px, 위쪽 모서리 24px, 안쪽 여백 위 12px·옆 20px·아래 20px(휴대폰 아래 안전 영역만큼 더), 칸 사이 16px, 높이는 최대 화면의 80%이고 넘치면 창 안에서 스크롤한다. 위 가운데에 손잡이(40×4px, `--line`). 제목은 20px 굵게이고 띄어쓰기에서만 줄을 바꾼다(`word-break: keep-all`. 모든 창 제목에 같다. 시안은 규칙이 없어 폭이 좁으면 어디서든 줄이 바뀌어 긴 제목의 '요?' 한 글자가 마지막 줄로 내려갔다. 글자 크기와 문구는 시안 그대로다. DIFF-431). 뒤는 검정 40%다.
  - 768px 이상: 화면 세로 가운데, 네 모서리 24px. 나머지는 같다.
  - 흐린 가운데 카드(`variant="blur"`, 달력 일정): 뒤는 검정 45%에 6px 흐림이고(시안 konnect_ui.html:810), 폭 최대 600px의 틀 안에 모서리 28px 흰 카드를 둔다(시안 konnect_ui.html:811-815). 틀 안의 제목·카드·넘기기 버튼은 programs가 그린다.
  - 가운데 작은 창(`variant="pop"`, account의 환영 인사): 화면 가운데, 폭 `min(화면 - 48px, 340px)`, 모서리 24px, 그림자(시안 konnect_ui.html:1204).
- 창 바깥(어두운 배경)을 누르거나 Esc를 누르면 창이 닫힌다(시안 konnect_ui.html:3255, 3425-3426). 바깥을 눌러 닫을 때 저장하는 창(account 3-10절)은 그 모듈이 닫힘을 받아 처리한다.
- 열린 창을 다시 그릴 때는 올라오는 움직임을 다시 하지 않고 창 안의 스크롤 위치를 지킨다(PLAN-852, 시안 konnect_ui.html:1188, 1976-1984).
- (제안) 창은 `role="dialog"`와 제목을 읽어 주는 이름(`aria-label`)을 단다(시안 konnect_ui.html:3002 등).
- 작은 동작:
  - 창을 열면 키보드 초점을 창 안으로 옮기고, 닫으면 창을 연 버튼으로 돌려준다(DIFF-304). 키보드와 화면 읽기 사용자가 창을 놓치지 않게 한다.
  - 창을 연 채 새로고침하면 창이 닫힌 화면으로 연다(DIFF-305). 기록 상태는 새로고침 뒤에도 남지만 창이 쓰던 값은 남지 않기 때문이다. (제안) 앱이 뜰 때마다 무작위 값 하나(`load`)를 만들고 `show`가 기록에 함께 넣는다. 앱이 처음 뜰 때 지금 기록의 `sheets`도 지워 바꿔 쓴다.
  - 새로고침한 뒤 휴대폰 뒤로를 눌러도 새로고침 전에 열었던 창은 다시 열리지 않는다(DIFF-361). (제안) 그 기록의 `load`가 지금 값과 달라서다. 그 기록에 오면 창 없이 같은 화면이 보여, 뒤로를 한 번 더 눌러야 앞 화면으로 간다(11절).
- (제안) 창이 열린 동안 뒤 화면은 스크롤되지 않는다. 시안은 화면 칸 안에서만 스크롤해 어두운 배경을 밀어도 뒤가 움직이지 않는데(시안 konnect_ui.html:57, 1184), 실제 앱은 브라우저 창 전체로 스크롤하므로(결정 기록 `2026-10-13-router-back-and-scroll.md` 영향) 시안과 같게 보이도록 막는다.

### 7-5. 확인 창

- 확인 창: 되돌릴 수 없는 일(리뷰 삭제, 대화방 나가기, 차단, 탈퇴, [선택] 동의 거두기)은 확인 창으로 한 번 더 묻는다(PLAN-878). 무엇을 묻고 어떤 문구를 쓰는지는 그 일을 가진 모듈이다(account 3-12~3-14절 등).
- (제안) 부품 `ConfirmDialog`(`src/components/ConfirmDialog.tsx`, 시안 konnect_ui.html:3052-3055): 7-4절의 아래에서 올라오는 창에 제목(20px 굵게), 그 아래 회색 14px 안내, 맨 아래 버튼 두 개를 나란히 둔다. 왼쪽은 연한 '취소'(창을 닫는다), 오른쪽은 실행 버튼이다. 위험한 일의 실행 버튼은 빨간 바탕 흰 글자(`cta danger`)다.
- 실행 버튼을 누르면 처리가 끝날 때까지 두 버튼을 잠근다. 성공하면 창을 닫고, 실패하면 창을 그대로 두고 그 모듈의 토스트를 띄운다(DIFF-306. account 3-13절의 로그아웃과 같다). 두 번 눌러 두 번 처리되지 않게 한다.
- 처리하는 동안에는 바깥·Esc로도 닫히지 않는다(DIFF-362). (제안) `Sheet`의 `locked`로 한다. 휴대폰 뒤로는 막을 수 없어 창이 닫히지만 처리는 이어지고, 결과 토스트는 그대로 뜬다.
- (제안) `ConfirmDialog`(이름, 제목, 안내, 실행 글, 위험 여부, `onConfirm`): `onConfirm()`은 `Promise`를 돌려준다. 풀리면 창을 닫고, 주소 글을 돌려주면 닫는 대신 `goTo(그 주소)`로 그 화면으로 간다(예: 대화방 나가기 뒤 채팅 목록, DEC-571). 거부되면 창을 그대로 둔다. 성공·실패 토스트는 `onConfirm` 안에서 그 모듈이 띄운다(모르는 오류는 `toastApiError`, 6-1절). `ConfirmDialog`는 토스트를 띄우지 않는다.

### 7-6. 토스트와 되돌리기

- 되돌리기: 가볍게 되돌릴 수 있는 일(담기 해제, 최근 검색어 삭제, 프로필 사진을 기본 이미지로)은 확인 창 없이 하고 잠깐 '되돌리기'를 보여준다(PLAN-877). 되돌리기가 무엇을 되살리는지는 그 모듈이다(programs 3-2·3-7절, account 3-8절).
- (제안) 함수 `toast(글, 버튼?, 오래?)`(`src/components/Toast.tsx`, 시안 konnect_ui.html:3144-3146):
  - 한 번에 하나다. 새 토스트가 뜨면 앞의 것은 바로 사라진다.
  - 버튼이 없으면 1.8초, 버튼('되돌리기', '켜기' 등)이 있으면 4초 뒤 사라진다. 버튼이 붙으면 '{글} · {버튼}' 모양이고 버튼은 굵은 밑줄 글자다. 누르면 토스트를 닫고 그 일을 한다.
  - 세 번째 값 `오래`가 참이면 버튼이 없어도 4초 뒤 사라진다. 글이 길어 1.8초에는 다 못 읽는 안내(account 3-2절의 구글 로그인 오류와 가입 마무리의 `account_mismatch`)가 쓴다(2026-10-25 사용자 결정, DEC-1319).
  - 화면 읽기 프로그램이 읽도록 `role="status"`를 단다.
- (제안) 모양(시안 konnect_ui.html:1218-1219, 1229, 1242): 화면 가운데 아래(아래에서 90px, 768px 이상 100px, 사이드 메뉴가 있는 1024px 이상은 32px. 스플래시만 아래의 두 버튼을 가리지 않게 위에서 24px, 2026-10-25 사용자 결정, DEC-1322). 바탕은 글자색(`--text`), 글자는 바탕색(`--surface`)으로 뒤집고, 안쪽 여백 12px·18px, 모서리 14px, 글자 14px.
- 긴 토스트는 화면 폭에서 좌우 16px씩 뺀 폭 안에서 줄을 바꿔 보인다(DIFF-303). 시안은 한 줄 고정이라 '관심 프로그램에 담았어요 · 마이페이지에서 마감 알림을 켜야 받아요 · 켜기' 같은 글이 좁은 휴대폰에서 화면 밖으로 나간다.
- (제안) 토스트 글은 그 화면의 데이터를 가진 모듈의 명세가 그대로 적는다. 공통 오류 글은 6-1절이다.

### 7-7. 잠긴 기능과 흐린 버튼

- 잠긴 기능 표시: 본인정보 입력 전의 맞춤 추천·지원 가능 탭처럼 쓸 수 없는 기능은 빗금 바탕에 이유와 할 일을 적고, 누르면 그 일을 할 곳으로 보낸다(PLAN-875). [선택] 동의를 하지 않아 받지 않는 칸의 안내와 '동의하기'는 account다(PLAN-876).
- (제안) 부품 `Locked`(글, 갈 주소)(시안 konnect_ui.html:305-310, 1597): 누를 수 있는 상자 하나. 높이 180px 이상, 안쪽 여백 24px·20px, 모서리 20px, 바탕은 `--fill`과 `--line`을 12px씩 번갈아 135도로 그은 빗금이다. 가운데에 굵은 15px `--sub` 글자가 1.2초마다 깜빡인다(움직임 줄이기면 깜빡이지 않는다). 글과 갈 주소는 쓰는 모듈이 준다(programs 3-1절).
- (제안) 흐린 버튼(시안 konnect_ui.html:102, 447): 쓸 수 없는 버튼은 `disabled`를 달아 누를 수 없게 한다. 큰 버튼은 바탕 `--fill`·글자 `--muted`, 작은 버튼은 투명도 40%다. 왜 흐린지 알리는 글(예: 리뷰 쓰기의 '참여 시기를 입력해 주세요')과 언제 흐리게 하는지는 그 버튼의 모듈이 정한다.

### 7-8. 불러오는 중과 불러오기 실패

- 홈·상세·달력을 불러오는 동안 '불러오는 중이에요', 실패하면 '프로그램을 불러오지 못했어요'와 '다시 시도'를 보인다(DIFF-269).
- 이 모양을 모든 화면이 처음 데이터를 받을 때 쓴다. 실패 글은 그 화면의 모듈이 정하고(programs는 "프로그램을 불러오지 못했어요"), 정하지 않으면 "불러오지 못했어요"다. 이미 그린 화면을 다시 받는 동안(예: 30초마다 묻는 점, 3초마다 묻는 대화)에는 보이지 않고, 처음 불러오기가 실패할 때는 6-1절의 공통 토스트를 띄우지 않는다(DIFF-298, DIFF-354. 시안에는 서버가 없어 불러오는 중·실패가 없다).
- (제안) 공통 부품:
  - `Loading`: 화면이나 칸이 처음 데이터를 받는 동안 그 자리 가운데에 회색(`--muted`) 14px "불러오는 중이에요".
  - `LoadError`(글, 다시 시도 함수): 처음 불러오기가 실패하면(서버에 닿지 못함·500대) 그 자리 가운데에 같은 모양의 글과 그 아래 글자 버튼 '다시 시도'.
- (제안) 언제 처음 불러오는지(주소의 `loader`, 창이 열릴 때)는 shell과 각 모듈이다. 주소의 `loader`로 받은 화면의 '다시 시도'는 shell의 `refreshScreen()`이다(7-4절, shell 4-5절).

### 7-9. 메뉴 아이콘과 점

- (제안) 메뉴 아이콘(시안 konnect_ui.html:2048, 2058, 866): 24칸 그림에 선 굵기 1.8, 끝과 이음이 둥근 선이다. 지금 화면이 아닌 메뉴는 선으로만, 지금 화면인 메뉴는 같은 모양의 안을 채워 그린다(선 굵기가 같아 크기가 변하지 않는다). 달력 아이콘의 가로줄은 채웠을 때 바탕색(`--surface`)이다. 크기는 22px, 색은 `--text`. 어느 아이콘을 어느 메뉴에 쓰는지는 shell이다(shell 3-1절).
- (제안) 부품 `Dot`(켜짐, 자리 `menu`·`bell`): 켜짐이면 빨간 점을 그린다(PLAN-863). 숫자를 쓰지 않고 점 자체는 화면 읽기에서 숨긴다(`aria-hidden`, 시안 konnect_ui.html:2029).
- 받는 값이 켜짐·꺼짐이라 화면 읽기는 개수 없이 버튼 이름 뒤 괄호로 알린다: 'Chat (새 글·요청 있음)', 'Calendar (오늘·내일 할 일 있음)'(DIFF-358), 종은 '알림 (새 알림 있음)'(시안 konnect_ui.html:2029, notify 3-4절). 시안처럼 '새 글·요청 3개'로 개수를 읽지 않는다(시안 konnect_ui.html:2062-2064). 이 이름을 버튼에 다는 것은 shell이다(shell 3-1절).
  - 메뉴 아이콘 점: 지름 9px `--urgent` 원, 2px 바탕색 테두리, 아이콘 오른쪽 위(위 -3px, 오른쪽 -5px)(시안 konnect_ui.html:562-563).
  - 종 점: 지름 8px, 같은 색과 테두리, 40px 버튼 안 위 9px·오른쪽 10px(시안 konnect_ui.html:260).
- (제안) 점을 언제 켜는지는 데이터를 가진 모듈(채팅은 community, 달력은 programs, 종은 notify), 어디에 붙이는지는 shell이다(PLAN-847).

### 7-10. 움직임

- (제안) 값은 시안을 따른다.
  - 768px 미만의 창은 아래에서 0.25초 동안 올라온다(ease-out). 768px 이상의 가운데 창은 움직이지 않고 바로 뜬다(시안 konnect_ui.html:1185-1186, 1228). 흐린 가운데 카드도 0.25초 동안 올라온다(시안 konnect_ui.html:816).
  - 가운데 작은 창(환영 인사)은 0.4초 동안 85%에서 커지며 또렷해진다(시안 konnect_ui.html:1204-1207).
  - 새 화면은 0.2초 동안 6px 아래에서 올라오며 투명도 50%에서 또렷해진다(시안 konnect_ui.html:72-73). 주소가 바뀔 때 거는 것은 shell이다.
- (제안) 움직임 줄이기: `prefers-reduced-motion: reduce`이면 CSS 규칙 하나로 모든 움직임(animation, transition)을 끈다. 움직임이 끝난 모양이 필요한 곳(스플래시 불러오기 막대는 꽉 찬 상태, account 3-1절)만 따로 적는다(시안 konnect_ui.html:1221). 화면을 미는 스크롤도 부드럽게 하지 않고 바로 옮긴다(시안 konnect_ui.html:3076).

## 8. 다른 모듈과의 약속

- (제안) 모든 모듈에 준다(프론트):
  - 주소(4절)와 `src/api/client.ts`의 `api(방법, 경로, {body, query})`, `ApiError{status, code, detail}`, `src/api/errors.ts`의 `toastApiError(err, 문구?)`(401 `not_logged_in`이면 `onUnauthorized`로 맡긴 함수를 부름), `SAVE_FAILED`(6-1절, 5-3절). 401 뒤 할 일은 shell이 `onUnauthorized(fn)`으로 맡기고, `loader` 안의 401은 shell의 `guard`가 처리한다.
  - 부품: `Sheet`(`name`, `title`, `variant`: 기본·`blur`·`pop`, `locked`, `onClose(이유)`)·`useSheet(이름)`(`open`, `args`, `show(값)`, `swap(이름, 값)`, `close()`, `goTo(주소)`)(7-4절), `ConfirmDialog`(이름, 제목, 안내, 실행 글, 위험 여부, `onConfirm(): Promise<void | 주소>`)(7-5절), `toast(글, {label, onClick}?, 오래?)`(7-6절), `CategoryTag`(키)(7-2절), `DDay`(마감, `closed`, 자리 `card`·`detail`)(7-3절), `Locked`(글, 갈 주소)(7-7절), `Loading`·`LoadError`(글, 다시 시도 함수)(7-8절), `Dot`(켜짐, 자리 `menu`·`bell`)(7-9절).
  - 함수: `date.ts`의 `today`, `formatDate`, `formatRange`, `formatDateTime`, `untilText`, `daysLeft`, `relDay`, `relTime`, `clock`, `chatTime`, `normDates`, `since`·`NOV6`(7-3절, 5-2절). `category.ts`의 `CATEGORIES`(7-2절).
  - CSS 변수와 버튼 이름(7-1절), 메뉴 아이콘의 선·채움(7-9절).
- (제안) 모든 모듈에 준다(백엔드): `konnect.core.db.get_conn`(FastAPI 의존성, SQLAlchemy `Connection`, 요청 하나에 거래 하나), `konnect.core.db.engine`(크롤러·운영 명령이 직접 거래를 열 때), `konnect.core.time.now()`·`today()`·`since(날짜)`·`NOV6`(한국 시간 `timezone(timedelta(hours=9))`), `konnect.core.tables`의 `MetaData`, `konnect.api.errors.api_error(상태, 코드, **값)`. 각 모듈은 `api/routers/<모듈>.py`의 라우터를 `api/main.py`에 붙인다(5-2절). 다른 모듈 함수가 받는 `conn`은 이 `Connection`이다(account·programs 8절의 `forget_user(conn, …)` 등).
- (제안) 설정: `APP_URL`(9절)로 바깥 주소를 만든다(account의 동문 정보 파일 링크). notify의 휴대폰 알림을 누르면 갈 곳은 `APP_URL`이 아니라 서비스 워커 범위를 기준으로 한 주소다(notify 3-8절). 로그인 쿠키의 Path(account 4-4절)는 `APP_URL`의 경로(`/` 또는 `/konnect`)다.
- (제안) collect에서 받는 것: 공지 테이블 다섯(`boards`, `crawl_runs`, `notices`, `notice_files`, `notice_facts`)의 칸과 자료형(collect 8절). base는 그 모양을 그대로 마이그레이션으로 만든다(6-4절). 모집 시작·마감(`apply_start`, `apply_end`)은 시각이 없는 마감과 있는 마감을 가를 수 있는 자료형이어야 한다(programs 5절). 테이블 모델 파일은 `core/tables/notices.py`다. 크롤러는 `konnect_app` 계정의 `DATABASE_URL`로 적재하고, 이사 뒤 작업 스케줄러 등록 XML은 collect가 `deploy/`에 둔다(STR-036).
- (제안) account에서 받는 것: 7절의 테이블(account 7절). 이사 때 `EMAIL_HASH_KEY`를 Vercel과 같은 값으로 옮긴다(account 2절). 처리방침 본문의 이사 때 고칠 곳(수탁자, 보관 위치, 실행 기록)은 account가 본문에서 고친다. 백업(3-6절, 12절 1)에 맞춰 제9조의 보관 위치에 '학교 안의 백업 장소'를, 제4조에 '지운 정보도 백업에서는 7일 안에 사라진다'를 이사 때 함께 적는다. account에 주는 것: 확인 창·토스트·되돌리기·잠긴 기능 부품(account 3절이 쓰는 PLAN-850, PLAN-878, PLAN-877, PLAN-875), 주소 `/login`·`/join`·`/me`, 서버의 7-Zip(동문 정보 파일, account 5-2절).
- (제안) programs에서 받는 것: 7절의 테이블(programs 7절), 카테고리 키 표 `CATEGORY_KEYS`가 7-2절과 같음(programs 5절), API의 `closed`(7-3절의 `DDay`). programs에 주는 것: programs 8절이 적은 공통 부품(창, 가운데 카드 창, 토스트와 그 버튼, 카테고리 이름표, D-day, 날짜 함수 `date.ts`, 빗금 잠금 안내, 점)과 `Loading`·`LoadError`, 주소 `/`, `/?tab=saved`, `/programs/<프로그램 식별자>`, `/calendar`.
- (제안) community에서 받는 것: 테이블 목록과 칸(개발 DB 10/23, Supabase 10/25. 6-4절), 주소 안의 리뷰 번호 `reviews.id`·대화 요청 번호 `chat_requests.id`. community에 주는 것: 4절의 주소(랭킹은 `/ranking`), `clock`·`chatTime`·`relTime`, 점, 확인 창(나가기·차단·삭제·거절).
- (제안) notify에서 받는 것: 테이블 목록과 칸(개발 DB 10/23, Supabase 10/25. 6-4절), `frontend/public/`의 `sw.js`와 `manifest.webmanifest`, `.env`의 VAPID 항목과 `NOTIFY_JOBS`(notify 9절). FastAPI 안에서 반복하는 일은 uvicorn 작업자 하나를 전제로 한다(3-4절). notify에 주는 것: `/alerts`, 점, `relTime`, IIS의 `.webmanifest` MIME(DEC-588, 3-4절), Vercel과 IIS에서 `sw.js`·`manifest.webmanifest`가 화면 주소 규칙에 잡히지 않고 파일 그대로 나감(3-3절, 3-4절), 학교가 준 HTTPS 인증서(3-4절), 이사 때 VAPID 키를 같은 값으로 옮기고 `NOTIFY_JOBS=true`를 두며 `push_subs`를 비움(3-5절), `core.time`의 한국 시간.
- (제안) shell에 주는 것: 4절의 주소표, `useSheet`가 쓰는 기록 상태 모양(`{sheets: [{name, args}], load}`), `onUnauthorized`, 메뉴 아이콘의 선·채움(7-9절), 7-10절의 화면 들어오기 움직임 값. shell에서 받는 것: `createBrowserRouter`의 `basename = import.meta.env.BASE_URL`, 모든 주소의 `loader`를 감싸 401 `not_logged_in`을 `replace('/login')`으로 바꾸는 `guard(loader)`(5-3절), `onUnauthorized(fn)`에 맡기는 로그인 화면으로 바꿔 쓰기, 창을 열고 닫을 때는 `loader`를 다시 부르지 않고 다시 받기 때는 부르는 `shouldReload`·`refreshScreen()`(7-4절, shell 4-4절), 앱을 열 때 갈 곳(4절, `시안과-다른-것.md` 27번), 표에 없는 주소의 찾을 수 없는 화면.

## 9. 설정 항목

- 비밀값은 `.env`에만 두고, 새 설정 항목은 `.env.example`에 이름과 가짜 값만 추가한다(AGT-015). Vercel에서는 Vercel 환경변수 화면에 넣는다(DEC-296).
- (제안) base가 쓰거나 더하는 항목. 모듈 항목(account 9절의 `AUTH_SECRET` 등, collect의 `KONNECT_DATA_DIR`·`CRAWLER_CONTACT`, notify의 VAPID 항목)은 각 명세다.

| 항목 | 뜻 | 개발 PC | Vercel | 교수님 서버 |
|---|---|---|---|---|
| `DATABASE_URL` | 서비스 DB 주소(이미 있음) | `docker-compose.yml`의 계정 | Supabase 연결 묶음 주소, `konnect_app` | `127.0.0.1`, `konnect_app` |
| `MIGRATION_DATABASE_URL` | 마이그레이션 주소(6-4절). 없으면 `DATABASE_URL` | 비움. 개발 담당 PC만 Supabase에 테이블을 만들 때(공지 10/22, account·programs 10/23, community·notify 10/25, 6-4절) Supabase 소유 계정의 직접 연결 주소를 넣고, 끝나면 지운다 | 넣지 않음 | `konnect_owner` |
| `APP_URL` | 바깥 주소. 출처 검사(6-1절)가 쓴다. 값이 없으면 앱이 켜지지 않고, 틀리면 `Sec-Fetch-Site`를 보내지 않는 기기의 POST가 모두 403이다 | `http://127.0.0.1:5173` | `https://<프로젝트>.vercel.app` | `https://kitri.kookmin.ac.kr/konnect` |
| `BACKUP_PASSWORD` | 백업 암호(3-6절) | 넣지 않음 | 넣지 않음 | 서버 `.env` |
| `BACKUP_DIR` | 백업을 복사할 학교 안 다른 컴퓨터의 경로(3-6절, 예: 공유 폴더 `\\<컴퓨터>\konnect-backup`) | 넣지 않음 | 넣지 않음 | 서버 `.env` |
| `VITE_BASE` | 화면 빌드의 앞부분(4절) | 비움(`/`) | 비움(`/`) | `deploy.ps1`이 `/konnect/` |
| `VITE_USE_MOCKS` | 가짜 응답(5-3절, `frontend/.env.local`) | 필요할 때 `true` | 넣지 않음 | 넣지 않음 |
| `PYTHONUTF8` | 한글 깨짐 막기(STR-021) | 필요 없음 | 필요 없음 | 시스템 환경변수 `1` |

## 10. 시험

- (제안) 백엔드(`backend`에서 `uv run --env-file ../.env pytest tests/test_<이름>.py`, AGENTS.md 개발 방식):
  - `test_db.py`(이미 있음): DB가 PostgreSQL 17이다.
  - `test_api_common.py`(새): `GET /api/health`가 200 `{"status": "ok", "db": 1}`이다. GET이 아닌 요청에 `Sec-Fetch-Site: same-site`·`cross-site`나 `APP_URL`과 다른 출처의 `Origin`이 오면 403 `cross_site`이고, `Sec-Fetch-Site: same-origin`, 경로가 있는 `APP_URL`(`https://x.example/konnect`)과 출처가 같은 `Origin`(`https://x.example`), 두 헤더가 다 없는 요청은 받는다(`TestClient`는 두 헤더를 붙이지 않으므로 다른 출처 막기 시험은 헤더를 넣어 본다, DEC-1116). `/api`의 응답은 200·403·422 모두 `Cache-Control: no-store`다(6-1절). `APP_URL`이 없으면 앱을 만들 때 멈춘다(시험은 `conftest.py`가 값을 넣는다). `api_error(403, "x")`를 내는 시험용 경로가 `{"detail": {"code": "x"}}`를 돌려준다. 형식이 틀린 요청은 FastAPI 기본 422 모양 그대로다. `core.time.now()`의 시간대가 +9시간이다. `today()`를 2026-11-05로 바꾸면 `since(NOV6)`는 거짓, 11-06이면 참이다. DB 주소를 닿지 않는 곳으로 바꾸면 `/api/health`가 503 `db_unavailable`이다.
  - 마이그레이션: CI가 빈 DB에 `alembic upgrade head`와 `alembic check`를 돈다(5-5절).
- 프론트는 `frontend`에서 Vitest로 시험하고, 화면은 Testing Library와 `jsdom`으로 그려서 누른다(DEC-1038). 서버는 부르지 않고 `fetch`를 가짜로 바꾼다. 로컬에서는 고친 파일의 시험만(`npx vitest run <시험 파일>`, DEC-1042) 돌리고 전체(`npm test`)는 CI가 돈다(DEC-1043). (제안) 계산 함수는 그대로 부른다. base 부품의 시험(참고 문서 프론트 작업 목록 F1~F6과 같다):
  - `App.test.tsx`: 첫 화면이 그려진다(프론트 작업 목록 F1).
  - `client.test.ts`: 주소가 `{앞부분}api/...`다. `api('GET', '/programs', {query: {tab: 'saved', q: null}})`의 주소가 `…api/programs?tab=saved`다. 객체 본문은 JSON 글과 `Content-Type: application/json`으로, `File` 본문은 바꾸지 않은 그 파일과 그 파일의 `type`으로 간다. 204는 `null`이다. 오류 응답이 `ApiError`의 `status`·`code`·`detail`이 되고, 422의 목록, JSON이 아닌 500대, 서버에 닿지 못함(`status: 0`)이 서로 다르다. 401은 `not_logged_in`·`no_signup` 모두 `ApiError`만 던져지고 `onUnauthorized`는 불리지 않는다. 200인데 본문이 HTML이면 `status: 0`이고, `/../me`처럼 모양이 틀린 경로는 `fetch`를 부르지 않고 오류다.
  - `errors.test.ts`: `toastApiError`가 닿지 못함·500대, 422, 그 밖의 4xx(400·403·404·409·429)에 6-1절 문구를 띄운다. 401 `not_logged_in`에는 토스트 없이 `onUnauthorized`로 맡긴 함수가 한 번 불린다.
  - `Sheet.test.tsx`: 열면 기록이 하나 늘고 주소·스크롤이 그대로다. 브라우저 뒤로·바깥·Esc는 맨 위 창만 닫는다. 창 위에 창을 열고 뒤로 한 번이면 아래 창이 보인다. 열면 초점이 창 안으로 가고 닫으면 연 버튼으로 돌아간다. 뒤로·바깥·Esc·`close()`·`swap`·`goTo` 어느 길로 닫혀도 `onClose`가 그 이유로 한 번 불린다. `locked`면 바깥·Esc로 닫히지 않는다. `load`가 다른 기록으로 돌아오면 창이 열리지 않는다.
  - `ConfirmDialog.test.tsx`: 실행 중에는 두 버튼이 잠기고 바깥·Esc로 닫히지 않는다. 실패하면 창이 남고, 성공하면 닫힌다. `onConfirm`이 주소를 돌려주면 그 주소로 바꿔 쓴 기록이 하나 있다.
  - `DDay.test.tsx`: 7-3절 표의 다섯 줄이 카드·상세에서 그 글과 색이다. `closed`가 아닌데 n < 0이면 '지남', 마감을 모르면 `closed`여도 '마감 확인 필요'다.
  - `Toast.test.tsx`: 새 토스트가 앞 것을 바꾸고, 버튼이 없으면 1.8초·있으면 4초 뒤 사라지고, `오래`를 주면 버튼이 없어도 4초다.
  - `CategoryTag.test.tsx`: 키 여섯은 이름을 그리고 `null`과 모르는 키는 아무것도 그리지 않는다. `Loading.test.tsx`: '다시 시도'를 누르면 넘겨받은 함수가 불린다.
- (제안) `src/lib/date.test.ts`:
  - `formatDate`: 2026-03-09 → '3월 9일(월)', 2025-09-01 → '2025년 9월 1일(월)'(올해를 2026으로 고정).
  - `formatRange`·`formatDateTime`: 둘 다 있음, 시작 모름 '~ 10월 30일(금)', 마감 모름 '10월 20일(화)부터', 둘 다 모름 빈 값, 마감 시각 '10월 30일(금) 18:00'.
  - `untilText`: 어제 '지남', 오늘 '오늘까지', 내일 '내일까지', 3월 9일 '3월 9일(월)까지'. `relDay`: 오늘 '오늘', 내일 '내일', 3일 뒤 '3일 뒤', 어제 '1일 전'.
  - `today`·`daysLeft`: 기기 시간대를 UTC로 두고 2026-10-26T23:30+09:00(UTC로는 14:30)이면 오늘은 10월 26일이다. 같은 때 2026-10-27까지의 `daysLeft`는 1이다.
  - `clock`: 9:05 '오전 9:05', 12:05 '오후 12:05', 0:05 '오전 12:05'. `chatTime`: 오늘 '오전 9:05', 어제 '어제', 그제는 날짜. `since(NOV6)`: 오늘을 11월 5일로 두면 거짓, 6일이면 참.
  - `relTime`: 30초 전 '방금 전', 5분 전 '5분 전', 3시간 전 '3시간 전', 어제 '어제', 3일 전 '3일 전', 10일 전은 날짜.
  - `normDates`: '2026.3.9.' → '3월 9일(월)', '2026.3.9(월)' → '3월 9일(월)'(요일 하나), '2026. 3. 9.(월요일)'·'2026.3.9（월）' → '3월 9일(월)', '2026년 3월 9일' → '3월 9일(월)', '2025.9.1' → '2025년 9월 1일(월)', '2월 30일'은 그대로. 게시일 2026-12-20의 '1월 5일(화)' → '2027년 1월 5일(화)', '1월 5일(월)'은 요일이 달라 그대로. 게시일 2026-10-12의 '4월 12일' → '4월 12일(일)', '4월 11일' → '2027년 4월 11일(일)', '10월 11일' → '10월 11일(일)'. 게시일 2027-01-05의 '7월 5일' → '2027년 7월 5일(월)', '7월 6일' → 2026년 7월 6일(오늘이 2026년이면 '7월 6일(월)'). 게시일이 없으면 오늘 기준.
  - `CATEGORIES`의 키가 `sch`, `job`, `intl`, `club`, `acad`, `kor` 순서다.
- (제안) Vercel에서 손으로(빈 뼈대와 배포 뒤): 휴대폰 LTE로 주소가 열린다. 화면 안의 깊은 주소(예: `/programs/1`)에서 새로고침해도 화면이 열린다. `/api/health`가 200이고 응답 머리 `x-vercel-id`에 `icn1`이 있다. `/docs`는 열리지 않는다.
- (제안) 서버에서 손으로(`deploy/`를 고친 PR, DEC-013): `https://kitri.kookmin.ac.kr/konnect/`가 휴대폰 LTE로 열린다. `/konnect/programs/1`에서 새로고침해도 화면이 열린다(404 아님). `/konnect/api/health`가 200이다. `http://kitri.kookmin.ac.kr/konnect/`로 열면 `https://` 같은 주소로 넘어간다(3-4절). `/konnect/manifest.webmanifest`의 Content-Type이 `application/manifest+json`이다. 다른 PC에서 서버의 8000·5432 포트에 접속되지 않는다. 서비스를 멈추면 WinSW가 다시 켠다. IIS·uvicorn 기록 폴더에 14일보다 오래된 파일이 없다. 3-6절의 복원 시험이 된다.
- 부하 시험: 11/2 리허설에서 200명 동시 접속을 시험한다(DEC-284). (제안) 이사를 마친 뒤 리허설 전에 한 번 먼저 하고, 리허설 당일에 같은 방법으로 한다. 팀원의 시험 계정 쿠키 하나로 200개를 동시에 보내 홈 목록(`GET /api/programs`)·내 정보(`GET /api/me`)·점 묻기를 1분 동안 되풀이한다(`httpx`로 짧은 스크립트, 읽기만). 기준: 오류 0건, 응답 95%가 1초 안. 못 미치면 3-4절대로 반복 일을 빼고 uvicorn 작업자를 늘려 다시 잰다.

## 11. 알려진 한계와 개발 밖에서 할 일

- (제안) 백업 작업이 하루 이상 돌지 않으면 그 컴퓨터의 옛 백업도 지워지지 않아 7일을 넘겨 남는다(3-6절). 그때는 다음 실행이 지운다. 작업 스케줄러 기록은 3-5절 완료 기준처럼 본다.
- (제안) Supabase 기간에는 백업이 없다(3-6절). 그 기간에 Supabase에서 데이터를 잃으면 그동안의 가입·리뷰를 되살릴 수 없다.
- (제안) 이사하는 동안(3-5절 2~6번) 서비스가 잠깐 멈춘다. 그동안은 '연결이 원활하지 않아요' 토스트가 뜬다.
- 이사로 주소가 바뀌면 로그인 쿠키가 따라가지 않아 모두 한 번 다시 로그인한다(account 11절).
- Vercel의 FastAPI는 요청이 올 때만 켜진다(DEC-288). (제안) 한동안 요청이 없다가 처음 연 사람은 몇 초 기다릴 수 있다. 정해진 시각에 도는 작업이 없어 마감 알림 반복 작업은 10/27 시연에서 동작하지 않는다(DEC-289, notify).
- (제안) 3초·30초마다 묻는 화면(community의 대화, shell의 점)은 Vercel 무료 요금제의 함수 실행 한도를 쓴다. 10/26 전에 Vercel 사용량 화면에서 하루 쓰임을 보고, 한도에 가까우면 묻는 간격을 늘리는 것을 그 모듈과 정한다.
- 교수님 서버에서 Supabase로 접속되는지(DEC-300, DEC-712)와 옮기는 접속이 안전한 인증을 채우는지(INT-088)는 아직 모른다. (제안) 채우지 못하면 이사 방법을 개발자와 다시 정한다.
- 관리 화면 조회가 무료 요금제의 DB 기록에 남는지 아직 모른다(DEC-986, INT-094). (제안) 남지 않으면 접속 대장만 남으므로 처리방침 제9조를 고친다(account).
- (제안) Supabase 기간의 DB 기록은 하루라도 내보내지 못하면 그 사이 기록이 없어진다(DEC-968).
- 통신비밀보호법의 기록 보관 의무는 법률가 확인 전이다(DEC-983).
- 이사 뒤 Vercel 주소 넘겨주기의 처리는 이사 때 처리방침에 미리 알린 범위 안에서 다시 정한다(DEC-977).
- (제안) 교수님 서버는 한 대라 고장 나면 서비스가 멈춘다. 그때는 마지막 백업으로 다른 서버에 다시 세우는 수밖에 없다. Windows Update 재부팅은 10/28~11/7에 미룬다(DEC-074).
- (제안) Vercel이 `backend/`의 `pyproject.toml`·`uv.lock`으로 Python 3.14 함수를 만드는 방법은 만들 때 공식 문서로 확인한다(3-3절). 안 되면 저장소 최상위에 파일을 하나 더하는 방법을 그때 정한다.
- (제안) 새로고침한 뒤 휴대폰 뒤로를 누르면 새로고침 전에 창을 열었던 기록마다 같은 화면이 한 번씩 더 보인다(7-4절, DIFF-361). 브라우저가 기록을 지우는 방법을 주지 않아서다.
- (제안) `DDay`는 `closed`를 받은 때의 값으로 쓴다(7-3절). 그래서 `2026-10-30T18:00` 마감 화면을 17시에 열어 두면 18시가 지나도 다시 받기 전까지 'D-DAY'·'오늘 마감'이 남는다. 7-3절 표 아래 설명은 자정을 넘긴 때만 다룬다.
- (제안) 연도가 없는 공지 속 날짜는 게시일로 연도를 정한다(7-3절). 그래서 게시일보다 6개월 넘게 앞의 날짜를 적은 공지(지난 일정을 다시 적은 글)는 다음 해로, 6개월 넘게 뒤의 날짜를 적은 공지(1월 글의 '8월 1일')는 앞 해로 센다. 다음 해 일정을 게시일보다 6개월 안쪽 앞의 날짜로 적은 공지(10월 글의 '5월 1일')는 그해로 센다. 원문의 요일과 맞지 않으면 원문 그대로 보인다.
- (제안) 프론트 화면 시험은 `jsdom`에서 그리므로 실제 브라우저의 모양, 휴대폰 뒤로 버튼, 스크롤 되돌리기, 휴대폰 아래 안전 영역은 사람이 휴대폰 폭(375px)과 PC 폭(1280px)에서 눌러 본다(참고 문서 프론트 작업 목록 '화면 확인', account·programs 2절의 QA).
- (제안) D-day 글자 가운데 작은 글자 기준 4.5:1에 못 미치는 것이 있다. 시안 색 그대로 둔다.
  - '오늘 마감' 알약(`--urgent` 바탕에 흰 12px 글자, 7-3절 표 3번 줄): 밝은 화면 약 3.7:1(`#F04452`), 어두운 화면 약 3.0:1(`#FF5C69`).
  - 빨간 'D-n'(`--dday-fg` `#E02D3C`, 13px, 7-3절 표 4번 줄): 맞춤 추천 카드 위 약 2.3~3.3:1, 어두운 화면의 카드 바탕(`--surface` `#17171C`) 위 약 3.9:1.
  - 맞춤 추천 카드의 회색 D-day(`#4E5968`, DIFF-364): 약 3.6~5.2:1(학사·전공이 가장 낮고 장학이 가장 높다).
  - 맞춤 추천 카드의 두 값은 카드에 깔린 아래로 짙어지는 검은 무늬(programs)가 D-day 자리에 3~10% 덮인 바탕으로 잰 것이다. 평평한 파스텔 바탕으로 재면 빨강 약 2.9~3.5:1, 회색은 모두 4.5:1이 넘는다.
- 6-1절의 출처 검사(403 `cross_site`)가 막지 못하는 것이 둘 있다. 옆 하위 도메인이 `Domain=kookmin.ac.kr`로 쿠키를 심는 것과, 같은 `kitri.kookmin.ac.kr`의 다른 앱이 보내는 요청(`same-origin`)이다(DEC-1118). 아래 자세한 설명과 막는 방법은 (제안)이다.
  - 옆 하위 도메인(다른 `*.kookmin.ac.kr`)의 페이지가 `Domain=kookmin.ac.kr; Path=/konnect`로 공격자 자기 계정의 `konnect_session` 쿠키(account 4-4절)를 심을 수 있다. 그러면 이용자는 모르는 사이 공격자 계정으로 로그인된 채 쓴다. 쿠키 이름의 `__Host-` 접두사가 이것을 막지만 `__Host-` 쿠키는 `Path=/`여야 한다. 그러면 로그인 쿠키가 같은 호스트의 다른 앱으로 가는 요청에도 실리므로, 쿠키 Path를 `/konnect`로 두는 지금(account 4-4절)은 쓰지 않는다.
  - 같은 `kitri.kookmin.ac.kr`의 다른 앱은 같은 출처(`same-origin`)라 검사를 지나간다.
  - 서브도메인(4절)을 받으면 둘째는 없어지고, 쿠키 이름을 `__Host-`로 바꿔 첫째도 막을 수 있다(account 4-4절과 함께 정한다).
- 개발 밖 할 일(account): 이사 때 처리방침 제9조의 보관 위치에 '학교 안의 백업 장소'를, 제4조에 '지운 정보도 백업에서는 7일 안에 사라진다'를 적는다(3-6절, 12절 1).
- (제안) 개발 밖 할 일: 10/21 교수님께 3-4절 부탁 목록 보내기, 10/27까지 지도교수님과 위탁 문서 주고받기(2-2절), 학교 VPN이나 2단계 인증을 교수님과 정하기(INT-073), 10/28~11/7 Windows Update 재부팅 미루기 부탁(DEC-074).

## 12. 정한 질문

명세를 쓰며 원문으로 정해지지 않아 사용자에게 물은 것이다. 2026-10-18 사용자가 정했다.

1. **백업을 서버 밖 어디에 둘까** (STR-029, STR-022, DEC-297, 처리방침 제9조): **A로 정함**(DEC-1081, DEC-1082, DEC-1083). 학교 안 다른 컴퓨터(교수님 연구실의 다른 PC나 저장 장치)에 7-Zip으로 암호를 건 파일을 매일 복사한다(3-6절). 자리는 교수님께 부탁하고(3-4절), 처리방침 제9조의 보관 위치에 '학교 안의 백업 장소'를, 제4조에 '지운 정보도 백업에서는 7일 안에 사라진다'(최근 7개 보관)를 적는다(account, 8절). 수탁자는 지금 넣기로 한 지도교수 연구실 그대로다. 이용자 정보가 학교 밖으로 나가지 않아 수탁자와 국외 이전이 늘지 않고, 서버가 고장 나도 남기 때문이다. 고르지 않은 안은 클라우드 저장소(B, 새 수탁자·국외 이전과 7일 전 알림), 같은 서버의 다른 디스크(C, STR-029의 '서버 밖'을 어기고 서버 고장 때 함께 잃음)였다.
