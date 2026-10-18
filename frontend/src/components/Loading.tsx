// 화면이나 칸이 처음 데이터를 받는 동안과 실패했을 때 그 자리에 둔다(base 7-8절).
export function Loading() {
  return (
    <p className="load-state" role="status">
      불러오는 중이에요
    </p>
  )
}

export function LoadError({ text = '불러오지 못했어요', onRetry }: { text?: string; onRetry: () => void }) {
  return (
    <div className="load-state">
      <p role="alert">{text}</p>
      <button type="button" className="text-btn" onClick={onRetry}>
        다시 시도
      </button>
    </div>
  )
}
