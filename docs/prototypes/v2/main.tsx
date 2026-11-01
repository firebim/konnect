// build_v2.mjs가 화면을 꺼낼 때 여는 앱의 진입 파일. 운영 앱(frontend/src/main.tsx)과 같은 App·주소 표를 쓰고,
// 다른 것은 주소를 해시(#/programs/41230)로 둔 것뿐이다. 파일을 바로 열어도(file://) 주소를 고를 수 있게 하려는 것이다.
// 가짜 응답(frontend/src/mocks)은 build_v2.mjs가 켠다. 글꼴은 index.html의 Google 글꼴이다.
import '../../../frontend/src/styles/tokens.css'
import '../../../frontend/src/styles/base.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createHashRouter } from 'react-router'
import App, { holdSplash, routes } from '../../../frontend/src/App.tsx'

holdSplash()
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App router={createHashRouter(routes)} />
  </StrictMode>,
)
