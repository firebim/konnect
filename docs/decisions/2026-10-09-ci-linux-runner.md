# CI는 운영 서버(Windows)와 달리 GitHub Actions의 Linux 러너에서 돌린다

- 날짜: 2026-10-09
- 상태: 확정
- 정한 사람: firebim(개발 담당)

## 배경

팀원 4명 중 2명은 AI로 작업한다. `uv.lock`을 빠뜨리거나 비밀값을 커밋하는 실수를 사람이 매번 잡기 어렵다. 그래서 PR마다 GitHub가 자동으로 검사(CI)를 돌리기로 했다.

운영 서버는 Windows다(`2026-10-09-windows-native-server.md`). CI를 같은 Windows에서 돌릴지 정해야 했다.

## 결정

CI(`.github/workflows/ci.yml`)는 GitHub가 제공하는 Linux 러너(`ubuntu-latest`)에서 돌린다. 테스트용 DB는 서비스 컨테이너로 PostgreSQL 17을 띄운다.

## 이유

- GitHub 러너에서 서비스 컨테이너(검사하는 동안 옆에 DB를 띄우는 기능)는 Linux에서만 쓸 수 있다.
- Windows 러너에서는 PostgreSQL을 매번 직접 설치해야 한다. 느리고 설정이 늘어난다.
- Windows 러너는 Linux보다 분당 비용이 높고 시작이 느리다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| Windows 러너 | 서비스 컨테이너를 못 쓴다. DB 설치 단계가 늘고 느리다 |
| 교수님 서버에 직접 러너 설치(self-hosted) | 아직 검토되지 않은 PR 코드가 운영 서버에서 실행된다. 서버 부담도 늘어난다 |
| CI 없이 각자 PC에서만 확인 | lock 파일 누락, 비밀값 커밋을 사람이 놓친다 |

## 영향

- CI는 Windows에서만 생기는 문제(경로 구분자, 한글 인코딩, 줄바꿈)를 잡지 못한다. 백엔드를 바꾸면 내 PC(Windows)에서도 `backend` 폴더의 `uv run --env-file ../.env pytest`를 한 번 돌린다.
- CI의 PostgreSQL은 `docker-compose.yml`, 운영 서버와 같은 메이저 버전(17)으로 유지한다. 한쪽만 올리지 않는다.
- `deploy/`의 Windows 전용 스크립트는 CI가 검사하지 않는다. 서버에서 직접 확인한다.
