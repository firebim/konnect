// 글꼴은 Google 글꼴 서버가 아니라 우리 주소에서 낸다(base 7-1절). 가변 글꼴 하나가 굵기 100~900을 모두 낸다.
// CSS를 화면 코드보다 먼저 불러온다.
import '@fontsource-variable/noto-sans-kr'
import './styles/tokens.css'
import './styles/base.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter } from 'react-router'
import App, { routes } from './App.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App router={createBrowserRouter(routes, { basename: import.meta.env.BASE_URL })} />
  </StrictMode>,
)
