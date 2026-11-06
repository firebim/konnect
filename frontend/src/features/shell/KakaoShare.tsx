import { Sheet, useSheet } from '../../components/Sheet.tsx'
import { toast } from '../../components/Toast.tsx'
import '../../styles/kakao.css'
import icon from './konnect-app-icon.jpg'

// 홈의 카카오톡 공유(shell 3-12절, 결정 기록 2026-10-18-kakao-share-sdk.md).
// SDK는 '보내기'를 처음 누를 때만 받는다. 고정 주소와 무결성 값은 카카오 개발자 문서(다운로드)의 2.8.4다(DEC-1055).
// 문서 페이지에는 무결성 값이 복사 버튼 뒤에 있어, 이 주소의 파일을 받아 sha384를 직접 계산했다.
const SDK = 'https://t1.kakaocdn.net/kakao_js_sdk/2.8.4/kakao.min.js'
const INTEGRITY = 'sha384-BGX7Wb16GmRFagri4bLJV2DgipVZaU2AI812GZtHtHzzDQJnfHasDXN5houxv45w'

const TITLE = 'Konnect | 국민대 공지를 한곳에서'
const INTRO = '내 조건으로 지원할 수 있는 프로그램을 모아 보고, 먼저 해본 선배에게 물어보세요.'
const FAILED = '카카오톡을 열지 못했어요. 잠시 뒤 다시 시도해 주세요'

type Link = { mobileWebUrl: string; webUrl: string }
type Kakao = {
  init: (key: string) => void
  isInitialized: () => boolean
  Share: { sendDefault: (o: { objectType: 'feed'; content: { title: string; description: string; imageUrl: string; link: Link } }) => void }
}
declare global {
  interface Window {
    Kakao?: Kakao
  }
}

function loadKakao(): Promise<Kakao> {
  if (window.Kakao) return Promise.resolve(window.Kakao)
  // 받는 중인 스크립트가 있으면 새로 달지 않고 그것을 기다린다(두 번 빨리 누름).
  let s = document.querySelector<HTMLScriptElement>(`script[src="${SDK}"]`)
  if (!s) {
    s = document.createElement('script')
    s.src = SDK
    s.integrity = INTEGRITY
    s.crossOrigin = 'anonymous'
    document.head.append(s)
  }
  const script = s
  return new Promise<Kakao>((resolve, reject) => {
    script.addEventListener('load', () => (window.Kakao ? resolve(window.Kakao) : reject(new Error('no Kakao'))))
    script.addEventListener('error', () => {
      // 실패한 스크립트를 남기면 다시 눌러도 받지 않는다.
      script.remove()
      reject(new Error('load failed'))
    })
  })
}

// 첫 화면 주소. 하위 경로(/konnect/)에서도 맞다.
const home = () => location.origin + import.meta.env.BASE_URL

async function send() {
  const kakao = await loadKakao()
  if (!kakao.isInitialized()) kakao.init(import.meta.env.VITE_KAKAO_JS_KEY)
  const url = home()
  // 카카오가 받아 가는 그림이라 공개 주소가 있는 public의 것을 쓴다(shell 9절).
  kakao.Share.sendDefault({
    objectType: 'feed',
    content: { title: TITLE, description: INTRO, imageUrl: url + 'konnect-app-icon.jpg', link: { mobileWebUrl: url, webUrl: url } },
  })
}

// 시안의 카카오톡 말풍선(konnect_ui.html:1192-1202).
const TALK = (
  <svg viewBox="0 0 24 24" aria-hidden="true">
    <path d="M12 3.2c-5.3 0-9.5 3.4-9.5 7.7 0 2.3 1.2 4.3 3.2 5.7l-.8 3.9 4.2-2.2c.9.2 1.9.3 2.9.3 5.3 0 9.5-3.4 9.5-7.7S17.3 3.2 12 3.2z" />
  </svg>
)

// cta면 떠 있는 둥근 버튼 대신 글자 버튼이다(Board 글 상세 아래, 시안 v2 post). 여는 창은 같다.
export function KakaoShare({ cta = false }: { cta?: boolean }) {
  const { show, close } = useSheet('kakaoShare')
  return (
    <>
      {cta ? (
        <button type="button" className="cta" onClick={() => show()}>
          카카오톡으로 공유
        </button>
      ) : (
        <button type="button" className="kakao-fab" aria-label="카카오톡으로 공유" onClick={() => show()}>
          {TALK}
        </button>
      )}
      <Sheet name="kakaoShare" title="카카오톡으로 공유">
        <div className="kakao-card">
          <img src={icon} alt="" />
          <div>
            <b>{TITLE}</b>
            <p>{INTRO}</p>
            <small>{home()}</small>
          </div>
        </div>
        <button
          type="button"
          className="cta kakao-send"
          onClick={() => {
            close()
            send().catch(() => toast(FAILED))
          }}
        >
          {TALK}카카오톡으로 보내기
        </button>
      </Sheet>
    </>
  )
}
