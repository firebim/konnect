import { daysLeft } from '../lib/date.ts'

type Props = {
  end: string | null // apply_end
  closed: boolean // 마감이 지났는지는 API 값을 쓰고 화면에서 다시 세지 않는다
  place: 'card' | 'detail'
  untilFilled?: boolean // 마감 날짜 없이 채용 시까지(API until_filled)
}

// base 7-3절 표에서 위부터 먼저 맞는 줄 하나. closed가 아닌데 n < 0이면 화면을 자정 너머 열어 둔 때라 '지남'이다.
export function DDay({ end, closed, place, untilFilled }: Props) {
  const n = end === null ? null : daysLeft(end)
  // [카드 글, 카드 모양, 상세 글, 상세 모양]
  const [cardText, cardClass, detailText, detailClass] =
    n === null && untilFilled
      ? ['채용 시 마감', 'dday', '채용 시 마감', 'row-dday unknown']
      : n === null
      ? ['마감 확인 필요', 'dday', '마감 확인 필요', 'row-dday unknown']
      : closed || n < 0
        ? ['지남', 'dday', '지남', 'row-dday big']
        : n === 0
          ? ['오늘 마감', 'dday today', 'D-DAY', 'row-dday big']
          : [`D-${n}`, n <= 3 ? 'dday soon' : 'dday', `D-${n}`, 'row-dday big']
  return place === 'card' ? (
    <span className={cardClass}>{cardText}</span>
  ) : (
    <span className={detailClass}>{detailText}</span>
  )
}
