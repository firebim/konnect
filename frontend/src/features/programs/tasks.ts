import { useRef, useState } from 'react'
import { useRouteLoaderData } from 'react-router'
import { api, ApiError } from '../../api/client.ts'
import { SAVE_FAILED, toastApiError } from '../../api/errors.ts'
import type { Me } from '../../api/types.ts'
import { toastMeError } from '../account/me.ts'

type Task = { no: number; done: boolean }

// 준비할 일 체크(programs 3-5·3-9절, 6-5절). 상세와 달력이 쓴다. 화면을 먼저 바꾸고 저장하며 토스트는 없다.
// 바꾼 값은 받은 데이터 위에 '프로그램-순서'로 얹는다. 같은 할 일의 요청은 누른 차례대로 하나씩 보내고, 마지막으로 누른 것의
// 결과만 화면에 쓴다. 실패하면 서버에 있다고 아는 마지막 값으로 되돌려 빨리 두 번 눌러 둘 다 실패해도 처음 값이다(save.ts와 같다).
// 그 할 일이 다시 추출되어 없으면(task_not_found) reload로 다시 받고, 받은 뒤에 얹은 값을 버린다.
// onCountsChanged: 저장되거나 다시 받으면 shell이 달력 메뉴 점을 다시 센다(shell 4-6절). 주소 표가 넘긴다.
export function useTaskChecks(reload: () => Promise<unknown>, onCountsChanged?: () => void) {
  const [checks, setChecks] = useState<Record<string, boolean | undefined>>({})
  // 화면이 붙을 때의 계정 번호. 그 뒤 내 정보를 다시 받아 번호가 바뀌어도 앞 계정이 누른 체크를 새 번호로 보내지 않는다(6-5절).
  const me = useRouteLoaderData('root') as Me | null | undefined
  const [meId] = useState(me?.id)
  // 할 일마다 보낸 요청: 앞 요청(last), 누른 횟수(n), 받은 데이터 뒤로 저장된 값(ok. 없으면 받은 데이터가 서버 값이다)
  const sent = useRef<Record<string, { last: Promise<unknown>; n: number; ok?: boolean }>>({})
  const merge = <T extends Task>(programId: number, t: T): T => {
    const done = checks[`${programId}-${t.no}`]
    return done === undefined ? t : { ...t, done }
  }

  // task는 merge한 값이다.
  const toggle = (programId: number, task: Task) => {
    const key = `${programId}-${task.no}`
    // undefined면 얹은 값을 지워 받은 데이터로 돌아간다.
    const set = (done?: boolean) => setChecks((m) => ({ ...m, [key]: done }))
    const q = (sent.current[key] ??= { last: Promise.resolve(), n: 0 })
    const n = ++q.n
    const done = !task.done
    set(done)
    const send = () => api<{ done: boolean }>('PUT', `/programs/${programId}/tasks/${task.no}`, { body: { me_id: meId, done } })
    q.last = q.last.then(send, send).then(
      (r) => {
        q.ok = r.done
        if (q.n === n) set(r.done)
        onCountsChanged?.()
      },
      (err) => {
        if (q.n !== n) return
        set(q.ok)
        // 졸업생 전용 막힘은 토스트 없이 무시한다(programs 6-1절).
        if (err instanceof ApiError && err.code === 'students_only') return
        toastMeError(err, SAVE_FAILED)
        // 다시 받은 데이터가 서버 값이므로 받은 뒤에 얹은 값과 저장된 값을 버린다. 다시 받지 못하면 얹은 값을 둔다.
        // 끝나지 않은 요청은 줄에 그대로 두어 다시 눌러도 차례를 지킨다.
        if (err instanceof ApiError && err.code === 'task_not_found')
          reload().then(() => {
            setChecks({})
            for (const s of Object.values(sent.current)) s.ok = undefined
            onCountsChanged?.()
          }, toastApiError)
      },
    )
  }

  return { merge, toggle }
}
