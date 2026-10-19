import { createBrowserRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { Toaster } from './components/Toast.tsx'

// 주소 표. 화면은 shell이 채운다.
const router = createBrowserRouter(
  [
    {
      path: '/',
      element: (
        <main>
          <h1>konnect</h1>
        </main>
      ),
    },
  ],
  { basename: import.meta.env.BASE_URL },
)

export default function App() {
  return (
    <>
      <RouterProvider router={router} />
      <Toaster />
    </>
  )
}
