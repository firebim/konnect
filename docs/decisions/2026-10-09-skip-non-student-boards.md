# 학생 대상이 아닌 게시판 10개는 수집하지 않는다

- 날짜: 2026-10-09
- 상태: 확정
- 정한 사람: firebim(개발 담당)

## 배경

ETL 계획(`docs/planning/etl-plan.md`)은 원본 게시판 58개를 모두 수집하고, 그중 학생 대상이 아닌 게시판 10개는 "학생 대상 아님"으로 분류해 화면에서 숨기기로 했다. 왜 숨길 글까지 받아야 하는지는 기록에 없었다.

10개 게시판은 3차 데이터 확인에서 정했다(`docs/recon/data-check.md` 1절).

| 게시판 | 목록 주소 |
|---|---|
| 본교 교내채용 | https://www.kookmin.ac.kr/user/kmuNews/notice/10/index.do |
| 본교 교원채용 | https://www.kookmin.ac.kr/user/kmuNews/notice/17/index.do |
| 본교 대학원입학 | https://www.kookmin.ac.kr/user/kmuNews/notice/3/index.do |
| 외국인입학 공지 | https://iat.kookmin.ac.kr/admission/community/notice/ |
| 산학협력단 공지 | https://research.kookmin.ac.kr/information/notice/ |
| 산학협력단 신규사업 | https://research.kookmin.ac.kr/information/application/ |
| 일반대학원 공지 | https://gds.kookmin.ac.kr/information/notice/ |
| 일반대학원 학과게시판 | https://gds.kookmin.ac.kr/information/epartmentnotice/ |
| 경영대학원 | https://mba.kookmin.ac.kr/mba/main/notice.do |
| 소프트웨어융합대학원 | https://swgs.kookmin.ac.kr/swgs/notice/notice.do |

개발 담당이 10개 게시판을 브라우저로 직접 열어 보고, 학부생이 지원할 공지가 없다고 확인했다.

## 결정

위 10개 게시판은 `boards.yaml`에 넣지 않는다. 수집 대상은 원본 게시판 48개다.

## 이유

- 화면에 보여주지 않을 글을 받으려고 학교 서버에 요청을 보낼 이유가 없다. 10개를 빼면 첫 수집 요청이 약 1,385건에서 약 1,146건으로, 평소 요청이 하루 약 260건에서 약 210건으로 준다.
- 학교 서버를 학교 IP에서 긁는 팀이라 차단이나 민원이 생기면 서비스 전체가 위험하다. 요청은 적을수록 좋다.
- 수집과 가공 코드가 다룰 게시판과 템플릿이 줄어든다.

## 버린 안

| 안 | 안 한 이유 |
|---|---|
| 모두 수집하고 "학생 대상 아님"으로 숨기기(ETL 계획 원안) | 쓰지 않는 글에 요청을 쓴다. 숨겨야 할 이유도 기록에 없었다 |

## 영향

- `boards.yaml`에 위 10개 주소를 넣지 않는다.
- 학생 대상 게시판에 섞여 올라오는 학생 대상이 아닌 글(예: 본교 행정공지의 학칙 개정 공고)은 여전히 수집한다. 이런 글은 가공 단계에서 "학생 대상 아님" 종류로 나눈다.
- 나중에 이 중 하나가 필요해지면(예: 대학원 진학 정보 기능) 새 결정 기록을 쓰고 추가한다.
