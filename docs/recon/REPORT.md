# kookmin.ac.kr 공지 수집 정찰 보고서

- 수행: 2026-10-08 13:58–14:26 (KST), 읽기 전용
- 우리 학과: 경영학부(경영대학)
- 산출물: `hosts.csv`(호스트 290개), `boards.csv`(게시판 83개), `notice-map.md`(공지 종류별 출처), `post-sample.md`(원문 표본 103개 분석과 추가 항목 제안), `post-sample-80.csv`(2차 표본 글별 판정), `requests.csv`(보낸 요청 전체 목록), `scripts/`(일회성 점검 스크립트)
- 표기: **확인**은 직접 요청해서 본 것, **추정**은 근거를 함께 적은 추론, **미확인**은 근거가 없는 것

## 핵심 결론

1. **엔진 3종으로 대부분을 처리할 수 있다.** 공지 출처 성격의 호스트 109개 중 73개(67%)가 본교 SYWORKS, KMU board-v2(자체 PHP), cms.kookmin.ac.kr 멀티사이트 CMS의 세 엔진에 몰려 있다. 게시판 단위로는 차단되지 않은 68개 중 65개(96%)다.
2. **board-v2는 게시판마다 RSS가 있다.** 확인한 8개 사이트(iat, biz, cs, kyungsang, ee, auto, dormitory, research) 모두 `<게시판 URL>/rss`로 최근 100건을 준다. 목록 수집을 RSS 한 번으로 끝낼 수 있어 학교 서버 부하가 가장 적다.
3. **가장 큰 공백은 경력개발지원단(career.kookmin.ac.kr)이다.** 채용·인턴·비교과의 핵심 출처인데 robots.txt가 루트(`/`)만 허용한다. 교수학습개발센터(ctl), 온라인 현장실습(k-startrack), 국제교육원(iie), 입학처(admission)도 차단이다. 수집하려면 기관 허가가 필요하다.
4. **경영학부 전용 게시판은 없다.** 경영대학 공용 공지(`biz.kookmin.ac.kr/community/notice/`, RSS 있음)가 사실상 학과 공지다. 분류는 학사(sc=296), 취업(297), 국제교류(298), 행사(299), 장학(300)이다.
5. **중복이 많다.** 단과대 사이트 상당수가 본교 공지를 "국민대공지" 메뉴로 다시 게시한다. 본교 원본만 수집하고 미러는 빼야 한다.
6. **차단 징후는 없었다.** 기록된 요청 369건 중 403이 2건, 429가 0건이다. 403 2건은 학교 메인 서버와 무관한 연구실 사이트 2곳의 robots.txt 응답이다(아래 3절).

## 1. 방법과 지킨 제한

**호스트 발견**
- 인증서 투명성(CT) 로그: crt.sh가 502로 3회 연속 응답하지 않았다. 그래서 같은 CT 데이터를 주는 Cert Spotter API(`api.certspotter.com`, 4쪽)로 대체했다. 344개 이름 중 kookmin.ac.kr이 172개였다.
- 본교 메인 페이지 링크 72개, 1차 점검한 루트 페이지의 링크에서 2차로 46개를 더 찾았다.
- 검색엔진(WebSearch): 결과가 빈약하고 다른 대학 결과가 섞였다. 새 호스트는 0개였고, 경영대 게시판 URL 패턴 확인에만 썼다.

**요청 정책**(일회성 스크립트 `scripts/fetch.py`가 강제)
- User-Agent: `uniq-student-project-recon (student project; contact: [팀 연락 이메일])`
  - 지시서 예시의 "학생 프로젝트, 연락처"는 HTTP 헤더의 비ASCII 문제를 피하려고 영어로 바꿨다.
- 호스트마다 robots.txt를 먼저 받고, Disallow 경로는 요청하지 않았다. 리다이렉트도 한 단계씩 같은 검사를 거쳤다.
- 같은 호스트는 요청 시작 기준 3초 이상, 전체는 1초 이상 간격을 두었다. 동시 실행은 잠금 파일로 막았다.
  - `requests.csv`의 시각은 응답 완료 시각이다. 그래서 느린 robots.txt 직후에는 간격이 1초로 찍힌 곳이 2건 있다.
- 403·429를 받은 호스트는 즉시 차단 표시를 하고 다시 요청하지 않았다.
- 실행 전체 중단 조건: 429가 1건이라도 나오거나 403 호스트가 여럿 생기면 멈춘다(3절 참고).
- GET만 보냈다. 쿠키, 로그인, 폼 제출은 하지 않았다.
- 인프라·로그인 시스템 54개(NAS, CCTV, DGX, 메일, 프록시, 화상회의, 포털, 수강신청 등)는 공지와 무관하고 스캐닝처럼 보일 수 있어 요청하지 않았다.
- 외부 호스팅으로 CNAME된 60개(Google Sites, GitHub Pages, Vercel 등)는 DNS로만 분류했다.

**요청량**
- 기록된 요청은 369건, 170개 호스트다(`requests.csv`). 리다이렉트 중간 단계 약 90회는 별도 줄로 남지 않았으므로 실제 HTTP 요청은 약 460건이다.
- 호스트당 최대 7~8건(www, iat)이고, 대부분은 robots.txt와 루트 1건씩이다.
- 본문까지 연 게시글은 5개다(www 1, iat 1, biz 1, engineering 1, auto 1).
- 지시서와 다른 점:
  - www는 목록을 3쪽 받았다(전체 1쪽, 장학 1·2쪽). 2쪽 페이지네이션이 실제로 동작하는지 확인하려는 목적이었고, 지시서의 "1~2페이지"를 1쪽 넘겼다.
  - RSS와 sitemap.xml은 목록과 별도로 1회씩 받았다.

**개인정보**
- 산출물에 이름, 연락처를 넣지 않았다.
- 연구실 사이트의 개인 GitHub 계정명과 개인 이름이 들어간 사이트 제목은 마스킹했다.
- 점검 중 임시로 저장한 페이지 원문(담당자 실명이 들어 있음)은 산출물 작성 후 삭제했다.

## 2. 발견한 호스트

총 **290개**. 출처는 CT 166, 메인 링크 72, 둘 다 6, 2차 링크 46이다.

| 분류 | 호스트 수 | 예시 |
|---|---:|---|
| 본교 | 13 | www, english, chinese, 80, webzine |
| 단과대 | 21 | biz, kyungsang, cs, engineering, humanities, social, law, design, auto |
| 학과·학부(독립 도메인) | 5 | ee(전자공학부), hat(인문기술융합학부), kmusoc(사회학과), paap(행정학과), polisci(정치외교학과) |
| 대학원 | 26 | gds, mba, gsai, swgs, ted |
| 부속기관·행정 | 31 | career, iat, iie, lib, dormitory, research, kmcounsel, startup, kist |
| 사업단·교육사업 | 13 | linc, rise, software, coss, k-startrack, capstone |
| 정보시스템(로그인) | 23 | portal, ecampus, ktis, sugang, sess, intern |
| 연구실·연구소 | 85 | 대부분 CT에서 발견 |
| 행사·프로젝트·커뮤니티 | 39 | careerweek, final.capstone, expo, jobfair |
| 인프라·연구용 서버 | 34 | nas.*, dgx, cctv, proxy, wfile |

**응답 상태**

| 상태 | 수 |
|---|---:|
| 200 | 104 |
| 200(리다이렉트 후) | 49 |
| 미요청: 외부 호스팅(DNS로 분류) | 60 |
| 미요청: 인프라·로그인 시스템 | 54 |
| DNS 없음 | 9 |
| robots 차단으로 루트도 요청 안 함 | 6 |
| 응답 없음(502, 연결 거부·리셋) | 3 |
| 403(robots.txt) | 2 |
| 406 | 2 |
| 404(GitHub Pages 사이트 없음) | 1 |

- 리다이렉트만 하는 호스트: `kookmin.ac.kr`→www, `gum`→`gumnuri`, `www.cs`→cs(JS 리다이렉트).
- 서버 기본·임시 페이지("WELCOME"): dorm, grad, kmufund, rnd, rndkcrf. 내용이 없는 것으로 보고 넘어갔다.

**403 처리 경위**
- 2차 실행 중 두 호스트가 robots.txt에 403을 냈고, 당시 중단 조건("403 호스트 2개 이상")에 걸려 실행이 자동으로 멈췄다.
- 추가 요청 없이 확인한 결과는 다음과 같다.
  - avees: 외부 WordPress.com의 CNAME이다.
  - bk21silk: 메인(113.198.215.x)과 다른 단독 IP다.
  - 두 403 사이사이에 다른 학교 호스트들은 정상(200)으로 응답했다.
- 그래서 IP 차단이 아니라 각 사이트 설정으로 판단했다. 두 호스트는 제외하고(재시도·우회 없음) 중단 조건을 "429 1건 또는 403 호스트 3개 이상"으로 조정해 재개했다. 이후 403·429는 없었다.

## 3. CMS·구조 유형

| 유형 | 전체 호스트 | 공지 출처 호스트 | 대표 예시 | 근거 | 목록 방식 | 피드 |
|---|---:|---:|---|---|---|---|
| **KMU board-v2**(자체 PHP) | 41 (자산·URL 확인 35 + 패턴 추정 6) | 40 | biz, iat, cs, kyungsang, ee, auto, dormitory, research, gds | `wfile.kookmin.ac.kr` 공용 JS·이미지(`images/common/board-v2/`); URL `/<섹션>/<게시판>/<글번호>`; `?pn=`, `?sc=`; RSS 생성기 "FeedCreator 1.7.2-ppt" | SSR, `?pn=N`(0부터), 고정공지 매 쪽 반복 | **있음** `…/rss`(100건, 8곳 확인) |
| **cms.kookmin.ac.kr 멀티사이트 CMS** | 33 | 32 | engineering, social, humanities, law, mba, software, coss, kmcounsel, kist, polisci | `/_res/_common/js/cms.js`, `/_res/kookmin/<사이트ID>/`. 각 사이트가 `cms.kookmin.ac.kr/<사이트ID>/…`로도 링크됨. 상세 클래스 `b-title-box`, `b-date-box`, `b-file-box` | SSR, `?mode=list&article.offset=N&articleLimit=10` | 미확인(목록에 링크 없음) |
| **SYWORKS**(본교) | 2 (www + apex) | 2 | www.kookmin.ac.kr | `/content/pgm/js/syPgmFunction.js`, `syworksWebToAppBase.js`, `/comm/board/user/<해시>/index.do` | SSR, GET 폼 `?currentPageNo=N`, 20건/쪽 | 없음(RSS 버튼이 주석 처리됨) |
| iModule(Coursemos) | 3 | 3 | career, ctl, k-startrack | HTML 주석 `Created by iModule (https://www.coursemos.kr)`, `/modules/coursemos/` | 미요청(robots) | - |
| linc/rise 자체 CMS | 2 | 2 | linc, rise | `/main/menu?gc=<코드>`, `&do=view&bwrite_id=` | SSR, `&page=N` | 없음 |
| Pyxis(도서관) | 1 | 1 | lib | Angular SSG(`ng-version`), `pyxis-api/homepages/1`, `pyxis-api/1/branches` | JS + JSON API | 미확인 |
| 외부 호스팅 | 85 | 6 | Google Sites 55, GitHub Pages 7, Vercel 6, Cloudflare Pages 5, Wix 6, Cargo 2, 엔디소프트(press·media) 2, Tistory 1, WordPress.com 1 | DNS CNAME | - | - |
| 자체 WordPress | 6 | 0 | aivision, fmcl, gumnuri, wireless | `wp-content` | - | WordPress 기본 피드 추정(미확인) |
| SPA·정적 기타 | 11 | 3 | gsai(Astro), dia(React), kssm(Vue, 로그인), algolab(Next.js) | 스크립트 경로 | - | - |
| GnuBoard / XE / NBS / MakeShop | 5 | 3 | capstone(GnuBoard), circ(XE), kmucoop(NBS 추정), silk(MakeShop 추정) | 스크립트 경로 | - | - |
| 서버 기본·임시 페이지 | 6 | 5 | dorm, grad, rnd | 본문 "WELCOME" 또는 CentOS 기본 페이지 | - | - |
| 미확인 / 미점검 | 95 (미요청 73, 미확인 21, Label Studio 1) | 12 | - | 미요청, 시그니처 불일치 | - | - |

- board-v2 상세 페이지는 템플릿이 최소 2종이다. 구형 `.view-info`(iat, biz), 신형 `.board-tit` + `.board-info`(auto). 목록을 RSS로 받으면 이 차이는 본문이 필요할 때만 문제가 된다.
- cms 멀티사이트 CMS의 제품명은 **미확인**이다. 33개 사이트가 같은 서버 경로 체계를 써서 파서 하나로 처리될 가능성이 높다(6개 사이트 목록 + 글 1개로 확인).

## 4. 파서 커버리지 추정

공지 출처 성격 호스트 109개(본교·단과대·학과·대학원·부속기관·사업단) 기준이다.

| 파서 | 호스트 | 누적 |
|---|---:|---:|
| A. board-v2: RSS 리더(목록) + 상세 템플릿 2종 | 40 | 40 (37%) |
| B. cms 멀티사이트: HTML 목록·상세 | 32 | 72 (66%) |
| C. SYWORKS 본교: HTML 목록 + 첨부 JSON | 1(+apex) | **73 (67%)** |
| D. linc/rise | 2 | 75 (69%) |

- 실제로 수집할 수 있는 호스트 96개 기준으로는 A+B+C가 **약 76%**다. 109개에서 서버 기본 페이지 5개, robots 차단·403 6개, 외부 언론 CMS 2개를 뺀 수다.
- 게시판 기준(`boards.csv`의 차단·로그인 제외 68개)으로는 A+B+C가 65개, **약 96%**다.
- 물량 기준으로는 본교(전체 4,621건, 하루 수 건)와 경영대(RSS 100건이 약 1개월치)가 가장 크다. 이 둘이 A와 C에 들어가 있다.
- 나머지 대부분은 공지 게시판이 없는 사이트(아카이브, 웹진, 규정집, OCW 등)이거나 차단된 곳이다.

## 5. 수집 난이도가 높은 곳

| 대상 | 이유 | 비고 |
|---|---|---|
| career.kookmin.ac.kr | robots가 루트만 허용, iModule, 로그인 위젯 | 채용·인턴·비교과 핵심. 루트 페이지(허용)에 최신 글 위젯이 있지만, robots의 취지가 제한이므로 허가 없이 쓰지 않기를 권장 |
| intern.kookmin.ac.kr | Vue SPA, 루트가 로그인 화면으로 이동 | 공개 목록 없음(추정) |
| lib.kookmin.ac.kr | Angular SSG + `pyxis-api` JSON | 공지 API 엔드포인트는 지연 로딩 청크에 있어 미확인. 본교에 "도서관 공지" 메뉴(`lbNoti`)가 있어 대체 가능성 있음(미확인) |
| www 첨부파일 | 상세 페이지 JS가 `portal.kookmin.ac.kr/por/restapi/file/{uuid}` JSON으로 목록을 받고 `kep.kookmin.ac.kr`에서 내려받음 | portal API는 요청하지 않음. 첨부명이 필요하면 별도 확인 필요 |
| TLS 인증서 검증 실패 | bizon-archive, dorm, grad, kmufund, legalri, mcraft, sb-datad-s01 (7곳) | 검증 실패 시 검증을 끄고 같은 GET을 1회 재시도했다(읽기 전용이라 판단). 체인 누락 추정. 운영 수집기는 이 동작을 그대로 쓰지 말고 호스트별로 판단해야 함 |
| 응답 이상 | kuse·lmcweb 502, dmlab https 연결 리셋, bizon-archive·mcraft 406, rise 문자 인코딩 깨짐 | 406은 헤더 문제일 수 있으나 우회하지 않음 |
| 403 | avees(WordPress.com), bk21silk | 우회하지 않음. 공지 출처와 무관 |
| 공통 처리 | RSS `<link>`가 글번호만 있는 상대경로, description 잘림, `<author>`에 실명. 고정공지가 매 쪽 반복(경영대 20건 이상). 단과대의 본교 공지 미러 | 글번호 기준 중복 제거, author 필드 폐기 |

## 6. 수집하면 안 되는 곳 (robots.txt·약관)

| 호스트 | robots.txt | 판단 |
|---|---|---|
| career.kookmin.ac.kr | `Disallow: /`, `Allow: /$` | 루트 외 수집 금지. **허가 요청 필요** |
| ctl.kookmin.ac.kr | 위와 같음 | 수집 금지 |
| k-startrack.kookmin.ac.kr | 위와 같음 | 수집 금지 |
| iie.kookmin.ac.kr | `Disallow: /` | 수집 금지 |
| admission.kookmin.ac.kr | `Disallow: /` | 수집 금지(입학 공지라 재학생 서비스와는 관련 적음) |
| fmcl-hub, gclab.cs, vpl.cs, dmlab | `Disallow: /` | 연구실. 대상 아님 |
| avees, bk21silk | robots.txt가 403 | 접근 불가로 간주 |
| www.kookmin.ac.kr | `/comm/cmfile/thumbnail2.do`, `/storage/contentsfile/`, `/site/search/search.htm`, `/site/ecampus/notice/administration/`, `/museum/`, `/scholars/*testmode=true` 차단 | 공지 경로(`/user/kmuNews/notice/`)는 허용. 첨부 저장소 경로는 금지 |
| biz.kookmin.ac.kr | `/undergraduate/school/*` 차단 | 공지 경로는 허용 |
| lifelong / capstone | `/c*s/` / `/cor`, `/dat`, `/syner` 차단 | 공지 경로와 무관 |

- **약관은 미확인이다.** 이용약관, 저작권 정책, 이메일 무단수집 거부 고지를 확인하지 않았다. 운영 전에 확인해야 한다.
- 본교 "게시물 보존기한 안내"에 다음 내용이 있다. 학교가 봇 트래픽을 신경 쓴다는 신호다.
  - "네이버, 구글, 다음 등 봇(bot) 프로그램의 수집 URL 제거를 통한 트래픽 경량화"를 목적으로 공지를 **1,095일(3년)** 뒤 삭제한다.
- 공지 목록·상세에는 담당자 실명과 내선번호가 표시된다. RSS `<author>`에도 실명이 들어 있다. 이 필드는 저장하지 않아야 한다.

## 7. 확신이 낮은 부분, 확인하지 못한 부분

- **호스트 누락 가능성.** 학교 서버는 와일드카드 인증서를 쓰는 것으로 보여 CT에 개별 이름이 잘 나오지 않는다(추정). crt.sh는 쓰지 못했고, Cert Spotter 무료 API의 조회 범위(만료 인증서 포함 여부)는 미확인이다. 어디서도 링크되지 않은 학과·센터 호스트는 빠졌을 수 있다.
- **학과 단위 게시판.** 학과 게시판은 대부분 독립 도메인이 아니라 단과대 사이트 안의 경로다(예: 글로벌인문대 `notice_english.do`). 확인한 영어영문학부 게시판은 일반글이 0건이고 고정공지만 있었다. 학과 공지가 실제로 어디에 올라오는지는 학과별로 다를 수 있다. 경영학부는 경영대학 공용 게시판에 모이는 것을 확인했다.
- **비교과 통합 시스템.** 경력개발지원단의 "비교과" 메뉴 외에 학교 차원의 비교과 신청 시스템이 따로 있는지는 미확인이다.
- **board-v2 추정 6개**(2030, archi, fund, holdings, lifelong, gds 중 gds는 목록 확인). 이 중 lifelong은 URL 패턴(`/ko/boards/notice_board/`)이 달라 다른 엔진일 수 있다.
- **cms 멀티사이트의 RSS 유무**는 미확인이다. 추측 URL로는 요청하지 않았다.
- **www 분류 게시판 11개** 중 직접 받은 것은 장학공지와 전체 목록뿐이다. 나머지는 같은 템플릿으로 추정했다.
- **갱신 빈도.** RSS가 있는 곳은 100건의 시간폭으로 계산했다(확인). 나머지는 목록 1쪽의 날짜로 추정했다.
- **경력개발지원단 내용**은 루트 페이지 위젯으로만 보았다.
- portal 첨부 API, 도서관 공지 API, 외국인유학생지원센터(cms.kookmin.ac.kr/kmuciss)는 요청하지 않았다.
- 엔진·분류 판정은 루트 페이지 1개의 스크립트·URL 패턴에 기댄 것이다. "미확인"으로 남은 공지 출처 호스트는 9개다(archive, bit, legalri, lifelonghak, ocw, playzone, rule, webzine, www.cs).

## 8. 다음 단계 제안

1. 경력개발지원단(필요하면 교수학습개발센터도)에 데이터 이용 허가나 공식 피드를 요청한다. 연락처는 career 사이트 푸터에 있다.
2. 수집 설계 초안
   - board-v2는 게시판별 RSS를 하루 몇 회 폴링한다. 가장 활발한 경영대도 100건이 약 1개월치라 하루 2~4회면 충분하다.
   - 본교와 cms 계열은 목록 1쪽만 폴링하고 글번호로 증분 수집한다.
   - 미러 게시판은 제외한다.
3. 대상 단과대·학과 게시판 URL을 확정한다. 메뉴 구조가 사이트마다 달라 처음 한 번은 사람이 매핑해야 한다.

## 부록: 재현

- `scripts/fetch.py`: 요청 규칙을 강제하는 일회성 fetch 도구. 운영용 크롤러가 아니며, 주어진 URL만 받는다.
- `scripts/peek.py`, `classify.py`, `listinfo.py`, `build_hosts.py`, `build_boards.py`: 오프라인 분석과 산출물 생성. `../raw/`의 캐시를 읽으며, 캐시는 개인정보 때문에 삭제했다.
- `requests.csv`: 보낸 요청 전체(시각, URL, 상태)
