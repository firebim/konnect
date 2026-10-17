/* 검증-지시문.md를 따라 다른 AI(Codex)에게 원문 목록이나 명세를 검증시킨다.
   실행: node docs/planning/spec/verify.js list <원문 파일> [시작줄-끝줄] <결과 파일>
         node docs/planning/spec/verify.js spec <모듈> <결과 파일>
         결과 파일 대신 --print를 주면 Codex에게 보낼 입력만 출력한다(Codex를 못 쓸 때 다른 AI에게 그대로 준다).
   Codex는 이 컴퓨터에서 파일을 직접 열지 못해서(Windows 보호 환경 오류), 검사할 내용을 모두 모아 입력으로 넘긴다.
   그래서 Codex가 보는 것은 지시문과 검사 대상뿐이고, 쓴 AI의 설명은 들어가지 않는다. */
const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');

const ROOT = path.join(__dirname, '..', '..', '..');
const read = f => fs.readFileSync(path.join(ROOT, f), 'utf8');
const SPEC = 'docs/planning/spec';
const numbered = (text, from = 1, to = Infinity) => text.split('\n')
  .map((l, i) => [i + 1, l]).filter(([n]) => n >= from && n <= to)
  .map(([n, l]) => `${String(n).padStart(4)}\t${l}`).join('\n');
// 번호 모양은 check.js의 ID·ROW와 같게 둔다
const rowsOf = test => read(`${SPEC}/원문-목록.md`).split('\n')
  .filter(l => /^\|\s*[A-Z]{2,}-\d{3,}\s*\|/.test(l) && test(l.split('|').map(s => s.trim())));

function listInput(file, range) {
  const [from, to] = range ? range.split('-').map(Number) : [1, Infinity];
  // 줄 범위를 주면 그 범위에 걸친 목록 줄만 넘긴다
  const touches = cell => cell.split(',').some(p => { const [a, b] = p.split('-').map(Number); return a <= to && (b || a) >= from; });
  const rows = rowsOf(c => c[2] === file && touches(c[3]));
  // "같음 → PLAN-090"처럼 다른 번호를 가리키는 줄이 있으면, 그 번호의 내용도 함께 넘겨 확인할 수 있게 한다
  const own = new Set(rows.map(r => r.split('|')[1].trim()));
  const refs = new Set(rows.flatMap(r => r.split('|')[5].match(/\b[A-Z]{2,}-\d{3,}\b/g) || []).filter(id => !own.has(id)));
  return [
    '검사: 1절 (원문 목록 검증)',
    `## 원문: ${file}${range ? ` (${range}줄)` : ''}`, numbered(read(file), from, to),
    '## 원문-목록.md에서 이 원문의 줄', ...rows,
    ...(refs.size ? ['## 참고: 위 줄이 가리키는 다른 원문의 번호', ...rowsOf(c => refs.has(c[1]))] : []),
  ];
}

function specInput(module) {
  const rows = rowsOf(c => c[4] === module);
  const files = [...new Set(rows.map(r => r.split('|')[2].trim()))];
  const specFile = module === '공통' ? `${SPEC}/모듈-지도.md` : `${SPEC}/${module}.md`;
  return [
    '검사: 2절 (명세 검증)',
    `## 명세: ${specFile}`, numbered(read(specFile)),
    `## 원문-목록.md에서 모듈이 ${module}인 줄`, ...rows,
    // 번호가 가리키는 원문 줄을 확인할 수 있게 원문 전체를 넘긴다
    ...files.flatMap(f => [`## 원문: ${f}`, numbered(read(f))]),
  ];
}

const [mode, a, b, c] = process.argv.slice(2);
const parts = mode === 'list' ? listInput(a, c ? b : undefined) : mode === 'spec' ? specInput(a) : null;
if (!parts) { console.error('사용법은 파일 맨 위 설명을 보세요'); process.exit(2); }
const out = mode === 'list' ? (c || b) : b;
const input = [
  '아래 입력만 보고 검사하라. 파일을 열거나 명령·도구를 쓰지 마라. 필요한 내용은 모두 아래에 있다.',
  read(`${SPEC}/검증-지시문.md`), '# 검사 대상', ...parts,
].join('\n\n');

if (out === '--print') { console.log(input); process.exit(0); }
// Windows의 codex는 .cmd라서 셸로 실행한다. 입력은 표준 입력(-)으로 넘긴다
const r = spawnSync(`codex exec -m gpt-6.1-sol -c model_reasoning_effort=high -s read-only --ephemeral -o "${out}" -`,
  { input, shell: true, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
const limit = /usage limit[^\n]*/.exec(r.stderr + r.stdout);
if (limit) { console.error('Codex 사용 한도: ' + limit[0]); process.exit(3); }
if (r.status !== 0) { console.error((r.stderr || '').slice(-2000)); process.exit(r.status || 1); }
console.log(fs.readFileSync(out, 'utf8'));
