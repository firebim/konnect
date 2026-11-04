// 리뷰 하나로 받는 랭킹 점수(v2 reviewPts, v2-1106.md 10-1절). 기본 10점에, 그 활동의 첫 리뷰면 보너스 5점이 더해진다.
export const REVIEW_PTS = 10
export const FIRST_REVIEW_PTS = 5
export const reviewPts = (first: boolean) => REVIEW_PTS + (first ? FIRST_REVIEW_PTS : 0)

// 그 활동의 리뷰 수(GET /api/programs/{id}/reviews의 review_count)로 첫 리뷰인지 정한다.
// 이미 쓴 리뷰는 그 수에 들어 있으므로 mine이면 하나를 뺀다.
export const isFirstReview = (reviewCount: number, mine: boolean) => reviewCount - (mine ? 1 : 0) <= 0
