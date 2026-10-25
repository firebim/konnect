"""새 데이터 파이프라인(10/25부터, 결정 기록 2026-10-24-finish-deferred-pipeline-now.md).

흐름(그림 docs/planning/파이프라인.png):
스케줄러 → 크롤러(크롤링 규칙) → 원본 저장 → 중복 제거 → 공지 원문
→ 텍스트·이미지·첨부 세 갈래 정제 → Qwen·PaddleOCR → 사람 확인(HITL, Gmail) → DB

기존 파이프라인(konnect.crawler, konnect.extract)은 이 폴더가 완성될 때까지 그대로 두고, 잘 되면 갈아끼운다.
최종 출력은 지금 백엔드가 읽는 공지 표 4개(boards, notices, notice_facts, notice_files)와 같은 모양이다.
"""
