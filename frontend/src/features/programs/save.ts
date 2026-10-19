import { createContext, useState } from 'react'
import { flushSync } from 'react-dom'
import { useRouteLoaderData } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED, toastApiError } from '../../api/errors.ts'
import type { Me, ProgramItem } from '../../api/types.ts'
import { toast } from '../../components/Toast.tsx'
import { useRefreshScreen } from '../shell/nav.ts'

type Saved = Pick<ProgramItem, 'saved' | 'notify' | 'saved_count'>

// 별을 누른 처리. 홈과 상세가 useSaves()의 star를 넘긴다. 넘기지 않은 곳(카드만 그린 시험)의 별은 아무 일도 하지 않는다.
export const StarContext = createContext<(p: ProgramItem, el: HTMLElement) => void>(() => {})

// 담기(programs 3-7절). 누르면 화면을 먼저 바꾸고 저장한다. 바꾼 값은 받은 데이터 위에 식별자로 얹어 화면을 떠날 때까지 둔다.
// 다시 받아도 얹은 값이 이기므로, 저장이 끝나기 전에 다시 받은 옛 값이 별을 되돌리지 않는다.
export function useSaves() {
  const [saves, setSaves] = useState<Record<number, Saved>>({})
  const me = useRouteLoaderData('root') as Me | null | undefined
  const refresh = useRefreshScreen()
  const merge = <T extends { id: number }>(p: T): T => (saves[p.id] ? { ...p, ...saves[p.id] } : p)

  // notify가 null이면 해제(DELETE), 아니면 담기나 알림 값 바꾸기(PUT)다. 실패하면 누르기 전으로 되돌린다(DIFF-287).
  const save = (p: ProgramItem, notify: boolean | null) => {
    const set = (s: Saved) => setSaves((m) => ({ ...m, [p.id]: s }))
    const saved = notify !== null
    set({ saved, notify, saved_count: p.saved_count + (saved === p.saved ? 0 : saved ? 1 : -1) })
    const req = saved ? api('PUT', `/programs/${p.id}/save`, { body: { notify } }) : api('DELETE', `/programs/${p.id}/save`)
    req.catch((err) => {
      set({ saved: p.saved, notify: p.notify, saved_count: p.saved_count })
      // 졸업생 전용 막힘은 토스트 없이 무시한다(programs 6-1절).
      if (!(err instanceof ApiError && err.code === 'students_only')) toastApiError(err, SAVE_FAILED)
    })
  }

  // '켜기'(DIFF-114, DIFF-115): 마이페이지 마감 알림 스위치를 켠다. 휴대폰 알림 허락 묻기(notify의 askPush('deadline'))는
  // notify 작업이 요청 앞에 넣는다. 켠 뒤 내 정보를 다시 받아 그다음부터는 '켜기'를 붙이지 않는다.
  const turnOn = () =>
    api('PATCH', '/me', { body: { notify_deadline: true } }).then(
      () => {
        toast('마감 알림을 켰어요')
        void refresh()
      },
      (err) => toastApiError(err, SAVE_FAILED),
    )

  // 별(목록·맞춤 추천·대신 지원 카드). 별로 담으면 늘 알림 켜짐이다(DIFF-112).
  const star = (p: ProgramItem, el: HTMLElement) => {
    // 관심 탭에서 해제하거나 맞춤 추천에서 담으면 그 카드가 없어지므로, 초점을 그 자리에 오는 별로 옮긴다.
    const i = [...document.querySelectorAll('.pc-star')].indexOf(el)
    flushSync(() => save(p, p.saved ? null : true))
    if (!el.isConnected) {
      const stars = document.querySelectorAll<HTMLElement>('.pc-star')
      ;(stars[i] ?? stars[stars.length - 1])?.focus()
    }
    // 되돌리기는 해제 전의 알림 값으로 다시 담는다(PLAN-877).
    if (p.saved)
      toast('담기를 해제했어요', {
        label: '되돌리기',
        onClick: () => save({ ...p, saved: false, notify: null, saved_count: p.saved_count - 1 }, p.notify),
      })
    else if (me?.notify_deadline === false)
      toast('관심 프로그램에 담았어요 · 마이페이지에서 마감 알림을 켜야 받아요', { label: '켜기', onClick: turnOn })
    else toast('관심 프로그램에 담았어요')
  }

  return { merge, star }
}
