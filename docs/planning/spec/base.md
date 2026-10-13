# base 명세

앱의 바닥(실행 기반, 개발 환경, CI, 서버 배포, 공통 화면 부품, 주소 모양)을 정한다. 맡는 일과 경계는 `모듈-지도.md`를 따른다.

- **상태**: 초안(2026-10-12). 1단계는 collect를 쓰고 만드는 데 필요한 실행 약속만 담고, 2단계는 나머지(서버 배포·백업, 저장소와 프론트 기반, API 자료형, 주소 모양, 공통 화면 부품과 표시 규칙)다. 서버 쪽은 첫 수집(10/14 시험 실행)과 적재(10/20)가 기다리므로 2단계 맨 앞에 둔다.
- **읽는 법**: 줄 끝 괄호는 `원문-목록.md`의 번호다. `(제안)`은 원문에 없어 이 명세가 정한 것이다. 다른 모듈의 번호도 함께 인용한다. 원문끼리 다르거나 사용자가 정할 곳은 8절 '질문'에 있다. `10/12 정함`은 그 질문에 사용자가 답해 정한 것이다.
- **참고 문서**(원문 아님): 시안의 색·크기 값은 `docs/prototypes/design.md`에도 있다.

## 1단계: collect가 쓰는 실행 약속

### 백엔드 프로젝트

- 백엔드는 `backend/`의 Python 프로젝트 하나이고 uv로 관리한다. Python 버전은 `.python-version`(3.14, 설치돼 있지 않으면 uv가 직접 받는다)과 `pyproject.toml`로, 패키지 버전은 `pyproject.toml`·`uv.lock`으로 고정한다. 구조는 `konnect/core`(설정, DB 연결, 테이블 모델), `api`(FastAPI: `main.py`, `routers/`의 notices·reviews·alumni·auth), `migrations`(Alembic), `tests`다(STR-015). 지금 저장소에는 폴더 뼈대만 있다.
- API와 크롤러는 이 프로젝트 하나에 두고, 공지 테이블 모델은 `core/`에 한 번만 정의한다. 실행만 나뉜다: API는 `uvicorn konnect.api.main:app`, 크롤러는 `python -m konnect.crawler.run`(STR-017).
- (제안) 코드 폴더는 지금 구조를 그대로 쓴다. collect의 수집·가공·적재는 `backend/konnect/crawler/`, AI 추출은 `backend/konnect/extract/`, 공지 테이블 모델은 `backend/konnect/core/`에 둔다. 폴더 이름을 모듈 이름으로 바꾸지 않는다. 바꾸면 `docs/repo-structure.md`와 기존 경로를 모두 고쳐야 하는데 얻는 것이 없다.
- (제안) `pyproject.toml`에 pytest가 `konnect`를 불러올 수 있게 `[tool.pytest.ini_options] pythonpath = ["."]`를 넣는다. 지금은 패키지 설정이 없어 테스트에서 `import konnect`가 실패한다.

### 개발 환경과 DB

- 처음이거나 라이브러리가 바뀐 뒤에는 저장소 최상위에서 `powershell -ExecutionPolicy Bypass -File .\setup.ps1`을 실행한다. Python은 `backend` 폴더에서 `uv run <명령>`으로 실행한다. 개발용 DB는 `docker compose up -d`로 켜고 `docker compose down`으로 끈다. `down -v`는 데이터를 지우므로 사용자가 명시적으로 요청할 때만 쓴다(AGT-013).
- Docker는 개발용 PostgreSQL과 Airflow 실습에만 쓰고 운영에는 쓰지 않는다. 개발 DB는 `127.0.0.1:5432`이고 개발과 운영 모두 PostgreSQL 17이다(DEC-005). `docker-compose.yml`은 PostgreSQL 17만 띄우고 포트가 `127.0.0.1:5432`라 각자 PC 안에서만 접속된다(DEC-015).
- 비밀번호 `konnect-dev`는 개발 전용이고, 운영 DB에는 다른 비밀번호를 `.env`에만 둔다(DEC-019, DEC-005).
- 앱(프론트, 백엔드, 크롤러)은 개발과 운영 모두 Docker 없이 실행한다. 운영 서버는 Windows 네이티브이고 PostgreSQL 17을 서버에 직접 설치한다(DEC-016).
- DB 테이블은 `backend/migrations/`(Alembic)로 만들고, 이 기록으로 노트북 DB와 서버 DB를 똑같이 맞춘다(STR-020, ETL-101). `migrations/`를 바꿀 때는 개발자 확인이 필요하다(AGT-010).

### 설정과 인코딩

- 설정은 `.env`에서 읽는다. 비밀값은 `.env`에만 두고, 새 항목은 `.env.example`에 이름과 가짜 값만 추가한다(STR-028, AGT-015).
- (제안) 실행할 때는 지금 테스트와 같이 `uv run --env-file ../.env <명령>`으로 `.env`를 넘긴다. 설정을 읽는 라이브러리를 따로 넣지 않고 `os.environ`으로 읽는다.
- 서버의 Python은 한글 깨짐을 막으려고 환경변수 `PYTHONUTF8=1`로 실행한다(STR-021, DEC-072).
- (제안) 노트북 수집도 Windows에서 돌므로 같은 `PYTHONUTF8=1`로 실행한다. 노트북과 서버가 파일을 같은 인코딩(UTF-8)으로 읽고 써야 원본 폴더를 서버로 옮겨도 그대로 읽힌다(DEC-038).

### CI

- PR마다 GitHub가 자동 검사(CI)를 돌린다. `.github/workflows/ci.yml`은 GitHub Linux 러너(`ubuntu-latest`)에서 돌고, 테스트용 DB는 서비스 컨테이너로 PostgreSQL 17을 띄운다(DEC-010).
- CI의 PostgreSQL은 `docker-compose.yml`, 운영 서버와 같은 메이저 버전(17)으로 유지한다(DEC-012).
- (제안) CI의 테스트는 학교 사이트에 요청하지 않는다. 네트워크가 필요한 부분은 `backend/tests/fixtures/`의 샘플이나 가짜 응답으로 시험한다. CI가 PR마다 학교 서버에 요청하면 요청 규칙(ETL-044~ETL-049)을 지킬 수 없다.

### 1단계 완료 기준

- (제안) `backend` 폴더에서 `uv run --env-file ../.env pytest`를 돌리면, `import konnect`를 하는 테스트를 포함해 모두 통과한다. CI도 통과한다.

## 2단계: 서버, 저장소, 주소, 공통 화면

### 1. 서버 일정과 완료 기준

| 언제까지 | 할 일 | 완료 기준 |
|---|---|---|
| 10/13 | (제안) 서버에서 크롤러를 돌릴 준비: 서버 계정의 관리자 권한 확인, git·uv 설치, 저장소 받기, `setup.ps1`, `.env`, `D:\konnect-data`, `PYTHONUTF8=1`(2절) | 서버의 `backend`에서 `uv run --env-file ..\.env pytest --ignore=tests/test_db.py`가 통과한다(DB 시험은 PostgreSQL을 설치한 10/19부터). 10/14 시험 실행(collect 1절)은 이 다음이다 |
| 10/19 | (제안) PostgreSQL 17 설치, 테이블 만들기, 빈 뼈대 배포(STR-031, STR-032) | 휴대폰 LTE로 `https://kitri.kookmin.ac.kr/konnect/`가 열리고, 화면이 `/konnect/api/health`로 DB에서 읽은 값을 보여준다. 10/20 적재(collect 1절, DEC-118)는 이 다음이다 |
| 10/26 | (제안) 백업 작업 등록(3절), Windows Update 재부팅 미루기 부탁(2절) | 서버 밖에 암호화한 백업이 하나 있고, 그것으로 개발 DB에 복원해 봤다 |

- 빈 뼈대를 먼저 배포한 뒤로는 기능을 만들 때마다 서버에 올린다(STR-033). (제안) 빈 뼈대를 10/19까지 올리는 이유: IIS·ARR 설정 문제를 10/27 파일럿 일주일 전에 찾는다.

### 2. 서버 배포

#### 서버와 구성

- 운영 서버는 교수님 컴퓨터 한 대(Windows Server 2022 Standard, IIS 10, Xeon E-2314 4코어, RAM 16GB, GPU 없음)이고, 학교가 `kitri.kookmin.ac.kr` 주소, 방화벽, 인증서를 준다. 개발자는 2명이고 11/6 시연까지 약 4주다(DEC-067).
- 11/6까지는 Linux 가상머신이나 컨테이너 없이 Windows 위에서 직접 운영한다(DEC-068, DEC-098). 운영에는 Docker를 들이지 않는다(DEC-093).
- 화면은 Vite로 빌드한 정적 파일을 IIS가 그대로 내보낸다. FastAPI는 Windows 서비스로 등록하고 IIS가 `/api` 요청을 넘긴다. 크롤러는 Windows 작업 스케줄러로 정기 실행하고(collect 10절), PostgreSQL 17은 서버에 직접 설치한다(DEC-069).
- IIS가 정적 파일과 `/api` 전달을 모두 맡는다. IIS 확장인 URL Rewrite와 ARR을 쓰고 nginx는 쓰지 않는다(DEC-041). 두 확장은 관리자 권한이 필요해 교수님께 설치를 부탁한다(DEC-043, DEC-073). (제안) ARR의 프록시 기능 켜기(서버 단위 설정)도 같이 부탁한다.
- (제안) FastAPI는 `127.0.0.1:8000`에서만 듣는다. 바깥 요청은 IIS를 거쳐서만 들어온다. PostgreSQL도 `127.0.0.1`에서만 접속을 받는다.
- (제안) 서버에서도 저장소 최상위에서 `setup.ps1`을 돌려 uv, Python, Node, 라이브러리를 맞춘다. 마지막에 나오는 Docker 설치 안내는 무시한다(DEC-093). Node 26은 서버에서 화면을 빌드하는 데 필요하다(아래 `deploy.ps1`).
- (제안) `PYTHONUTF8=1`(STR-021)은 서버의 시스템 환경변수로 둔다. 그래야 작업 스케줄러와 Windows 서비스로 도는 Python에도 적용된다.

#### web.config 두 개의 자리

- `/api`를 FastAPI로 넘기는 규칙은 `deploy/iis/web.config`에 둔다(DEC-042). IIS가 모르는 주소를 `index.html`로 넘기는 규칙은 `frontend/public/web.config`에 둔다. 없으면 새로고침 때 404가 난다(DEC-065, STR-006).
- (제안) IIS는 폴더마다 web.config를 하나만 읽는다. 하위 경로 배포(4절)에서는 두 규칙이 같은 폴더(`C:\inetpub\wwwroot\konnect\`)에 걸리므로 두 파일을 이렇게 둔다:
  - `C:\inetpub\wwwroot\konnect\web.config` = 빌드 결과에 들어 있는 `public/web.config`. `api/`로 시작하는 주소는 `index.html`로 넘기지 않는다.
  - `C:\inetpub\wwwroot\konnect\api\web.config` = `deploy/iis/web.config`. `/konnect/api/<나머지>`를 `http://127.0.0.1:8000/api/<나머지>`로 넘긴다. FastAPI는 하위 경로를 몰라도 된다.
- `deploy/`의 Windows 전용 스크립트는 CI가 검사하지 않으므로 서버에서 직접 확인한다(DEC-013). (제안) `deploy/`를 고친 PR은 본문 '확인한 것'에 서버에서 돌려 본 결과를 적는다.

#### deploy 폴더

- `deploy/`에는 `iis/web.config`, `deploy.ps1`(코드 받기 → 빌드 → 재시작을 한 번에), `install-services.ps1`(FastAPI를 Windows 서비스로 등록, 최초 1회), `backup-db.ps1`(매일 DB 백업, 작업 스케줄러로 실행)을 둔다(STR-022). 크롤러 등록 설정 `crawler-task.xml`은 collect 10절이 정한다.
- (제안) `deploy.ps1` 순서: `git pull --ff-only` → `backend`에서 `uv sync --locked`와 `alembic upgrade head` → `frontend`에서 `npm ci`와 `npm run build` → 빌드 결과와 `deploy/iis/web.config`를 위 두 자리에 복사 → FastAPI 서비스 재시작. 중간에 실패하면 멈추고 서비스는 재시작하지 않는다.
- 서버는 이 저장소만 읽는 배포 키로 코드를 받고, FastAPI는 WinSW로 Windows 서비스에 등록한다. WinSW 설정 파일은 `deploy/konnect-api.xml`이다(8절 질문 1·2, 10/12 정함. 결정 기록 `2026-10-12-server-deploy-key.md`, `2026-10-12-fastapi-winsw-service.md`).

#### 관리자 권한이 필요한 일

- (제안) 아래는 관리자 권한이 필요하다. 서버 계정이 관리자면 교수님 허락을 받고 개발자가 하고, 아니면 교수님께 부탁한다. URL Rewrite·ARR 설치는 원문대로 교수님께 부탁한다(DEC-043).
  - 10/13: git·uv 설치, `PYTHONUTF8=1` 시스템 환경변수, 원본 폴더 `D:\konnect-data`
  - 10/19: PostgreSQL 17, Node 26, URL Rewrite·ARR, FastAPI 서비스 등록
  - 10/24: 크롤러 작업 스케줄러 등록(collect 10절), 백업 작업 등록(3절)
- Windows Update 자동 재부팅을 11/6 전후로 미룬다(DEC-074). (제안) 교수님께 10/26–11/7(파일럿 공개 전날부터 시연 다음 날까지) 자동 재부팅을 멈춰 달라고 10/26까지 부탁한다.

### 3. DB 백업

- `deploy/backup-db.ps1`이 매일 DB를 백업하고 작업 스케줄러로 실행한다(STR-022). 백업 파일은 서버 밖 다른 장소에 암호화해서 보관한다(STR-029).
- (제안) 매일 새벽 3시(크롤러가 돌지 않는 시각, collect 10절)에 `pg_dump -Fc`로 받고, 서버에는 최근 7일 치만 둔다. 서버 밖에 둘 곳과 암호화 도구는 9절 열린 질문이다.
- (제안) 10/27 파일럿 전에는 DB에 공지만 있고 서버의 원본으로 다시 만들 수 있다(collect 8절). 사용자 데이터가 생기는 파일럿 공개 전에 백업을 시작하면 된다.

### 4. 주소 모양

- 하위 경로(예: `kitri.kookmin.ac.kr/konnect`)로 배포하면 `vite.config.ts`의 `base`, 라우터 `basename`(`App.tsx`), `public/web.config`의 rewrite 경로를 모두 같게 맞춘다. 하나라도 다르면 새로고침 때 404가 나거나 화면 파일을 못 찾는다(STR-010, DEC-064). 서브도메인(예: `konnect.kookmin.ac.kr`)이 나오면 세 곳을 함께 `/`로 바꾼다(STR-011).
- (제안) 하위 경로는 `/konnect/`다. 10/11 교수님이 `C:\inetpub\wwwroot` 아래 폴더 하나를 쓰라고 안내했다. 서버 주소는 `https://kitri.kookmin.ac.kr/konnect/`이고, 로그인 뒤 돌아올 주소처럼 바깥 서비스에 등록하는 주소도 이 경로를 쓴다. 서버에 시험 `index.html`을 올려 이 주소가 휴대폰 LTE로 열리는지 확인한 뒤 결정 기록으로 남긴다.
- (제안) 라우터 `basename`은 값을 따로 적지 않고 Vite가 주는 `import.meta.env.BASE_URL`을 쓴다. 손으로 맞출 곳이 `vite.config.ts`와 `public/web.config` 두 곳으로 준다.
- (제안) 화면 주소는 아래와 같다. 모두 하위 경로 아래이고, 다른 모듈은 이 주소로 화면을 가리킨다. 주소를 화면에 연결하는 일은 shell이 한다. 창(7절)은 주소를 바꾸지 않는다.

| 화면 | 주소 |
|---|---|
| 스플래시 겸 로그인 | `/login` |
| 확인(재학생·졸업생)과 온보딩 | `/join` |
| 홈 | `/` |
| 프로그램 상세 | `/programs/<프로그램 식별자>` |
| 프로그램의 참여 리뷰 | `/programs/<프로그램 식별자>/reviews` |
| 프로그램의 선배 목록 | `/programs/<프로그램 식별자>/seniors` |
| 리뷰 하나 | `/reviews/<리뷰 번호>` |
| 리뷰 쓰기·수정 | `/reviews/new?program=<프로그램 식별자>`, `/reviews/<리뷰 번호>/edit` |
| 달력 | `/calendar` |
| 채팅 목록, 대화방 | `/chat`, `/chat/<대화 요청 번호>` |
| HOT | `/hot` |
| 알림함 | `/alerts` |
| 경험 나누기 | `/share` |
| 마이페이지, 내 리뷰 | `/me`, `/me/reviews` |
| 운영진 확인 도구(account 4절) | `/admin` |

- (제안) 프로그램 식별자는 programs가, 리뷰 번호와 대화 요청 번호는 community가 정한다.
- (제안) 개인정보 처리방침은 화면이 아니라 정적 파일 `/privacy.html`이다(account 9절 질문 4). 로그인 없이 열린다.

### 5. 저장소와 프론트 기반

- 최상위는 `frontend/`, `backend/`(API + 크롤러 + AI 추출), `deploy/`(교수님 서버 배포용), `docs/`, `.github/workflows/ci.yml`(PR마다 백엔드 테스트·lock 파일 누락·비밀값 커밋 검사, Linux), `docker-compose.yml`(개발용 PostgreSQL만), `.env.example`(설정 항목 견본, 실제 비밀번호 커밋 금지), `.gitattributes`(Windows와 노트북이 섞여 있어 줄바꿈 규칙), `setup.ps1`(개발 환경 준비), `README.md`(처음 받은 사람이 실행까지 가는 순서)다(STR-005). 지금 저장소가 이 모양이다.
- 프론트는 React + TypeScript로 만들고 Vite로 빌드한다. 빌드 결과는 정적 파일이고 IIS가 그대로 내보낸다(DEC-062). 서버 쪽 렌더링(SSR)이 필요한 기능은 만들지 않고, 데이터는 브라우저에서 FastAPI `/api`로 받아온다(DEC-063).
- `frontend/`에는 `README.md`(실행·빌드·서버 연결 방법), `.nvmrc`(Node 메이저 26), `package.json`(`gen:api`로 `types.ts` 다시 만들기), `vite.config.ts`(하위 경로 `base`), `tsconfig.json`, `index.html`, `.env.example`(가짜 응답 사용 여부 등), `public/web.config`, `src/main.tsx`(시작점), `App.tsx`(라우터 `basename`), `src/api/types.ts`(주고받는 데이터 모양)·`client.ts`(서버 호출 모음), `mocks/`(가짜 응답: meta·profile·notices·plans·reviews·alumni.json), `components/`(공통 부품), `styles/`(시안에서 옮긴 CSS)를 둔다(STR-006). 지금은 `.nvmrc`와 빈 폴더만 있다.
- (제안) 가짜 응답 설정은 `VITE_USE_MOCKS`다. `true`면 `client.ts`가 서버 대신 `mocks/`의 JSON을 돌려준다. 백엔드 API가 생기기 전에 화면을 만들 때 쓴다.
- (제안) 개발할 때 Vite 개발 서버는 `/konnect/api`로 가는 요청을 `http://127.0.0.1:8000/api`로 넘긴다. 서버의 IIS와 같은 모양이라 화면 코드가 개발과 운영에서 같다.
- 시안의 화면이 이미 10개를 넘어서 `pages/` 대신 처음부터 모듈별 폴더 `src/features/<모듈>/`(account, programs, community, notify, shell)에 둔다(STR-014, STR-035, 8절 질문 3에서 10/12 정함). 여러 모듈이 같이 쓰는 부품은 `components/`, 날짜 함수는 `lib/date.ts`에 둔다(STR-006).
- 빈 뼈대는 React 화면 1개, FastAPI `/api/health`, DB 값 하나 읽기다(STR-031). (제안) `/api/health`는 DB에 `SELECT 1`을 보내고 `{"status": "ok", "db": 1}`을 돌려준다. 화면은 이 값을 그대로 보여준다.

### 6. API 자료형

- 백엔드가 생기기 전에는 API 명세를 기준으로 `types.ts`를 손으로 쓴다(STR-012). 칸 이름은 기획 팀원이 다시 줄 API 명세에 맞추는데(ETL-102), 그 API 명세는 따로 오지 않고 이 기능 명세가 맡는다(collect 12절 질문 4, 10/12 정함). `docs/planning/API_명세.md`는 저장소에 없다. (제안) 그래서 손으로 쓸 때는 각 모듈 명세의 칸 이름을 따른다.
- 백엔드가 생긴 뒤에는 FastAPI 모델을 기준으로 `types.ts`를 자동으로 만들고 손으로 고치지 않는다. 데이터 모양의 기준은 FastAPI 모델 하나다(STR-013). `API_명세.md`의 역할은 FastAPI의 `/docs` 화면이 넘겨받는다(STR-026).
- (제안) `gen:api`는 `openapi-typescript http://127.0.0.1:8000/openapi.json -o src/api/types.ts`다. 원문 명령의 `localhost`를 `127.0.0.1`로 바꾼다. Windows는 `localhost`를 IPv6로 먼저 찾아 오래 멈춘다(`.env.example`의 DB 주소와 같은 이유). `openapi-typescript`는 `npm install -D`로 넣어 lock 파일에 버전을 고정한다.
- (제안) FastAPI의 `/docs`와 `/openapi.json`은 기본 주소 그대로 둔다. IIS는 `/api`만 넘기므로 서버에서는 바깥에 열리지 않고, 개발 PC에서만 `http://127.0.0.1:8000/docs`로 본다.

### 7. 공통 화면 부품과 표시 규칙

- (제안) base가 만드는 공통 부품은 창, 토스트, 불러오는 중 표시, 카테고리 이름표, D-day, 날짜 함수다. 공지 카드(`NoticeCard`)는 내용이 programs의 데이터라 programs가 만든다.
- (제안) 색과 크기 값은 시안 CSS(`konnect_ui.html` 앞부분의 `:root` 값)를 `frontend/src/styles/`로 옮겨 쓴다. 아래에 없는 값은 시안을 따른다(DEC-090).

#### 카테고리와 D-day

- 카테고리는 장학, 취업·인턴, 국제교류, 교내활동, 학사·전공, 한국어·문화이고, 카테고리마다 정한 색을 이름표, 추천 카드, 달력 막대에 똑같이 쓴다(PLAN-253). 값은 collect가 붙이는 카테고리 6개와 같다(collect 6-5절).
- (제안) 색은 시안 값이고 밝은·어두운 화면에서 같다(시안 CSS 16, 20).

| 카테고리 | 키 | 바탕 | 글자 |
|---|---|---|---|
| 장학 | `sch` | `#FFE08A` | `#6E5200` |
| 취업·인턴 | `job` | `#FFC9A8` | `#8F3A0C` |
| 국제교류 | `intl` | `#B4DEB6` | `#1F5E23` |
| 교내활동 | `club` | `#B3D3F7` | `#003C7A` |
| 학사·전공 | `acad` | `#D5C8F2` | `#4E2C8C` |
| 한국어·문화 | `kor` | `#F9C3D7` | `#9A1248` |

- (제안) 카테고리 이름표는 바탕색 위에 글자색으로 이름을 쓴다. 12px, 굵기 700, 좌우 여백 8px, 모서리는 완전히 둥글다(시안 CSS 746).
- D-day는 빨간 글자로 표시한다(PLAN-254). (제안) 모든 화면에서 바탕 없이 `#E02D3C`이고, 마감 3일 이내도 같은 색이다(시안 CSS 19, 318).
- 당일은 'D-DAY', 지난 날은 '지남'으로 쓴다(CMP-008). (제안) 그 밖에는 'D-남은 날 수'(예: 'D-3')다(시안 1736).

#### 날짜

- 날짜는 '3월 9일(월)', 기간은 '3월 9일(월) ~ 3월 11일(수)'로 어디서나 같게 쓰고, 공지 원문에서 가져온 날짜도 같은 형식으로 바꿔 보여준다(PLAN-255). 가까운 날은 '오늘까지', '내일까지'로 쓴다(PLAN-256). 지난 날은 '지남'이다(CMP-008).
- (제안) 마감 표시는 지난 날 '지남', 당일 '오늘까지', 다음 날 '내일까지', 그 밖에는 '3월 9일(월)까지'다(시안 1023). 올해가 아닌 날짜는 앞에 연도를 붙인다(예: '2025년 9월 1일(월)')(시안 1019).
- (제안) 공지 원문 속 날짜는 `2026.3.9`(뒤 점 있어도 됨)와 `(2026년 )3월 9일` 모양을 찾아 바꾼다. 뒤에 요일 `(월)`이 붙어 있으면 그것까지 함께 바꿔 요일이 두 번 붙지 않게 한다(예: `2026.3.9(월)` → `3월 9일(월)`). 시안(1020-1022)은 앞 모양에 요일이 붙으면 두 번 붙는다.
- (제안) '오늘'은 한국 시간(Asia/Seoul) 날짜로 센다. 시각이 있으면 날짜 뒤에 24시간제로 붙인다(예: '3월 9일(월) 18:00').
- (제안) 날짜를 화면 글로 바꾸는 함수는 `frontend/src/lib/date.ts` 한 곳에만 둔다. collect는 날짜를 `YYYY-MM-DD`로 저장하고(collect 6-7절) 화면 형식으로 바꾸는 일은 이 함수가 한다.

#### 창

- 창은 대부분 아래에서 올라오는 창이고 폭 768px 이상에서는 화면 가운데 창이다(PLAN-242, CMP-103). 달력 일정 창만 예외로, 폭과 관계없이 뒤를 흐리게 한 가운데 카드다(PLAN-275, shell이 배치). (제안) 흐린 배경은 검정 45%에 6px 흐림이다(시안 CSS 670).
- (제안) 768px 미만: 화면 아래에 붙고 폭은 최대 600px, 위쪽 모서리 24px, 높이는 최대 화면의 80%이고 넘치면 창 안에서 스크롤한다. 위 가운데에 손잡이(40×4px)를 둔다(시안 CSS 953, 957). 768px 이상: 화면 세로 가운데, 네 모서리 24px(시안 CSS 973).
- 창 바깥(어두운 배경)을 누르거나 Esc를 누르면 창이 닫힌다(CMP-010). (제안) 배경은 검정 40%다(시안 CSS 952).
- (제안) 휴대폰 뒤로 버튼을 누르면 화면을 떠나지 않고 열린 창만 닫힌다. 창을 열 때 같은 주소로 기록을 하나 더하는 방법은 shell 6절이다(결정 기록 `2026-10-13-router-back-and-scroll.md`).
- 열린 창 안에서 고를 때는 창이 다시 움직이지 않는다(PLAN-243). (제안) 창 안의 스크롤 위치도 지킨다(시안 1597-1606).
- (제안) 창은 `role="dialog"`와 제목을 읽어 주는 이름을 단다(시안 2425). 열면 키보드 초점을 창 안으로 옮기고, 닫으면 창을 연 버튼으로 돌려준다(시안에는 없다. 키보드와 화면 읽기 사용자가 창을 놓치지 않게 한다).

#### 움직임

- 창 움직임은 명세에서 정한다(CMP-006). (제안) 768px 미만의 창은 아래에서 0.25초 동안 올라온다(ease-out). 768px 이상의 가운데 창은 움직이지 않고 바로 뜬다(시안 CSS 953, 973).
- (제안) 새 화면은 0.2초 동안 6px 아래에서 올라오며 흐린 상태(투명도 50%)에서 또렷해진다(시안 CSS 72-73).
- 움직임 줄이기 설정이면 움직임을 끈다(CMP-007). (제안) `prefers-reduced-motion: reduce`에서 CSS 규칙 하나로 모든 움직임(animation, transition)을 끈다. 움직임이 끝난 모양이 필요한 곳(스플래시 불러오기 막대는 꽉 찬 상태)만 따로 적는다(시안 CSS 966).

#### 토스트

- 토스트 문구는 명세에서 정한다(CMP-009). (제안) 문구는 그 화면의 데이터를 가진 모듈의 명세가 그대로 적는다(DEC-077). 한 줄이고 '~했어요', '~해 주세요'처럼 쓰며 마침표를 찍지 않는다(시안의 토스트 문구들).
- (제안) 토스트는 한 번에 하나다. 새 토스트가 뜨면 앞의 것은 바로 사라진다. 1.8초 뒤 사라지고(시안 2487), 화면 읽기 프로그램이 읽도록 `role="status"`를 단다.
- (제안) 아래 메뉴 위 가운데에 뜬다(아래에서 90px, 768px 이상 100px, 사이드 메뉴가 있는 1024px 이상은 32px). 바탕은 글자색(`--text`), 글자는 바탕색(`--surface`)으로 뒤집고, 모서리 14px, 글자 14px다(시안 CSS 964, 972-986).

#### 쓸 수 없는 버튼

- 쓸 수 없는 버튼은 흐리게 두고 누를 수 없게 하며, 이유를 화면 위 안내로 알린다(PLAN-257).
- (제안) 버튼에 `disabled`를 단다. 큰 버튼은 바탕 `--fill`, 글자 `--muted`이고 작은 버튼은 투명도 40%다(시안 CSS 102, 378). 이유는 토스트가 아니라 화면 위쪽의 안내 글로 늘 보이게 둔다. 어떤 버튼을 언제 잠그는지는 그 기능의 모듈 명세가 정한다.

#### 밝은·어두운 화면

- 휴대폰 설정에 따라 밝은 화면과 어두운 화면을 모두 지원한다(PLAN-258).
- (제안) `prefers-color-scheme`만 따르고 앱 안에 바꾸는 스위치를 두지 않는다(시안에도 없다). 어두운 화면의 색 값은 시안 CSS 29-50을 쓴다. 어두운 화면에서는 가로형 로고의 회색 글자가 묻히므로 앱 아이콘과 'Konnect' 글자로 대신한다(시안 1660).

#### 메뉴 아이콘과 새 소식 점

- 메뉴 아이콘의 선·채움 모양과 점 크기는 명세에서 정한다(CMP-004).
- (제안) 아이콘은 24×24 그림이고 선 굵기 1.8, 선 끝과 꺾이는 곳은 둥글다. 지금 화면이 아닌 메뉴는 선으로만, 지금 화면인 메뉴는 같은 모양을 안까지 채워 그린다. 선 굵기가 같아 켜질 때 크기가 변하지 않는다. 달력 아이콘을 채울 때 가로줄은 바탕색으로 그린다(시안 1666-1674).
- (제안) 새 소식 점은 지름 9px의 `--urgent` 색 원이고 2px 바탕색 테두리를 두르며 아이콘 오른쪽 위(위 -3px, 오른쪽 -5px)에 붙는다. 화면 읽기용으로 '새 글·요청 3개'처럼 개수를 읽어 준다(시안 CSS 475, 시안 1677-1681). 점을 언제 켜는지는 shell과 데이터를 가진 모듈이 정한다.

#### 불러오는 중

- (제안) 시안은 데이터를 바로 갖고 있어 불러오는 중 화면이 없다. 모양은 처음 서버에서 데이터를 받는 화면을 만들 때 정하고 여기에 적는다.

### 8. 질문 (사용자가 정할 곳)

1. **서버가 비공개 저장소를 받는 방법**: 저장소가 비공개라 서버에서 `git pull`을 하려면 권한이 필요하다. (제안) 이 저장소만 읽을 수 있는 배포 키(deploy key)를 서버에 둔다. 사람 계정에 묶이지 않고, 들켜도 읽기만 된다. GitHub 저장소 설정에 키를 넣는 일은 AI가 하지 않고 개발자가 직접 한다(AGT-007). 다른 안: 읽기 전용 개인 토큰(개발자 계정에 묶임), git 없이 압축 파일 복사(받을 때마다 손이 감). **10/12 정함: 배포 키.**
2. **FastAPI를 Windows 서비스로 등록하는 도구**: Python은 그대로는 Windows 서비스가 되지 못해 감싸는 도구가 필요하다. (제안) WinSW. 설정이 `deploy/`의 XML 파일 하나라 저장소에서 보고 고칠 수 있고, 멈추면 다시 켠다. 다른 안: NSSM(명령 한 줄이지만 설정이 서버 레지스트리에만 남고 2017년 뒤로 새 판이 없다), 작업 스케줄러로 부팅 때 실행(설치할 것이 없지만 원문의 'Windows 서비스'가 아니다). **10/12 정함: WinSW.**
3. **프론트 폴더를 처음부터 기능별로 둘지**: 10/12 전의 레포 구조 문서는 화면이 10개를 넘으면 기능별 폴더로 옮기고 지금은 필요 없다고 했다. 그런데 시안 화면은 이미 10개를 넘는다. (제안) 처음부터 `src/features/<모듈>/`(account, programs, community, notify, shell)로 둔다. 모듈 명세와 폴더가 1:1이라 두 사람이 다른 모듈을 고칠 때 덜 부딪힌다. 이렇게 하면 `docs/repo-structure.md`의 프론트 구조도 같은 PR에서 고친다. **10/12 정함: 처음부터 모듈별.** 레포 구조 문서와 원문 목록(STR-006, STR-014, STR-035)을 고쳤고 결정 기록은 `2026-10-12-frontend-feature-folders.md`다.

### 9. 열린 질문

- (제안) **백업을 서버 밖 어디에 둘지와 암호화 도구**: 10/26까지 정한다. 백업에는 파일럿부터 학생 정보가 들어간다. 암호화는 7-Zip(AES 256비트, 비밀번호는 서버 `.env`)이 Windows에서 가장 간단하지만 서버에 설치해야 한다.
- (제안) **하위 경로 `/konnect/` 확인**: 서버에 시험 `index.html`을 올려 휴대폰 LTE로 열리는지 확인하고 결정 기록으로 남긴다(4절).
