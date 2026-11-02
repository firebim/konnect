import { beforeEach, vi } from 'vitest'

// 가짜 응답(src/mocks)의 마감일이 2026-10-29~11-14 언저리라, 실제 날짜가 지나면 홈 목록에서 빠져 시험이 깨진다.
// 모든 시험의 오늘을 2026-10-29로 고정한다. 날짜가 중요한 시험은 자기 시각을 vi.setSystemTime으로 다시 정한다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-29T12:00:00+09:00'))
})
