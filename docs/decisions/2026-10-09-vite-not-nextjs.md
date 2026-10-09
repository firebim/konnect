# 프론트는 Next.js 대신 React + TypeScript + Vite로 만든다

- 날짜: 2026-10-09
- 상태: 확정
- 정한 사람: firebim(개발 담당)

## 배경

프론트를 무엇으로 만들지 정해야 했다. 운영 서버는 IIS다(`2026-10-09-windows-native-server.md`). 팀원이 화면 구조안(`docs/repo-structure.md`의 frontend)을 이미 냈다.

## 결정

React + TypeScript로 만들고 Vite로 빌드한다. 빌드 결과는 정적 파일이고 IIS가 그대로 내보낸다.

## 이유

- 정적 파일이면 서버에 Node.js를 따로 띄울 필요가 없다. IIS만으로 서빙된다.
- 운영할 프로그램이 하나 줄어든다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| Next.js | 서버에서 Node.js 서버를 따로 돌려야 한다 |
| 화면을 Vanilla JS로 따로 만들기 | 화면이 여러 개라 React로 통일하는 게 낫다 |

## 영향

- 서버 쪽 렌더링(SSR)이 필요한 기능은 만들지 않는다. 데이터는 브라우저에서 FastAPI `/api`로 받아온다.
- 하위 경로(예: `kitri.kookmin.ac.kr/konnect`)로 배포하면 세 곳을 같은 경로로 맞춘다: `vite.config.ts`의 `base`, 라우터 `basename`, `public/web.config`의 rewrite 경로.
- IIS가 모르는 주소를 `index.html`로 넘기도록 `web.config`를 둔다. 없으면 새로고침할 때 404가 난다.
