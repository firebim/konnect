// konnect_ui_v2.html의 화면 넘기기. 화면은 <section class="v2-screen">이고 한 번에 하나만 보인다.
// 주소의 #s01 같은 값이 지금 화면이다. ?nav=off면 막대를 숨긴다. 그림은 V2_IMG에서 채운다(같은 그림을 화면마다 넣지 않으려고).
;(() => {
  for (const img of document.querySelectorAll('img[data-v2img]')) img.src = V2_IMG[img.dataset.v2img]
  const screens = [...document.querySelectorAll('.v2-screen')]
  const bar = document.querySelector('.v2v')
  const pill = document.querySelector('.v2v-pill')
  const select = bar.querySelector('select')
  let group
  for (const [i, s] of screens.entries()) {
    if (s.dataset.group !== group?.label) {
      group = document.createElement('optgroup')
      group.label = s.dataset.group
      select.append(group)
    }
    group.append(new Option(`${i + 1}. ${s.dataset.name}`, s.id))
  }
  const now = () => Math.max(0, screens.findIndex((s) => '#' + s.id === location.hash))
  const show = () => {
    const i = now()
    for (const [n, s] of screens.entries()) s.hidden = n !== i
    select.value = screens[i].id
    document.title = `${i + 1}. ${screens[i].dataset.name} · Konnect 화면`
    scrollTo(0, 0)
  }
  const go = (d) => (location.hash = screens[(now() + d + screens.length) % screens.length].id)
  bar.querySelector('[data-v2="prev"]').onclick = () => go(-1)
  bar.querySelector('[data-v2="next"]').onclick = () => go(1)
  select.onchange = () => (location.hash = select.value)
  addEventListener('hashchange', show)
  // 접은 상태는 그 탭에 적어 둔다.
  const fold = (on) => {
    bar.hidden = on
    pill.hidden = !on
    try {
      sessionStorage.setItem('v2-nav-folded', on ? '1' : '0')
    } catch {}
  }
  bar.querySelector('[data-v2="fold"]').onclick = () => fold(true)
  pill.onclick = () => fold(false)
  let folded = false
  try {
    folded = sessionStorage.getItem('v2-nav-folded') === '1'
  } catch {}
  if (new URLSearchParams(location.search).get('nav') === 'off') {
    bar.hidden = true
    pill.hidden = true
  } else fold(folded)
  show()
})()
