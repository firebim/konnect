"""새 데이터 파이프라인(10/25부터, 결정 기록 2026-10-24-finish-deferred-pipeline-now.md). 무엇을 하는지는 README.md가 기준이다.

흐름: ① 크롤러 → ② 글자 뽑기 → ③ 중복 제거 → ④ 가리기 → ⑤ AI 추출 → ⑥ 사람 확인 → ⑦ DB 적재(실행은 run.py)
출력은 백엔드가 읽는 공지 표 4개(boards, notices, notice_facts, notice_files)다. 옛 파이프라인(konnect.crawler, konnect.extract)은
이 폴더가 쓰지 않는다.
"""
