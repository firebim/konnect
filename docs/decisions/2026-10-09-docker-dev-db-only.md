# Docker는 개발용 PostgreSQL에만 쓴다

- 날짜: 2026-10-09
- 상태: 대체됨 → 2026-10-09-airflow-local-practice.md
- 정한 사람: firebim(개발 담당)

## 배경

팀원마다 PC에 같은 DB가 있어야 개발할 수 있다. PostgreSQL을 각자 직접 설치하면 버전과 설정이 어긋난다. 한편 운영 서버는 Windows 네이티브로 운영한다(`2026-10-09-windows-native-server.md`).

## 결정

- 개발: `docker-compose.yml`로 PostgreSQL 17만 띄운다. 포트는 `127.0.0.1:5432`라 각자 PC 안에서만 접속된다.
- 운영: Docker를 쓰지 않는다. PostgreSQL 17을 서버에 직접 설치한다.
- 앱(프론트, 백엔드, 크롤러)은 개발과 운영 모두 Docker 없이 실행한다.

## 이유

- 개발 DB는 Docker로 띄우면 모두 같은 버전과 설정을 명령 하나로 얻는다.
- Windows Server에서 Docker는 설정이 까다롭고, 서버가 한 대라 얻는 게 적다.
- 개발과 운영의 DB 종류와 메이저 버전을 같게 맞추면 "내 PC에선 되는데"가 줄어든다(12-Factor의 dev/prod parity).

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| 앱 전체를 Docker로 개발·운영 | Windows Server 설정 부담, 서버 한 대라 이점 적음 |
| 운영 DB도 Docker | 서버에 Docker 자체를 들이지 않기 위해 |
| 팀원마다 PostgreSQL 직접 설치 | 버전과 설정이 사람마다 달라진다 |

## 영향

- 개발 DB와 운영 DB는 같은 PostgreSQL 메이저 버전(17)을 유지한다. 한쪽만 올리지 않는다.
- 개발 DB 데이터는 각자 PC에만 있다. 팀원 간 데이터 공유는 마이그레이션(`backend/migrations/`)과 가짜 데이터로 한다.
- `docker-compose.yml`의 비밀번호 `konnect-dev`는 개발 전용이다. 운영 DB에는 다른 비밀번호를 쓰고 `.env`에만 둔다.
