# 화면 글꼴은 Noto Sans KR을 @fontsource로 우리 주소에서 낸다

- 날짜: 2026-10-18
- 상태: 확정
- 정한 사람: firebim(개발 담당), 2026-10-18

## 배경

시안은 Noto Sans KR(400·500·700·800)을 Google 글꼴 서버에서 받아 쓴다(시안 konnect_ui.html:7-9, 57). F6 리뷰에서 실제 앱의 글꼴을 어디서 받을지 정해야 했다. Google 글꼴 서버에서 받으면 이용자 브라우저가 그 서버에 접속해 접속 IP가 처리방침에 없는 곳으로 간다(base 명세 새 판 1절, 7-1절).

## 결정

- 글꼴은 Noto Sans KR 400·500·700·800 네 굵기다. `frontend`에 `@fontsource/noto-sans-kr`(5.3.1)를 `npm install`로 넣고, `src/main.tsx`에서 굵기별 CSS(`@fontsource/noto-sans-kr/400.css` 등)를 불러와 우리 주소에서 낸다.
- `base.css`의 글꼴 순서는 시안과 같이 "Noto Sans KR", "Apple SD Gothic Neo", "Malgun Gothic", system-ui, sans-serif다.

## 이유

- 시안과 같은 모양이다.
- 글꼴 파일을 우리 주소에서 내므로 Google 글꼴 서버로 이용자의 접속 IP가 나가지 않는다(base 새 판 1절, 7-1절).
- 라이선스가 SIL Open Font License 1.1이다(`npm view @fontsource/noto-sans-kr license` → `OFL-1.1`, 패키지의 `LICENSE`도 같다). 상업용 서비스에 쓰고 웹에 함께 내보내도 되고, 글꼴만 따로 파는 것은 안 된다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| Google 글꼴 서버(시안의 방법) | 이용자 브라우저가 Google 서버에 접속해 접속 IP가 처리방침에 없는 곳으로 간다 |
| 기기 글꼴만(Apple SD Gothic Neo, Malgun Gothic 등) | 기기마다 모양이 달라 시안과 같게 보이지 않는다 |

## 영향

- 빌드 결과(`dist/assets`)에 글꼴 파일이 들어간다. 2026-10-18 `npm run build` 기준:
  - 굵기마다 글자 범위 조각 124개다. woff2 496개(모두 8.2MB, 한 조각 4.5~35KB)와 옛 브라우저용 woff 496개(모두 11MB)가 생기고, `dist/assets`는 모두 20MB다.
  - 글꼴 CSS가 들어가 CSS 파일이 3.28KB에서 346.63KB(gzip 113.68KB)로 커진다.
- 브라우저는 그 화면에 쓰는 글자 범위의 조각만 받는다(`unicode-range`). 그러나 CSS 파일은 첫 화면 전에 받아야 하므로, 첫 화면이 느리면 글꼴 CSS를 따로 불러오는 방법을 정한다.
- 빌드 결과에 `fonts.googleapis`·`fonts.gstatic` 주소가 없어야 한다. 글꼴 굵기를 더하거나 다른 글꼴을 쓸 때는 새 결정 기록을 쓴다.
- `frontend/README.md`에 글꼴과 라이선스를 한 줄로 적는다.
