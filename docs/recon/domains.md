# 공지 출처 도메인 정리표 (kookmin.ac.kr, 2026-10-09)

- 대상: `hosts.csv`의 공지 출처 성격 호스트 109개(본교·단과대·학과·대학원·부속기관·행정·사업단).
- 이 표를 위해 새로 보낸 요청은 없다. `hosts.csv`, `boards.csv`, 루트 페이지 제목, 이번 게시판 수집(작업 1) 결과와 그 페이지들의 메뉴 링크로 채웠다.
- 근거 표시: **[확인]** 앞 정찰이나 이번에 목록을 직접 받음 · **[메뉴]** 받은 페이지의 메뉴 링크로만 봄(요청 안 함) · **[이름]** 사이트 제목·호스트명으로 추정. 근거가 없으면 "미확인".
- 공지 게시판 URL 뒤의 "(메뉴)"는 메뉴 링크로만 확인하고 요청하지 않은 주소다. "미러"는 본교 공지를 다시 올리는 게시판이다.
- 엔진: SYWORKS(본교), board-v2(자체 PHP, 게시판마다 `/rss`), cms(cms.kookmin.ac.kr 멀티사이트), 기타, 미확인.

| 분류 | 호스트 수 | 학부생 공지 비중 높음 |
|---|---:|---:|
| 본교 | 13 | 1 |
| 단과대 | 21 | 14 |
| 학과 | 5 | 1 |
| 대학원 | 26 | 0 |
| 부속기관·행정 | 31 | 8 |
| 사업단 | 13 | 3 |
| 합계 | 109 | 27 |

## 본교 (13)

| 도메인 | 사이트 이름 | 담당 | 대표 URL | 공지 게시판 URL | 엔진 | 수집 상태 | 학부생 공지 비중 |
|---|---|---|---|---|---|---|---|
| 2030.kookmin.ac.kr | 중장기발전계획 KMU VISION 2035 | 학교 중장기 발전계획 소개 | https://2030.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 없음 — [이름] 사이트 제목 |
| 70.kookmin.ac.kr | 개교 70주년 기념 | 개교 70주년 기념 사이트 | https://70.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 없음 — [이름] 사이트 제목 |
| 80.kookmin.ac.kr | 개교 80주년 | 개교 80주년 기념 사이트 | https://80.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 없음 — [이름] 사이트 제목 |
| archive.kookmin.ac.kr | 미확인(제목 없음) | 미확인(기록물 아카이브 추정) | https://archive.kookmin.ac.kr/ | 미확인 | 미확인 | 수집 가능 | 미확인 — [이름] 호스트명만 |
| chinese.kookmin.ac.kr | 국민대학교 중문 사이트 | 중국어 학교 소개 | https://chinese.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 낮음 — [이름] 사이트 제목(외국어 소개 사이트) |
| english.kookmin.ac.kr | 국민대학교 영문 사이트 | 영어 학교 소개 | https://english.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 낮음 — [이름] 사이트 제목(외국어 소개 사이트) |
| fund.kookmin.ac.kr | 발전기금 | 발전기금 모금·기부 안내 | https://fund.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 없음 — [이름] 사이트 제목 |
| kmufund.kookmin.ac.kr | 미확인(서버 기본 페이지) | 내용 없음(WELCOME 페이지) | https://kmufund.kookmin.ac.kr/ | 미확인 | 기타(서버 기본/임시 페이지) | 수집 가능(내용 없음) | 없음 — [확인] 앞 정찰: 서버 기본 페이지 |
| kmuhistory.kookmin.ac.kr | Cyber역사관 | 학교 역사 자료 | https://kmuhistory.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 없음 — [이름] 사이트 제목 |
| kookmin.ac.kr | 국민대학교 대표 홈페이지(apex) | www로 리다이렉트만 함 | https://kookmin.ac.kr/ | 미확인 | SYWORKS | 수집 가능(www로 이동) | 없음 — [확인] 앞 정찰: 루트가 www로 이동 |
| playzone.kookmin.ac.kr | 미확인(제목 없음) | 미확인 | https://playzone.kookmin.ac.kr/ | 미확인 | 미확인 | 수집 가능 | 미확인 — [이름] 호스트명만 |
| webzine.kookmin.ac.kr | 웹진 uniK | 학교 웹진(소식·기사) | https://webzine.kookmin.ac.kr/ | 미확인 | 미확인 | 수집 가능 | 낮음 — [이름] 사이트 제목(기사형) |
| www.kookmin.ac.kr | 국민대학교 대표 홈페이지 | 학교 전체 공지(학사·장학·특강·공모·채용·행정 등 12개 하위 게시판), 목요특강, 교내행사 | https://www.kookmin.ac.kr/ | https://www.kookmin.ac.kr/user/kmuNews/notice/index.do<br>https://www.kookmin.ac.kr/user/kmuNews/notice/<3\|4\|5\|6\|7\|8\|9\|10\|11\|lbNoti\|16\|17>/index.do<br>https://www.kookmin.ac.kr/user/kmuNews/specBbs/thursdayLecture/index.do<br>https://www.kookmin.ac.kr/user/kmuNews/specBbs/schoolEvents/index.do | SYWORKS | 수집 가능(공지 경로 허용; 첨부 저장소 등 일부 경로 Disallow) | 높음 — [확인] 15개 게시판 중 학생 대상 아님은 교내채용·교원채용·대학원입학 3개 |

## 단과대 (21)

| 도메인 | 사이트 이름 | 담당 | 대표 URL | 공지 게시판 URL | 엔진 | 수집 상태 | 학부생 공지 비중 |
|---|---|---|---|---|---|---|---|
| archi.kookmin.ac.kr | 건축대학 | 건축대학 공지(강연·포럼·학사·수상 소식)와 강연·세미나·행사 | https://archi.kookmin.ac.kr/ | https://archi.kookmin.ac.kr/life/notice/<br>https://archi.kookmin.ac.kr/life/activity/(메뉴) | board-v2 | 수집 가능 | 높음 — [확인] 대학공지 20행 대부분 학생 대상 강연·학사 |
| art.kookmin.ac.kr | 예술대학 | 예술대학 공지(외부 공모전·전시·행사 홍보 중심) | https://art.kookmin.ac.kr/ | https://art.kookmin.ac.kr/community/notice/<br>https://art.kookmin.ac.kr/community/event/(행사안내, 메뉴) | board-v2 | 수집 가능 | 높음 — [확인] 대학공지 19행 중 [홍보]·[공모] 15건이 학생 대상 외부 홍보 |
| auto.kookmin.ac.kr | 자동차모빌리티대학 | 자동차모빌리티대학 학사·프로그램 공지, 취업 게시판 | https://auto.kookmin.ac.kr/ | https://auto.kookmin.ac.kr/board/notice/<br>https://auto.kookmin.ac.kr/board/jobs/ | board-v2 | 수집 가능 | 높음 — [확인] 학사공지 20행 모두 학생 대상. 취업 게시판은 2025-10 이후 갱신 없음 |
| biz.kookmin.ac.kr | 경영대학 | 경영대학 소속 학부(경영학부·경영정보학부·기업경영학부·AI빅데이터융합경영학과·회계세무학과 등)의 학사·취업·국제교류·행사·장학 공지, 본교 공지 미러 | https://biz.kookmin.ac.kr/ | https://biz.kookmin.ac.kr/community/notice/ (분류 sc=296~300)<br>https://biz.kookmin.ac.kr/community/kookmin/academic/ 외 7개(본교 미러) | board-v2 | 수집 가능(/undergraduate/school/* 만 Disallow) | 높음 — [확인] 경영대 공지 첫 페이지 39행 모두 학부생 대상(학사 고정공지 29, 취업 10) |
| cs.kookmin.ac.kr | 소프트웨어융합대학 | 소프트웨어융합대학 학사·장학·취업·특강/행사 공지 | https://cs.kookmin.ac.kr/ | https://cs.kookmin.ac.kr/news/notice/<br>https://cs.kookmin.ac.kr/news/scholarship/<br>https://cs.kookmin.ac.kr/news/jobs/<br>https://cs.kookmin.ac.kr/news/event/ | board-v2 | 수집 가능 | 높음 — [확인] 4개 게시판 모두 학부생 대상 |
| cst.kookmin.ac.kr | 과학기술대학 | 과학기술대학 단과대 공지(학과별 분류)와 본교 공지 미러 | https://cst.kookmin.ac.kr/ | https://cst.kookmin.ac.kr/community/notice/<br>https://cst.kookmin.ac.kr/community/<academic\|administration\|scholarship\|special_lecture\|job/recruit\|job/suburb\|library>/(메뉴, 미러 추정) | board-v2 | 수집 가능 | 높음 — [확인] 단과대학공지 19행 모두 학생 대상 |
| culture.kookmin.ac.kr | 교양대학 | 교양 교육과정·글말교실 등 교양 프로그램 공지 | https://culture.kookmin.ac.kr/ | https://culture.kookmin.ac.kr/community/notice/<br>https://culture.kookmin.ac.kr/community/kookmin/*(본교 미러, 메뉴) | board-v2 | 수집 가능 | 높음 — [확인] 교양대학 공지 10행 모두 학생 대상(최신 글 날짜는 목록에 없음) |
| design.kookmin.ac.kr | 조형대학 | 조형대학 소식·공지와 본교 공지 미러 | https://design.kookmin.ac.kr/ | https://design.kookmin.ac.kr/sangsang/notice/(자체 공지사항, 메뉴)<br>https://design.kookmin.ac.kr/community/news/(조형대소식, 메뉴)<br>https://design.kookmin.ac.kr/community/notice/(본교 학사 미러) | board-v2 | 수집 가능 | 높음 — [확인] boards.csv의 공지 URL은 본교 학사 미러. 자체 게시판은 미요청 |
| en-art.kookmin.ac.kr | 예술대학 영문 | 예술대학 영문 소개 | https://en-art.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 낮음 — [이름] 사이트 제목(영문 소개) |
| en-design.kookmin.ac.kr | 조형대학 영문 | 조형대학 영문 소개 | https://en-design.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 낮음 — [이름] 사이트 제목(영문 소개) |
| eng-old.kookmin.ac.kr | 공과대학(구 사이트) | 공과대학 구 홈페이지 | https://eng-old.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 낮음 — [이름] 호스트명 eng-old(현행은 engineering) |
| engineering.kookmin.ac.kr | 공과대학 | 공과대학 학사·국제교류·인턴 공지, 세미나·채용·장학 게시판, 본교 공지 미러 | https://engineering.kookmin.ac.kr/ | https://engineering.kookmin.ac.kr/engineering/etc-board/eng-notice.do<br>https://engineering.kookmin.ac.kr/engineering/etc-board/board06.do(세미나·특강, 미요청)<br>https://engineering.kookmin.ac.kr/engineering/etc-board/board08.do(채용, 미요청)<br>https://engineering.kookmin.ac.kr/engineering/intro/notification_scholarship.do(공대 장학, 메뉴)<br>https://engineering.kookmin.ac.kr/engineering/etc-board/board07.do(본교 학사 미러)<br>https://engineering.kookmin.ac.kr/engineering/etc-board/notification_other_scholarship.do(본교 전체 미러) | cms | 수집 가능 | 높음 — [확인] 공대 공지 11행 모두 학부 학사·국제교류·인턴 |
| humanities.kookmin.ac.kr | 글로벌인문·지역대학 | 단과대 공지와 학부(과)별 공지(한국어문·영어영문·중어중문·한국역사), 채용·교직 공지, 본교 공지 미러 | https://humanities.kookmin.ac.kr/ | https://humanities.kookmin.ac.kr/humanities/notice/notice_college.do<br>https://humanities.kookmin.ac.kr/humanities/notice/notice_<korea\|english\|china\|history>.do<br>https://humanities.kookmin.ac.kr/humanities/notice/recruitment.do(메뉴)<br>https://humanities.kookmin.ac.kr/humanities/notice/teaching.do(메뉴)<br>https://humanities.kookmin.ac.kr/humanities/notice/kmu_notice.do 외 2개(본교 미러) | cms | 수집 가능 | 높음 — [확인] 단과대 공지 16행 모두 학부생 대상 |
| kibs.kookmin.ac.kr | KIBS | 미확인(경영 관련 국제 과정 추정) | https://kibs.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 미확인 — [이름] 사이트 제목 'KIBS'만 |
| kmu-cts.kookmin.ac.kr | 미래융합대학 | 미래융합대학(성인 학습자 대상 단과대 추정) 공지·학사일정 | https://kmu-cts.kookmin.ac.kr/ | https://kmu-cts.kookmin.ac.kr/kmu-cts/etc/sitemap016.do(메뉴)<br>https://kmu-cts.kookmin.ac.kr/kmu-cts/etc-board/board01.do·board04.do(메뉴) | cms | 수집 가능 | 미확인 — [확인] boards.csv URL은 학사일정 페이지였고 공지 게시판은 미요청 |
| kyungsang.kookmin.ac.kr | 경상대학 | 경상대학 학사·행사·장학·국제교류 공지와 취업·진로 공지 | https://kyungsang.kookmin.ac.kr/ | https://kyungsang.kookmin.ac.kr/community/board/notice/<br>https://kyungsang.kookmin.ac.kr/jobs/?sc=308 (진로 sc=309) | board-v2 | 수집 가능 | 높음 — [확인] 대학공지 분류 4개 모두 학부 대상 |
| law.kookmin.ac.kr | 법과대학 | 법과대학 학사·장학·특강·공모전 공지, 취업/공모전 공지 | https://law.kookmin.ac.kr/ | https://law.kookmin.ac.kr/law/etc-board/notice01.do<br>https://law.kookmin.ac.kr/law/etc-board/notice03.do(취업/공모전, 메뉴) | cms | 수집 가능 | 높음 — [확인] 법대 공지 25행 대부분 학부 학사·장학 |
| social.kookmin.ac.kr | 사회과학대학 | 사회과학대학 단과대 공지(글 적음)와 본교 공지 미러(채용·특강·장학) | https://social.kookmin.ac.kr/ | https://social.kookmin.ac.kr/social/menu/social_notice.do<br>https://social.kookmin.ac.kr/social/promo/job001.do(본교 교내채용 미러)<br>https://social.kookmin.ac.kr/social/promo/<job002\|job003\|scholarship\|kmunotice>.do(메뉴, 미러 추정) | cms | 수집 가능 | 높음 — [확인] 자체 공지는 2건뿐이고 나머지는 본교 미러 |
| sport.kookmin.ac.kr | 체육대학 | 체육대학 공지(추정) | https://sport.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 미확인 — [이름] 사이트 제목. 게시판 미확인 |
| teaching.kookmin.ac.kr | 교직과정부 | 교직이수·교육봉사·학교현장실습 공지 | https://teaching.kookmin.ac.kr/ | https://teaching.kookmin.ac.kr/introduce/notice/ | board-v2 | 수집 가능 | 높음 — [확인] 13행 모두 교직이수 학부생 대상 |
| www.cs.kookmin.ac.kr | 소프트웨어융합대학(www) | cs로 JS 리다이렉트 | https://www.cs.kookmin.ac.kr/ | 미확인 | 미확인 | 수집 가능(cs로 이동) | 없음 — [확인] 앞 정찰: JS 리다이렉트만 함 |

## 학과 (5)

| 도메인 | 사이트 이름 | 담당 | 대표 URL | 공지 게시판 URL | 엔진 | 수집 상태 | 학부생 공지 비중 |
|---|---|---|---|---|---|---|---|
| ee.kookmin.ac.kr | 전자공학부 | 전자공학부 학부공지·취업정보·교내외경진대회 | https://ee.kookmin.ac.kr/ | https://ee.kookmin.ac.kr/community/board/notice/<br>https://ee.kookmin.ac.kr/community/board/ee_recruit/<br>https://ee.kookmin.ac.kr/community/board/contest/ | board-v2 | 수집 가능 | 높음 — [확인] 3개 게시판 모두 학부생 대상 |
| hat.kookmin.ac.kr | 인문기술융합학부 | 인문기술융합학부 소개·공지(추정) | https://hat.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 미확인 — [이름] 사이트 제목. 게시판 미확인 |
| kmusoc.kookmin.ac.kr | 사회학과 | 사회학과 소개·게시판 | https://kmusoc.kookmin.ac.kr/ | https://kmusoc.kookmin.ac.kr/kmusoc/etc-board/board04.do(차단 안내로 이동) | cms | 일부 차단(게시판이 '웹서비스 차단 안내'로 리다이렉트) | 미확인 — [확인] 게시판 요청이 보안정책 차단 페이지로 이동 |
| paap.kookmin.ac.kr | 행정학과 | 행정학과 공지(학부·대학원)·학과 소식·취업정보 | https://paap.kookmin.ac.kr/ | https://paap.kookmin.ac.kr/paap/notice/notice.do(학과 공지, 메뉴)<br>https://paap.kookmin.ac.kr/paap/news/news01.do(학과 소식)<br>https://paap.kookmin.ac.kr/paap/recruit/recruit02.do(취업진로정보, 메뉴) | cms | 수집 가능 | 미확인 — [확인] 받은 것은 소식 갤러리뿐. 공지 게시판은 미요청 |
| polisci.kookmin.ac.kr | 정치외교학과 | 정치외교학과 공지·국민대 공지 미러·학과 소식 | https://polisci.kookmin.ac.kr/ | https://polisci.kookmin.ac.kr/polisci/etc-board/board02.do(학과 공지, 메뉴)<br>https://polisci.kookmin.ac.kr/polisci/community/notice001.do(2023 이후 갱신 없음)<br>https://polisci.kookmin.ac.kr/polisci/etc-board/board01.do(국민대 공지 미러 추정, 메뉴) | cms | 수집 가능 | 미확인 — [확인] 받은 notice001은 2023-07 이후 글 없음. 현행 게시판은 미요청 |

## 대학원 (26)

| 도메인 | 사이트 이름 | 담당 | 대표 URL | 공지 게시판 URL | 엔진 | 수집 상태 | 학부생 공지 비중 |
|---|---|---|---|---|---|---|---|
| aisw.cs.kookmin.ac.kr | AI·SW대학원 | AI·SW대학원 소개(Cloudflare Pages) | https://aisw.cs.kookmin.ac.kr/ | 미확인 | 기타(외부 Cloudflare Pages) | 미확인(외부 호스팅, 루트만 확인) | 없음 — [이름] 대학원 |
| bit.kookmin.ac.kr | 비즈니스IT대학원 | 비즈니스IT대학원(추정: 경영정보 계열 대학원) | https://bit.kookmin.ac.kr/ | 미확인 | 미확인 | 수집 가능 | 없음 — [이름] 대학원 |
| edu.kookmin.ac.kr | 교육대학원 | 교육대학원 공지(추정) | https://edu.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 없음 — [이름] 대학원 |
| gds.kookmin.ac.kr | 일반대학원 | 일반대학원 입학·장학·논문·수강 공지와 대학원 학과별 게시판 | https://gds.kookmin.ac.kr/ | https://gds.kookmin.ac.kr/information/notice/<br>https://gds.kookmin.ac.kr/information/epartmentnotice/ | board-v2 | 수집 가능 | 없음 — [확인] 두 게시판 모두 대학원생 대상 |
| gdse.kookmin.ac.kr | 일반대학원 영문 | 일반대학원 영문 사이트 | https://gdse.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 없음 — [이름] 대학원 |
| gpu.kookmin.ac.kr | 글로벌평화·통일대학원 | 대학원 공지(추정) | https://gpu.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [이름] 대학원 |
| grad.kookmin.ac.kr | 미확인(서버 기본 페이지) | 내용 없음(WELCOME 페이지) | https://grad.kookmin.ac.kr/ | 미확인 | 기타(서버 기본/임시 페이지) | 수집 가능(내용 없음) | 없음 — [확인] 앞 정찰: 서버 기본 페이지 |
| gsa.kookmin.ac.kr | 건축전문대학원 | 대학원 공지(추정) | https://gsa.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [이름] 대학원 |
| gsaek.kookmin.ac.kr | 자동차모빌리티대학원 | 대학원 공지(추정) | https://gsaek.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [이름] 대학원 |
| gsai.kookmin.ac.kr | AI·SW대학원 | AI·SW대학원 소개·공지(추정) | https://gsai.kookmin.ac.kr/ | 미확인 | 기타(Astro) | 수집 가능 | 없음 — [이름] 대학원 |
| gsaik.kookmin.ac.kr | 자동차산업대학원 | 대학원 공지(추정) | https://gsaik.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 없음 — [이름] 대학원 |
| gsam.kookmin.ac.kr | 자동차모빌리티대학원 | 대학원 공지(추정) | https://gsam.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [이름] 대학원 |
| gsd-cn.kookmin.ac.kr | 디자인대학원(중문) | 디자인대학원 중문 소개 | https://gsd-cn.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [이름] 대학원 |
| gsd-en.kookmin.ac.kr | 디자인대학원(영문) | 디자인대학원 영문 소개 | https://gsd-en.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [이름] 대학원 |
| gsd.kookmin.ac.kr | 디자인대학원 | 대학원 공지(추정) | https://gsd.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [이름] 대학원 |
| gsge.kookmin.ac.kr | 글로벌창업벤처대학원 | 대학원 공지(추정) | https://gsge.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [이름] 대학원 |
| gspa.kookmin.ac.kr | 행정대학원 | 대학원 공지(추정) | https://gspa.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [이름] 대학원 |
| gspl.kookmin.ac.kr | 정치대학원 | 대학원 공지(추정) | https://gspl.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 없음 — [이름] 대학원 |
| ifl.kookmin.ac.kr | 법무대학원 | 대학원 공지(추정) | https://ifl.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [이름] 대학원 |
| mba-cn.kookmin.ac.kr | 경영대학원(중문) | 경영대학원 중문 소개 | https://mba-cn.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [이름] 대학원 |
| mba.kookmin.ac.kr | 경영대학원 | 경영대학원 학사·입학 공지 | https://mba.kookmin.ac.kr/ | https://mba.kookmin.ac.kr/mba/main/notice.do | cms | 수집 가능 | 없음 — [확인] 16행 모두 경영대학원 대상 |
| ogs.kookmin.ac.kr | 아시아올림픽대학원 | 대학원 공지(추정) | https://ogs.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 없음 — [이름] 대학원 |
| sports.kookmin.ac.kr | 스포츠산업대학원 | 대학원 공지(추정) | https://sports.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 없음 — [이름] 대학원 |
| swgs.kookmin.ac.kr | 소프트웨어융합대학원 | 소프트웨어융합대학원 학사·행사 공지 | https://swgs.kookmin.ac.kr/ | https://swgs.kookmin.ac.kr/swgs/notice/notice.do | cms | 수집 가능 | 없음 — [확인] 12행 모두 대학원 대상 |
| ted.kookmin.ac.kr | 테크노디자인전문대학원 | 대학원 공지(추정) | https://ted.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [이름] 대학원 |
| totalart.kookmin.ac.kr | 종합예술대학원 | 대학원 공지(추정) | https://totalart.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 없음 — [이름] 대학원 |

## 부속기관·행정 (31)

| 도메인 | 사이트 이름 | 담당 | 대표 URL | 공지 게시판 URL | 엔진 | 수집 상태 | 학부생 공지 비중 |
|---|---|---|---|---|---|---|---|
| admission.kookmin.ac.kr | 입학처 | 대학 입학 공지 | https://admission.kookmin.ac.kr/ | https://admission.kookmin.ac.kr/helper/notice.php | 미확인 | 차단(robots 전체 Disallow) | 없음 — [이름] 입학 지원자 대상 |
| career.kookmin.ac.kr | 경력개발지원단 | 채용·인턴·비교과(교육프로그램)·대학일자리플러스센터 공지 | https://career.kookmin.ac.kr/ | https://career.kookmin.ac.kr/ko/education/notice 외 8개 | 기타(iModule) | 차단(robots가 루트만 허용) | 높음 — [메뉴] 앞 정찰: 루트 위젯에 학생 대상 채용·비교과 글 |
| cieek.kookmin.ac.kr | 공학교육혁신센터 | 공학인증과 공학계열 교내·교외 활동(캠프·경진대회) 공지 | https://cieek.kookmin.ac.kr/ | https://cieek.kookmin.ac.kr/community/notice/ | board-v2 | 수집 가능 | 높음 — [확인] 14행 모두 학부생 대상(최신 2026-08-03) |
| circ.kookmin.ac.kr | 중국인문사회연구소 | 연구소 소식 | https://circ.kookmin.ac.kr/ | 미확인 | 기타(XpressEngine) | 수집 가능 | 없음 — [이름] 연구소 |
| cms.kookmin.ac.kr | CMS 홈페이지 | cms 멀티사이트 공용 서버 홈 | https://cms.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [확인] 앞 정찰: CMS 홈 |
| ctl.kookmin.ac.kr | 교수학습개발센터 | 학습법·튜터링 등 교수학습 지원 공지 | https://ctl.kookmin.ac.kr/ | https://ctl.kookmin.ac.kr/ko/elearning/notice | 기타(iModule) | 차단(robots가 루트만 허용) | 높음 — [이름] 센터 성격 + 본교 학사공지의 [교수학습개발센터] 글 |
| dia.kookmin.ac.kr | 디지털AI혁신센터 | 디지털·AI 교육 지원(추정) | https://dia.kookmin.ac.kr/ | 미확인 | 기타(Vite/React SPA) | 수집 가능 | 미확인 — [이름] 센터. React SPA |
| dorm.kookmin.ac.kr | 미확인(서버 기본 페이지) | 내용 없음(WELCOME 페이지) | https://dorm.kookmin.ac.kr/ | 미확인 | 기타(서버 기본/임시 페이지) | 수집 가능(내용 없음) | 없음 — [확인] 앞 정찰: 서버 기본 페이지 |
| dormitory.kookmin.ac.kr | 생활관 | 생활관 입실·점호·모집·식당 공지 | https://dormitory.kookmin.ac.kr/ | https://dormitory.kookmin.ac.kr/notice/notice/ | board-v2 | 수집 가능 | 높음 — [확인] 16행 모두 생활관생(학생) 대상 |
| holdings.kookmin.ac.kr | KMU Holdings(기술지주) | 기술지주회사 소개 | https://holdings.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 없음 — [이름] 사이트 제목 |
| iat.kookmin.ac.kr | 국제교류팀 | 교환·방문학생, 해외 장학, 외국인 입학 공지와 본교 공지 미러 | https://iat.kookmin.ac.kr/ | https://iat.kookmin.ac.kr/international/community/notice/<br>https://iat.kookmin.ac.kr/admission/community/notice/(외국인 입학)<br>https://iat.kookmin.ac.kr/international/community/kookmin/academic/(본교 미러) | board-v2 | 수집 가능 | 높음 — [확인] 국제교류 공지 12행 모두 재학생 대상(외국인 입학 게시판은 제외 대상) |
| iie.kookmin.ac.kr | 국제교육원 | 미확인(어학·외국인 교육 추정) | https://iie.kookmin.ac.kr/ | 미확인 | 미확인 | 차단(robots 전체 Disallow) | 미확인 — 미요청 |
| innovation.kookmin.ac.kr | 대학혁신추진단 | 대학혁신지원사업 공지 | https://innovation.kookmin.ac.kr/ | https://innovation.kookmin.ac.kr/board/notice/ | board-v2 | 수집 가능 | 없음 — [확인] 최신 글 2023-05-15(갱신 중단) |
| kcrf.kookmin.ac.kr | 공동기기원 | 연구 기기 공동 이용 | https://kcrf.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 낮음 — [이름] 연구 지원 기관 |
| kist.kookmin.ac.kr | 정보통신처 | 정보서비스 점검·소프트웨어 배포·무선랜 안내 | https://kist.kookmin.ac.kr/ | https://kist.kookmin.ac.kr/kist_new/board/notice01.do | cms | 수집 가능 | 높음 — [확인] 15행 모두 학생 포함 전 구성원 대상(생활·기타 성격) |
| kmcounsel.kookmin.ac.kr | 학생생활상담센터 | 상담 프로그램(또래상담 등)·뉴스레터 공지 | https://kmcounsel.kookmin.ac.kr/ | https://kmcounsel.kookmin.ac.kr/kmcounsel/board/notice.do | cms | 수집 가능 | 높음 — [확인] 10행 모두 학생 대상 |
| kmucoop.kookmin.ac.kr | 생활협동조합 | 생협 매장·복지 안내(추정) | https://kmucoop.kookmin.ac.kr/ | 미확인 | 기타(NBS 게시판) | 수집 가능 | 미확인 — [이름] 생협. 게시판 미확인 |
| legalcc.kookmin.ac.kr | 법률상담센터/인권센터 | 법률상담·인권 상담 안내 | https://legalcc.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 낮음 — [이름] 상담 기관 |
| legalri.kookmin.ac.kr | 법학연구소 | 연구소 소식 | https://legalri.kookmin.ac.kr/ | 미확인 | 미확인 | 수집 가능 | 없음 — [이름] 연구소 |
| lib.kookmin.ac.kr | 성곡도서관 | 도서관 이용·휴관·이용교육(비교과) 공지 | https://lib.kookmin.ac.kr/ | https://lib.kookmin.ac.kr/library-guide/notice/<번호>(글)<br>https://www.kookmin.ac.kr/user/kmuNews/notice/lbNoti/index.do(본교 미러 목록) | 기타(Pyxis) | 수집 가능(JS 렌더링; 목록은 본교 미러로) | 높음 — [확인] 본교 도서관 공지 미러 10행 모두 학생 대상 |
| lifelong.kookmin.ac.kr | 미래인재교육원 | 평생교육 과정 공지(일반인 대상 추정) | https://lifelong.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능(/c*s/ 만 Disallow) | 낮음 — [이름] + 본교 특강공지의 [미래인재교육원] 강좌 2건 |
| lifelonghak.kookmin.ac.kr | 미래인재교육원(학점은행 추정) | 평생교육 과정(추정) | https://lifelonghak.kookmin.ac.kr/ | 미확인 | 미확인 | 수집 가능 | 낮음 — [이름] 호스트명 |
| media.kookmin.ac.kr | 미확인(언론 CMS) | 학교 언론(방송·영자 매체 추정) | https://media.kookmin.ac.kr/ | 미확인 | 기타(외부 엔디소프트) | 미확인(외부 호스팅, 미요청) | 낮음 — [이름] CNAME ndsoftnews |
| museum.kookmin.ac.kr | 명원박물관 | 박물관 전시·체험 행사 | https://museum.kookmin.ac.kr/ | 미확인 | board-v2 | 수집 가능 | 낮음 — [이름] + 본교 교내행사 목록의 명원박물관 행사 |
| ocw.kookmin.ac.kr | 국민대학교 OCW | 공개 강의 | https://ocw.kookmin.ac.kr/ | 미확인 | 미확인 | 수집 가능 | 없음 — [이름] 사이트 제목 |
| press.kookmin.ac.kr | 미확인(언론 CMS) | 학교 신문(추정) | https://press.kookmin.ac.kr/ | 미확인 | 기타(외부 엔디소프트) | 미확인(외부 호스팅, 미요청) | 낮음 — [이름] CNAME ndsoftnews |
| research.kookmin.ac.kr | 산학협력단 | 연구행정·연구비·공모사업 공지 | https://research.kookmin.ac.kr/ | https://research.kookmin.ac.kr/information/notice/<br>https://research.kookmin.ac.kr/information/application/ | board-v2 | 수집 가능 | 낮음 — [확인] 연구자·기관 대상 글이 대부분 |
| rnd.kookmin.ac.kr | 미확인(서버 기본 페이지) | 내용 없음(WELCOME 페이지) | https://rnd.kookmin.ac.kr/ | 미확인 | 기타(서버 기본/임시 페이지) | 수집 가능(내용 없음) | 없음 — [확인] 앞 정찰: 서버 기본 페이지 |
| rndkcrf.kookmin.ac.kr | 미확인(서버 기본 페이지) | 내용 없음(WELCOME 페이지) | https://rndkcrf.kookmin.ac.kr/ | 미확인 | 기타(서버 기본/임시 페이지) | 수집 가능(내용 없음) | 없음 — [확인] 앞 정찰: 서버 기본 페이지 |
| rule.kookmin.ac.kr | 미확인(제목 없음) | 규정집(호스트명 기준 추정) | https://rule.kookmin.ac.kr/ | 미확인 | 미확인 | 수집 가능 | 없음 — [이름] 호스트명 |
| startup.kookmin.ac.kr | 창업지원단(창업교육센터) | 창업 프로그램·창업정보 공지와 행사 달력 | https://startup.kookmin.ac.kr/ | https://startup.kookmin.ac.kr/board/notice/<br>https://startup.kookmin.ac.kr/board/event/(달력형) | board-v2 | 수집 가능 | 낮음 — [확인] 공지 최신 글 2022-08-29(갱신 중단) |

## 사업단 (13)

| 도메인 | 사이트 이름 | 담당 | 대표 URL | 공지 게시판 URL | 엔진 | 수집 상태 | 학부생 공지 비중 |
|---|---|---|---|---|---|---|---|
| auto-contest.kookmin.ac.kr | 자율주행 경진대회 | 경진대회 행사 사이트(Google Sites) | https://auto-contest.kookmin.ac.kr/ | 미확인 | 기타(외부 Google Sites) | 미확인(외부 호스팅, 루트만 확인) | 낮음 — [이름] 행사 사이트 |
| bk21-auto.kookmin.ac.kr | 미래자동차 모빌리티 혁신인재 교육연구단(BK21) | 대학원 BK21 교육연구단 소식 | https://bk21-auto.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [이름] 대학원 BK21 |
| bk21silk.kookmin.ac.kr | 미확인(BK21 추정) | 미확인 | https://bk21silk.kookmin.ac.kr/ | 미확인 | 미확인 | 차단(robots.txt 403) | 미확인 — 앞 정찰에서 403 |
| capstone.kookmin.ac.kr | 캡스톤디자인 | 캡스톤디자인 과제·경진대회(추정) | https://capstone.kookmin.ac.kr/ | 미확인 | 기타(GnuBoard) | 일부 차단(/cor, /dat, /syner Disallow; 로그인 위젯) | 미확인 — [이름] 게시판 미확인 |
| coss.kookmin.ac.kr | 미래자동차사업단 | 미래자동차 비교과(Skill-up)·경진대회·수강 공지 | https://coss.kookmin.ac.kr/ | https://coss.kookmin.ac.kr/fvedu/community/notice.do | cms | 수집 가능 | 높음 — [확인] 13행 모두 학생 대상 |
| fis.kookmin.ac.kr | 정보보안 교육연구단(BK21) | 대학원 BK21 교육연구단 소식 | https://fis.kookmin.ac.kr/ | 미확인 | cms | 수집 가능 | 없음 — [이름] 대학원 BK21 |
| k-startrack.kookmin.ac.kr | K-StarTrack(온라인 현장실습) | 현장실습 공고·신청(추정) | https://k-startrack.kookmin.ac.kr/ | https://k-startrack.kookmin.ac.kr/ | 기타(iModule) | 차단(robots가 루트만 허용) | 높음 — [이름] 현장실습 시스템 |
| kssm.kookmin.ac.kr | K*-스마트멘토 | 멘토링 신청 시스템 | https://kssm.kookmin.ac.kr/ | 미확인 | 기타(Vue SPA) | 로그인 필요 | 미확인 — [확인] 앞 정찰: 루트가 로그인 화면 |
| linc.kookmin.ac.kr | LINC 3.0 사업단 | 산학협력·창업·현장실습·캡스톤 공지 | https://linc.kookmin.ac.kr/ | https://linc.kookmin.ac.kr/main/menu?gc=605XOAS<br>https://linc.kookmin.ac.kr/main/menu?gc=482JLTD(프로그램 신청, 로그인) | 기타(linc/rise 자체 CMS) | 수집 가능(프로그램 신청은 로그인) | 낮음 — [확인] 최신 글 2025-07-07(사업 종료 추정) |
| rise.kookmin.ac.kr | 앵커사업단(구 RISE사업단) | 지역혁신 사업 소식(보도자료성) | https://rise.kookmin.ac.kr/ | https://rise.kookmin.ac.kr/main/menu?gc=1167FYHO | 기타(linc/rise 자체 CMS) | 수집 가능 | 낮음 — [확인] 최신 글 2024-08-12. 사업 공지는 본교 특강공지에 [앵커사업단]으로 올라옴 |
| software.kookmin.ac.kr | SW중심대학사업단 | SW중심대학 사업의 프로그램·학생지원·산학협력 공지 | https://software.kookmin.ac.kr/ | https://software.kookmin.ac.kr/software/bulletin/notice.do | cms | 수집 가능 | 높음 — [확인] 11행 모두 학부생 대상 |
| softwarecontest.kookmin.ac.kr | 미확인(Google Sites) | SW 경진대회 사이트(호스트명 기준 추정) | https://softwarecontest.kookmin.ac.kr/ | 미확인 | 기타(외부 Google Sites) | 미확인(외부 호스팅, 미요청) | 미확인 — [이름] 호스트명 |
| sw4all.kookmin.ac.kr | 미확인(Google Sites) | SW 교육 사이트(호스트명 기준 추정) | https://sw4all.kookmin.ac.kr/ | 미확인 | 기타(외부 Google Sites) | 미확인(외부 호스팅, 미요청) | 미확인 — [이름] 호스트명 |
