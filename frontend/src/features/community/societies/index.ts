import type { Society } from '../../../api/types.ts'
import ebizen from './e-bizen.jpg'
import hansarang from './hansarang.jpg'
import itis from './itis.jpg'
import sita from './sita.jpg'
import xville from './x-ville.jpg'

// 학회 프로필 사진(시안 v2 SOCIETY_IMG). 팀원이 준 학회별 jpg를 그대로 옮겼다. 무소속은 사진이 없다.
export const SOCIETY_IMG: Partial<Record<Society, string>> = {
  'E-bizen': ebizen,
  ITIS: itis,
  SITA: sita,
  'X-ville': xville,
  한사랑: hansarang,
}
