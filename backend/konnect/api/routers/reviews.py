"""리뷰 API(community 명세 6-2~6-8절, server.md S42~). 모두 로그인이 필요하다(6-1절)."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from konnect.account.session import LoggedIn
from konnect.api.deps import Conn, api_error
from konnect.api.routers.community import Person, Program
from konnect.api.routers.me import IMAGE_CONTENT, SameAccount, _photo_body
from konnect.api.routers.programs import ProgramId
from konnect.community import reports, reviews

router = APIRouter()

BIGINT = {"ge": -(2**63), "le": 2**63 - 1}  # bigint 밖은 PostgreSQL에서 500이다(ProgramId와 같다)
ReviewId = Annotated[int, Path(**BIGINT)]


def _text(lo, hi):
    """앞뒤 공백을 뺀 lo~hi자(4-3절). 줄바꿈은 받는다. NUL은 PostgreSQL이 받지 않아 500이 된다."""
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=lo, max_length=hi, pattern=r"^[^\x00]*$")]


Term, Body, Tip = _text(0, 20), _text(15, 2000), _text(0, 1000)  # 참여 시기는 안 골라도 되고, 활동 내용은 15자 이상
Score = Annotated[int, Field(ge=1, le=5)]


class Review(BaseModel):
    id: int
    program: Program
    author: Person | None
    mine: bool
    term: str
    score: int
    recommend: bool
    body: str
    tip: str
    verified: bool
    complete: bool
    hidden: bool
    helpful_count: int
    helped_by_me: bool
    views: int | None


class New(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    me_id: int  # 화면이 아는 내 계정 번호. 세션의 사용자와 다르면 거절한다(6-3절)
    program_id: Annotated[int, Field(**BIGINT)]
    term: Term
    score: Score
    recommend: bool
    body: Body
    tip: Tip = ""


class Edit(BaseModel):
    """보낸 칸만 바꾼다. 기본값은 검사하지 않으므로 빈 값(null)을 보내면 422다. `program_id`는 바꿀 수 없다(6-5절)."""

    model_config = ConfigDict(strict=True, extra="forbid")
    me_id: int  # 6-5절. 보낸 칸만 바꾸지만 me_id는 늘 보낸다
    term: Term = None
    score: Score = None
    recommend: bool = None
    body: Body = None
    tip: Tip = None


@router.post("/reviews", status_code=201)
def write(body: New, user_id: LoggedIn, conn: Conn) -> Review:
    if body.me_id != user_id:  # 다른 탭에서 계정이 바뀌었다. 새 계정의 리뷰가 생기지 않게 프로그램을 보기 전에 거절한다
        raise api_error(409, "account_changed")
    return reviews.view(conn, user_id, reviews.write(conn, user_id, body.model_dump(exclude={"me_id"})))


@router.get("/reviews/{review_id}")
def review(review_id: ReviewId, user_id: LoggedIn, conn: Conn) -> Review:
    return reviews.view(conn, user_id, review_id)


@router.patch("/reviews/{review_id}")
def edit(review_id: ReviewId, body: Edit, user_id: LoggedIn, conn: Conn) -> Review:
    if body.me_id != user_id:  # 리뷰 확인(404, 403 not_mine)보다 먼저다. 옛 탭이 계정이 바뀐 줄 알게 한다
        raise api_error(409, "account_changed")
    reviews.edit(conn, user_id, review_id, body.model_dump(exclude_unset=True, exclude={"me_id"}))
    return reviews.view(conn, user_id, review_id)


# 지우기·도움이 됐어요·신고는 본문이 없어 me_id를 쿼리로 받는다(6-5~6-7절). 빠졌거나 다르면 리뷰를 보기 전에 거절한다.
@router.delete("/reviews/{review_id}", status_code=204)
def delete(review_id: ReviewId, user_id: SameAccount, conn: Conn, background: BackgroundTasks) -> None:
    _unlink_later(background, reviews.delete(conn, user_id, review_id))


@router.put("/reviews/{review_id}/proof", status_code=204, openapi_extra={"requestBody": {"required": True, "content": IMAGE_CONTENT}})
def proof(
    review_id: ReviewId, user_id: SameAccount, conn: Conn, background: BackgroundTasks,
    image: Annotated[tuple[bytes, str], Depends(_photo_body)],
) -> None:
    """참여 인증 사진(6-9절). 받는 방식과 검사는 프로필 사진과 같다. 본문이 그림이라 me_id는 쿼리로 받고,
    _photo_body가 me_id가 없거나 달라도 날짜(11/6 전 403)와 본문 읽기를 하지 않게 한다."""
    _unlink_later(background, reviews.put_proof(conn, user_id, review_id, *image))


def _unlink_later(background, name):
    """사진 파일을 거래를 확정한 뒤(응답 뒤) 지운다. 지우지 못해 남은 파일은 운영 명령 proofs가 거둔다."""
    if name:
        background.add_task(reviews.proof_file(name).unlink, missing_ok=True)


class Experience(BaseModel):
    review_count: int
    score_avg: float | None
    tip: str | None
    people_count: int


class ReviewItem(BaseModel):
    id: int
    term: str
    score: int
    verified: bool
    mine: bool
    body: str
    author: Person | None


class ProgramReviews(BaseModel):
    program: Program
    review_count: int
    score_avg: float | None
    recommend_count: int
    my_review_id: int | None
    my_review_hidden: bool
    items: list[ReviewItem]


class MyReview(BaseModel):
    id: int
    program: Program
    term: str
    score: int
    verified: bool
    hidden: bool
    body: str


class MyReviews(BaseModel):
    items: list[MyReview]


class Helpful(BaseModel):
    helpful_count: int
    helped_by_me: bool


@router.get("/programs/{program_id}/experience")
def experience(program_id: ProgramId, user_id: LoggedIn, conn: Conn) -> Experience:
    return reviews.experience(conn, user_id, program_id)


@router.get("/programs/{program_id}/reviews")
def program_reviews(program_id: ProgramId, user_id: LoggedIn, conn: Conn) -> ProgramReviews:
    return reviews.listing(conn, user_id, program_id)


@router.get("/me/reviews")
def my_reviews(user_id: LoggedIn, conn: Conn) -> MyReviews:
    return MyReviews(items=reviews.my_reviews(conn, user_id))


@router.put("/reviews/{review_id}/helpful")
def helpful(review_id: ReviewId, user_id: SameAccount, conn: Conn) -> Helpful:
    return reviews.helpful(conn, user_id, review_id, True)


@router.delete("/reviews/{review_id}/helpful")
def unhelpful(review_id: ReviewId, user_id: SameAccount, conn: Conn) -> Helpful:
    return reviews.helpful(conn, user_id, review_id, False)


@router.post("/reviews/{review_id}/report", status_code=204)
def report(review_id: ReviewId, user_id: SameAccount, conn: Conn, background: BackgroundTasks) -> None:
    if (report_id := reviews.report(conn, user_id, review_id)) is not None:
        background.add_task(reports.alert, "review", review_id, report_id)  # 확정한 뒤 응답 뒤에 보낸다
