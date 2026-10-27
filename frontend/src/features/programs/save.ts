import { createContext, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { useRouteLoaderData } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED } from '../../api/errors.ts'
import type { Me, ProgramItem } from '../../api/types.ts'
import { toast } from '../../components/Toast.tsx'
import { toastMeError } from '../account/me.ts'
import { askPush } from '../notify/push.ts'
import { useRefreshScreen } from '../shell/nav.ts'

type Saved = Pick<ProgramItem, 'saved' | 'notify' | 'saved_count'>

// 별을 누른 처리. 홈과 상세가 useSaves()의 star를 넘긴다. 넘기지 않은 곳(카드만 그린 시험)의 별은 아무 일도 하지 않는다.
export const StarContext = createContext<(p: ProgramItem, el: HTMLElement) => void>(() => {})

// 담기(programs 3-7절). 누르면 화면을 먼저 바꾸고 저장한다. 바꾼 값은 받은 데이터 위에 식별자로 얹어 화면을 떠날 때까지 둔다.
// 다시 받아도 얹은 값이 이기므로, 저장이 끝나기 전에 다시 받은 옛 값이 별을 되돌리지 않는다.
// onCountsChanged: 저장되면 shell이 달력 메뉴 점을 다시 센다(shell 4-6절). 주소 표가 넘긴다. 저장한 프로그램의 식별자를 준다.
export function useSaves(onCountsChanged?: (id: number) => void) {
  const [saves, setSaves] = useState<Record<number, Saved>>({})
  // 프로그램마다 보낸 요청: 앞 요청(last), 누른 횟수(n), 서버에 있다고 아는 마지막 값(ok)
  const sent = useRef<Record<number, { last: Promise<unknown>; n: number; ok: Saved }>>({})
  const me = useRouteLoaderData('root') as Me | null | undefined
  // 화면이 붙을 때의 계정 번호. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 계정이 누른 담기를 새 번호로 보내지 않는다(6-4절).
  const [meId] = useState(me?.id)
  const refresh = useRefreshScreen()
  const merge = <T extends { id: number }>(p: T): T => (saves[p.id] ? { ...p, ...saves[p.id] } : p)

  // notify가 null이면 해제(DELETE), 아니면 담기나 알림 값 바꾸기(PUT)다. 같은 프로그램의 요청은 누른 차례대로 하나씩 보내
  // 서버가 순서를 바꾸지 않게 하고, 마지막으로 누른 것의 결과만 화면에 쓴다. 성공하면 응답 값(담은 인원 포함)을 쓰고,
  // 실패하면 서버에 있다고 아는 마지막 값으로 되돌린다(DIFF-287).
  const save = (p: ProgramItem, notify: boolean | null) => {
    const set = (s: Saved) => setSaves((m) => ({ ...m, [p.id]: s }))
    // 처음 누를 때는 얹은 값이 없으니 p가 받은 데이터 그대로다.
    const q = (sent.current[p.id] ??= { last: Promise.resolve(), n: 0, ok: { saved: p.saved, notify: p.notify, saved_count: p.saved_count } })
    const n = ++q.n
    const saved = notify !== null
    set({ saved, notify, saved_count: p.saved_count + (saved === p.saved ? 0 : saved ? 1 : -1) })
    const send = () =>
      saved
        ? api<Saved>('PUT', `/programs/${p.id}/save`, { body: { me_id: meId, notify } })
        : api<Saved>('DELETE', `/programs/${p.id}/save`, { query: { me_id: meId } })
    q.last = q.last.then(send, send).then(
      (s) => {
        q.ok = s
        if (q.n === n) set(s)
        onCountsChanged?.(p.id)
      },
      (err) => {
        if (q.n !== n) return
        set(q.ok)
        // 졸업생 전용 막힘은 토스트 없이 무시한다(programs 6-1절).
        if (!(err instanceof ApiError && err.code === 'students_only')) toastMeError(err, SAVE_FAILED)
      },
    )
  }

  // '켜기'(DIFF-114, DIFF-115): 마이페이지 마감 알림 스위치를 켠다. 휴대폰 알림 허락은 저장보다 먼저 묻고 기다리지 않는다
  // (notify 3-7절). 켠 뒤 내 정보를 다시 받아 그다음부터는 '켜기'를 붙이지 않는다.
  const turnOn = () => {
    void askPush('deadline')
    return api('PATCH', '/me', { body: { me_id: me?.id, notify_deadline: true } }).then(
      () => {
        toast('마감 알림을 켰어요')
        void refresh()
      },
      (err) => toastMeError(err, SAVE_FAILED),
    )
  }

  // 별(목록·맞춤 추천·대신 지원 카드). 별로 담으면 늘 알림 켜짐이다(DIFF-112).
  const star = (p: ProgramItem, el: HTMLElement) => {
    if (!p.saved) void askPush('save')
    // 관심 탭에서 해제하거나 맞춤 추천에서 담으면 그 카드가 없어진다. 초점은 목록이면 그 자리에 오는 별(별이 없으면 빈 안내)로,
    // 맞춤 추천이면 첫 장부터 다시 보이므로(DIFF-279) 첫 장의 별로 옮긴다. 마지막 장을 담아 추천 칸이 통째로 없어지면
    // 고른 탭으로 옮긴다. 바로 아래 검색칸은 휴대폰에서 자판이 올라오므로 건너뛴다.
    const box = el.closest('#home-list, .rec')
    const i = box ? [...box.querySelectorAll('.pc-star')].indexOf(el) : -1
    flushSync(() => save(p, p.saved ? null : true))
    if (box && !el.isConnected) {
      const stars = box.querySelectorAll<HTMLElement>('.pc-star')
      const to = !box.isConnected
        ? document.querySelector<HTMLElement>('.ftab[aria-selected="true"]')
        : box.matches('.rec')
          ? stars[0]
          : (stars[i] ?? stars[stars.length - 1] ?? box.querySelector<HTMLElement>('.list-empty'))
      to?.focus()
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

  // 상세의 '마감 알림'(3-7절). 담았고 켜져 있으면 담기는 두고 끈다. 그 밖에는 켜고, 담지 않았으면 담기도 한다.
  const bell = (p: ProgramItem) => {
    if (p.saved && p.notify) {
      save(p, false)
      return toast('마감 알림을 껐어요')
    }
    void askPush('deadline')
    save(p, true)
    const text = `마감 7일 전과 1일 전에 알려드려요${p.saved ? '' : ' · 관심 프로그램에도 담았어요'}`
    if (me?.notify_deadline === false) toast(`${text} · 마이페이지에서 마감 알림을 켜야 받아요`, { label: '켜기', onClick: turnOn })
    else toast(text)
  }

  return { merge, star, bell }
}
