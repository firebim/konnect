import { api } from '../../api/client.ts'
import type { Gain } from '../../api/types.ts'

// 입력하면 판정되는 건수(programs 6-7절, 8절). 마이페이지의 '입력하면 n건 판정'과 온보딩의 '지금 모르는 프로그램 N개'에 쓴다.
export const loadGain = () => api<Gain>('GET', '/programs/gain')
