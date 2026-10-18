"""FastAPI 앱(server.md S1). 모든 API 경로는 /api로 시작한다.

실행: backend 폴더에서 `uv run --env-file ../.env uvicorn konnect.api.main:app --reload --host 127.0.0.1`
"""

from fastapi import FastAPI

from konnect.api.routers import health

app = FastAPI(title="konnect")
app.include_router(health.router, prefix="/api")
