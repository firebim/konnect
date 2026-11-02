/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// 화면 주소 앞부분. Vercel은 비워 두어 '/'이고, 교수님 서버는 VITE_BASE=/konnect/로 빌드한다.
// .env 파일은 이 설정보다 늦게 읽히므로 VITE_BASE는 빌드하는 창의 환경변수로만 준다.
const base = process.env.VITE_BASE || '/'
// 끝의 '/'가 빠진 값이나 Git Bash가 Windows 경로로 바꾼 값은 api 주소를 조용히 깨뜨리므로 여기서 멈춘다.
if (!/^\/(?:[^/]+\/)*$/.test(base)) {
  throw new Error(`VITE_BASE는 '/'로 시작하고 '/'로 끝나야 한다: ${base}`)
}

export default defineConfig({
  base,
  plugins: [react()],
  server: {
    // 기본값 localhost는 IPv6(::1)에만 열려 127.0.0.1로 닿지 않을 때가 있다.
    host: '127.0.0.1',
    // 개발 중 '{앞부분}api/...' 요청을 FastAPI의 '/api/...'로 넘긴다. 교수님 서버의 IIS와 같은 모양이다.
    proxy: {
      [`${base}api/`]: {
        target: 'http://127.0.0.1:8000',
        rewrite: (path) => path.slice(base.length - 1),
      },
    },
  },
  test: {
    environment: 'jsdom',
    // Testing Library는 전역 afterEach가 있어야 시험마다 그린 화면을 지운다.
    // 전역의 자료형은 넣지 않았으므로 시험 파일은 test·expect를 'vitest'에서 import한다.
    globals: true,
    // 내 PC의 .env.local이 가짜 응답을 켜도 시험은 서버 쪽으로 돈다. 가짜 응답 시험은 vi.stubEnv로 켠다.
    env: { VITE_USE_MOCKS: 'false' },
    setupFiles: ['./src/test-clock.ts'],
  },
})
