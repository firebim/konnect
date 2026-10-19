# Vercel에서 화면을 빌드할 때만 Node 24를 쓴다

- 날짜: 2026-10-19
- 상태: 확정
- 정한 사람: firebim(개발 담당)

## 배경

저장소는 Node 26으로 고정이다(AGENTS.md '버전', `frontend/.nvmrc`). 10/26부터 이사를 마칠 때까지 화면을 Vercel이 빌드해 낸다(`2026-10-15-pilot-on-vercel-supabase.md`). 그런데 Vercel 공식 문서는 빌드와 함수에 쓸 수 있는 Node를 24.x(기본값)와 22.x로만 적었고, Node 26은 Vercel Sandbox에만 있다(2026-10-19 확인). Vercel은 `.nvmrc`를 읽지 않는다.

## 결정

Vercel에서 화면을 빌드할 때는 Vercel 기본값 Node 24를 쓴다. 저장소의 Node 26 고정(`.nvmrc`, 개발 PC, CI, 교수님 서버의 `deploy.ps1`)은 바꾸지 않는다.

## 이유

- Node는 빌드할 때만 쓴다. 결과물은 정적 파일이고 브라우저에서 돈다.
- `package-lock.json`의 패키지가 모두 Node 24를 지원한다(vite `^20.19.0 || >=22.12.0`, vitest `^22.12.0 || ^24.0.0 || >=26.0.0`, jsdom `^22.22.2 || ^24.15.0 || >=26.0.0`).
- 빌드가 깨지면 배포할 때 빌드 실패로 바로 드러나고, Vercel은 앞 배포를 그대로 낸다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| GitHub Actions에서 Node 26으로 빌드해 `vercel deploy --prebuilt`로 올리기 | GitHub 비밀값에 Vercel 토큰을 넣고 `ci.yml`을 바꿔야 해서 일이 커진다. 이사까지 2주만 쓴다 |
| Vercel이 26을 지원할 때까지 멈추기 | 10/21 Vercel 빈 뼈대와 10/26 실제 가입이 밀린다 |

## 영향

- `frontend/package.json`에 `engines.node`를 26으로 적지 않는다. 적으면 Vercel 빌드가 깨진다.
- 화면에 Node 26에서만 되는 빌드 도구나 설정을 넣으면 Vercel 빌드가 깨진다. 넣기 전에 이 기록을 본다.
- 이사 뒤 교수님 서버의 빌드는 Node 26이다. Vercel이 26을 지원하게 되면 이 기록을 대체한다.
