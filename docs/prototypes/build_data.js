/* 프로토타입에 넣을 프로그램 데이터를 만든다.
   실행: node docs/prototypes/build_data.js
   입력: data/referecnce/notices.json (크롤링 공지 DB에서 내보낸 파일. 담당자 연락처가 들어 있어 저장소에 올리지 않는다)
   출력: konnect_ui.html 안의 DATA:START ~ DATA:END 사이를 새 데이터로 바꾸고, 기준 날짜(TODAY)를 맞춘다.

   저장소에 올라가는 HTML에 연락처가 섞이지 않도록 공지 본문(body_text)과 담당자 이름은 쓰지 않고,
   이메일·전화번호가 들어 있는 안내 항목은 빼고 내보낸다. */
const fs = require('fs');
const path = require('path');

const SRC = path.join(__dirname, '..', '..', 'data', 'referecnce', 'notices.json');
const HTML = path.join(__dirname, 'konnect_ui.html');
/* 공지 수집 기간(2026-02 ~ 04) 가운데 모집 중인 프로그램이 많고 카테고리가 고르게 섞인 날을 기준 날짜로 삼는다 */
const TODAY = '2026-03-10';

/* DB의 분류를 화면의 카테고리 6개에 맞춘다 */
const CAT = { '장학': '장학', '인턴·현장실습': '취업·인턴', '국제교류': '국제교류', '교내활동': '교내활동', '학사·전공': '학사·전공',
  '자격증·어학': '학사·전공', '공모전·경진대회': '교내활동', '창업': '교내활동' };
const CONTACT = /[\w.+-]+@[\w-]+\.[\w.]+|0\d{1,2}[-)\s.]?\d{3,4}[-\s.]?\d{4}|내선|☎|Tel/i;
const addDays = (iso, n) => { const d = new Date(iso + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const hash = s => [...s].reduce((h, ch) => (h * 31 + ch.charCodeAt(0)) >>> 0, 7);

if (!fs.existsSync(SRC)) { console.error('입력 파일이 없어요: ' + SRC); process.exit(1); }
const { notices } = JSON.parse(fs.readFileSync(SRC, 'utf8'));

/* 구조화된 정보(card)와 한 줄 요약(summary)이 모두 있고, 기준 날짜에 아직 마감되지 않은 공지만 쓴다 */
const usable = notices.filter(n => n.card && !n.card.hidden && n.card.apply_end && n.card.apply_end >= TODAY && (n.summary || '').trim() && CAT[n.card.category]);
const all = usable.map(n => {
  const c = n.card;
  return {
    id: n.key, cat: CAT[c.category], dept: c.dept, title: c.title,
    sub: n.summary.trim(),           // 한 줄 요약(목록에 표시)
    info: c.sub,                     // 기간·규모 등 사실 요약
    open: c.apply_start || n.posted_date, due: c.apply_end, url: n.url,
    conds: c.conditions.map(x => ({ type: x.type, label: x.label, need: x.need, params: x.params || {} })),
    fields: c.fields.filter(f => !CONTACT.test(f.join(' '))),
    tasks: (c.tasks || []).slice().sort((a, b) => a.ord - b.ord).map(t => ({ t: t.title, due: t.due })),
    savedBase: 3 + hash(n.key) % 40  // 담은 인원 수는 DB에 없어 화면 확인용 값을 만든다
  };
}).sort((a, b) => a.due.localeCompare(b.due));

/* '공지 새로고침'을 눌렀을 때 새로 들어오는 프로그램 1건: 가장 최근에 모집을 시작한 것을 빼 둔다 */
const fresh = all.filter(p => p.open <= TODAY).sort((a, b) => b.open.localeCompare(a.open))[0] || null;
const programs = all.filter(p => p !== fresh);

/* 처음부터 담겨 있는 프로그램 2건: 마감 7일 전 알림을 보여줄 수 있는 것 하나와, 오늘·내일 할 일이 있는 것 하나 */
const hasTaskSoon = p => p.tasks.some(t => t.due === TODAY || t.due === addDays(TODAY, 1));
const d7 = programs.find(p => p.due === addDays(TODAY, 7));
const soon = programs.find(p => p !== d7 && hasTaskSoon(p));
const saved = [d7, soon].filter(Boolean).map(p => p.id);
programs.filter(p => !saved.includes(p.id)).slice(0, 2 - saved.length).forEach(p => saved.push(p.id));

/* 화면 확인용 가상 리뷰·선배 데이터가 붙을 프로그램을 성격이 비슷한 것으로 고른다(없으면 null이고 해당 가상 데이터는 표시되지 않는다) */
const pick = (re, cat) => (programs.find(p => re.test(p.title) && (!cat || p.cat === cat)) || {}).id || null;
const alias = { ex: pick(/교환|파견|해외/, '국제교류') || pick(/./, '국제교류'), ws: pick(/근로/) || pick(/./, '장학'), tu: pick(/튜터|멘토|서포터|도우미/), hk: pick(/해커톤|경진|대회|공모|챌린지/),
  in: pick(/현장실습|인턴/), gl: pick(/연수|탐방|글로벌/), da: pick(/캠프|교육|특강|아카데미/) };

const data = { today: TODAY, programs, fresh, saved, alias };
let html = fs.readFileSync(HTML, 'utf8');
const a = html.indexOf('/*DATA:START*/'), b = html.indexOf('/*DATA:END*/');
if (a < 0 || b < a) { console.error('HTML에서 DATA:START ~ DATA:END 표시를 찾지 못했어요'); process.exit(1); }
html = html.slice(0, a) + '/*DATA:START*/\nconst DATA = ' + JSON.stringify(data) + ';\n' + html.slice(b);
const [y, m, d] = TODAY.split('-').map(Number);
const todayLine = /const TODAY = new Date\(\d+, \d+, \d+\);/;
if (!todayLine.test(html)) { console.error('HTML에서 TODAY 줄을 찾지 못했어요'); process.exit(1); }
html = html.replace(todayLine, `const TODAY = new Date(${y}, ${m - 1}, ${d});`);
fs.writeFileSync(HTML, html);

const byCat = programs.reduce((acc, p) => { acc[p.cat] = (acc[p.cat] || 0) + 1; return acc; }, {});
console.log(`프로그램 ${programs.length}건(+새로고침용 1건), 기준 날짜 ${TODAY}`);
console.log('카테고리:', Object.entries(byCat).map(e => e.join(' ')).join(', '));
console.log('처음부터 담긴 것:', saved.map(id => programs.find(p => p.id === id).title).join(' / '));
console.log('가상 리뷰가 붙는 프로그램:', Object.entries(alias).map(([k, id]) => `${k}=${id ? programs.find(p => p.id === id).title : '없음'}`).join(' | '));
console.log('연락처 때문에 뺀 안내 항목:', usable.reduce((n, x) => n + x.card.fields.filter(f => CONTACT.test(f.join(' '))).length, 0));
