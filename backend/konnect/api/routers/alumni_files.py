"""동문 정보 파일 내려받기(account 명세 6-12절, server.md S35). 로그인 없이 한 번 쓰는 링크로 받는다(교수님 서버)."""

from fastapi import APIRouter, Response
from fastapi.responses import PlainTextResponse

from konnect.account import alumni
from konnect.api.deps import Conn

router = APIRouter()
GONE = "이미 내려받았거나 기한이 지난 링크예요"
SEVEN_Z = "application/x-7z-compressed"


@router.get(
    "/alumni-files/{token}",
    response_class=Response,
    responses={200: {"content": {SEVEN_Z: {}}}, 404: {"content": {"text/plain": {}}}},
)
def get_alumni_file(token: str, conn: Conn):
    """학과 직원이 메일의 링크를 브라우저로 열어 404는 JSON이 아니라 글이다(6-12절)."""
    data = alumni.take(conn, token)
    if data is None:
        return PlainTextResponse(GONE, status_code=404)
    return Response(data, media_type=SEVEN_Z, headers={"Content-Disposition": 'attachment; filename="konnect-alumni.7z"'})
