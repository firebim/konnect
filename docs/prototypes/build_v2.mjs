// konnect_ui_v2.html을 만든다. 운영 프론트(frontend/src)를 가짜 응답을 켠 채로 빌드해 JS·CSS·그림을 HTML 한 파일에 넣는다.
// 프론트 코드가 바뀌면 저장소 최상위에서 `node docs/prototypes/build_v2.mjs`로 다시 만든다. 결과 파일은 손으로 고치지 않는다.
// 진입 파일과 화면 넘기기 막대는 docs/prototypes/v2/에 있다. vite와 라이브러리는 frontend/node_modules의 것을 쓴다.
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const frontend = resolve(here, '../../frontend')
const root = join(here, 'v2')
const out = join(here, 'konnect_ui_v2.html')

const need = createRequire(join(frontend, 'package.json'))
const load = async (name) => import(pathToFileURL(need.resolve(name)).href)
const { build } = await load('vite')
const react = (await load('@vitejs/plugin-react')).default

// v2/의 파일이 부르는 라이브러리(react, react-router 등)를 frontend 안에서 부른 것처럼 찾는다.
// 그래야 앱 코드와 같은 파일 하나를 쓴다(React가 두 벌이면 동작하지 않는다).
// vite는 경로를 'C:/...'처럼 '/'로 준다.
const posix = (p) => p.replaceAll('\\', '/').toLowerCase()
const fromFrontend = {
  name: 'v2-from-frontend',
  enforce: 'pre',
  async resolveId(source, importer, options) {
    if (!importer || !posix(importer).startsWith(posix(root) + '/') ||source.startsWith('.') || source.startsWith('/') || /^[A-Za-z]:/.test(source)) return null
    return this.resolve(source, join(frontend, 'src', 'main.tsx'), { ...options, skipSelf: true })
  },
}

const dist = mkdtempSync(join(tmpdir(), 'konnect-v2-'))
try {
  await build({
    configFile: false,
    root,
    base: '/',
    logLevel: 'warn',
    plugins: [fromFrontend, react()],
    // 가짜 응답(frontend/src/api/client.ts)은 개발 서버에서만 켜지므로 그 두 값을 참으로 넣는다.
    define: {
      'import.meta.env.DEV': 'true',
      'import.meta.env.VITE_USE_MOCKS': JSON.stringify('true'),
    },
    build: {
      outDir: dist,
      emptyOutDir: true,
      // 그림은 모두 data: 주소로 넣고, CSS와 나눠 부르는 JS(가짜 응답)도 한 덩어리로 묶는다.
      assetsInlineLimit: () => true,
      cssCodeSplit: false,
      modulePreload: false,
      rolldownOptions: { output: { codeSplitting: false } },
      // 한 파일에 모두 넣으므로 덩어리 크기 경고는 끈다.
      chunkSizeWarningLimit: Infinity,
    },
  })

  let html = readFileSync(join(dist, 'index.html'), 'utf8')
  const assets = join(dist, 'assets')
  const files = readdirSync(assets)
  const js = files.filter((f) => f.endsWith('.js'))
  const css = files.filter((f) => f.endsWith('.css'))
  const rest = files.filter((f) => !f.endsWith('.js') && !f.endsWith('.css'))
  if (js.length !== 1 || css.length !== 1 || rest.length) throw new Error(`한 파일로 묶이지 않았다: ${files.join(', ')}`)
  const code = readFileSync(join(assets, js[0]), 'utf8').replaceAll('</script', '<\\/script')
  if (!code.includes('가짜 응답이 없다')) throw new Error('가짜 응답이 빌드에 들어가지 않았다')
  const style = readFileSync(join(assets, css[0]), 'utf8')
  // 함수로 넘겨 코드 안의 $&·$1 같은 글자를 바꾸기 규칙으로 읽지 않게 한다.
  html = html
    .replace(/<script type="module" crossorigin src="[^"]+"><\/script>\s*/, '')
    .replace(/<link rel="stylesheet" crossorigin href="[^"]+">/, () => `<style>${style}</style>`)
    .replace('</body>', () => `<script type="module">${code}</script>\n</body>`)
  if (/(src|href)="\/assets\//.test(html)) throw new Error('밖의 파일을 부르는 줄이 남았다')
  const note =
    '<!-- 자동으로 만든 파일이다. 손으로 고치지 않고 docs/prototypes/build_v2.mjs로 다시 만든다. 기준은 frontend/src이고 데이터는 가짜 응답(frontend/src/mocks)이다. -->\n'
  // 주석은 <!doctype html> 줄 바로 뒤에 둔다.
  html = html.replace(/^(<!doctype html>\s*)/i, (m) => m + note)
  writeFileSync(out, html)
  console.log(`만들었다: ${out} (${Math.round(Buffer.byteLength(html) / 1024)}KB)`)
} finally {
  rmSync(dist, { recursive: true, force: true })
}
