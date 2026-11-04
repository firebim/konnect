import { expect, test } from 'vitest'
import { TERMS } from './terms.ts'

// 처리방침 본문에서 한 조(제n조 제목부터 다음 조 제목 앞까지)를 글자만 꺼낸다.
function article(n: number): string {
  const body = TERMS.privacy.body
  const start = body.indexOf(`<h3>제${n}조(`)
  const end = body.indexOf(`<h3>제${n + 1}조(`)
  expect(start).toBeGreaterThan(-1)
  expect(end).toBeGreaterThan(start)
  return body.slice(start, end).replace(/<[^>]+>/g, ' ')
}

// v2-1106 6절 5번: 대화 사진·링크와 신고 사유를 제2조 항목 표에, 대화 사진·신고 사유 보관을 제4조에 더한다.
test('처리방침 제2조 항목 표에 대화 사진·링크와 신고 사유가 있다', () => {
  const a2 = article(2)
  expect(a2).toContain('대화 사진·링크(2026년 11월 6일부터, 보낸 경우)')
  expect(a2).toContain('대화방이 지워지면 함께 지우고')
  expect(a2).toContain('신고되면 운영팀이 확인')
  expect(a2).toContain('신고(2026년 11월 6일부터 고른 사유')
  // 다시 그리기는 화면에서만 한다(서버는 앞 세 바이트와 크기만 본다, v2-1106 11-2절).
  expect(a2).toContain('이 서비스 화면에서 보낸 사진은 보내기 전에')
})

test('처리방침 제4조에 대화 사진과 신고 사유의 보관이 있다', () => {
  const a4 = article(4)
  expect(a4).toContain('대화 내용(2026년 11월 6일부터 사진·링크 포함)을 지웁니다')
  expect(a4).toContain('숨긴 대화 메시지(2026년 11월 6일부터 사진 포함)와 그에 관한 신고 기록(2026년 11월 6일부터 고른 신고 사유와 적은 내용 포함)')
  // 탈퇴한 사람의 사진은 대화가 지워질 때까지 상대 방에 남는다(v2-1106 11-9절).
  expect(a4).toContain('대화 메시지(2026년 11월 6일부터 사진·링크 포함). 작성자를 알아볼 수 있는 정보(이름·학과·학번 등)는 지운 상태이며, 메시지와 사진의 내용은 그대로 남음')
})

// v2-1106 6절 6번: 대화를 요청한 가입자의 프로필이 요청받은 사람에게 보인다(익명 요청은 제외).
test('처리방침 제3조에 대화를 요청한 가입자의 프로필 공개가 있다', () => {
  const a3 = article(3)
  // 서버는 대화방 밖(/people/{id})에서도, 수락 전에도 열어 준다(v2-1106 11-4절).
  expect(a3).toContain('2026년 11월 6일부터, 대화를 요청하면 요청을 받은 이용자가 요청한 사람의 프로필 화면을 열어')
  expect(a3).toContain('이름, 학과·학번, 학년, 학회, 희망 진로(재학생)·경력(졸업생), 참여한 활동, 쓴 리뷰')
  expect(a3).toContain('익명으로 요청한 경우에는 열리지 않습니다')
})
