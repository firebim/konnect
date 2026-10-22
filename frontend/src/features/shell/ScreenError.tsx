import { useContext, useEffect, useLayoutEffect, useRef } from 'react'
import { useRevalidator, useRouteError, useRouteLoaderData } from 'react-router'
import { ApiError } from '../../api/client.ts'
import { LoadError, Loading } from '../../components/Loading.tsx'
import '../../styles/shell.css'
import { FailedContext } from './Frame.tsx'
import { useRefreshScreen } from './nav.ts'
import { NotFound } from './NotFound.tsx'

// 처음 데이터를 받지 못하면(서버에 닿지 못함·500대) 그 자리에 안내와 '다시 시도'를 둔다(shell 4-5절). 오류 내용은
// 보이지 않는다. 맨 위 주소(메뉴 없이 화면 전체)와 loader가 있는 주소의 ErrorBoundary다. 안내는 그 주소의 모듈이 정한다.
// '다시 시도'는 내 정보와 그 주소를 다시 받고, 받는 동안 그 자리에 불러오는 중을 둔다.
export function ScreenError({ text }: { text?: string }) {
  const error = useRouteError()
  const me = useRouteLoaderData('root')
  const refresh = useRefreshScreen()
  const retrying = useRevalidator().state === 'loading'
  const main = useRef<HTMLElement>(null)
  const retried = useRef(false)
  // 처음 데이터가 404면 찾을 수 없는 화면이다(shell 4-5절). 맨 위 주소는 내 정보가 없어 그 화면을 그릴 수 없다.
  const notFound = me && error instanceof ApiError && error.status === 404
  // 화면 틀이 실패 안내의 위쪽 줄('<')을 그리게 칠하기 전에 알린다(Frame의 FailedContext).
  const setFailed = useContext(FailedContext)
  useLayoutEffect(() => {
    setFailed(true)
    return () => setFailed(false)
  }, [setFailed])
  // 코드 실수는 화면에 보이지 않는 대신 console에 남긴다. ApiError는 422의 보낸 값이 들어 있을 수 있어 찍지 않는다.
  useEffect(() => {
    if (!(error instanceof ApiError)) console.error(error)
  }, [error])
  // '다시 시도' 버튼이 없어지면 초점이 body로 간다(F6 리뷰). 다시 받는 동안과 또 실패하면 이 자리, 받아서 이 안내가
  // 없어지거나 찾을 수 없는 화면으로 바뀌면 화면 자리(맨 위 화면의 #screen)로 옮긴다.
  useEffect(
    () => () => {
      if (retried.current && document.activeElement === document.body) document.getElementById('screen')?.focus()
    },
    [notFound],
  )
  if (notFound) return <NotFound />
  const retry = () => {
    retried.current = true
    main.current?.focus()
    void refresh()
  }
  return (
    <main ref={main} tabIndex={-1} className="screen-error">
      {retrying ? <Loading /> : <LoadError text={text} onRetry={retry} />}
    </main>
  )
}
