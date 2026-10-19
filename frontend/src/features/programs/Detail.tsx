import { Fragment, useEffect } from 'react'
import { useLoaderData, useNavigate, useParams, type LoaderFunctionArgs } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import type { ProgramDetail } from '../../api/types.ts'
import { CategoryTag } from '../../components/CategoryTag.tsx'
import { DDay } from '../../components/DDay.tsx'
import { CATEGORIES } from '../../lib/category.ts'
import { formatRange, normDates } from '../../lib/date.ts'
import '../../styles/detail.css'

// 처음 불러오기 실패 안내(DIFF-269). 홈·상세·달력 주소의 ErrorBoundary가 쓴다.
export const LOAD_FAIL = '프로그램을 불러오지 못했어요'

// 상세를 받는다(programs 8절). 404면 그대로 던져 shell이 찾을 수 없는 화면을 보인다.
export async function loadProgram(id: string) {
  // 숫자가 아닌 식별자는 부르지 않고 404와 같게 던진다. api()의 경로 검사는 ApiError가 아닌 Error를 던져
  // 다시 시도 안내가 되기 때문이다(F2 리뷰).
  if (!/^\d+$/.test(id)) throw new ApiError(404, 'program_not_found', null)
  return api<ProgramDetail>('GET', `/programs/${id}`)
}

// 상세 주소의 loader. 앱의 주소 표가 guard로 감싸 붙인다.
export const detailLoader = ({ params }: LoaderFunctionArgs) => loadProgram(params.id ?? '')

// 첫 줄(이름표 · 부서, 큰 D-day)과 제목(programs 3-5절). 리뷰 한 줄(community)이 이 아래, 모집 기간 위에 온다.
export function ProgramHead({ data }: { data: ProgramDetail }) {
  const tagged = CATEGORIES.some((c) => c.key === data.category)
  return (
    <>
      <div className="dt-head">
        <span className="dt-meta">
          {tagged && (
            <>
              <CategoryTag category={data.category} />
              {' · '}
            </>
          )}
          {data.dept}
        </span>
        <DDay end={data.apply_end} closed={data.closed} place="detail" />
      </div>
      <h1 className="title">{data.title}</h1>
    </>
  )
}

// 모집 기간과 담은 인원. 졸업생 응답에는 담은 인원이 없다(3-6절).
export function ProgramPeriod({ data }: { data: ProgramDetail }) {
  const range = formatRange(data.apply_start, data.apply_end) || '모집 기간은 공지 원문에서 확인해 주세요'
  return (
    <p className="label">
      {range}
      {'saved_count' in data && ` · ${data.saved_count}명이 담음`}
    </p>
  )
}

// 공지 요약과 공지 원문 링크(3-5절)
export function ProgramSummary({ data }: { data: ProgramDetail }) {
  const posted = 'posted_at' in data ? data.posted_at : null
  return (
    <section className="section">
      <div className="h-row">
        <h2>공지 요약</h2>
        <a className="h-link" href={data.url} target="_blank" rel="noopener">
          공지 원문 ↗
        </a>
      </div>
      {data.needs_original && (
        <p className="label">
          <b>원문 확인 필요</b> · 포스터나 첨부에 있는 내용은 읽지 못했어요. 공지 원문에서 확인해 주세요
        </p>
      )}
      {data.summary_table.length ? (
        <dl className="kv">
          {data.summary_table.map(([k, v], i) => (
            <Fragment key={i}>
              <dt>{k}</dt>
              <dd>{normDates(v, posted)}</dd>
            </Fragment>
          ))}
        </dl>
      ) : (
        <p className="label">요약을 만들지 못했어요. 공지 원문에서 확인해 주세요</p>
      )}
    </section>
  )
}

// 프로그램 상세(programs 3-5·3-6절). 판정 줄(F16), 대신 지원(F16), 준비할 것(F18), 버튼 줄(F17)은 그 작업이 더한다.
export function Detail() {
  const data = useLoaderData<typeof detailLoader>()
  const { id } = useParams()
  const navigate = useNavigate()
  // 대표가 아닌 공지의 식별자면 서버가 대표 프로그램을 주므로 주소를 그 식별자로 바꿔 쓴다(DIFF-286). loader에서
  // replace()를 던지면 앱 안에서 옮겨 올 때 아직 기록에 오르기 전이라 떠나온 화면의 기록을 덮어써서, 그린 뒤에 바꾼다.
  // 받은 것이 이미 대표 프로그램이라 바꾼 주소에서 다시 받지 않는다(shouldReload 규칙 4가 이 값을 돌려준다).
  useEffect(() => {
    if (String(data.id) !== id) navigate(`/programs/${data.id}`, { replace: true, defaultShouldRevalidate: false })
  }, [data.id, id, navigate])
  return (
    <main className="detail">
      <div className="detail-top">
        <ProgramHead data={data} />
        <ProgramPeriod data={data} />
      </div>
      <hr className="band" />
      <ProgramSummary data={data} />
    </main>
  )
}
