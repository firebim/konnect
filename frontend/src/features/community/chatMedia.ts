import { shrink } from '../../lib/image.ts'

// 대화방에서 보낼 사진을 긴 변 1280px JPEG(품질 0.8)로 다시 그린다(v2-1106.md 11-2절). JPEG가 아닌 것(PNG·HEIC 등)도 JPEG가 되고
// 찍은 위치 같은 EXIF가 빠진다. 이미지 파일이 아니거나 그리지 못하면 거부된 약속이다(화면은 '이미지 파일만 보낼 수 있어요').
export async function chatPhoto(file: File) {
  if (!file.type.startsWith('image/')) throw new Error('not_image')
  return shrink(file, 1280, 0.8)
}

// 링크 창에 적은 주소를 보낼 주소로 바꾼다(시안 v2 sendLink). 앞에 http(s)://가 없으면 https://를 붙이고, 점이 있는 http·https 주소만
// 받는다(javascript: 같은 주소는 보내지 않는다). 서버 규칙(공백 없는 한 줄, 500자 이하, 11-2절)을 넘으면 받지 않는다. 못 받으면 null이다.
export function toLink(typed: string): string | null {
  const v = typed.trim()
  let u: URL
  try {
    u = new URL(/^https?:\/\//i.test(v) ? v : `https://${v}`)
  } catch {
    return null
  }
  if (!/^https?:$/.test(u.protocol) || !u.hostname.includes('.') || u.href.length > 500 || /\s/.test(u.href)) return null
  return u.href
}

// 링크 글을 링크로 그려도 되는지. 서버가 http·https만 받지만 화면도 한 번 더 본다(javascript: 주소를 링크로 만들지 않는다).
export const isWebLink = (text: string) => /^https?:\/\//i.test(text)

// 링크 카드의 굵은 도메인(시안 v2 linkHost).
export const linkHost = (url: string) => {
  try {
    return new URL(url).hostname
  } catch {
    return url
  }
}
