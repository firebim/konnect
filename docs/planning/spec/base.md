# base 명세

앱의 바닥(실행 기반, 개발 환경, CI, 서버 배포, 공통 화면 부품, 주소 모양)을 정한다. 맡는 일과 경계는 `모듈-지도.md`를 따른다.

- **상태**: 1단계만 썼다(2026-10-12). 1단계는 collect를 쓰고 만드는 데 필요한 실행 약속만 담는다. 나머지(서버 배포·백업, API 자료형, 주소 모양, 공통 화면 부품과 표시 규칙)는 collect 다음에 이 파일 아래에 이어 쓴다. 그래서 `check.js base`는 그때까지 빠짐을 낸다.
- **읽는 법**: 줄 끝 괄호는 `원문-목록.md`의 번호다. `(제안)`은 원문에 없어 이 명세가 정한 것이다. 다른 모듈의 번호도 함께 인용한다.

## 1단계: collect가 쓰는 실행 약속

### 백엔드 프로젝트

- 백엔드는 `backend/`의 Python 프로젝트 하나이고 uv로 관리한다. Python 3.14와 패키지 버전은 `pyproject.toml`·`uv.lock`으로 고정한다. 구조는 `konnect/core`(설정, DB 연결, 테이블 모델), `api`(FastAPI), `migrations`(Alembic), `tests`다(STR-015). 지금 저장소에 이 뼈대가 있다.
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
