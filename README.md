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
   - `.env`가 없으면 `.env.example`을 복사해서 만든다.
   - 개발용 PostgreSQL을 띄운다 (`docker compose up -d`).

   마지막에 "직접 해야 할 일"이 나오면 그대로 하고 다시 실행한다. 여러 번 실행해도 된다.

## 자주 쓰는 명령

| 할 일 | 명령 |
|---|---|
| 개발용 DB 켜기 / 끄기 | `docker compose up -d` / `docker compose down` |
| 백엔드 라이브러리 추가 | `backend` 폴더에서 `uv add <이름>`. `pyproject.toml`과 `uv.lock`을 함께 커밋한다 |
| 팀원이 바꾼 라이브러리 받기 | `git pull` 후 `setup.ps1`을 다시 실행한다 |
| 백엔드 테스트 | 개발용 DB를 켜고 `backend` 폴더에서 `uv run --env-file ../.env pytest`. PR을 올리면 GitHub도 같은 테스트를 돌린다 |

개발용 DB는 각자 PC에서만 돈다(`127.0.0.1:5432`). 다른 사람의 DB 데이터는 보이지 않는다.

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

### AI로 작업할 때

Claude Code를 저장소 폴더에서 열고 아래처럼 말한다. git 명령은 AI가 대신 실행한다.

| 말 | AI가 하는 일 |
|---|---|
| "작업 시작" | 하던 작업이 있으면 이어서 할지 묻고, 새 작업이면 최신 `main`을 받아 새 브랜치를 만든다 |
| "저장해줘" | 커밋하고 push한다 |
| "다 됐어, 올려줘" | PR을 만들고, 확인 후 머지한다 |
| "결정 기록 남겨줘" | 방금 정한 것과 그 이유를 `docs/decisions/`에 남긴다 |

AI가 "개발자 확인이 필요해요"라고 하면 멈추고 개발자에게 알린다. AI가 `/clear`를 권하면 입력하고 "작업 시작"부터 다시 말한다. AI가 "결정 기록으로 남길까요?"라고 물으면 대부분 "응"이면 된다. AI가 따르는 규칙 전체는 [AGENTS.md](AGENTS.md)에 있다.

## 문서

- [docs/repo-structure.md](docs/repo-structure.md): 폴더 구조와 이유
- [docs/decisions/](docs/decisions/): 팀이 내린 결정과 이유
- [docs/recon/](docs/recon/): 공지 사이트 정찰 결과
