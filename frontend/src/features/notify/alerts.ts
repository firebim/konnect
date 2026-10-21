import { api } from '../../api/client.ts'
import type { Alerts } from '../../api/types.ts'

// 알림함 목록(notify 6-2절). /alerts의 loader이고 받은 그대로 돌려준다.
export const loadAlerts = () => api<Alerts>('GET', '/alerts')
