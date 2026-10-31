# 운영 서버는 Windows Server + IIS에서 네이티브로 운영한다

- 날짜: 2026-10-09
- 상태: 대체됨 → 2026-10-31-homecoming-on-vercel-then-kislab.md
- 정한 사람: firebim(개발 담당), 교수님(IIS 사용 지시)

## 배경

운영 서버는 교수님 컴퓨터 한 대다(Windows Server 2022 Standard, IIS 10, Xeon E-2314 4코어, RAM 16GB, GPU 없음). 학교가 `kitri.kookmin.ac.kr` 주소, 방화벽, 인증서를 이미 이 컴퓨터에 제공하고 있다. 교수님이 IIS로 운영하라고 했다. 개발자는 2명이고 2026-11-06 시연까지 약 4주다.

## 결정

Linux 가상머신이나 컨테이너를 쓰지 않고 Windows 위에서 직접 운영한다.

- 프론트: Vite로 빌드한 정적 파일을 IIS가 그대로 내보낸다.
- 백엔드: FastAPI를 Windows 서비스로 등록한다. IIS가 `/api` 요청을 넘긴다.
- 크롤러: Windows 작업 스케줄러로 정기 실행한다.
- DB: PostgreSQL 17을 서버에 직접 설치한다.

## 이유

- 교수님 지시이고, 주소·방화벽·인증서가 이미 IIS에 붙어 있다.
- 서버가 한 대라 가상머신이나 컨테이너로 얻는 이점이 적다.
- 서버와 IIS를 처음 다루는 개발자 2명이 짧은 기간에 운영해야 해서 층을 최소화한다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| Hyper-V로 Linux 가상머신 | 가능하지만 관리할 층이 하나 늘어난다. 11/6까지는 네이티브로 간다 |
| Docker로 앱 운영 | `2026-10-09-docker-dev-db-only.md` 참고 |
| Kubernetes | 서버 여러 대를 관리하는 도구라 서버 한 대에는 과하다 |

## 영향

- Windows 전용 배포 파일은 `deploy/`에만 둔다. 나중에 Linux로 옮길 때 이 폴더만 바꾼다.
- 크롤러를 IIS 안에서 돌리지 않는다. IIS는 접속이 없으면 앱을 멈추고 주기적으로 재시작한다.
- 서버의 Python은 한글 깨짐을 막기 위해 환경변수 `PYTHONUTF8=1`로 실행한다.
- IIS에 URL Rewrite와 ARR 확장이 필요하다. 관리자 권한이라 교수님께 설치를 부탁한다.
- Windows Update 자동 재부팅을 11/6 전후로 미룬다.
