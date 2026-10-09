# Airflow는 개발 PC에서 실습용으로만 쓰고, 운영 크롤러는 작업 스케줄러로 돌린다

- 날짜: 2026-10-09
- 상태: 확정
- 정한 사람: firebim(개발 담당)

## 배경

공지 수집·가공(ETL)을 설계하면서 Airflow를 써 보고 싶다는 의견이 나왔다. 공지 원본 형식(HTML, RSS, 포스터 이미지, PDF·HWP 첨부)이 제각각이라 복잡하다는 걱정도 함께 있었다.

- Airflow는 Linux·macOS에서만 공식 지원된다. Windows에서는 WSL2로 개발할 때만 쓸 수 있고, Windows 운영 배포는 지원하지 않는다(Airflow 3.3 문서).
- 운영 서버는 Windows Server 네이티브로 운영하고(`2026-10-09-windows-native-server.md`), 운영에는 Docker를 들이지 않기로 했다(`2026-10-09-docker-dev-db-only.md`).
- 수집 작업은 하나(수집 → 가공 → 적재)이고, 하루 4회 돈다. 3차 확인 결과 학교 전체의 새 공지는 하루 약 17건이다(`docs/recon/data-check.md`).

## 결정

- 운영(교수님 서버): Windows 작업 스케줄러가 `python -m konnect.crawler.run`을 실행한다. Airflow는 쓰지 않는다.
- 실습(개발 PC, 선택): 각자 노트북에서 Docker로 Airflow를 띄워, 수집·가공·적재 함수를 감싼 DAG를 돌려 볼 수 있다. Airflow가 없어도 개발할 수 있어야 하며, `setup.ps1`에 넣지 않는다.
- Docker 사용 범위는 개발용 PostgreSQL과 이 Airflow 실습 두 가지다. 운영에는 Docker를 쓰지 않는다. 나머지는 `2026-10-09-docker-dev-db-only.md`의 내용 그대로다(개발 DB `127.0.0.1:5432`, 개발과 운영 모두 PostgreSQL 17, 비밀번호 `konnect-dev`는 개발 전용).

## 이유

- 형식이 여러 가지인 문제는 형식별 변환 코드로 푼다. Airflow는 언제, 어떤 순서로 돌릴지만 정하므로 이 문제를 줄여 주지 않는다.
- 운영 서버에 Airflow를 두려면 Linux(WSL2나 Hyper-V 가상머신)를 들여야 한다. 관리할 층이 늘고, 11/6 홈커밍 무중단에 위험이 된다.
- 작업 하나를 하루 4회 돌리는 데는 작업 스케줄러로 충분하다. 다시 시도, 실행 기록, 실패 알림은 코드와 `crawl_runs` 테이블로 처리한다.
- 노트북 실습은 운영과 분리되어 있어 위험 없이 Airflow를 익힐 수 있다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| 운영 서버에 WSL2로 Airflow | Airflow 문서상 WSL2는 개발용이다. 로그인하지 않으면 자동으로 켜지지 않고, 재부팅마다 IP가 바뀐다 |
| 운영 서버에 Hyper-V Linux 가상머신을 두고 백엔드 전체 이전 | 처음 설정할 것(Hyper-V, 가상머신, IIS 연결, 자동 시작)과 관리할 운영체제가 늘어난다. 교수님 허락도 필요하다 |
| 클라우드 Airflow(MWAA, Cloud Composer) | 비용이 들고, 학교 밖 IP에서 학교 사이트를 긁게 되며, 교수님 서버 DB를 외부에 열어야 한다 |

## 영향

- 크롤러 코드는 수집, 가공, 적재를 따로 부를 수 있는 함수로 나눈다. Airflow DAG는 이 함수를 순서대로 부르는 얇은 껍데기여야 하고, 운영 코드가 Airflow에 의존하면 안 된다.
- Airflow 실습 파일을 저장소에 넣을 때는 위치를 정하고 `docs/repo-structure.md`를 같은 PR에서 고친다.
- 다시 검토할 때: 11/6 이후 서버를 Linux로 옮길 때, 또는 파이프라인이 여러 개로 늘어 순서가 얽힐 때.
- `2026-10-09-docker-dev-db-only.md`는 이 기록으로 대체됐다.
