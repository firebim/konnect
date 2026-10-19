import { replace, type LoaderFunctionArgs, type ShouldRevalidateFunctionArgs } from 'react-router'
import { ApiError } from '../../api/client.ts'

// 하위 경로(교수님 서버 /konnect/)를 뗀 앱 안 주소로, 주소 표의 주소와 견줄 때 쓴다. React Router가
// loader·shouldRevalidate에 주는 주소에는 하위 경로가 붙어 있다. 반대로 loader가 던지는 replace('/login')에는
// React Router가 하위 경로를 붙인다. React Router처럼 %를 풀고 대소문자를 가리지 않으며 끝의 '/'를 무시한다.
export function appPath(url: URL) {
  let path = url.pathname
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

// 모든 주소의 shouldRevalidate(shell 4-4절). 다시 받기 중과 같은 주소(창 열기)의 규칙은 F7 ②에서 더한다.
export function shouldReload({ currentUrl, nextUrl, defaultShouldRevalidate }: ShouldRevalidateFunctionArgs) {
  const from = appPath(currentUrl)
  const to = appPath(nextUrl)
  // 처음 절차에 들어가거나 나오면 맨 위 주소가 내 정보를 다시 받아 4-2절 표를 다시 따른다.
  if (from !== to && (ENTRY.includes(from) || ENTRY.includes(to))) return true
  return defaultShouldRevalidate
}
