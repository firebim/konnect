import { Fragment, type ReactNode } from 'react'
import { Link, useLoaderData, useNavigate, type LoaderFunctionArgs } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import type { PersonPage } from '../../api/types.ts'
import { CategoryTag } from '../../components/CategoryTag.tsx'
import { today } from '../../lib/date.ts'
import '../../styles/detail.css' // .detail·.band·.section·.kv
import '../../styles/person.css'
import '../../styles/reviews.css'
import { CHEV } from '../account/fields/common.tsx'
import { Avatar, personText, respText } from './person.tsx'
import { societyCell } from './ProfileCard.tsx'
import { Stars } from './Reviews.tsx'

// 프로필 화면 주소의 받기 함수(v2-1106.md 11-4절). 대화방에서 열면 ?request_id=로 그 방 번호를 달고 와서 서버에 그대로 넘긴다
// (community 6-12절, 버튼과 연결됨을 그 방으로 정한다). 숫자가 아닌 번호는 부르지 않는다. 없거나 열 수 없는 사람(404)은
// 화면 안에 '프로필을 찾을 수 없어요'라 null이다. 그 밖의 실패는 화면 전체의 실패 안내다.
export async function personLoader({ params, request }: LoaderFunctionArgs): Promise<PersonPage | null> {
  const id = params.id ?? ''
  if (!/^\d+$/.test(id)) return null
  const room = new URL(request.url).searchParams.get('request_id')
  const query = room && /^\d+$/.test(room) ? { request_id: room } : undefined
  try {
    // shortcut: 서버(S73) 머지 전에는 reviews·asked 칸이 없어 빈 목록으로 둔다. S73 머지 뒤 지운다
    const p = await api<Omit<PersonPage, 'reviews' | 'asked'> & Partial<Pick<PersonPage, 'reviews' | 'asked'>>>('GET', `/people/${id}`, { query })
    return { ...p, reviews: p.reviews ?? [], asked: p.asked ?? [] }
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null
    throw e
  }
}

// 학년(시안 v2 gradeOf): 한국 날짜의 올해에서 입학년도를 뺀 학년(1~4학년). 졸업생은 '졸업생'이다.
const gradeOf = (role: string, admYear: number) =>
  role === 'alumni' ? '졸업생' : `${Math.min(4, Math.max(1, Number(today().slice(0, 4)) - admYear + 1))}학년`

// 구역 하나: 위에 가는 줄을 긋고 제목과 내용이다(시안 v2 user의 sec).
const Sec = ({ title, children }: { title: string; children: ReactNode }) => (
  <>
    <hr className="band" />
    <section className="section">
      <h2>{title}</h2>
      {children}
    </section>
  </>
)

// 대화방 상대의 프로필 화면(front.md F94, 시안 v2 user). 맨 위 큰 사진과 숫자 세 칸 → 이름·한 줄 소개·학적·응답 정보
// → 정보 → 나에게 문의한 활동(있을 때) → 참여한 활동 → 쓴 리뷰 순이다. 숫자는 이번 시즌 수이고(시안과-다른-것 110번)
// 재학생은 답변이 없어 0이다. 쓴 리뷰 구역의 수만 reviews의 길이다. 활동을 누르면 프로그램 상세, 리뷰를 누르면 리뷰다.
export function PersonScreen() {
  const p = useLoaderData<PersonPage | null>()
  const navigate = useNavigate()
  if (!p)
    return (
      <main className="detail up">
        <p className="up-empty">프로필을 찾을 수 없어요</p>
      </main>
    )
  const { person } = p
  const alum = person.role === 'alumni'
  const rows: [string, ReactNode][] = [
    ['학년', gradeOf(person.role, person.adm_year)],
    ['소속 학회', societyCell(p.society)],
    alum ? ['경력', p.career_line] : ['희망 진로', p.wish],
  ]
  const acts = (items: PersonPage['asked']) =>
    items.map((a) => (
      <button type="button" key={a.id} className="rp-act" onClick={() => navigate(`/programs/${a.id}`)}>
        <CategoryTag category={a.category} /> <span>{a.title}</span>
        {CHEV}
      </button>
    ))
  const { name, info } = personText(person)
  // 리뷰 카드의 쓴 사람 줄은 다른 리뷰 카드처럼 졸업생 뒤에 ' 졸업'을 붙인다(community 3절)
  const by = `${name} · ${personText(person, { grad: true }).info}`
  return (
    <main className="detail up">
      <section className="up-head">
        <Avatar person={person} className="up-av" />
        <div className="up-stats">
          {(
            [
              [p.stats.reviews, '쓴 리뷰'],
              [p.stats.helpful, '도움이 됐어요'],
              [p.stats.answers, '답변'],
            ] as const
          ).map(([n, k]) => (
            <div key={k}>
              <b>{n ?? 0}</b>
              <small>{k}</small>
            </div>
          ))}
        </div>
      </section>
      <h2 className="up-name">
        {name}
        {p.connected && <span className="conn-tag">✓ 연결됨</span>}
      </h2>
      {p.intro && <p className="up-intro">{p.intro}</p>}
      <p className="up-sub">{`${info} · ${alum ? '졸업생' : '재학생'}`}</p>
      {p.resp && <small className="sn-resp">{respText(p.resp)}</small>}
      <Sec title="정보">
        <dl className="kv">
          {rows.map(([k, v]) => (
            <Fragment key={k}>
              <dt>{k}</dt>
              <dd>{v || '입력 안 함'}</dd>
            </Fragment>
          ))}
        </dl>
      </Sec>
      {p.asked.length > 0 && <Sec title="나에게 문의한 활동">{acts(p.asked)}</Sec>}
      <Sec title="참여한 활동">{p.activities.length ? acts(p.activities) : <p className="up-empty">아직 참여한 활동이 없어요</p>}</Sec>
      <Sec title={`쓴 리뷰 ${p.reviews.length}개`}>
        {p.reviews.length ? (
          p.reviews.map((r) => (
            <Link key={r.id} className="rv-card" to={`/reviews/${r.id}`}>
              <b className="rv-prog">{r.program_title}</b>
              <span className="exp-head">
                <span className={`rv-rec ${r.recommend ? 'yes' : 'no'}`}>{r.recommend ? '추천해요' : '추천 안 해요'}</span>
                <Stars n={r.score} />
              </span>
              <span className="exp-quote">{r.body}</span>
              {r.tip && (
                <span className="exp-tip">
                  <b>준비 팁</b>
                  {r.tip}
                </span>
              )}
              <span className="exp-by">{by}</span>
            </Link>
          ))
        ) : (
          <p className="up-empty">아직 쓴 리뷰가 없어요</p>
        )}
      </Sec>
    </main>
  )
}
