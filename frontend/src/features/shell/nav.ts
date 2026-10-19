import { replace, useRevalidator, type LoaderFunctionArgs, type ShouldRevalidateFunctionArgs } from 'react-router'
import { ApiError } from '../../api/client.ts'

// 하위 경로(교수님 서버 /konnect/)를 뗀 앱 안 주소로, 주소 표의 주소와 견줄 때 쓴다. React Router가
// loader·shouldRevalidate에 주는 주소에는 하위 경로가 붙어 있다. 반대로 loader가 던지는 replace('/login')에는
// React Router가 하위 경로를 붙인다. React Router처럼 %를 풀고 대소문자를 가리지 않으며 끝의 '/'를 무시한다.
export function appPath({ pathname }: { pathname: string }) {
  let path = pathname
  try {
    path = decodeURI(path)
  } catch {
    // 잘못된 %는 그대로 둔다.
  }
  path = path.toLowerCase()
  const base = import.meta.env.BASE_URL.slice(0, -1).toLowerCase() // '/konnect/' → '/konnect', '/' → ''
  if (path.startsWith(base)) path = path.slice(base.length)
  return path.replace(/\/+$/, '') || '/'
}

// 주소의 loader를 감싸 401 not_logged_in이면 로그인으로 바꿔 쓴다(shell 4-2절). 그 밖의 오류는 그대로 던진다.
export function guard<T>(loader: (args: LoaderFunctionArgs) => Promise<T>) {
  return async (args: LoaderFunctionArgs) => {
    try {
      return await loader(args)
    } catch (e) {
      if (e instanceof ApiError && e.status === 401 && e.code === 'not_logged_in') throw replace('/login')
      throw e
    }
  }
}

const ENTRY = ['/login', '/join']

// 다시 받는 중인 수(shouldReload 규칙 1). refreshWith가 늘리고 줄인다.
let reloading = 0

// run(React Router의 revalidate나 navigate)이 끝날 때까지 같은 주소라도 모든 loader를 다시 부른다(shell 4-4절).
// 약관 동의를 마친 뒤의 옮기기(onAgreed, shell 4-3절)도 두 길 모두 이것으로 감싸야 내 정보를 다시 받아 온보딩이
// 열린다. 첫 기록이면 지금 기록을 /join으로 바꿔 써서, 아니면 한 칸 돌아간 /login에서 맨 위 loader가 /join으로
// 바꿔 써서 옮기기 전 주소(/join)와 같은 주소가 되기 때문이다.
export async function refreshWith(run: () => Promise<void>) {
  reloading++
  try {
    await run()
  } finally {
    reloading--
  }
}

// 다시 받기(shell 7절 refreshScreen). 맨 위 주소(내 정보)와 지금 주소의 loader를 다시 부른다.
// '다시 시도'와 저장 뒤 다시 받기(onReload)가 쓴다.
export function useRefreshScreen() {
  const { revalidate } = useRevalidator()
  return () => refreshWith(revalidate)
}

// 물음 칸 tab(홈의 관심 탭, 채팅의 요청 탭)을 뺀 물음 칸
function withoutTab(url: URL) {
  const q = new URLSearchParams(url.search)
  q.delete('tab')
  return q.toString()
}

// 모든 주소의 shouldRevalidate(shell 4-4절). 먼저 맞는 규칙 하나를 따른다.
export function shouldReload(args: ShouldRevalidateFunctionArgs, now = reloading > 0) {
  // 1. 다시 받기 중이면 같은 주소라도 다시 받는다.
  if (now) return true
  const from = appPath(args.currentUrl)
  const to = appPath(args.nextUrl)
  // 2. 처음 절차에 들어가거나 나오면 맨 위 주소가 내 정보를 다시 받아 4-2절 표를 다시 따른다.
  if (from !== to && (ENTRY.includes(from) || ENTRY.includes(to))) return true
  // 3. 같은 주소(창을 열고 닫음)이거나 tab만 바뀌면 받은 데이터로 그린다. React Router 기본값은 다시 받기다.
  if (from === to && withoutTab(args.currentUrl) === withoutTab(args.nextUrl)) return false
  return args.defaultShouldRevalidate
}
