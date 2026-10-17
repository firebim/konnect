/* 기능 명세(spec)에서 빠진 요구를 센다. AI가 "다 넣었다"고 말해도 이 검사로 판정한다.
   실행: node docs/planning/spec/check.js            ← 전체
         node docs/planning/spec/check.js collect    ← 한 모듈의 명세만 (원문 줄 검사는 늘 전체)
         node docs/planning/spec/check.js --self-test
   검사 1. 원문의 내용 있는 줄이 모두 원문-목록.md의 어느 줄(제외 포함)에 들어갔는지
   검사 2. 원문-목록.md의 번호가 그 모듈의 명세(<모듈>.md, '공통'은 모듈-지도.md)에 나오는지
   검사 3. 명세에 적힌 번호가 원문-목록.md에 있는지 (근거 없이 지어낸 번호)
   하나라도 빠지면 1로 끝난다. 외부 패키지 없음 */
const fs = require('fs');
const os = require('os');
const path = require('path');

const LIST = '원문-목록.md';
const MAP = '모듈-지도.md';
// 번호는 대문자 두 글자 이상-숫자 세 자리 이상('Xeon E-2314' 같은 제품 이름을 번호로 세지 않게). verify.js도 같게 쓴다
const ID = /\b[A-Z]{2,}-\d{3,}\b/g;
const ROW = /^\|\s*([A-Z]{2,}-\d{3,})\s*\|\s*([^|]+?)\s*\|\s*([\d,\s-]+?)\s*\|\s*([^|]+?)\s*\|/;
// 표 구분줄(|---|)과 코드 울타리(```)는 내용이 없어 세지 않는다
const NO_CONTENT = /^\s*(\|[\s|:-]*|```.*)$/;

// "14", "10-22", "14, 16-18" → [[14,14],[10,22],...]
const parseLines = s => s.split(',').map(p => p.trim()).filter(Boolean).map(p => {
  const [a, b] = p.split('-').map(Number);
  return [a, b || a];
});

function readList(specDir) {
  const text = fs.readFileSync(path.join(specDir, LIST), 'utf8');
  const sources = [];
  let inSources = false, inList = false;
  const rows = [];
  const unreadable = [];
  for (const line of text.split('\n')) {
    if (line.startsWith('## ')) inSources = line.trim() === '## 원문';
    if (line.trim() === '## 목록') inList = true; // 목록 뒤에 다른 절이 붙어도 끄지 않는다
    const src = inSources && line.match(/^- `([^`]+)`/);
    if (src) sources.push(src[1]);
    const row = line.match(ROW);
    if (row) {
      rows.push({ id: row[1], file: row[2], lines: parseLines(row[3]), module: row[4] });
      // 내용 칸의 'DEC-903~909'는 verify.js가 안쪽 번호를 읽지 못한다. 물결·줄표 뒤에 숫자가 올 때만 범위로 본다
      if (/[A-Z]{2,}-\d{3,}\s*[~–—～〜-]\s*(?:[A-Z]{2,}-)?\d/.test(line)) unreadable.push(`범위로 적은 번호: ${row[1]}`);
    }
    // 목록 표에서 머리 줄·구분줄이 아닌데 읽지 못한 행(줄 칸의 '~', 두 자리 번호, 굵게 등)은 버리지 않고 알린다
    else if (inList && /^\s*\|/.test(line) && !NO_CONTENT.test(line) && !/^\|\s*번호\s*\|/.test(line)) unreadable.push(`읽을 수 없는 행: ${line.slice(0, 60)}`);
  }
  return { sources, rows, unreadable };
}

function check(root, specDir, only) {
  const { sources, rows, unreadable } = readList(specDir);
  const problems = { uncovered: {}, badRow: [...unreadable], dup: [], missing: {}, unknown: {} };

  const seen = new Set();
  for (const r of rows) {
    if (seen.has(r.id)) problems.dup.push(r.id);
    seen.add(r.id);
    if (!sources.includes(r.file)) problems.badRow.push(`${r.id}: 원문 목록에 없는 파일 ${r.file}`);
  }

  for (const file of sources) {
    const lines = fs.readFileSync(path.join(root, file), 'utf8').split('\n');
    const ranges = rows.filter(r => r.file === file).flatMap(r => r.lines);
    const miss = [];
    lines.forEach((text, i) => {
      const n = i + 1;
      if (!text.trim() || NO_CONTENT.test(text)) return;
      if (!ranges.some(([a, b]) => a <= n && n <= b)) miss.push(n);
    });
    if (miss.length) problems.uncovered[file] = miss;
    for (const r of rows.filter(r => r.file === file))
      if (!r.lines.length || r.lines.some(([a, b]) => !(a >= 1 && a <= b && b <= lines.length))) problems.badRow.push(`${r.id}: 줄 칸이 비었거나 원문 줄 범위 밖`);
  }

  const ids = new Set(rows.map(r => r.id));
  const modules = [...new Set(rows.map(r => r.module))].filter(m => m !== '제외' && (!only || m === only));
  for (const m of modules) {
    const specFile = path.join(specDir, m === '공통' ? MAP : `${m}.md`);
    const text = fs.existsSync(specFile) ? fs.readFileSync(specFile, 'utf8') : '';
    const cited = new Set(text.match(ID) || []);
    const miss = rows.filter(r => r.module === m && !cited.has(r.id)).map(r => r.id);
    if (miss.length) problems.missing[m] = miss;
    const unknown = [...cited].filter(id => !ids.has(id));
    if (unknown.length) problems.unknown[m] = unknown;
  }
  return problems;
}

// [3,4,5,9] → "3-5, 9"
const toRanges = ns => ns.reduce((out, n) => {
  const last = out[out.length - 1];
  if (last && last[1] === n - 1) last[1] = n; else out.push([n, n]);
  return out;
}, []).map(([a, b]) => (a === b ? `${a}` : `${a}-${b}`)).join(', ');

function report(p) {
  let count = 0;
  const say = (title, items) => { if (items.length) { console.log(title); items.forEach(s => console.log('  ' + s)); } };
  const unc = Object.entries(p.uncovered);
  count += unc.reduce((s, [, ns]) => s + ns.length, 0) + p.badRow.length + p.dup.length;
  say('[1] 원문-목록.md에 들어가지 않은 원문 줄', unc.map(([f, ns]) => `${f}: ${toRanges(ns)} (${ns.length}줄)`));
  say('[1] 원문-목록.md의 잘못된 줄', [...p.badRow, ...p.dup.map(id => `${id}: 번호가 두 번 나옴`)]);
  const miss = Object.entries(p.missing);
  count += miss.reduce((s, [, ids]) => s + ids.length, 0);
  say('[2] 명세에 없는 번호', miss.map(([m, ids]) => `${m} (${ids.length}개): ${ids.join(', ')}`));
  const unk = Object.entries(p.unknown);
  count += unk.reduce((s, [, ids]) => s + ids.length, 0);
  say('[3] 원문-목록.md에 없는 번호', unk.map(([m, ids]) => `${m}: ${ids.join(', ')}`));
  console.log(count ? `결과: 빠짐 ${count}건` : '결과: 빠짐 없음');
  return count;
}

function selfTest() {
  const assert = require('assert');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'spec-check-'));
  const spec = path.join(dir, 'spec');
  fs.mkdirSync(spec);
  fs.writeFileSync(path.join(dir, 'a.md'), '# 제목\n\n|칸|\n|---|\n하루 4회\n3초 간격\n');
  fs.writeFileSync(path.join(spec, LIST), [
    '## 원문', '- `a.md`', '## 목록',
    '| AA-001 | a.md | 1, 3 | 제외 | 제목·표 머리 |',
    '| AA-002 | a.md | 5 | collect | 하루 4회 |',
    '| AA-003 | a.md | 5 | 공통 | 하루 4회 |',
    '| AA-1000 | a.md | 5 | collect | 하루 4회 |',
    '| AA-004 | a.md | 5~5 | collect | 줄 칸을 읽을 수 없음 |',
    '| E-123 | a.md | 5 | collect | 접두어가 한 글자 |',
    '| AA-005 | a.md | 9-3 | 제외 | 줄 칸이 거꾸로 |',
    '| **AA-006** | a.md | 5 | 제외 | 굵게 |',
    '| AA-007 | a.md | 5 | 제외 | → AA-001~003 |',
    '| AA-008 | a.md |  | 제외 | 줄 칸 빈칸 |',
    '| AA-010 | a.md | 0 | 제외 | 0줄 |',
    '| AA-011 | a.md | 99 | 제외 | 원문보다 긴 줄 |',
    '| AA-012 | a.md | 5 | 제외 | → AA-001–003 |',
    '| AA-013 | a.md | 5 | 제외 | → AA-001-003 |',
    '| AA-014 | a.md | 5 | 제외 | → AA-001 – 같은 내용, AA-002 ~에 따른다 |',
    '## 질문',
    '| AA-009 | a.md | 5~6 | 제외 | 목록 뒤의 다른 절 |',
  ].join('\n'));
  fs.writeFileSync(path.join(spec, 'collect.md'), 'AA-002를 지킨다. AA-1000도. AA-009도. Xeon E-2314.');
  const p = check(dir, spec);
  assert.deepStrictEqual(p.uncovered, { 'a.md': [6] });      // 6줄(3초 간격)이 빠짐
  assert.deepStrictEqual(p.missing, { 공통: ['AA-003'] });    // 네 자리 번호도 읽음, 모듈-지도.md가 없음
  assert.deepStrictEqual(p.unknown, { collect: ['AA-009'] }); // 목록에 없는 번호('E-2314'는 번호가 아님)
  assert.deepStrictEqual(p.badRow, [
    '읽을 수 없는 행: | AA-004 | a.md | 5~5 | collect | 줄 칸을 읽을 수 없음 |',
    '읽을 수 없는 행: | E-123 | a.md | 5 | collect | 접두어가 한 글자 |',
    '읽을 수 없는 행: | **AA-006** | a.md | 5 | 제외 | 굵게 |',
    '범위로 적은 번호: AA-007',
    '범위로 적은 번호: AA-012',
    '범위로 적은 번호: AA-013',
    '읽을 수 없는 행: | AA-009 | a.md | 5~6 | 제외 | 목록 뒤의 다른 절 |',
    ...['AA-005', 'AA-008', 'AA-010', 'AA-011'].map(id => `${id}: 줄 칸이 비었거나 원문 줄 범위 밖`),
  ]);
  assert.deepStrictEqual(check(dir, spec, 'collect').missing, {});
  assert.strictEqual(toRanges([3, 4, 5, 9]), '3-5, 9');
  fs.rmSync(dir, { recursive: true });
  console.log('self-test 통과');
}

if (process.argv[2] === '--self-test') selfTest();
else process.exit(report(check(path.join(__dirname, '..', '..', '..'), __dirname, process.argv[2])) ? 1 : 0);
