# 서버의 FastAPI는 WinSW로 Windows 서비스에 등록한다

- 날짜: 2026-10-12
- 상태: 대체됨 → 2026-10-31-homecoming-on-vercel-then-kislab.md
- 정한 사람: firebim(개발 담당)

## 배경

운영 서버에서 FastAPI는 Windows 서비스로 등록하고 IIS가 `/api` 요청을 넘긴다(`2026-10-09-windows-native-server.md`). 그런데 Python 프로그램은 그대로는 Windows 서비스가 되지 못해서 감싸는 도구가 필요하다.

## 결정

WinSW로 FastAPI(uvicorn)를 Windows 서비스로 등록한다. WinSW 설정 XML 파일은 `deploy/`에 둔다.

## 이유

- 설정이 파일 하나라 저장소에서 보고 고칠 수 있고, PR로 바뀐 곳을 확인할 수 있다.
- 서비스가 멈추면 다시 켜도록 설정할 수 있다.
- 실행 파일 하나라서 서버에 따로 설치할 것이 적다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| NSSM | 명령 한 줄로 등록되지만 설정이 서버 레지스트리에만 남아 저장소에서 볼 수 없고, 2017년 뒤로 새 판이 없다 |
| 작업 스케줄러로 부팅 때 실행 | 설치할 것은 없지만 서비스가 아니다. 원래 결정(Windows 서비스)과 다르다 |

## 영향

- `deploy/install-services.ps1`은 WinSW로 서비스를 등록한다(최초 1회, 관리자 권한).
- `deploy/`를 바꾸는 일이라 개발자 확인이 필요하고, CI가 검사하지 않으므로 서버에서 직접 돌려 본다(AGENTS.md, `2026-10-09-ci-linux-runner.md`).
- 기능 명세: `docs/planning/spec/base.md` 2단계 2절, 8절 질문 2.
