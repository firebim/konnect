# 시험 공통 준비. 로컬에서 `uv run --env-file ../.env pytest`로 돌려도 .env의 LLM 키로 llm-x를 부르지 않게 지운다.
# test_vlm.py는 진짜 게이트웨이를 보는 시험이라 뺀다(키가 없으면 그 파일이 스스로 건너뛴다).
import pytest


@pytest.fixture(autouse=True)
def no_llm_keys(request, monkeypatch):
    if request.path.name != "test_vlm.py":
        for name in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_THINKING"):
            monkeypatch.delenv(name, raising=False)
