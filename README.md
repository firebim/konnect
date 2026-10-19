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
| 백엔드 테스트 | 개발용 DB를 켜고 `backend` 폴더에서 `uv run --env-file ../.env pytest`. PR을 올리면 GitHub도 같은 테스트를 돌린다 |
| API 실행 | 개발용 DB를 켜고 `backend` 폴더에서 `uv run --env-file ../.env uvicorn konnect.api.main:app --reload --host 127.0.0.1`. `http://127.0.0.1:8000/docs`에서 눌러 본다 |

개발용 DB는 PC마다 따로 돈다(`127.0.0.1:5432`). 다른 PC의 DB 데이터는 보이지 않는다.

## 버전

| 도구 | 버전 | 고정한 파일 |
|---|---|---|
| Python | 3.14 | `backend/.python-version`, `backend/pyproject.toml` |
| Node.js | 26 | `frontend/.nvmrc` |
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
