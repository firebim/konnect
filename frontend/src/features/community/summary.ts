import { api } from '../../api/client.ts'
import type { CommunitySummary } from '../../api/types.ts'

// 점·칸 수(community 3-18절, 6-21절, 8-2절). shell의 화면 틀이 shell 4-6절의 때마다 부른다.
export const loadCommunitySummary = () => api<CommunitySummary>('GET', '/community/summary')
