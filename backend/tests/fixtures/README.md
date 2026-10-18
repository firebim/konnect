# 파서 테스트용 샘플 파일 (3차 정찰, 2026-10-09)

엔진·템플릿마다 목록 1개와 상세 1개를 넣었다. board-v2는 RSS 1개도 넣었다. 모두 3차 정찰 때 받은 원본(`raw-3/`)을 복사했고, 이 파일들을 위해 새로 요청한 것은 없다. 상세 칸 위치는 `docs/recon/detail-structure.md`에 있다.

- 인코딩은 UTF-8이다(원본 응답을 UTF-8로 풀어 저장한 것). 페이지 전체(메뉴·푸터 포함)를 그대로 두었다. 바꾼 것은 아래 개인정보뿐이다.
- 만든 스크립트: `scripts/fixtures3.py`(정찰 PC에만 있고 저장소에는 넣지 않았다)

## 바꾼 항목

- meta.json의 `ocr_names`는 실명이라 빼거나 가짜로 바꾼다.

| 항목 | 바꾼 값 | 찾은 방법 |
|---|---|---|
| 사람 이름 | `홍길동` | 템플릿별 작성자·담당자 칸, RSS `<author>`, 목록의 작성자 칸, 본문을 읽고 찾은 이름(강연자·패널·동문·교원·첨부 파일명). 파일명 속 이름은 URL 인코딩된 형태도 바꿈 |
| 전화번호 | `02-000-0000` | `0\d{1,2}-\d{3,4}-\d{4}`, `02. xxx. xxxx`(점과 공백), `02xxxxxxxx`(하이픈 없음), `910-\d{4}` 형태 |
| 내선번호 | `0000` | 전화번호 뒤 `~3, 6525`, `4317 (입학)`, `4055(국가)` 형태 |
| 이메일 | `user@example.com` | 일반 형태, 그리고 태그로 쪼개진 형태(`software</strong><strong>@cs.kookmin.ac.k</strong><strong>r` → `user…@example.co…m`) |
| RSS `<author>` | `홍길동` | 전부 |

바꾸지 않은 것: 부서·기관명(`교학팀`, `국제교류팀`, `관리자`, `산림청` 등), 학교 주소, 글 제목·본문의 나머지 내용, RSS 생성기 표기(이메일 부분만 바꿈).

## 확인한 방법

1. 원본과 한 줄씩 비교했다. 바뀐 줄은 모두 위 대체값 중 하나를 담고 있고, 줄 수는 원본과 같다.
2. 바꾼 뒤 전체 파일을 전화번호(`0\d{1,2}-\d{3,4}-\d{4}`, `910-\d{4}`, `☎…`)와 이메일 정규식으로 다시 검색했다. 대체값 외에는 0건이다.
3. 각 파일의 보이는 텍스트 전체를 읽었다(같은 사이트의 메뉴·푸터 반복은 한 번만). "담당", "작성자", "문의", "연락", "TEL", "☎" 주변은 따로 확인했다.
4. 이번 정찰에서 받은 페이지 전체의 작성자·담당자 칸에서 모은 이름 278개를 모든 파일에서(URL 인코딩 형태 포함) 다시 찾았다. 남은 것은 `작성자`·`이미지`·`글쓴이` 같은 칸 이름뿐이고 실제 이름은 0건이다.
5. 중간에 고친 것: 기관명 `산림청`을 이름으로 바꾼 것, 분류명(`산학협력`·`학생지원`)을 이름으로 바꾼 것, 표 머리글 `작성자`를 바꾼 것을 되돌렸다. 확실하지 않아서 뺀 파일은 없다.

남은 것: RSS 한 글의 잘린 설명에 기관 메일 주소의 앞 세 글자(`uis …`)가 남아 있다. `@`과 도메인이 없는 조각이고 개인 정보가 아니라서 두었다.

## 파일 목록

받은 날짜는 2026-10-09(KST)다. 생활관 목록(`list-L7-dormitory.html`)과 창업교육센터 목록(`list-L2-startup.html`)만 10/16 첫 수집 때 받은 원본이고, 새로 요청하지 않고 개발자 PC의 `C:\konnect-data\lists\`에서 복사했다(10/27까지 이 PC에서 수집한다, `docs/decisions/2026-10-16-pc-crawl-until-pilot.md`). "바꾼 항목"의 건수는 치환 횟수다.

| 파일 | 원문 URL | 받은 날짜 | 엔진·템플릿 | 바꾼 항목 |
|---|---|---|---|---|
| `syworks/list-notice7.html` | https://www.kookmin.ac.kr/user/kmuNews/notice/7/index.do | 2026-10-09 | SYWORKS 목록(하위 게시판 장학공지 1쪽, 고정공지 11행 포함) | 이름 9건, 전화 2건, 내선 3건 |
| `syworks/detail-11-12453.html` | https://www.kookmin.ac.kr/user/kmuNews/notice/11/12453/view.do | 2026-10-09 | SYWORKS 상세(view_top/view_cont) | 이름 1건, 전화 2건, 이메일 2건 |
| `board-v2/rss-innovation.xml` | https://innovation.kookmin.ac.kr/board/notice/rss | 2026-10-09 | board-v2 RSS(FeedCreator 1.7.2, 18건) | 이름 19건, 전화 1건, 이메일 2건 |
| `board-v2/list-L1-biz.html` | https://biz.kookmin.ac.kr/community/notice/ | 2026-10-09 | board-v2 목록 L1(div.list-tbody > ul) | 이름 39건, 전화 3건, 이메일 2건 |
| `board-v2/list-L2-cst.html` | https://cst.kookmin.ac.kr/community/notice/ | 2026-10-09 | board-v2 목록 L2(table tbody tr) | 전화 1건 |
| `board-v2/list-L3-gds.html` | https://gds.kookmin.ac.kr/information/notice/ | 2026-10-09 | board-v2 목록 L3(ul.board-list-type1 > li) | 전화 2건, 내선 5건, 이메일 2건 |
| `board-v2/list-L4-archi.html` | https://archi.kookmin.ac.kr/life/notice/ | 2026-10-09 | board-v2 목록 L4(ul.board-list-type01 > li) | 이름 2건, 전화 2건, 내선 1건 |
| `board-v2/list-L5-auto.html` | https://auto.kookmin.ac.kr/board/notice/ | 2026-10-09 | board-v2 목록 L5(.list-type01 + 고정공지 .list-r) | 전화 1건 |
| `board-v2/list-L6-design.html` | https://design.kookmin.ac.kr/sangsang/notice/ | 2026-10-09 | board-v2 목록 L6(ul.article-list + 고정공지 aside) | 전화 2건 |
| `board-v2/list-L2-startup.html` | https://startup.kookmin.ac.kr/board/notice/ | 2026-10-16 | board-v2 목록 L2의 `td.title` 변형(고정 행 `tr.notice` 7개 + 일반 10개, 일반 행 제목 앞 `<b>[라벨]</b>`) | 전화 1건(푸터 대표번호, `02-000-0000`). 작성자 칸은 기관명(`창업지원단` 등)뿐이고 이메일은 없다. 개발자 PC의 `C:\konnect-data\lists\`에서 복사한 뒤 바꿨다 |
| `board-v2/list-L7-dormitory.html` | https://dormitory.kookmin.ac.kr/notice/notice/ | 2026-10-16 | board-v2 목록 L7(div.list-tbody > ul > li > ul.after-type, 고정 행 li.list-fixed 2개 + 일반 10개) | 이름 12건, 전화 2건(`02-000-0000`, `02.000.0000`). 표 머리글 `글쓴이`는 되돌림 |
| `board-v2/detail-A-biz-5725.html` | https://biz.kookmin.ac.kr/community/notice/5725 | 2026-10-09 | board-v2 상세 A(.view-thead + ul.view-info) | 이름 1건, 전화 3건, 이메일 2건 |
| `board-v2/detail-B-teaching-334.html` | https://teaching.kookmin.ac.kr/introduce/notice/334 | 2026-10-09 | board-v2 상세 B(table.article-info-type) | 이름 4건, 전화 3건 |
| `board-v2/detail-C-dormitory-690.html` | https://dormitory.kookmin.ac.kr/notice/notice/690 | 2026-10-09 | board-v2 상세 C(.view-header) | 이름 1건, 전화 2건 |
| `board-v2/detail-D-art-55.html` | https://art.kookmin.ac.kr/community/notice/55 | 2026-10-09 | board-v2 상세 D(.view-head li.view-title) | 이름 1건, 전화 3건, 내선 1건 |
| `board-v2/detail-E-auto-3053.html` | https://auto.kookmin.ac.kr/board/notice/3053 | 2026-10-09 | board-v2 상세 E(.board-tit + .board-info) | 전화 2건, 이메일 3건 |
| `board-v2/detail-F-archi-85.html` | https://archi.kookmin.ac.kr/life/notice/85 | 2026-10-09 | board-v2 상세 F(.board-tit.board-other) | 이름 15건, 전화 2건, 내선 1건 |
| `board-v2/detail-G-gds-4317.html` | https://gds.kookmin.ac.kr/information/notice/4317 | 2026-10-09 | board-v2 상세 G(.board-view-area) | 이름 4건, 전화 2건, 내선 5건, 이메일 2건 |
| `cms/list-software.html` | https://software.kookmin.ac.kr/software/bulletin/notice.do | 2026-10-09 | cms 목록(table.board-table, b-top-box) | 이름 22건, 전화 2건 |
| `cms/detail-software-5940038.html` | https://software.kookmin.ac.kr/software/bulletin/notice.do?mode=view&articleNo=5940038 | 2026-10-09 | cms 상세(b-title-box/b-content-box) | 이름 1건, 전화 3건, 이메일 1건 |
| `linc-rise/list-linc.html` | https://linc.kookmin.ac.kr/main/menu?gc=605XOAS | 2026-10-09 | linc 목록(ul.content_wrap > li) | 전화 2건 |
| `linc-rise/list-rise.html` | https://rise.kookmin.ac.kr/main/menu?gc=1167FYHO | 2026-10-09 | rise 목록(table.board_list) | 전화 3건 |
| `linc-rise/detail-linc-340.html` | https://linc.kookmin.ac.kr/main/menu?gc=605XOAS&do=view&bwrite_id=340 | 2026-10-09 | linc/rise 상세(.board_view) | 전화 2건 |

## 테스트할 때 주의할 점

- 본교(SYWORKS) 상세의 첨부 목록은 비어 있다. 실제 페이지는 JS가 portal API로 채운다. 이 파일만으로는 첨부를 테스트할 수 없다.
- 본교 목록의 고정공지 행(`li.notice`)에는 날짜·작성자가 없다.
- board-v2 RSS에는 고정공지 표시와 분류 라벨이 없다. `<link>`는 글번호만 있는 상대경로다.
- 자동차대(L5)·조형대(L6) 목록은 고정공지를 본문 목록 밖의 별도 상자에 둔다. 같은 글이 두 곳에 다 나올 수 있다.
- 교양대 목록은 날짜 칸이 HTML 주석 처리되어 있어 여기 넣지 않았다(날짜는 RSS에서만 얻는다).
- 교직과정부 상세(`detail-B-teaching-334.html`)의 "구분" 칸 값이 가명 처리로 `홍길동`이 됐다. 원래 값은 모른다. 이 파일은 분류 라벨 테스트에 쓰지 않는다.
