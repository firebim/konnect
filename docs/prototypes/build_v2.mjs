// konnect_ui_v2.html을 만든다. 지금 프론트(frontend/src)와 같은 화면을, 손으로 고칠 수 있는 HTML로 한 파일에 담는다.
// 1. frontend/src를 가짜 응답을 켠 채 빌드해 임시 폴더에 앱 한 파일을 만든다.
// 2. PC의 Chrome을 화면 없이(headless) 띄워 휴대폰 폭(390px)으로 화면마다 앱을 열고, v2/screens.mjs의 순서대로 누른 뒤
//    그려진 HTML(body 안)을 꺼낸다.
// 3. 꺼낸 HTML을 <section class="v2-screen">으로 모으고, 운영 CSS와 화면 넘기기(v2/viewer.*)를 붙여 쓴다.
// 프론트 코드가 바뀌면 저장소 최상위에서 `node docs/prototypes/build_v2.mjs`로 다시 만든다(Chrome이 있어야 한다).
// vite와 라이브러리는 frontend/node_modules의 것을 쓴다.
import { spawn } from 'node:child_process'
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { GROUPS } from './v2/screens.mjs'

const here = dirname(fileURLToPath(import.meta.url))
const frontend = resolve(here, '../../frontend')
const root = join(here, 'v2')
const out = join(here, 'konnect_ui_v2.html')
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const CHROME = [
  process.env.CHROME_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
].find((p) => p && existsSync(p))
if (!CHROME) throw new Error('Chrome을 찾지 못했다. CHROME_PATH에 chrome 실행 파일 경로를 넣어 다시 실행한다')

// 1. 앱 빌드. JS·CSS·그림을 한 HTML에 넣은 앱과, 사람이 읽을 수 있게 압축하지 않은 CSS를 돌려준다.
async function buildApp(dist) {
  const need = createRequire(join(frontend, 'package.json'))
  const load = async (name) => import(pathToFileURL(need.resolve(name)).href)
  const { build } = await load('vite')
  const react = (await load('@vitejs/plugin-react')).default
  // v2/의 파일이 부르는 라이브러리(react, react-router 등)를 frontend 안에서 부른 것처럼 찾는다.
  // 그래야 앱 코드와 같은 파일 하나를 쓴다(React가 두 벌이면 동작하지 않는다). vite는 경로를 'C:/...'처럼 '/'로 준다.
  const posix = (p) => p.replaceAll('\\', '/').toLowerCase()
  const fromFrontend = {
    name: 'v2-from-frontend',
    enforce: 'pre',
    async resolveId(source, importer, options) {
      if (!importer || !posix(importer).startsWith(posix(root) + '/') || source.startsWith('.') || source.startsWith('/') || /^[A-Za-z]:/.test(source))
        return null
      return this.resolve(source, join(frontend, 'src', 'main.tsx'), { ...options, skipSelf: true })
    },
  }
  await build({
    configFile: false,
    root,
    base: '/',
    logLevel: 'warn',
    plugins: [fromFrontend, react()],
    // 가짜 응답(frontend/src/api/client.ts)은 개발 서버에서만 켜지므로 그 두 값을 참으로 넣는다.
    define: { 'import.meta.env.DEV': 'true', 'import.meta.env.VITE_USE_MOCKS': JSON.stringify('true') },
    build: {
      outDir: dist,
      emptyOutDir: true,
      assetsInlineLimit: () => true,
      cssCodeSplit: false,
      cssMinify: false,
      modulePreload: false,
      chunkSizeWarningLimit: Infinity,
      rolldownOptions: { output: { codeSplitting: false } },
    },
  })
  const assets = join(dist, 'assets')
  const files = readdirSync(assets)
  const js = files.filter((f) => f.endsWith('.js'))
  const cssFiles = files.filter((f) => f.endsWith('.css'))
  if (js.length !== 1 || cssFiles.length !== 1 || files.length !== 2) throw new Error(`한 파일로 묶이지 않았다: ${files.join(', ')}`)
  const code = readFileSync(join(assets, js[0]), 'utf8').replaceAll('</script', '<\\/script')
  if (!code.includes('가짜 응답이 없다')) throw new Error('가짜 응답이 빌드에 들어가지 않았다')
  const css = readFileSync(join(assets, cssFiles[0]), 'utf8')
  // 함수로 넘겨 코드 안의 $&·$1 같은 글자를 바꾸기 규칙으로 읽지 않게 한다.
  const app = readFileSync(join(dist, 'index.html'), 'utf8')
    .replace(/<script type="module" crossorigin src="[^"]+"><\/script>\s*/, '')
    .replace(/<link rel="stylesheet" crossorigin href="[^"]+">/, () => `<style>${css}</style>`)
    .replace('</body>', () => `<script type="module">${code}</script>\n</body>`)
  return { app, css }
}

// 2. 화면 꺼내기. Chrome DevTools 프로토콜로 화면마다 새 탭을 열어(가짜 응답의 상태가 탭마다 새로 시작한다) 누르고 꺼낸다.
async function capture(appUrl, screens, profile) {
  const chrome = spawn(CHROME, ['--headless=new', '--disable-gpu', '--no-first-run', '--remote-debugging-port=0', `--user-data-dir=${profile}`, 'about:blank'], {
    stdio: 'ignore',
  })
  try {
    const portFile = join(profile, 'DevToolsActivePort')
    for (let i = 0; i < 100 && !existsSync(portFile); i++) await sleep(100)
    const [port, path] = readFileSync(portFile, 'utf8').trim().split('\n')
    const ws = new WebSocket(`ws://127.0.0.1:${port}${path}`)
    await new Promise((ok, fail) => ((ws.onopen = ok), (ws.onerror = fail)))
    let seq = 0
    const waiting = new Map()
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data)
      const w = waiting.get(m.id)
      if (!w) return
      waiting.delete(m.id)
      if (m.error) w.fail(new Error(m.error.message))
      else w.ok(m.result)
    }
    const send = (method, params = {}, sessionId) =>
      new Promise((ok, fail) => {
        const id = ++seq
        waiting.set(id, { ok, fail })
        ws.send(JSON.stringify({ id, method, params, sessionId }))
      })
    const shots = []
    for (const [n, s] of screens.entries()) {
      const { targetId } = await send('Target.createTarget', { url: 'about:blank' })
      const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true })
      const run = (method, params) => send(method, params, sessionId)
      const evaluate = async (expression) => {
        const r = await run('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
        if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text)
        return r.result.value
      }
      await run('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true })
      await run('Page.navigate', { url: `${appUrl}?mock=${s.mock ?? ''}#${encodeURI(s.path)}` })
      // 스플래시(1초)와 처음 데이터를 기다린다.
      await sleep(2200)
      await evaluate(HELPERS)
      for (const step of s.steps ?? []) {
        if (step.click) {
          const found = await evaluate(`(() => { const el = __v2find(${JSON.stringify(step.click)}, ${JSON.stringify(step.sel ?? null)}); el?.click(); return !!el })()`)
          if (!found) throw new Error(`${n + 1}. ${s.name}: '${step.click}'를 찾지 못했다`)
        }
        if (step.type) {
          const found = await evaluate(`(() => { const el = document.querySelector('[placeholder=${JSON.stringify(step.type[0])}]'); el?.focus(); return !!el })()`)
          if (!found) throw new Error(`${n + 1}. ${s.name}: '${step.type[0]}' 칸을 찾지 못했다`)
          await run('Input.insertText', { text: step.type[1] })
        }
        // 창이 열리는 움직임과 다음 데이터를 기다린다.
        await sleep(900)
      }
      const shot = await evaluate(CAPTURE)
      if (shot.empty) throw new Error(`${n + 1}. ${s.name}: 화면이 비었다`)
      shots.push(shot.html)
      console.log(`${n + 1}. ${s.group} · ${s.name}`)
      await send('Target.closeTarget', { targetId })
    }
    ws.close()
    return shots
  } finally {
    chrome.kill()
    // Chrome이 프로필 폴더를 놓을 때까지 기다린다(임시 폴더를 지우려고).
    await sleep(500)
  }
}

// 글자나 aria-label이 같은 버튼·링크를 찾는다. 같은 것이 없으면 글자로 시작하는 것을 찾는다. 화면에 보이는 것만 본다.
const HELPERS = `window.__v2find = (text, sel) => {
  const all = [...document.querySelectorAll(sel ?? 'button, a, [role="button"], [role="tab"], label')].filter((e) => e.getClientRects().length)
  const name = (e) => (e.getAttribute('aria-label') ?? e.textContent).replace(/\\s+/g, ' ').trim()
  return all.find((e) => name(e) === text) ?? all.find((e) => e.textContent.replace(/\\s+/g, ' ').trim().startsWith(text))
}`

// 지금 그려진 body 안의 HTML. 입력칸의 값·체크는 속성에 옮겨 적어야 HTML에 남는다.
// 창이 열리면 뒤 화면(#root)에 inert가 붙는데, 고칠 때 글자를 고를 수 있게 뗀다.
const CAPTURE = `(() => {
  for (const el of document.querySelectorAll('input')) {
    if (el.type === 'checkbox' || el.type === 'radio') el.toggleAttribute('checked', el.checked)
    else el.setAttribute('value', el.value)
  }
  for (const el of document.querySelectorAll('textarea')) el.textContent = el.value
  for (const el of document.querySelectorAll('option')) el.toggleAttribute('selected', el.selected)
  const body = document.body.cloneNode(true)
  for (const el of body.querySelectorAll('script')) el.remove()
  body.querySelector('#root')?.removeAttribute('inert')
  return { html: body.innerHTML.trim(), empty: !document.getElementById('root')?.textContent.trim() }
})()`

// 3. 한 파일로 쓰기. 같은 그림을 화면마다 넣지 않게 data: 그림은 맨 아래 V2_IMG에 한 번만 두고 viewer.js가 채운다.
function page(css, screens, shots) {
  const images = new Map()
  const body = shots.map((html, n) => {
    const s = screens[n]
    const id = `s${String(n + 1).padStart(2, '0')}`
    const inner = html.replace(/ src="(data:[^"]+)"/g, (_, uri) => {
      if (!images.has(uri)) images.set(uri, `i${images.size + 1}`)
      return ` data-v2img="${images.get(uri)}"`
    })
    const label = (t) => t.replaceAll('&', '&amp;').replaceAll('"', '&quot;')
    return `<!-- ===== ${n + 1}. ${s.group} · ${s.name} (주소 ${s.path}${s.mock ? `, 상황 ${s.mock}` : ''}) ===== -->
<section class="v2-screen" id="${id}" data-group="${label(s.group)}" data-name="${label(s.name)}" hidden>
${inner}
</section>`
  })
  // 휴대폰 폭에서 꺼낸 화면이므로, 폭 1024px 이상에서만 켜지는 운영 CSS(사이드 메뉴 자리를 비우는 규칙)는 끈다.
  // html:has(…)·body:has(…) 규칙(예: 경험 나누기면 바탕을 회색으로)은 숨긴 다른 화면에도 걸리므로 지금 보이는 화면 안만 보게 한다.
  const appCss = css
    .replace(/@media\s*\(min-width:\s*1024px\)/g, '@media not all')
    .replace(/\b(html|body):has\(/g, '$1:has(.v2-screen:not([hidden]) ')
  const img = JSON.stringify(Object.fromEntries([...images].map(([uri, key]) => [key, uri])))
  return `<!doctype html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<title>Konnect 화면</title>
<!--
  Konnect 화면 (지금 프론트 코드 기준). docs/prototypes/build_v2.mjs가 frontend/src를 가짜 데이터로 띄워 휴대폰 폭(390px)에서
  화면마다 그려진 HTML을 꺼내 만들었다. 이 파일을 고쳐서 개발자에게 넘긴다. 다시 만들면 고친 내용은 덮이니, 고친 파일은 따로 둔다.
  - 화면 하나는 <section class="v2-screen"> 하나다. 각 화면 앞의 주석에 번호·이름·주소가 있다.
  - 글자·태그는 그 화면 안에서 고친다. 색·간격은 아래 <style>의 운영 CSS를 고친다(모든 화면에 함께 걸린다).
  - 버튼을 눌러도 동작하지 않는다. 창이 열린 모습은 따로 한 화면씩 넣었다.
  - 그림(<img data-v2img>)은 맨 아래 V2_IMG의 값으로 채운다.
-->
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@100..900&display=swap">
<style>
${appCss}
</style>
<style>
${readFileSync(join(root, 'viewer.css'), 'utf8')}
</style>
</head>
<body>
<nav class="v2v" aria-label="화면 넘기기"><button type="button" data-v2="prev" aria-label="이전 화면">‹</button><select aria-label="화면 고르기"></select><button type="button" data-v2="next" aria-label="다음 화면">›</button><button type="button" data-v2="fold" aria-label="막대 접기">✕</button></nav>
<button type="button" class="v2v-pill" aria-label="화면 넘기기 막대 펴기" hidden>☰</button>

${body.join('\n\n')}

<script>
const V2_IMG = ${img}
${readFileSync(join(root, 'viewer.js'), 'utf8')}
</script>
</body>
</html>
`
}

const tmp = mkdtempSync(join(tmpdir(), 'konnect-v2-'))
try {
  const { app, css } = await buildApp(join(tmp, 'dist'))
  const appFile = join(tmp, 'app.html')
  writeFileSync(appFile, app)
  const screens = GROUPS.flatMap(([group, list]) => list.map((s) => ({ ...s, group })))
  const shots = await capture(pathToFileURL(appFile).href, screens, join(tmp, 'chrome'))
  writeFileSync(out, page(css, screens, shots))
  console.log(`만들었다: ${out} (화면 ${screens.length}개, ${Math.round(readFileSync(out).length / 1024)}KB)`)
} finally {
  rmSync(tmp, { recursive: true, force: true })
}
