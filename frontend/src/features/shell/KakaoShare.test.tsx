import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Toaster } from '../../components/Toast.tsx'
import { KakaoShare } from './KakaoShare.tsx'

// 홈의 카카오톡 공유(front.md F62, shell 3-12절).
const FAILED = '카카오톡을 열지 못했어요. 잠시 뒤 다시 시도해 주세요'
const scripts = () => document.querySelectorAll<HTMLScriptElement>('script[src*="kakao"]')

beforeEach(() => {
  vi.stubEnv('VITE_KAKAO_JS_KEY', 'fake-js-key')
})
afterEach(() => {
  vi.unstubAllEnvs()
  scripts().forEach((s) => s.remove())
  delete (window as { Kakao?: unknown }).Kakao
})

function open() {
  const router = createMemoryRouter(
    [
      {
        path: '/',
        element: (
          <>
            <KakaoShare />
            <Toaster />
          </>
        ),
      },
    ],
    { initialEntries: ['/'] },
  )
  render(<RouterProvider router={router} />)
  return userEvent.setup()
}

const fakeKakao = (sendDefault = vi.fn()) => ({ init: vi.fn(), isInitialized: vi.fn(() => false), Share: { sendDefault } })

// 스크립트를 받았다고 치고 SDK를 단다.
function loaded(kakao = fakeKakao()) {
  ;(window as { Kakao?: unknown }).Kakao = kakao
  fireEvent.load(scripts()[0]!)
  return kakao
}

const openSheet = async (user: ReturnType<typeof open>) => user.click(await screen.findByRole('button', { name: '카카오톡으로 공유' }))

test('홈을 그려도 카카오 스크립트를 받지 않는다', () => {
  open()
  expect(scripts()).toHaveLength(0)
})

test('버튼을 누르면 미리보기 창이 열리지만 아직 스크립트는 받지 않는다', async () => {
  const user = open()
  await openSheet(user)
  expect(await screen.findByRole('heading', { name: '카카오톡으로 공유' })).toBeTruthy()
  expect(screen.getByText('Konnect | 국민대 공지를 한곳에서')).toBeTruthy()
  expect(screen.getByText('내 조건으로 지원할 수 있는 프로그램을 모아 보고, 먼저 해본 선배에게 물어보세요.')).toBeTruthy()
  expect(screen.getByText(location.origin + '/')).toBeTruthy()
  expect(scripts()).toHaveLength(0)
})

test('보내기를 누르면 고정 주소에서 스크립트를 받고, 받으면 제목·소개·아이콘·주소만 보낸다', async () => {
  const user = open()
  await openSheet(user)
  await user.click(await screen.findByRole('button', { name: '카카오톡으로 보내기' }))
  const script = scripts()[0]!
  expect(script.src).toBe('https://t1.kakaocdn.net/kakao_js_sdk/2.8.4/kakao.min.js')
  expect(script.integrity).toMatch(/^sha384-/)
  expect(script.crossOrigin).toBe('anonymous')
  const kakao = loaded()
  const url = location.origin + '/'
  await waitFor(() => expect(kakao.Share.sendDefault).toHaveBeenCalledTimes(1))
  expect(kakao.init).toHaveBeenCalledWith('fake-js-key')
  expect(kakao.Share.sendDefault).toHaveBeenCalledWith({
    objectType: 'feed',
    content: {
      title: 'Konnect | 국민대 공지를 한곳에서',
      description: '내 조건으로 지원할 수 있는 프로그램을 모아 보고, 먼저 해본 선배에게 물어보세요.',
      imageUrl: url + 'konnect-app-icon.jpg',
      link: { mobileWebUrl: url, webUrl: url },
    },
  })
  await waitFor(() => expect(screen.queryByRole('heading', { name: '카카오톡으로 공유' })).toBeNull())
})

test('스크립트를 받은 뒤에는 다시 받지 않고 공유만 연다', async () => {
  const user = open()
  await openSheet(user)
  await user.click(await screen.findByRole('button', { name: '카카오톡으로 보내기' }))
  const kakao = loaded()
  await waitFor(() => expect(kakao.Share.sendDefault).toHaveBeenCalledTimes(1))
  await waitFor(() => expect(screen.queryByRole('heading', { name: '카카오톡으로 공유' })).toBeNull())
  await openSheet(user)
  await user.click(await screen.findByRole('button', { name: '카카오톡으로 보내기' }))
  await waitFor(() => expect(kakao.Share.sendDefault).toHaveBeenCalledTimes(2))
  expect(scripts()).toHaveLength(1)
})

test('스크립트를 받지 못하면 토스트를 띄우고 다시 누르면 다시 받는다', async () => {
  const user = open()
  await openSheet(user)
  await user.click(await screen.findByRole('button', { name: '카카오톡으로 보내기' }))
  fireEvent.error(scripts()[0]!)
  expect(await screen.findByText(FAILED)).toBeTruthy()
  expect(scripts()).toHaveLength(0)
  await openSheet(user)
  await user.click(await screen.findByRole('button', { name: '카카오톡으로 보내기' }))
  expect(scripts()).toHaveLength(1)
})

test('공유를 열지 못하면 토스트를 띄운다', async () => {
  const user = open()
  await openSheet(user)
  await user.click(await screen.findByRole('button', { name: '카카오톡으로 보내기' }))
  loaded(
    fakeKakao(
      vi.fn(() => {
        throw new Error('blocked')
      }),
    ),
  )
  expect(await screen.findByText(FAILED)).toBeTruthy()
})
