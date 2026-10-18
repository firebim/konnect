/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// 화면 주소 앞부분. Vercel은 비워 두어 '/'이고, 교수님 서버는 VITE_BASE=/konnect/로 빌드한다.
const base = process.env.VITE_BASE || '/'

export default defineConfig({
  base,
  plugins: [react()],
  server: {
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
  },
})
