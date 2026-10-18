# 프론트 시험은 Vitest와 Testing Library로 한다

- 날짜: 2026-10-18
- 상태: 확정
- 정한 사람: firebim(개발 담당)

## 배경

`frontend/`에는 아직 Vite 프로젝트도 시험 도구도 없다(base 명세 2단계 5절). AGENTS.md '테스트 먼저'는 시험이 있는 코드에 실패하는 시험을 먼저 쓰라고 하는데, 지금은 `backend`만 해당한다. shell 명세 1절은 처음 넣는 사람이 `vitest`를 넣으라고 제안만 했다.

프론트에는 계산이 많다. 홈 목록의 탭·카테고리·검색·정렬·건수, 맞춤 추천, 달력 막대 줄 나누기, 날짜·D-day, 로그인 아이디 검사가 화면에서 계산된다(programs 명세 4-5절, 6-2절). 화면 동작도 규칙이 많다. 담기 실패 때 되돌리기, 6자리를 넣으면 바로 인증, 창을 닫을 때 바뀐 칸만 저장하기가 그 예다. 10/26 실제 가입 전까지 화면 작업 40여 개(`docs/planning/tasks/front.md`)를 여러 작업 폴더에서 나란히 하므로, 서로의 변경이 앞서 만든 동작을 깨는지 자동으로 알아야 한다.

## 결정

- 프론트 시험은 Vitest로 한다. 화면은 Testing Library(`@testing-library/react`, `@testing-library/user-event`)와 `jsdom`으로 그려서 누른다. 이 넷과 `@testing-library/react`가 함께 요구하는 `@testing-library/dom`만 `npm install -D`로 넣는다.
- 프론트 코드도 AGENTS.md '테스트 먼저'를 따른다. CI는 PR마다 `npm ci`, `npm run build`, `npm test`를 돌린다.

## 이유

- 화면 동작(되돌리기, 바로 인증, 닫을 때 저장)도 시험으로 지킬 수 있다.
- Vitest는 Vite 설정을 그대로 읽어 `import.meta.env`, `.tsx`, 경로를 따로 맞출 일이 없다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| Node 기본 `node --test`로 계산 함수만 시험 | 라이브러리가 없어 가볍고, Node 26은 `.ts`를 바로 돌린다(10/18 확인). 그러나 `.tsx` 화면은 돌리지 못해 화면 동작을 지킬 수 없다 |
| 시험 없이 빌드(타입 검사)와 브라우저 확인만 | 추천·정렬·달력 계산이 틀려도 화면에서 눈으로 찾아야 한다. 여러 작업 폴더에서 나란히 고칠 때 깨진 것을 놓친다 |

## 영향

- `docs/planning/tasks/front.md` F1에서 넣는다. 같은 PR에서 `.github/workflows/ci.yml`에 `frontend` 일을 더하고, AGENTS.md '테스트 먼저' 줄에 프론트 명령(`frontend` 폴더에서 `npx vitest run <시험 파일>`)을 더하고, `docs/repo-structure.md`의 frontend 구조를 고친다.
- 시험은 서버를 부르지 않고 `fetch`를 가짜로 바꾼다. 로컬에서는 고친 파일의 시험만 돌리고 전체는 CI가 돈다.
- CI의 `frontend` 일을 필수 검사로 등록하는 것은 GitHub 설정이라 개발자가 한다.
- shell 명세 1절의 '프론트에는 아직 시험 도구가 없다(base 5절)'와 처음 넣는 사람이 `vitest`를 넣으라는 제안은 base·shell 명세를 다시 쓸 때 이 기록에 맞춘다.
- 시험 도구를 더 넣을 때(예: 브라우저를 띄우는 시험)는 새 결정 기록을 쓴다.
