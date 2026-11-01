// konnect_ui_v2.html의 진입 파일. 운영 앱(frontend/src/main.tsx)과 같은 App·주소 표를 쓰고, 다른 것은 셋뿐이다.
// 1. 주소를 해시(#/programs/41230)로 둔다. 파일을 더블클릭해 열어도(file://) 화면을 옮길 수 있게 하려는 것이다.
// 2. 글꼴은 index.html의 Google 글꼴이다(v2.css).
// 3. 아래에 화면 넘기기 막대(Nav)를 붙인다.
// 가짜 응답(frontend/src/mocks)은 build_v2.mjs가 켠다.
import '../../../frontend/src/styles/tokens.css'
import '../../../frontend/src/styles/base.css'
import './v2.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createHashRouter } from 'react-router'
import App, { holdSplash, routes } from '../../../frontend/src/App.tsx'
import { Nav } from './Nav.tsx'

holdSplash()
const router = createHashRouter(routes)
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App router={router} />
  </StrictMode>,
)
createRoot(document.getElementById('v2-nav')!).render(<Nav router={router} />)
