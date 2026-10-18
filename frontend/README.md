# frontend

React + TypeScript 화면. Vite로 빌드한다. 라이브러리는 저장소 최상위의 `setup.ps1`이 설치한다(`npm ci`).

## 자주 쓰는 명령

`frontend` 폴더에서 실행한다.

| 할 일 | 명령 |
|---|---|
| 개발 서버 | `npm run dev` → http://127.0.0.1:5173 |
| 빌드 | `npm run build`. 자료형을 검사한 뒤 `dist/`에 만든다 |
| 시험 파일 하나 | `npx vitest run <시험 파일>`. 고친 파일의 시험만 돌린다 |
| 시험 전체 | `npm test`. PR을 올리면 GitHub도 빌드와 시험 전체를 돌린다 |
| hooks 규칙 검사 | `npm run lint`. hook을 조건·반복 안에서 부르거나 effect의 의존성 목록에 쓰는 값을 빠뜨리면 실패한다(oxlint). PR을 올리면 GitHub도 빌드 전에 돌린다 |
| 라이브러리 추가 | `npm install <이름>`(시험 도구는 `-D`). `package.json`과 `package-lock.json`을 함께 커밋한다 |

글꼴: Noto Sans KR 가변 글꼴(SIL Open Font License 1.1, `@fontsource-variable/noto-sans-kr`).

## 서버 연결

- 개발 서버는 `api/`로 가는 요청을 `http://127.0.0.1:8000`의 FastAPI(`/api/...`)로 넘긴다. FastAPI를 먼저 켠다.
- 서버 없이 가짜 응답(`src/mocks/`)으로 보려면 `frontend/.env.local`에 `VITE_USE_MOCKS=true`를 둔다(`.env.example` 참고). `.env.local`은 커밋하지 않는다.
- 가짜 응답은 개발 서버(`npm run dev`)에서만 켜진다. 빌드한 화면(`npm run build`)은 `VITE_USE_MOCKS=true`여도 서버를 부르고 가짜 응답 파일을 담지 않는다. 시험은 `.env.local`과 관계없이 꺼진 채 돌고, 가짜 응답 시험만 켠다.
- 가짜 응답의 상황은 주소 뒤 `?mock=`로 고른다(쉼표로 여럿, 예: `?mock=alumni,onboarding`). 고른 상황과 바꾼 값은 그 탭이 열려 있는 동안 남고, 같은 `?mock=`으로 새로 고쳐도 이어 간다. `?mock=`(빈 값)으로 처음 상태로 돌린다. 상황 이름은 `docs/planning/tasks/front.md` F2.

## 주소 앞부분

화면 주소의 앞부분은 빌드할 때 환경변수 `VITE_BASE`로 고른다. 비우면 `/`(Vercel)이고, 교수님 서버는 `/konnect/`로 빌드한다. 라우터의 `basename`과 개발 서버의 `api/` 넘기기도 이 값을 따른다. `.env` 파일에 적은 `VITE_BASE`는 읽지 않는다. 값은 `/`로 시작하고 `/`로 끝나야 하며, 아니면 빌드·개발 서버·시험이 멈춘다.

```powershell
$env:VITE_BASE = '/konnect/'; npm run build; Remove-Item Env:VITE_BASE
```

Git Bash에서는 `/konnect/`가 Windows 경로로 바뀌지 않게 `MSYS_NO_PATHCONV=1 VITE_BASE=/konnect/ npm run build`로 한다.
