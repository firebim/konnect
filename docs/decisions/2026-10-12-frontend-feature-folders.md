# 프론트 화면 코드는 처음부터 모듈별 폴더(src/features/<모듈>/)에 둔다

- 날짜: 2026-10-12
- 상태: 확정
- 정한 사람: firebim(개발 담당)

## 배경

`docs/repo-structure.md`는 화면을 `src/pages/`에 두고, 화면이 10개를 넘거나 두 사람이 `pages/`를 자주 동시에 고치면 기능별 폴더로 옮긴다고 했다. 그런데 시안(`docs/prototypes/konnect_ui.html`)의 화면은 이미 10개를 넘는다. 기능 명세는 모듈별로 나눴다(`2026-10-12-spec-module-map.md`).

## 결정

프론트 화면 코드는 `pages/`를 쓰지 않고 처음부터 `src/features/<모듈>/`(account, programs, community, notify, shell)에 둔다. 여러 모듈이 같이 쓰는 부품은 `src/components/`에 둔다.

## 이유

- 옮기는 조건(화면 10개 초과)을 처음부터 넘는다. 나중에 옮기면 경로를 모두 고쳐야 한다.
- 폴더가 모듈 명세와 1:1이라 어느 명세를 보고 어느 폴더를 고칠지 바로 안다.
- 두 사람이 다른 모듈을 맡으면 같은 파일을 덜 건드린다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| `pages/`로 시작하고 나중에 옮기기 | 이미 조건을 넘었고, 옮길 때 경로를 모두 고쳐야 한다 |

## 영향

- `docs/repo-structure.md`의 프론트 구조를 같은 PR에서 고친다.
- 기능 명세: `docs/planning/spec/base.md` 2단계 5절, 8절 질문 3.
