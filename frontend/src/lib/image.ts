// 고른 사진을 긴 변 side px 이하의 JPEG(품질 quality)로 다시 그린다(시안과-다른-것 79번 프로필 1024px, 82번 참여 인증 2048px,
// v2-1106.md 11-2절 대화 사진 1280px 품질 0.8).
// 큰 휴대폰 사진도 15초 안에 올라가고, 찍은 위치 같은 EXIF가 빠진다. 투명한 PNG는 흰 바탕에 그린다.
// 그리지 못하는 파일이면 거부된 약속이다.
export async function shrink(file: File, side: number, quality = 0.85) {
  const img = await createImageBitmap(file)
  const k = Math.min(1, side / Math.max(img.width, img.height))
  const c = document.createElement('canvas')
  c.width = Math.round(img.width * k)
  c.height = Math.round(img.height * k)
  const ctx = c.getContext('2d')!
  ctx.fillStyle = '#fff'
  ctx.fillRect(0, 0, c.width, c.height)
  ctx.drawImage(img, 0, 0, c.width, c.height)
  img.close()
  return new Promise<Blob>((ok, fail) => c.toBlob((b) => (b ? ok(b) : fail(new Error('toBlob'))), 'image/jpeg', quality))
}
