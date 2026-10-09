# 공지 종류별 출처 지도 (kookmin.ac.kr, 2026-10-08 정찰)

표기
- **확인**: 이번 정찰에서 목록(또는 RSS)을 직접 받아 구조를 확인함
- **링크**: 루트 페이지 메뉴 링크로만 존재를 확인함(목록은 요청하지 않음)
- **차단**: robots.txt가 해당 경로를 Disallow함 → 요청하지 않았고, 허가 없이 수집하면 안 됨
- **로그인**: 로그인 벽 때문에 요청하지 않음
- **미러**: 본교(www) 공지를 그대로 다시 게시하는 게시판. 수집하면 중복 제거가 필요함

엔진 약어: **SY** = 본교 SYWORKS, **BV** = board-v2(자체 PHP, `/<게시판>/rss` 제공), **CMS** = cms.kookmin.ac.kr 멀티사이트(`.do?mode=list&article.offset=`)

## 1. 장학금

| 출처 | 게시판 | URL | 엔진 | 상태 | 비고 |
|---|---|---|---|---|---|
| 본교 | 장학공지 | https://www.kookmin.ac.kr/user/kmuNews/notice/7/index.do | SY | 확인 | 교내·교외 장학의 중심 출처. 775건. 분류(등록금지원/등록금외지원/대출/기타)가 목록에 표시됨 |
| 경영대학 | 경영대 공지 · 분류 "장학공지"(sc=300) | https://biz.kookmin.ac.kr/community/notice/?sc=300 | BV | 확인(게시판), 분류 필터 링크 | 단과대 자체 장학(근로장학 등) |
| 공과대학 | 공대 장학공지 / 공대 외 장학공지 | https://engineering.kookmin.ac.kr/engineering/etc-board/notification_other_scholarship.do | CMS | 링크 | |
| 소프트웨어융합대학 | SW 장학공지 | https://cs.kookmin.ac.kr/news/scholarship/ | BV | 링크 | |
| 글로벌인문·지역대학 | 장학공지 | https://humanities.kookmin.ac.kr/humanities/notice/notice_kmu2.do | CMS | 링크 | 미러 추정 |
| 사회과학대학 | 장학공지 | https://social.kookmin.ac.kr/social/promo/scholarship.do | CMS | 링크 | 미러 추정 |
| 여러 BV 사이트 | 국민대공지 > 장학공지 | 예: https://biz.kookmin.ac.kr/community/kookmin/scholarship/ , https://ee.kookmin.ac.kr/community/kookmin/scholarship/ | BV | 링크 | **미러** |
| 국제교류팀 | 국제교류 공지(해외 장학 포함) | https://iat.kookmin.ac.kr/international/community/notice/ | BV | 확인 | 풀브라이트·DAAD 등 해외 장학 |
| (장학 신청) | ON국민 포털 > 장학신청 | portal.kookmin.ac.kr | - | 로그인 | 공지 본문이 신청 경로로 포털을 안내함. 수집 대상 아님 |

## 2. 비교과 프로그램

| 출처 | 게시판 | URL | 엔진 | 상태 | 비고 |
|---|---|---|---|---|---|
| 경력개발지원단 | 교육프로그램(메뉴명 "비교과") / 공지사항 | https://career.kookmin.ac.kr/ko/education/education , /ko/education/notice | iModule | **차단** | **비교과의 핵심 출처인데 robots가 루트(`/`)만 허용**. 루트 페이지에 최신 글 위젯이 있음 |
| 교수학습개발센터 | 공지 | https://ctl.kookmin.ac.kr/ko/elearning/notice | iModule | **차단** | 학습법·튜터링류 비교과 추정 |
| 온라인 현장실습 (K-StarTrack) | - | https://k-startrack.kookmin.ac.kr/ | iModule 추정 | **차단** | |
| 본교 | 특강공지 / 사회봉사 / 공모·행사 | https://www.kookmin.ac.kr/user/kmuNews/notice/6/index.do 외 /8, /9 | SY | 확인(전체 목록으로) | 외부 기관 특강·공모전 다수 |
| 본교 | KMU 교육(팀팀Class, 알파프로젝트, 유레카프로젝트 등) | https://www.kookmin.ac.kr/user/kmuNews/kmuEdu/0001/index.do 외 | SY 추정 | 링크 | 비교과 성격 교육 프로그램 소개 |
| 학생생활상담센터 | 공지 / 프로그램 안내 | https://kmcounsel.kookmin.ac.kr/kmcounsel/board/notice.do | CMS | 확인 | 상담·특강 프로그램 |
| 공학교육혁신센터 | 공지사항 | https://cieek.kookmin.ac.kr/community/notice/ | BV | 확인 | 공학계열 비교과 |
| SW중심대학사업단 | 공지 | https://software.kookmin.ac.kr/software/bulletin/notice.do | CMS | 확인 | SW 비교과·해외교육 |
| 미래자동차사업단 | 공지 | https://coss.kookmin.ac.kr/fvedu/community/notice.do | CMS | 확인 | 동계 Skill-up 등 비교과 |
| 창업교육센터 | 공지 / 행사 및 특강 | https://startup.kookmin.ac.kr/board/notice/ | BV | 확인 | 공지 최신 글이 2022-08 → 갱신 중단 추정 |
| LINC 3.0 사업단 | 공지 / 프로그램 신청 | https://linc.kookmin.ac.kr/main/menu?gc=605XOAS | 자체(gc=) | 확인 | 최신 글 2025-07 → 사업 종료 추정. 프로그램 신청은 로그인 메뉴만 보임 |
| RISE 사업단 | NEWS | https://rise.kookmin.ac.kr/main/menu?gc=1167FYHO | 자체(gc=) | 링크 | LINC 후속 추정 |
| 경영대학 | 경영대 공지 "행사" 분류(sc=299) | https://biz.kookmin.ac.kr/community/notice/?sc=299 | BV | 확인(게시판) | 경영대 비교과(플러스알파 등) |

## 3. 학과 행사·특강

| 출처 | 게시판 | URL | 엔진 | 상태 | 비고 |
|---|---|---|---|---|---|
| 본교 | 특강공지 | https://www.kookmin.ac.kr/user/kmuNews/notice/6/index.do | SY | 확인(전체 목록으로) | |
| 본교 | 특강 및 행사(목요특강) / 교내행사 | https://www.kookmin.ac.kr/user/kmuNews/specBbs/thursdayLecture/index.do | SY 추정 | 링크 | |
| **경영대학(경영학부)** | 경영대 공지 "행사"(sc=299) | https://biz.kookmin.ac.kr/community/notice/?sc=299 | BV | 확인(게시판) | 경영학부 전용 게시판은 없음. 경영대학 공용 게시판 하나에 모임 |
| 소프트웨어융합대학 | SW 특강 및 행사 | https://cs.kookmin.ac.kr/news/event/ | BV | 링크 | |
| 공과대학 | 세미나&특강 | https://engineering.kookmin.ac.kr/engineering/etc-board/board06.do | CMS | 링크 | |
| 전자공학부 | 교내외경진대회 | https://ee.kookmin.ac.kr/community/board/contest/ | BV | 링크 | |
| 창업교육센터 | 행사 및 특강 | https://startup.kookmin.ac.kr/board/event/ | BV | 링크 | |
| 소프트웨어융합대학원 | 세미나 | https://swgs.kookmin.ac.kr/swgs/notice/seminar.do | CMS | 링크 | |
| 학과 게시판(예) | 영어영문학부 / 한국어문학부 / 중어중문학과 / 한국역사학과 | https://humanities.kookmin.ac.kr/humanities/notice/notice_english.do 외 | CMS | 확인(영문) | 영문학부는 일반글 0건, 고정공지만 → **학과 게시판 활용도가 낮을 수 있음** |
| 학과 사이트 | 전자공학부, 사회학과, 행정학과, 정치외교학과 | ee / kmusoc / paap / polisci .kookmin.ac.kr | BV / CMS | 확인(ee), 링크 | 독립 학과 도메인은 이 정도만 발견됨 |
| 일반대학원 | 학과게시판 | https://gds.kookmin.ac.kr/information/epartmentnotice/ | BV | 확인 | 대학원 학과별 공지 통합 |
| 행사 전용 사이트 | 커리어위크, 캡스톤, Expo 등 | 2025.careerweek.cs, final.capstone.cs, expo.cs … | Google Sites/정적 | 미요청 | 연 1회 행사 사이트. 공지 게시판 없음(추정) |

## 4. 인턴·채용

| 출처 | 게시판 | URL | 엔진 | 상태 | 비고 |
|---|---|---|---|---|---|
| 경력개발지원단 | 일반채용 / 인턴 / 추천채용 / 교내채용 / 각종활동 / 채용설명회 | https://career.kookmin.ac.kr/ko/recruitment/normal 외 | iModule | **차단** | **채용·인턴의 핵심 출처인데 robots가 루트만 허용**. 루트 위젯에 2026-10-08 글이 보임(하루 수 건 추정) |
| 현장실습(인턴) 시스템(용도는 호스트명으로 추정) | - | https://intern.kookmin.ac.kr/ | Vue SPA | **로그인** | 루트가 /login/default로 이동 |
| 본교 | 교내채용 / 교외채용 | https://www.kookmin.ac.kr/user/kmuNews/notice/10/index.do , /11/index.do | SY | 확인(전체 목록으로) | 교내채용은 주로 직원 채용 |
| **경영대학(경영학부)** | 경영대 공지 "취업"(sc=297) | https://biz.kookmin.ac.kr/community/notice/?sc=297 | BV | 확인(게시판) | RSS 100건이 약 1개월치. 기업 채용 공고 비중이 큼 |
| 경상대학 | 취업공지 / 진로공지 | https://kyungsang.kookmin.ac.kr/jobs/?sc=308 , ?sc=309 | BV | 링크 | |
| 소프트웨어융합대학 | SW 취업공지 | https://cs.kookmin.ac.kr/news/jobs/ | BV | 링크 | |
| 전자공학부 | 취업정보 | https://ee.kookmin.ac.kr/community/board/ee_recruit/ | BV | 링크 | |
| 공과대학 | 채용공지 | https://engineering.kookmin.ac.kr/engineering/etc-board/board08.do | CMS | 링크 | |
| 자동차모빌리티대학 | 취업 | https://auto.kookmin.ac.kr/board/jobs/ | BV | 링크 | |
| 사회과학대학 | 취업안내(교내/교외채용) | https://social.kookmin.ac.kr/social/promo/job001.do , job002.do | CMS | 링크 | 미러 추정 |
| 글로벌인문·지역대학 | 채용정보 | https://humanities.kookmin.ac.kr/humanities/notice/recruitment.do | CMS | 링크 | |

## 5. 국제교류

| 출처 | 게시판 | URL | 엔진 | 상태 | 비고 |
|---|---|---|---|---|---|
| 국제교류팀 | 국제교류 공지사항 | https://iat.kookmin.ac.kr/international/community/notice/ | BV | 확인(+RSS) | 교환·방문학생, 복수학위, 해외 장학. 주 1건 내외 |
| 국제교류팀 | 외국인입학 공지 | https://iat.kookmin.ac.kr/admission/community/notice/ | BV | sitemap에서 확인 | 외국인 학생 대상 |
| 국제교육원 | (전체) | https://iie.kookmin.ac.kr/ | - | **차단** | robots `Disallow: /` |
| 외국인유학생지원센터 | - | https://cms.kookmin.ac.kr/kmuciss/index.do | CMS | 링크(미요청) | |
| **경영대학(경영학부)** | 경영대 공지 "국제교류"(sc=298) | https://biz.kookmin.ac.kr/community/notice/?sc=298 | BV | 확인(게시판) | |
| 경상대학 | 교환학생·글로벌 프로그램 | https://kyungsang.kookmin.ac.kr/exchange/exchange_student | BV | 링크 | 소개 페이지(게시판 아님 추정) |
| 공과대학 / 사회과학대학 | SGE 프로그램 | https://engineering.kookmin.ac.kr/engineering/international-program/SGE-program-UTM-2026.do 외 | CMS | 링크 | |

## 6. 학사

| 출처 | 게시판 | URL | 엔진 | 상태 | 비고 |
|---|---|---|---|---|---|
| 본교 | 학사공지 | https://www.kookmin.ac.kr/user/kmuNews/notice/4/index.do | SY | 링크(같은 엔진은 확인) | 수강·등록·졸업의 중심 출처 |
| 본교 | 행정공지 / 시스템공지 | /notice/5/index.do , /notice/16/index.do | SY | 링크 | |
| **경영대학(경영학부)** | 경영대 공지 "학사"(sc=296) | https://biz.kookmin.ac.kr/community/notice/?sc=296 | BV | 확인(게시판) | 다전공·제1전공·조기졸업·학적변경 등 **경영학부 학생에게 직접 해당하는 공지가 고정공지로 다수** |
| 공과대학 | 공대 공지사항 / 학사공지 | https://engineering.kookmin.ac.kr/engineering/etc-board/eng-notice.do , board07.do | CMS | 확인 / 링크 | |
| 소프트웨어융합대학 | SW 학사공지 | https://cs.kookmin.ac.kr/news/notice/ | BV | 확인(+RSS) | |
| 경상대학 | 대학공지 | https://kyungsang.kookmin.ac.kr/community/board/notice/ | BV | 확인(+RSS) | |
| 자동차모빌리티대학 | 알림마당(학사공지) | https://auto.kookmin.ac.kr/board/notice/ | BV | 확인(+RSS) | |
| 전자공학부 | 학부공지 | https://ee.kookmin.ac.kr/community/board/notice/ | BV | 확인(+RSS) | |
| 그 밖의 단과대 | 공지 | art / cst / culture / design / archi / teaching / law / kmu-cts | BV / CMS | 링크 | |
| 생활관 | 생활관 공지 | https://dormitory.kookmin.ac.kr/notice/notice/ | BV | 확인(+RSS) | 학사는 아니지만 재학생 생활 공지 |
| 정보통신처 | 일반공지 | https://kist.kookmin.ac.kr/kist_new/board/notice01.do | CMS | 링크 | 시스템 점검 등 |
| 여러 BV/CMS 사이트 | 국민대공지 > 학사공지 | 예: https://biz.kookmin.ac.kr/community/kookmin/academic/ , https://humanities.kookmin.ac.kr/humanities/notice/kmu_notice.do | BV/CMS | 링크 | **미러**. humanities 미러 링크의 `pid` 값(예: 12364)이 본교 글번호와 같은 범위라 본교 글번호를 재사용하는 것으로 보임(일치 여부는 미확인). 맞다면 중복 제거가 쉬움 |

## 경영학부 학생 기준 최소 출처 세트

1. 본교 공지 전체 목록: `www.kookmin.ac.kr/user/kmuNews/notice/index.do` (모든 분류를 한 목록으로 받고, 분류 라벨로 나눔)
   - **정정(3차 확인, `data-check.md` 1-2절)**: 전체 목록 앞쪽은 하위 게시판의 고정글뿐이고 일반글이 나오지 않는다. 본교는 하위 게시판 11개를 각각 수집해야 한다.
2. 경영대학 공지: `biz.kookmin.ac.kr/community/notice/rss` (RSS 하나로 경영대 학사·취업·국제교류·행사·장학을 받음. 분류는 상세 페이지나 `?sc=` 목록으로 매김)
3. 국제교류팀: `iat.kookmin.ac.kr/international/community/notice/rss`
4. 경력개발지원단(채용·인턴·비교과): **허가가 필요함.** robots 때문에 지금은 수집 불가
