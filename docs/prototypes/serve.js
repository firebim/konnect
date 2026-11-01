/* 프로토타입 미리보기 서버: 이 폴더의 파일이 바뀌면 열려 있는 브라우저 탭을 자동으로 새로고침한다.
   실행: node docs/prototypes/serve.js  →  http://localhost:5500
   새로고침 스크립트는 응답에만 끼워 넣으며 HTML 파일 자체는 건드리지 않는다. 외부 패키지 없음 */
const http = require('http');
const fs = require('fs');
const path = require('path');

const ROOT = __dirname;
const PORT = Number(process.argv[2]) || 5500;
const INDEX = 'konnect_ui_v2.html'; // 화면 기준인 시안 v2를 먼저 연다(처음 시안은 /konnect_ui.html)
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8', '.png': 'image/png', '.jpg': 'image/jpeg', '.svg': 'image/svg+xml' };
const RELOAD = `<script>new EventSource('/__reload').onmessage = () => location.reload();</script>`;

const clients = new Set();

http.createServer((req, res) => {
  const url = decodeURIComponent(req.url.split('?')[0]);
  if (url === '/__reload') {
    res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache', Connection: 'keep-alive' });
    res.write('\n');
    clients.add(res);
    req.on('close', () => clients.delete(res));
    return;
  }
  if (url === '/__reload-now') { reloadAll(); res.writeHead(200, { 'Content-Type': 'text/plain; charset=utf-8' }); return res.end(`새로고침: ${clients.size}개 탭`); }
  const file = path.join(ROOT, url === '/' ? INDEX : url);
  if (!file.startsWith(ROOT)) { res.writeHead(403); return res.end(); }
  fs.readFile(file, (err, buf) => {
    if (err) { res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' }); return res.end('파일이 없어요'); }
    const ext = path.extname(file).toLowerCase();
    res.writeHead(200, { 'Content-Type': TYPES[ext] || 'application/octet-stream', 'Cache-Control': 'no-store' });
    if (ext !== '.html') return res.end(buf);
    const html = buf.toString('utf8');
    res.end(html.includes('</body>') ? html.replace('</body>', `${RELOAD}\n</body>`) : html + RELOAD);
  });
}).listen(PORT, '127.0.0.1', () => console.log(`미리보기: http://localhost:${PORT}`));

function reloadAll() { clients.forEach(res => res.write('data: reload\n\n')); }

/* --manual로 실행하면 파일이 바뀌어도 새로고침하지 않고, http://localhost:5500/__reload-now 를 열 때만 새로고침한다
   (여러 번 나눠 고치는 동안 화면이 계속 바뀌지 않게 할 때 쓴다) */
if (!process.argv.includes('--manual')) {
  /* 편집기가 저장할 때 변경 이벤트가 여러 번 연달아 오므로 한 번으로 묶는다 */
  let timer;
  fs.watch(ROOT, (event, name) => {
    if (!name || name === path.basename(__filename)) return;
    clearTimeout(timer);
    timer = setTimeout(reloadAll, 150);
  });
}
