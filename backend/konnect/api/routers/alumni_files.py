"""동문 정보 파일 내려받기(account 명세 6-12절, server.md S35). 로그인 없이 한 번 쓰는 링크로 받는다(교수님 서버)."""

from fastapi import APIRouter, Response
from fastapi.responses import HTMLResponse, PlainTextResponse

from konnect.account import alumni
from konnect.api.deps import Conn

router = APIRouter()
GONE = "이미 내려받았거나 기한이 지난 링크예요"
SEVEN_Z = "application/x-7z-compressed"
TEXT = {"text/plain": {"schema": {"type": "string"}}}
# action이 없는 폼은 같은 주소로 보낸다. 같은 출처 POST라 api/main.py의 출처 검사를 지난다.
# 누르면 버튼을 잠근다. 두 번 누르면 두 번째 POST의 404 글이 화면을 바꿔 받은 직원이 실패로 안다(S35 리뷰)
PAGE = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Konnect 동문 정보 파일</title></head>
<body><p>버튼을 누르면 파일을 한 번 내려받아요. 받은 뒤에는 이 링크를 다시 쓸 수 없어요.</p>
<form method="post" onsubmit="this.querySelector('button').disabled = true"><button>내려받기</button></form></body></html>
"""


@router.get(
    "/alumni-files/{token}",
    response_class=HTMLResponse,
    responses={200: {"content": {"text/html": {"schema": {"type": "string"}}}}, 404: {"content": TEXT}},
)
def alumni_file_page(token: str, conn: Conn):
    """내려받기 버튼 쪽. 메일 보안 검사·메신저 미리보기는 GET만 보내므로 GET은 링크를 쓰지 않는다(6-12절, 10/22 사용자 정함).
    학과 직원이 브라우저로 열어 404는 JSON이 아니라 글이다."""
    if not alumni.is_live(conn, token):
        return PlainTextResponse(GONE, status_code=404)
    return HTMLResponse(PAGE)


@router.post(
    "/alumni-files/{token}",
    response_class=Response,
    responses={200: {"content": {SEVEN_Z: {"schema": {"type": "string", "format": "binary"}}}}, 404: {"content": TEXT}},
)
def download_alumni_file(token: str, conn: Conn):
    """링크를 쓰고 파일을 내준다(6-12절)."""
    data = alumni.take(conn, token)
    if data is None:
        return PlainTextResponse(GONE, status_code=404)
    return Response(data, media_type=SEVEN_Z, headers={"Content-Disposition": 'attachment; filename="konnect-alumni.7z"'})
