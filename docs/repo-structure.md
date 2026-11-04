# konnect 개발 저장소 구조 제안

- 작성일: 2026-10-09 (같은 날 팀원 프론트 구조안 반영)
- 상태: 제안(확정 전). 폴더 이름은 모듈 지도를 확정할 때 모듈 이름에 맞춰 바꿀 수 있다.

## 전제

| 항목 | 내용 |
|---|---|
| 프론트 | React + TypeScript (Vite로 빌드) |
| 백엔드 | FastAPI (Python, uv로 관리) |
| DB | PostgreSQL. 운영은 교수님 컴퓨터에 직접 설치, 개발은 Docker로 실행 |
| 서버 | 교수님 컴퓨터 (Windows Server 2022, IIS 10) |
| 크롤러 | 백엔드와 같은 Python 프로젝트. Windows 작업 스케줄러로 정기 실행 |

## 전체 구조

```
konnect/
├─ frontend/                 ← React + TypeScript (Vite)
├─ backend/                  ← Python 하나: API + 크롤러 + AI 추출
├─ ocr/                      ← 포스터·첨부(PDF·HWP·HWPX) 글자 읽기(PaddleOCR, pypdfium2, olefile). 따로 만든 Python 3.13 환경이고 크롤러가 하위 프로세스로 부른다
├─ deploy/                   ← 교수님 서버(Windows, IIS) 배포용
├─ docs/                     ← 기획, 의도, 정찰 결과, 결정 기록
├─ .github/workflows/ci.yml  ← PR마다 자동 검사: 백엔드 테스트, 프론트 hooks 검사·빌드·시험, lock 파일 누락, 비밀값 커밋 (Linux)
├─ docker-compose.yml        ← 개발용 PostgreSQL만
├─ vercel.json               ← 이사 전 Vercel 배포: 화면(frontend/)과 FastAPI(backend/)를 services로 따로 빌드, /api/*만 FastAPI로, main만 배포
├─ .env.example              ← 백엔드 설정 항목 견본 (실제 비밀번호는 커밋 금지)
├─ .gitattributes            ← 줄바꿈 규칙 (Windows와 노트북이 섞여 있으므로)
├─ setup.ps1                 ← 개발 환경 준비: uv, Python, Node, 라이브러리, .env, 개발 DB
└─ README.md                 ← 처음 받은 사람이 실행까지 가는 순서
```

## frontend/ (프론트)

팀원이 제안한 구조를 기준으로 하고, 필요한 항목을 추가했다. "(추가)" 표시가 추가한 항목이다.

```
frontend/
├─ README.md                ← 실행·빌드·시험·서버 연결 방법
├─ .nvmrc                   ← Node 메이저 버전 (26)
├─ package.json             ← 필요한 도구 목록과 명령(dev, build, test, lint). "gen:api" 스크립트로 src/api/schema.ts 재생성
├─ package-lock.json        ← 설치한 버전 고정. package.json과 함께 커밋한다
├─ .oxlintrc.json           ← npm run lint(oxlint) 설정. React hooks 규칙 두 가지만 켠다
├─ vite.config.ts           ← 빌드 설정 (하위 경로 base는 환경변수 VITE_BASE, 개발 서버의 api/ 넘기기, 시험 환경)
├─ tsconfig.json            ← TypeScript 설정 (src는 tsconfig.app.json, vite.config.ts는 tsconfig.node.json)
├─ index.html               ← 화면 틀
├─ .env.example             ← 환경 설정 예시 (VITE_USE_MOCKS). 내 PC의 값은 .env.local에 둔다
├─ public/
│  ├─ web.config            ← 교수님 서버 IIS용: 모르는 주소는 index.html로(api/는 빼고), .webmanifest MIME
│  ├─ sw.js                 ← 휴대폰 알림 서비스 워커(받기와 누르기만, notify 3-8절)
│  ├─ manifest.webmanifest  ← 홈 화면 앱 이름·아이콘(notify 9절)
│  ├─ konnect-app-icon.jpg  ← 카카오톡 공유 미리 보기 그림(공유 창이 절대 주소로 넘긴다, shell 3-12절)
│  └─ icons/                ← 앱 아이콘 180·192·512px(docs/assets/konnect-app-icon.jpg를 줄인 것)
└─ src/
   ├─ main.tsx              ← 시작점. 브라우저 라우터를 만든다 (basename = 하위 경로)
   ├─ App.tsx               ← 주소별 화면 연결(routes)과 맨 위 주소의 loader
   ├─ App.test.tsx          ← 시험은 시험할 파일 옆에 <이름>.test.ts(x)로 둔다 (Vitest, Testing Library)
   ├─ api/
   │  ├─ types.ts           ← 주고받는 데이터의 형태. 백엔드가 생기면 자동 생성으로 전환
   │  ├─ client.ts          ← 서버 호출 모음
   │  └─ errors.ts          ← API 오류의 공통 토스트(toastApiError, SAVE_FAILED)와 401 때 부를 함수(onUnauthorized)
   ├─ mocks/                ← 가짜 응답 데이터. 파일 이름과 내용은 그 API를 주는 모듈 명세의 6-1절
   │  ├─ index.ts           ← VITE_USE_MOCKS=true일 때 client.ts가 부른다
   │  ├─ profile.json, profile-alumni.json, signup.json, departments.json            ← account
   │  ├─ notices.json, notices-locked.json, program.json, program-alumni.json         ← programs
   │  └─ judge.json, gain.json, plans.json, pick.json                                 ← programs
   ├─ features/             ← 화면. 기능 명세의 모듈마다 폴더 하나 (2026-10-12 고침)
   │  └─ account/, programs/, community/, notify/, shell/
   ├─ components/           ← 여러 모듈이 같이 쓰는 부품 (창, Toast, Loading 등)
   ├─ lib/
   │  ├─ date.ts            ← 날짜를 '3월 9일(월)' 형식으로 바꾸는 함수
   │  ├─ category.ts        ← 카테고리 키와 이름(CATEGORIES), 참여 목적(PURPOSES)
   │  ├─ history.ts         ← 상위 화면으로 가며 기록 비우기(useGoRoot), 뒤로(useGoBack)
   │  ├─ dragScroll.ts      ← 가로로 넘기는 줄을 PC 마우스로 끌어 넘기기(useDragScroll)
   │  └─ image.ts           ← 올릴 사진을 작은 JPEG로 다시 그리기(shrink)
   └─ styles/               ← 시안에서 옮긴 CSS
      ├─ tokens.css         ← 시안의 색 변수(밝은·어두운 화면)
      └─ base.css           ← 앱 바탕, 움직임 줄이기, 공통 부품 모양
```

### 화면과 기능 대응

| 확정한 기능 | 화면 |
|---|---|
| 프로그램 탐색·맞춤 추천 | 홈(목록·맞춤 추천·검색), 프로그램 상세, HOT의 많이 본 프로그램 |
| 관심 프로그램·지원 일정 관리 | 홈 관심 탭, 프로그램 상세의 담기·준비할 것, 달력, 알림 |
| 참여 리뷰·선배와 대화·경험 나누기 | 참여 리뷰·리뷰, 선배에게 질문하기, 채팅·대화방, 경험 나누기, HOT의 랭킹 |
| 공통 절차 | 스플래시 겸 로그인, 확인(재학생·졸업생), 온보딩, 마이페이지 |

- 기능과 화면은 시안 v2(`docs/prototypes/konnect_ui_v2.html`)를 따르고, v2로 보일 수 없는 것은 `docs/planning/시안과-다른-것.md`를 따른다(2026-11-01 고침). 채팅은 선배·후배 대화이고 AI 챗봇이 아니다.
- 동문 가입은 기획서의 졸업생 확인·온보딩으로 하고, 따로 동문 가입·동문 찾기 화면을 두지 않는다. 11/6 홈커밍 현장에서 동문이 QR로 들어오는 방법은 기능 명세에서 정한다.

### 하위 경로 배포 주의

`kitri.kookmin.ac.kr/konnect` 같은 하위 경로로 배포하면 아래 두 곳의 경로를 같게 맞춘다. 하나라도 다르면 새로고침 시 404가 나거나 화면 파일을 못 찾는다. 라우터의 `basename`(`main.tsx`)은 Vite가 주는 `import.meta.env.BASE_URL`이라 1번을 따라간다.

1. 빌드할 때의 환경변수 `VITE_BASE`(`vite.config.ts`의 `base`. 비우면 `/`)
2. `public/web.config`의 rewrite 경로

나중에 서브도메인(예: `konnect.kookmin.ac.kr`)이 나오면 두 곳을 함께 `/`로 바꾼다.

### 데이터 형태(types.ts) 관리

- 백엔드가 생기기 전: `docs/planning/API_명세.md`를 기준으로 `types.ts`를 손으로 쓴다.
- 백엔드가 생긴 뒤: FastAPI 모델을 기준으로 삼고 `types.ts`를 자동 생성한다. 손으로 고치지 않는다.
  - 명령: `npx openapi-typescript http://localhost:8000/openapi.json -o src/api/types.ts`
- 데이터 모양을 적는 곳이 여러 군데(명세 문서, types.ts, FastAPI 모델)면 서로 어긋난다. 백엔드가 생긴 뒤에는 FastAPI 모델 하나만 기준이다.

### 화면 폴더

시안의 화면이 이미 10개를 넘어서 `pages/` 대신 처음부터 모듈별 폴더(`features/<모듈>/`)에 둔다. 모듈은 `docs/planning/spec/모듈-지도.md`와 같다(결정 기록 `2026-10-12-frontend-feature-folders.md`).

## backend/ (API + 크롤러)

```
backend/
├─ .python-version          ← Python 버전 (3.14). uv가 없으면 직접 받는다
├─ pyproject.toml           ← uv로 관리. Python 버전과 패키지 버전 고정
├─ uv.lock
├─ alembic.ini              ← Alembic 설정. 한국어를 넣으면 Windows에서 깨져 설명은 migrations/env.py에 있다
├─ konnect/
│  ├─ core/                 ← 공통: 설정, DB 연결, 테이블 모델
│  │  ├─ tables/            ← 테이블 모델. 모듈마다 <모듈>.py에 SQLAlchemy Core Table로 적고 __init__.py의 MetaData 하나에 모은다
│  │  └─ departments.py     ← 학과 목록(account 6-11절). account·programs·collect가 같이 쓴다
│  ├─ api/                  ← FastAPI
│  │  ├─ main.py
│  │  ├─ deps.py            ← 오류 응답 함수, 요청마다 DB 거래(get_conn)
│  │  └─ routers/           ← health.py, me.py, programs.py, notify.py, reviews.py, chat.py, community.py, auth.py, signup.py, alumni_files.py, board.py
│  ├─ account/              ← account 모듈의 서버 규칙. email.py(이메일 정리와 키)부터, 파일 목록은 account 명세 9절. 명세에 없는 session.py는 로그인 상태와 서명한 쿠키, alumni.py는 동문 정보 파일(한 번 쓰는 링크, 7일 지우기), feedback.py는 피드백·문의(v2-1106 3-8절)
│  ├─ community/            ← 리뷰·선배·대화 규칙. groups.py(묶음과 참여한 활동), referral.py(추천인 찾기와 저장), board.py(Board 글과 볼 수 있는 글)부터, 파일 목록은 community 명세 9절. 선배 목록은 재학생도 들어 라우터는 alumni.py가 아니라 community.py
│  ├─ crawler/
│  │  ├─ engines/           ← 정찰에서 나온 엔진 4종
│  │  │  ├─ syworks.py      ← 본교
│  │  │  ├─ boardv2.py      ← board-v2 (RSS)
│  │  │  ├─ kmucms.py       ← cms.kookmin.ac.kr 계열
│  │  │  └─ lincrise.py     ← linc/rise 사업단
│  │  ├─ boards.yaml        ← 수집할 게시판 목록 (코드가 아니라 데이터)
│  │  └─ run.py             ← 작업 스케줄러가 실행하는 진입점
│  ├─ extract/              ← AI 추출: 자격조건, 마감일, 프로그램 묶기, 첨부 글자 추출
│  │  └─ prompts/           ← AI 지시문(facts-v1.md). 파일 이름이 지시문 버전이고, 고치면 새 파일을 만든다
│  ├─ pipeline/             ← 새 데이터 파이프라인(10/25~). 완성되면 crawler/·extract/를 갈아끼운다. 흐름은 __init__.py
│  ├─ notify/               ← 알림 규칙(notify 명세 9절)
│  │  ├─ alerts.py          ← 알림함의 알림과 문구, 마감 표시 함수, 다른 모듈이 부르는 함수(forget_user 등)
│  │  └─ push.py            ← 휴대폰 알림 구독 저장·지우기(remove_endpoint)와 보내기
│  └─ programs/             ← 프로그램 규칙(programs 명세 9절)
│     ├─ judge.py           ← 지원 판정. DB를 읽지 않는 함수
│     └─ query.py           ← 프로그램 읽기·쓰기와 다른 모듈이 부르는 함수(forget_user 등)
├─ migrations/              ← DB 테이블 변경 기록 (Alembic)
│  ├─ env.py                ← 대상 DB 주소(MIGRATION_DATABASE_URL, 없으면 DATABASE_URL)
│  └─ versions/             ← 마이그레이션 파일. <날짜>_<시각>_<짧은 영어>.py
└─ tests/
   └─ fixtures/             ← 파서 테스트용 학교 페이지 샘플(개인정보를 가짜로 바꾼 것). README.md에 출처
```

- API와 크롤러는 Python 프로젝트 하나에 둔다. 둘 다 같은 공지 테이블을 쓰므로 모델을 `core/`에 한 번만 정의한다. 실행할 때만 나뉜다.
  - API: `uvicorn konnect.api.main:app`
  - 크롤러: `python -m konnect.crawler.run`
- 파서는 사이트별이 아니라 엔진별이다. 정찰 결과 게시판의 96%가 엔진 3개로 처리되고, 목록·상세 모양이 다른 linc/rise는 작은 네 번째 엔진으로 읽는다.
- 게시판 목록은 `boards.yaml`로 뺀다. 게시판을 추가하거나 끌 때 코드를 고치지 않고 이 파일만 바꾼다. 허가가 나서 경력개발지원단을 추가할 때도 여기에 한 줄을 넣는다.
- `migrations/`는 테이블 구조 변경 기록이다. 노트북 DB와 서버 DB를 똑같이 맞추는 데 쓴다.
- Windows 서버에서는 한글 깨짐을 막기 위해 환경변수 `PYTHONUTF8=1`을 설정한다.

## ocr/ (포스터 글자 읽기)

```
ocr/
├─ .python-version   ← 3.13. paddlepaddle이 3.14를 지원하지 않아 이 폴더만 예외다(2026-10-16-local-ocr-paddleocr.md)
├─ pyproject.toml    ← paddleocr, paddlepaddle, numpy, pillow, pypdfium2, olefile. backend와 따로 uv로 관리한다
├─ uv.lock
└─ read.py           ← 남은 초를 인자로, 이미지·첨부(PDF·HWP·HWPX) 경로를 표준 입력으로 받아 장마다 글자를 JSON 한 줄로 돌려준다
```

- 크롤러(`run --step process`)가 `ocr/.venv`의 python으로 `read.py`를 부른다. 글자를 가리고 저장하는 일은 크롤러가 한다(작업 목록 collect-process.md P8).
- 설치: 가공을 돌리는 PC에서만 `ocr` 폴더에서 `uv sync`(약 0.7GB, 모델은 처음 읽을 때 받는다). `setup.ps1`과 CI는 설치하지 않고, 없으면 가공이 포스터 읽기를 건너뛴다.

## deploy/ (교수님 서버용)

```
deploy/
├─ iis/
│  └─ web.config            ← /api 요청을 FastAPI로 넘기는 규칙 (URL Rewrite + ARR)
├─ deploy.ps1               ← 코드 받기 → 빌드 → 재시작을 한 번에
├─ install-services.ps1     ← FastAPI를 Windows 서비스로 등록 (최초 1회)
├─ konnect-api.xml          ← WinSW 서비스 설정 (2026-10-12 추가)
├─ crawler-task.xml         ← 작업 스케줄러 등록 설정 (하루 N회)
├─ cleanup-task.xml         ← 서버 기록 지우기 (IIS 14일, PostgreSQL 366일, 매일 SYSTEM으로)
├─ cleanup-api-task.xml     ← uvicorn 기록 지우기 (14일, 매일 서비스 계정으로)
├─ backup-db.ps1            ← 매일 DB 백업 (작업 스케줄러로 실행)
└─ db-roles.sql             ← 서비스 DB 계정 konnect_app과 기본 권한. Supabase와 교수님 서버에서 한 번씩 손으로 돌린다
```

- Windows 전용 파일은 전부 이 폴더에만 둔다. 나중에 Linux로 옮길 때 이 폴더만 바꾸면 된다.
- 크롤러는 IIS 안에서 돌리지 않는다. IIS는 접속이 없으면 앱을 멈추고 주기적으로 재시작하기 때문이다.

## docs/

```
docs/
├─ planning/
│  ├─ PRD.md                ← 기능별 요구사항, 판정 규칙 예시
│  ├─ API_명세.md            ← 요청 목록과 주고받는 값 (백엔드가 생기기 전 합의용)
│  ├─ 서비스기획서.md         ← 서비스 개요, 문제 정의, 핵심 기능, 화면 구성. 근거 자료: problem_definition_evidence.md, kmunews.md
│  ├─ 서비스기획서-AI사본.md   ← 원본 기획서를 시안·시안과-다른-것.md·intent.md에 맞춰 AI가 고친 사본. 기능 명세의 근거
│  ├─ 기획서-시안-대조표.md    ← 기획서와 시안(prototypes/konnect_ui.html)을 한 줄씩 맞춘 표. 기능 명세로 넘길 항목도 표시
│  ├─ 시안과-다른-것.md       ← 처음 시안(10/16에 끝남, 고치지 않음)과 다르게 정한 것. 지금은 시안 v2로 보일 수 없는 것(서버 동작, 적용 날짜)을 적는다
│  ├─ 약관-처리방침.md        ← 서비스 이용약관·개인정보 처리방침·[선택] 동의 본문. 시안 속 팀 초안을 법률 검토로 고친 판
│  ├─ 약관-처리방침-검토.md    ← 약관·처리방침 마지막 검토 기록. 작성지침 기준표와 판정, 법령 대조, 지적과 처리, 법률가에게 물을 것
│  ├─ spec/                 ← 기능 명세. 모듈 지도, 모듈별 명세(<모듈>.md), 원문 목록, 빠짐 검사(check.js)·틀림 검사(verify.js)와 검증 지시문
│  └─ tasks/                ← 모듈별 작업 목록(<모듈>.md, 큰 모듈은 <모듈>-<단계>.md). 명세를 PR 하나 크기의 작업으로 자른 것과 진행 표시. 화면 작업 목록은 모듈을 가리지 않고 front.md 한 파일에, 서버 API·테이블 작업 목록은 server.md 한 파일에 둔다
├─ prototypes/              ← 화면 시안. 화면 기준은 konnect_ui_v2.html이고 konnect_ui.html은 10/16 판 기록이다. 둘 다 한 파일로 동작한다(브라우저로 바로 열거나 `node docs/prototypes/serve.js`). build_data.js는 시안에 넣을 공지 데이터를 다시 뽑는 도구. konnect_ui_v2.html은 konnect_ui.html을 복제해 지금 프론트(frontend/src)의 화면·동작에 맞춘 시안이다. konnect_ui.html처럼 한 파일로 동작하고, 팀이 손으로 고쳐 개발자에게 넘기는 용도다(`node docs/prototypes/serve.js` 뒤 `/konnect_ui_v2.html`). 기준이 된 코드 시점과 이 파일에만 있는 것은 파일 맨 위 주석에 있다
├─ assets/                  ← 로고 원본 (심볼, 가로형, 앱 아이콘, 스플래시)
├─ intent.md                ← 확정한 의도 정리
├─ data-pipeline.md         ← 데이터 파이프라인(수집 → 가공 → 적재 → 채점) 한눈에 보기. 평가·인수인계용 요약
├─ recon/                   ← 정찰 결과 (REPORT.md, notice-map.md, boards.csv, 3차 data-check.md 등)
├─ decisions/               ← 결정과 그 이유 기록 (예: Linux 대신 Windows). _template.md 양식, 파일 이름은 날짜-영어제목.md
└─ repo-structure.md        ← 이 문서
```

- 정찰 결과를 저장소에 넣어두면 팀원과 AI가 같은 근거를 본다. 원본 페이지 캐시는 정찰 세션에서 이미 지워서 개인정보는 들어 있지 않다.
- `API_명세.md`는 백엔드가 생긴 뒤에는 FastAPI의 `/docs` 화면으로 대체한다.

## 저장소 밖에 둘 것

- 크롤러가 받은 원본 HTML·RSS(데이터레이크)와 첨부파일: 서버의 별도 폴더(예: `D:\konnect-data\`)에 두고, 경로는 `.env`에서 지정한다.
- `.env`(실제 비밀번호, API 키): 커밋하지 않는다. `.env.example`에는 항목 이름과 가짜 값만 둔다(AGENTS.md).
- DB 백업 파일: 서버 밖 다른 장소에 암호화해서 보관한다.

## 일부러 뺀 것

| 항목 | 이유 |
|---|---|
| Docker로 앱 실행 | Windows Server에서 설정이 까다롭고, 서버가 한 대라 얻는 게 적다. 개발용 DB만 Docker로 띄운다 |
| Kubernetes | 서버 여러 대를 관리하는 도구라 이 환경에는 과하다 |
| Cloudflare | `kookmin.ac.kr` 도메인은 학교가 관리해서 붙일 수 없다 |
| nginx | IIS와 같은 역할이다. 443 포트를 IIS가 쓰고 있고, Windows용 nginx는 운영용으로 권장되지 않는다 |
| Next.js | 서버에서 Node.js를 따로 돌려야 한다. Vite로 만든 정적 파일이면 IIS가 그대로 내보낸다 |
| API와 크롤러 저장소 분리 | 2명이 저장소 여러 개를 관리하면 부담만 커진다 |

## 다음 단계

1. 이 구조대로 빈 뼈대를 만든다: React 화면 1개, FastAPI `/api/health`, DB 값 하나 읽기.
2. 빈 뼈대를 교수님 서버에 배포하고, 휴대폰 LTE로 접속되는지 확인한다.
3. 그 뒤로 기능을 만들 때마다 서버에 올린다.
