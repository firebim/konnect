# 프론트의 React hooks 규칙은 oxlint로 두 가지만 검사한다

- 날짜: 2026-10-18
- 상태: 확정
- 정한 사람: firebim(개발 담당). 아래 비교 결과를 보고 oxlint를 골랐다

## 배경

F1(PR #90) 리뷰에서 React hooks 규칙을 자동으로 검사하자고 정했다(`docs/planning/tasks/front.md` F45). 곧 hook을 쓰는 부품(F3 창의 `popstate` 듣기, F4 토스트 타이머, shell의 30초 점 묻기)이 생긴다. hook을 조건문 안에서 부르거나 effect가 쓰는 값을 의존성 목록에서 빠뜨리는 실수는 빌드(자료형 검사)와 시험이 잘 잡지 못한다.

후보는 ESLint(`eslint-plugin-react-hooks`)와 Vite 공식 템플릿이 넣는 oxlint였다. 둘 다 `frontend`에 넣고, 두 규칙을 일부러 어긴 임시 `.tsx`(조건문 안의 `useState`, 의존성 목록에서 뺀 `id`)에 실제로 돌려 봤다(10/18, 이 PC, Windows).

| | oxlint 1.88.0 | ESLint 10.13.0 |
|---|---|---|
| 직접 넣는 패키지 | 1개(`oxlint`) | 3개(`eslint`, `eslint-plugin-react-hooks` 7.1.1, `@typescript-eslint/parser` 8.71.2). 파서 없이는 `.tsx`에서 `Parsing error: Unexpected token <` |
| lock 파일에 더해지는 항목 | 20개. `oxlint`와 운영체제별 실행 파일 19개이고, PC마다 그중 하나만 받는다 | 120개. hooks 플러그인 7판이 `@babel/core` 묶음, `zod`, `hermes-parser`를 끌고 온다 |
| `node_modules` 크기 | 111MB → 126MB(+15MB) | 111MB → 154MB(+43MB) |
| 설정 파일 | `.oxlintrc.json` 8줄 | `eslint.config.js` 14줄(TS 파서, 플러그인, 규칙 둘) |
| 실행 시간(`src` 파일 4개) | 약 1.0초(`npx`) | 약 2.7초(`npx`), 직접 실행하면 약 2.1초 |
| `rules-of-hooks` | `5:5: error react-hooks(rules-of-hooks): React Hook "useState" is called conditionally.` | `5:5 error React Hook "useState" is called conditionally.` |
| `exhaustive-deps` | `9:13: error react-hooks(exhaustive-deps): React Hook useEffect has a missing dependency: 'id'` | `10:6 error React Hook useEffect has a missing dependency: 'id'.` |
| 실패 종료 코드 | 1 | 1 |

둘 다 두 규칙을 모두 잡았다. 임시 파일 말고 지금 코드(`App.tsx`, `App.test.tsx`, `main.tsx`)에서는 둘 다 아무것도 잡지 않았다.

## 결정

- `frontend`에 `oxlint`만 `npm install -D`로 넣고, `.oxlintrc.json`에서 `react/rules-of-hooks`와 `react/exhaustive-deps` 두 규칙만 오류로 켠다.
- `npm run lint`로 돌리고, CI `frontend` 일에서 `npm run build` 앞에 돈다.

## 이유

- 두 규칙을 똑같이 잡으면서 패키지는 하나, 크기는 3분의 1쯤이고 두 배쯤 빠르다.
- TypeScript·TSX를 따로 설정 없이 읽어서 파서를 넣을 일이 없고, 설정 파일이 짧다.
- 두 규칙만 켜는 이유: 다른 규칙을 켜면 지금 없던 검사가 생겨, 이 일과 관계없는 코드 고치기가 따라온다. oxlint는 아무 설정이 없으면 correctness 묶음과 unicorn·typescript·oxc 플러그인을 켜므로, `plugins`를 `["react"]`로 적고 `categories.correctness`를 끈다(`npx oxlint --print-config`로 켜진 규칙이 둘뿐인 것을 봤다).

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| ESLint + `eslint-plugin-react-hooks` + `@typescript-eslint/parser` | 두 규칙을 똑같이 잡지만 패키지 3개(전부 120개), +43MB, 파서 설정이 더 필요하고 더 느리다. React 팀이 직접 만든 원본이라는 장점은 있다 |
| 검사 도구 없이 리뷰로만 | hook을 쓰는 부품이 여러 작업 폴더에서 나란히 생겨, 사람 눈으로는 놓친다 |

## 영향

- oxlint의 두 규칙은 `eslint-plugin-react-hooks`를 옮겨 만든 것이라, 드문 경우에 판정이 다르거나 원본의 바뀐 점을 늦게 따라올 수 있다. 원본과 다르게 잡아서 막히면 이 기록을 다시 본다.
- React Compiler 규칙처럼 `eslint-plugin-react-hooks` 7판에만 있는 규칙이 필요해지면, 새 결정 기록을 쓰고 ESLint로 옮긴다.
- 규칙을 더 켤 때도 새 결정 기록을 쓴다. `.oxlintrc.json`에 규칙만 슬쩍 더하지 않는다.
- CI의 `frontend` 일은 이미 있으므로 GitHub 설정은 바꾸지 않는다.
