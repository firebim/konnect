# 상세 페이지 구조와 첨부·이미지 위치 (3차 정찰 B, 2026-10-09)

- 대상: 최근 60일 글 48개 + linc/rise 2개 = 50개. linc·rise에는 최근 60일 글이 없어서(최신 2025-07-07, 2024-08-12) 가장 최근 글 1개씩을 구조 확인용으로 넣었다. 고른 방법과 목록은 `gold-set-draft.csv` 앞 다섯 칸이다.
- 결과발표·합격자 글은 고르지 않았다(제목 정규식으로 제외). 제목에 "차단"이 든 글도 뺐다. fetch3.py가 상세 `<title>`의 "차단"을 차단 안내로 보고 전체를 멈추기 때문이다.
- 50개 모두 200으로 받았고 리다이렉트는 없었다. 추출 스크립트는 `scripts/detail3.py`(lxml XPath)다. 칸 추출 성공 수는 아래 표의 "확인" 칸에 적었다.
- 표기: **확인** = 이번에 받은 페이지에서 직접 봄 · **추정** = 표본 1~2개로 본 것 · **미확인** = 표본에 해당 사례가 없음.

## 1. 템플릿 수

| 엔진 | 상세 템플릿 | 목록 템플릿 | 비고 |
|---|---:|---:|---|
| SYWORKS(본교 www) | 1 | 1(+ specBbs 2종) | 하위 게시판·전체 목록이 같은 틀이다. 목요특강·교내행사(specBbs)는 목록 칸이 다르고 상세는 JS 이동이라 받지 않았다 |
| board-v2 | **7 (A~G)** | **7 (L1~L7)** | 본문은 A~D가 모두 `#view-detail-data`라 공통이다. 머리(제목·작성자·날짜) 구조만 다르다. 첨부·이미지는 모두 `wfile.kookmin.ac.kr/files-v2/` |
| cms | 1 | 1 | 10개 사이트 모두 같다. 분류(`b-cate`)는 분류가 있는 게시판에만 붙는다 |
| linc/rise | 1 | 2 | 상세는 같고 목록만 다르다(linc `ul.content_wrap > li`, rise `table.board_list`) |

board-v2 상세 템플릿별 사이트(이번 표본 기준, **확인**):

| 템플릿 | 표본 사이트 | 구분 표시 |
|---|---|---|
| A `.view-thead` + `ul.view-info` | biz, iat | 구형(1차 정찰의 `.view-info`) |
| B `table.article-info-type` | cs, kyungsang, ee, cst, teaching | cs 페이지에도 `.view-thead`가 숨어 있다. **B를 A보다 먼저 판별해야 한다** |
| C `.view-header` | dormitory | 라벨 없는 span 3개 |
| D `.view-head li.view-title` | art | |
| E `strong.board-tit` + `.board-info` | auto | 신형(1차 정찰의 `.board-tit + .board-info`) |
| F `.board-tit.board-other` | archi | 작성자 칸 없음 |
| G `.board-view-area` | gds | 작성자 칸 없음 |

이번에 상세를 받지 않은 board-v2 사이트(research, cieek, startup, innovation, culture, design, auto 취업 등)는 어느 템플릿인지 **미확인**이다. 사이트 단위로 갈리므로 수집기에서 사이트별 템플릿 표를 두는 것이 안전하다.

## 2. 칸 위치 (CSS 선택자)

### 2-1. SYWORKS (본교, 표본 15개)

| 칸 | 위치 | 확인 |
|---|---|---|
| 글번호 | URL `/user/kmuNews/notice/<게시판코드>/<글번호>/view.do`. 페이지 안에는 번호 표시가 없음 | 15/15 |
| 제목 | `div.view_top p.view_tit` | 15/15 |
| 게시일 | `div.view_top div.board_etc > span` 중 "작성일 YYYY.MM.DD" | 15/15 |
| 작성 부서 | 같은 span 중 "담당부서 …" | 15/15 |
| 분류 라벨 | `div.view_top span.ctg_name`이 있지만 **15개 모두 비어 있음**. 분류는 URL의 게시판 코드(4=학사, 7=장학 …)나 목록의 `span.ctg_name`에서 얻어야 함 | 0/15 |
| 조회수 | 같은 span 중 "조회수 `<em class="num">`N`</em>`" | 15/15 |
| 본문 | `div.view_cont div.view_inner` | 15/15 |
| 첨부 목록 | `div.board_atc.file ul li`는 HTML에서 **비어 있음**. 페이지 스크립트가 채운다: ① 인라인 목록 변수가 있으면 `https://wfile.kookmin.ac.kr/files-v2/<파일명>?id=<hex>` 링크, ② 없으면 `attflUuidValue`로 `https://portal.kookmin.ac.kr/por/restapi/file/<uuid>`(JSON)를 부르고 `https://kep.kookmin.ac.kr/com/cmsv/FileCtr/fileDefaultDownload.do?fileNo=…&seq=…` 링크를 만든다. 15개 모두 ②(uuid 있음). portal은 요청 금지 대상이라 **첨부 수·형식은 미확인** | 미확인 |
| 본문 이미지 | `div.view_inner img`. src는 `https://kep.kookmin.ac.kr/com/cmsv/FileCtr/findUploadImg.do?fileNo=…`(10개), 외부 사이트 1개 | 11개 이미지 |
| 담당자 이름·전화 | `div.board_etc > span` "담당자 `<이름>`<em lang="en"> ☎ `<전화>`</em>". **모든 글에 실명과 전화가 표시됨**(15/15). 하이픈 없는 10자리 번호(`02xxxxxxxx` 형태)도 있음. 본문 끝 "문의" 줄에도 이름·전화·이메일이 자주 있음(15개 중 7개) | 15/15 |
| 이전·다음 글 | `div.view_bottom li.prev / li.next a`(href가 `#;`인 JS 이동) | |
| 목록(참고) | `div.board_list li`, 고정공지는 `li.notice`(날짜·작성자 없음). 일반 행은 `div.board_etc > span` 순서대로 날짜·부서·**담당자 이름**·조회수 | |

### 2-2. board-v2 (표본 23개)

공통(**확인**):
- 글번호: URL 끝 숫자(`…/notice/5725`). 목록 링크는 `./5725` 또는 `5725`, RSS `<link>`는 `5725`(상대경로).
- 첨부: `https://wfile.kookmin.ac.kr/files-v2/<URL인코딩된 파일명>?id=<32자리 hex>` 링크. 링크 글자는 대개 "파일명 (크기 KB)"(E는 크기 없음). 형식은 파일명 확장자로만 알 수 있다.
- 본문 이미지: `//wfile.kookmin.ac.kr/files-v2/<파일명>?type=image&id=<hex>`(프로토콜 생략형). 첨부와 같은 파일이 이미지로도 들어가는 경우가 있다(gds 4317).
- 분류 라벨: 상세에는 B형의 "구분" 칸에만 있다. 나머지는 목록의 `<b>[라벨]</b>`에서 얻는다. RSS 제목에는 라벨이 없다(**확인**, 경영대 RSS).
- 이전·다음 글: `.besides-list a.prev-content / a.next-content`(A~D), `.board-view-list-btn li.board-prev a`(E).

| 칸 | A (biz, iat) | B (cs, kyungsang, ee, cst, teaching) | C (dormitory) | D (art) | E (auto) | F (archi) | G (gds) |
|---|---|---|---|---|---|---|---|
| 제목 | `.view-thead > p` | `td.view-title` | `.view-header .view-title > strong` | `.view-head li.view-title` | `strong.board-tit` | `.board-tit.board-other > p` | `.view-head strong.subject` |
| 게시일 | `ul.view-info > li`의 strong "작성일" 옆 span(YY.MM.DD) | `th`"작성일" 다음 `td` | `.view-info > span` 두 번째 | `.view-head li > ul > li` strong "작성일" 옆 span | `.board-info li` `p.board-info-name`"작성일" 다음 `p.board-info-txt`(YYYY-MM-DD) | `ul.board-element > li` 첫째(YYYY-MM-DD) | `.view-head ul.ect > li` 첫째(YYYY.MM.DD) |
| 작성자(부서 또는 사람) | strong "작성자" 옆 span | `th`"작성자" 다음 `td.txt-cen` | `.view-info > span` 첫째 | strong "작성자" 옆 span | "작성자" 칸 | 없음 | 없음 |
| 분류 라벨 | 없음 | `th`"구분" 다음 `td`(cs·kyungsang·teaching 있음, ee·cst 없음) | `.view-title > span`(예: "공지") | 없음 | 없음 | 없음 | 없음 |
| 조회수 | strong "조회수" 옆 span | `th`"조회수" 다음 `td` | `.view-info > span` 셋째 | strong "조회수" 옆 span | "조회수" 칸 | `span.check-views` | `ul.ect > li` 둘째("조회수 N") |
| 본문 | `#view-detail-data` | `td.board-view-content #view-detail-data` | `#view-detail-data` | `#view-detail-data` | `.board-content .board-content-inner` | `.board-contents` | `.view-body .view-content` |
| 첨부 목록 | `.file-area .inner-file-area ul li a` | `td.attach-file a`(cs) 또는 `td.file-list a`(kyungsang, teaching) | 미확인(표본에 첨부 없음) | 미확인 | `.board-file ul li a` | 미확인 | `.view-file ul li a` |
| 확인 수 | 11/11 | 7/7 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |

- 작성자 칸에는 교직원 **실명**이 들어가는 경우가 많다(표본 기준: biz·cs·kyungsang·ee·cst·teaching·dormitory·art는 사람 이름, iat·auto는 부서명. cs 목록에는 부서명 글도 섞여 있음). 목록(L1·L7 `li.name`, L2 작성자 `td`)과 RSS `<author>`에도 실명이 있다.
- 본문의 연락처: 23개 중 11개 본문에 전화나 이메일이 있다(대부분 끝부분 "문의" 줄).
- 목록 템플릿(**확인**): L1 `div.list-tbody > ul`(고정 행은 `li.notice`에 `<strong>NOTICE|Notice|공지</strong>`; biz·iat·cs·kyungsang·art·cieek·culture·teaching·innovation), L7 `div.list-tbody > ul > li`(행이 ul 하나 안의 li이고 안에 `ul.after-type`이 있다. 고정 행은 `li.list-fixed`; dormitory, 첫 수집 원본으로 확인), L2 `table tbody tr`(고정 행은 `tr.notice` 또는 `td.notice-line strong`; ee·cst·research. startup은 `tr.notice`·`td.title`이라 L2로 읽히지 않는다(정찰 당시 기준. 10/16부터 읽기 코드가 L2 제목 칸을 `td.title`까지 받아 읽어 지금은 읽힌다)), L3 `ul.board-list-type1 > li.notice`(gds), L4 `ul.board-list-type01 > li.notice`(archi), L5 `.list-type01.list-l li` + 고정공지는 옆 상자 `.aside-list-type01.list-r`(auto), L6 `ul.article-list > li` + 고정공지는 `<aside>`(design). 교양대(L1)는 날짜 칸이 HTML 주석 처리되어 목록에서 날짜를 얻을 수 없다.

### 2-3. cms (표본 10개, 10개 사이트)

| 칸 | 위치 | 확인 |
|---|---|---|
| 글번호 | URL `?mode=view&articleNo=<번호>`. 미러 게시판은 `pid=<본교 글번호>` | 10/10 |
| 제목 | `.b-title-box span.b-title` (`.b-title-box`가 사이트에 따라 `div` 또는 `p`) | 10/10 |
| 게시일 | `.b-etc-box li.b-date-box span`(YYYY-MM-DD) | 10/10 |
| 작성자 | `li.b-writer-box span` — 10개 중 사람 이름 5, "관리자" 3, 부서명 2 | 10/10 |
| 분류 라벨 | `.b-title-box span.b-cate`(예: `[기타]`, `[학사]`, `[장학]`) — 분류 있는 게시판만 | 3/10 |
| 조회수 | `li.b-hit-box span` | 10/10 |
| 본문 | `div.b-content-box` | 10/10 |
| 첨부 목록 | `.b-file-box .b-popup-file-box ul li a`. 링크는 같은 호스트의 `?mode=download&articleNo=<글번호>&attachNo=<번호>`, 글자는 파일명(형식은 확장자) | 6개 글 10개 파일 |
| 본문 이미지 | `div.b-content-box img`. src는 같은 호스트의 `/_attach/kookmin/editor-image/YYYY/MM/<무작위>.png|jpg` | 6개 |
| 담당자 이름·전화 | 작성자 칸(`li.b-writer-box`)에 실명(10개 중 5개). 본문 "문의" 줄에 이름·전화·이메일(10개 중 5개). 목록에도 `span.b-writer`와 작성자 `td`에 실명 | |
| 목록(참고) | `table.board-table tbody tr`, 고정 행은 `tr.b-top-box`·`td.num-notice`. 고정 행이 **2쪽에도 반복됨**(software·law·mba 2쪽에서 **확인**). 목록에 첨부 파일명까지 나온다 | |

### 2-4. linc/rise (표본 2개)

| 칸 | 위치 | 확인 |
|---|---|---|
| 글번호 | URL `bwrite_id`(linc 숫자, rise 무작위 문자열) | 2/2 |
| 제목 | `.board_view .tit_wrap .tit` | 2/2 |
| 게시일·작성자·조회수 | `.tit_wrap .name > span` 순서대로 작성자("관리자"), YYYY-MM-DD, "조회 N" | 2/2 |
| 분류 | 없음 | |
| 본문 | `.board_view .content_wrap` | 2/2 |
| 첨부 | 표본에 없음(목록의 `.sfile` 아이콘으로 존재만 짐작). **미확인** | |
| 본문 이미지 | rise `https://rise.kookmin.ac.kr/r/<id>` | 1개 |
| 담당자 | 작성자는 "관리자"뿐. 실명 없음(2/2) | |

## 3. 글별 측정 (50개)

본문 글자 수는 공백을 뺀 수다. 첨부 "?"는 본교(portal API 미요청)라 모르는 것이다. "본문 연락처"는 본문에 전화나 이메일이 있는지다(내용은 옮기지 않음).

| 출처 | 템플릿 | 글번호 | 본문 글자 | 이미지 | 첨부 수 | 첨부 형식 | 본문 연락처 |
|---|---|---|---:|---:|---:|---|---|
| 본교 장학 | SYWORKS | 12260 | 797 | 0 | ? | 미확인 | 있음 |
| 본교 장학 | SYWORKS | 12324 | 1843 | 0 | ? | 미확인 | 있음 |
| 본교 장학 | SYWORKS | 12473 | 0 | 1 | ? | 미확인 | 없음 |
| 본교 학사 | SYWORKS | 12213 | 0 | 2 | ? | 미확인 | 없음 |
| 본교 학사 | SYWORKS | 12333 | 0 | 1 | ? | 미확인 | 없음 |
| 본교 학사 | SYWORKS | 12482 | 407 | 1 | ? | 미확인 | 없음 |
| 본교 특강 | SYWORKS | 12271 | 1173 | 1 | ? | 미확인 | 있음 |
| 본교 특강 | SYWORKS | 12475 | 1652 | 0 | ? | 미확인 | 있음 |
| 본교 공모·행사 | SYWORKS | 12338 | 0 | 1 | ? | 미확인 | 없음 |
| 본교 공모·행사 | SYWORKS | 12408 | 657 | 1 | ? | 미확인 | 있음 |
| 본교 공모·행사 | SYWORKS | 12481 | 0 | 1 | ? | 미확인 | 없음 |
| 본교 교외채용 | SYWORKS | 12214 | 2911 | 0 | ? | 미확인 | 있음 |
| 본교 교외채용 | SYWORKS | 12453 | 511 | 0 | ? | 미확인 | 있음 |
| 본교 사회봉사 | SYWORKS | 12253 | 0 | 1 | ? | 미확인 | 없음 |
| 본교 사회봉사 | SYWORKS | 12430 | 0 | 1 | ? | 미확인 | 없음 |
| 경영대 공지 | board-v2 A | 5641 | 222 | 0 | 0 | - | 있음 |
| 경영대 공지 | board-v2 A | 5690 | 0 | 1 | 0 | - | 없음 |
| 경영대 공지 | board-v2 A | 5792 | 182 | 0 | 0 | - | 없음 |
| 경영대 공지 | board-v2 A | 5701 | 143 | 1 | 0 | - | 없음 |
| 경영대 공지 | board-v2 A | 5725 | 422 | 1 | 1 | pdf 1 | 없음 |
| 경영대 공지 | board-v2 A | 5750 | 268 | 1 | 0 | - | 있음 |
| 경영대 공지 | board-v2 A | 5775 | 209 | 1 | 0 | - | 있음 |
| 경영대 공지 | board-v2 A | 5801 | 67 | 1 | 0 | - | 없음 |
| 국제교류 공지 | board-v2 A | 848 | 342 | 0 | 1 | pdf 1 | 있음 |
| 국제교류 공지 | board-v2 A | 849 | 0 | 1 | 1 | pdf 1 | 없음 |
| 국제교류 공지 | board-v2 A | 850 | 250 | 1 | 0 | - | 있음 |
| SW 학사 | board-v2 B | 2862 | 0 | 2 | 1 | hwpx 1 | 없음 |
| SW 특강·행사 | board-v2 B | 1987 | 502 | 1 | 0 | - | 있음 |
| SW 취업 | board-v2 B | 2151 | 829 | 1 | 0 | - | 있음 |
| 경상대 대학공지 | board-v2 B | 1864 | 266 | 1 | 2 | hwp 2 | 있음 |
| 전자공학부 취업정보 | board-v2 B | 1003 | 1767 | 1 | 0 | - | 있음 |
| 자동차대 알림마당 | board-v2 E | 3053 | 947 | 0 | 2 | pdf 1, hwpx 1 | 있음 |
| 생활관 공지 | board-v2 C | 690 | 0 | 1 | 0 | - | 없음 |
| 일반대학원 공지 | board-v2 G | 4317 | 0 | 2 | 2 | png 2 | 없음 |
| 과학기술대 | board-v2 B | 593 | 0 | 1 | 0 | - | 없음 |
| 건축대 | board-v2 F | 85 | 478 | 1 | 0 | - | 없음 |
| 교직과정부 | board-v2 B | 334 | 353 | 0 | 1 | pdf 1 | 없음 |
| 예술대 | board-v2 D | 55 | 508 | 0 | 0 | - | 있음 |
| 공과대학 공지 | cms | 5939874 | 20 | 1 | 1 | hwp 1 | 없음 |
| 글로벌인문대 학과·단과대 공지 | cms | 5939832 | 40 | 1 | 0 | - | 없음 |
| SW중심대학사업단 | cms | 5940038 | 199 | 1 | 2 | xls 1, pptx 1 | 있음 |
| 미래자동차사업단 | cms | 5940525 | 498 | 1 | 1 | pdf 1 | 있음 |
| 법과대학 | cms | 5940127 | 986 | 0 | 0 | - | 없음 |
| 경영대학원 | cms | 5940046 | 0 | 1 | 0 | - | 없음 |
| 소프트웨어융합대학원 | cms | 5940143 | 2329 | 0 | 4 | xlsx 1, hwp 2, zip 1 | 있음 |
| 행정학과 | cms | 5939452 | 453 | 0 | 1 | hwp 1 | 있음 |
| 사회과학대 공지 | cms | 5939699 | 0 | 1 | 0 | - | 없음 |
| 정치외교학과 | cms | 5940645 | 331 | 0 | 1 | hwp 1 | 있음 |
| LINC 공지 | linc/rise | 340 | 339 | 0 | 0 | - | 없음 |
| RISE NEWS | linc/rise | ULDCm36L0Js9 | 688 | 1 | 0 | - | 없음 |

요약(**확인**, 50개):
- 본문 글자 수 중앙값 267자. 60자 미만(사실상 본문 없음) 17개(34%). 본교는 15개 중 7개가 본문 0자다.
- 본문 이미지가 있는 글 34개(68%).
- 첨부: 첨부 목록을 볼 수 있는 35개 중 14개(40%)에 21개 파일. 형식은 hwp 7, pdf 6, hwpx 2, png 2, xls·xlsx·pptx·zip 각 1. 본교 15개는 미확인.
- 본문에 전화·이메일이 있는 글 23개(46%). 머리 칸(담당자·작성자)의 실명까지 치면 linc/rise·archi·gds를 뺀 거의 모든 글에 실명이 있다.

## 4. 첨부·이미지 호스트와 robots.txt

파일·이미지 자체는 하나도 받지 않았다. robots.txt는 이번 3차에서 받은 것(목록 호스트를 받을 때 함께)과 앞 정찰에서 확인한 것을 썼다. 첨부·이미지 때문에 새로 받은 robots.txt는 0건이다. 해당 호스트가 모두 이미 받았거나 알려진 곳이었다.

| 종류 | 엔진 | 호스트 | 경로 | robots.txt | 우리 UA 허용 여부 |
|---|---|---|---|---|---|
| 첨부·본문 이미지 | board-v2 (+본교 인라인 첨부) | wfile.kookmin.ac.kr | `/files-v2/<파일명>?id=…` (이미지는 `&type=image`) | `Disallow: /`(앞 정찰 **확인**, 이번 미요청) | **불허** |
| 본문 이미지 | SYWORKS | kep.kookmin.ac.kr | `/com/cmsv/FileCtr/findUploadImg.do?fileNo=…` | 없음(앞 정찰 **확인**) | 규칙상 제한 없음 |
| 첨부 목록 API | SYWORKS | portal.kookmin.ac.kr | `/por/restapi/file/<uuid>` (JSON) | - | 요청 금지 대상(지시서). 미요청 |
| 첨부 파일 | SYWORKS | kep.kookmin.ac.kr | `/com/cmsv/FileCtr/fileDefaultDownload.do?fileNo=…&seq=…` | 없음(앞 정찰) | 규칙상 제한 없음. 단 파일 번호는 portal API로만 얻음 |
| 첨부 파일 | cms | 각 사이트 호스트 | `<게시판>.do?mode=download&articleNo=…&attachNo=…` | 13개 호스트 모두 같은 내용(이번 3차 **확인**): `*` 그룹이 없음. Googlebot·Yeti·Daumoa에 `/*.xls`·`/*.hwp`·`/*.doc(x)`·`/*.pdf` 금지, ClaudeBot·GPTBot·Google-Extended·Amazonbot·Bytespider 등 11개 봇에 `Disallow: /` | 규칙상 허용(우리 UA는 어느 그룹에도 없음). **아래 주의 참고** |
| 본문 이미지 | cms | 각 사이트 호스트 | `/_attach/kookmin/editor-image/YYYY/MM/…` | 위와 같음 | 규칙상 허용 |
| 본문 이미지 | rise | rise.kookmin.ac.kr | `/r/<id>` | `User-agent: * Allow: /`(Bingbot만 금지) | 허용 |
| 본문 이미지 | SYWORKS(1건) | www.climate.ac.kr | `/attachment/view/…` | 학교 밖, 미요청 | - |

주의(**확인**한 사실과 판단):
- cms 13개 호스트의 robots.txt는 검색엔진에 문서 파일(pdf·hwp 등) 수집을 막고, **AI 수집기(ClaudeBot, GPTBot, Google-Extended 등)는 사이트 전체를 막는다.** 우리 UA는 이름이 달라 규칙상 걸리지 않는다. 하지만 학교가 "AI용 수집"을 원하지 않는다는 의사 표시로 읽힌다(판단). 공지 본문을 AI로 추출·가공하는 설계라면 이 점을 정책 검토 항목에 넣어야 한다.
- board-v2 첨부·이미지는 robots.txt가 막는다. 포스터·첨부에만 정보가 있는 board-v2 글은 허가 없이 OCR·텍스트 추출을 할 수 없다. 원문 링크만 안내해야 한다.
- 본교 첨부는 파일 서버(kep) 자체는 막혀 있지 않다. 하지만 파일 목록이 portal API에서만 나오므로, portal을 쓰지 않으면 첨부 이름·형식도 알 수 없다.
