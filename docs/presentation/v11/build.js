// node build.js           → ../deck/cellpacktory-v11.html   올리는 판: 공개 저장소에 있는 것만
// node build.js --local   → local/cellpacktory-v11.html     발표용: local/team.json, local/media/를 먼저 쓴다 (git에 안 올라감)
const fs = require('fs'), path = require('path'), at = f => path.join(__dirname, f), LOCAL = process.argv.includes('--local');
// 찾는 순서: local/ (발표용만) → v11 → v10 → v9 → v8
const near = f => [at(f), path.join(__dirname, '../v10', f), path.join(__dirname, '../v9', f), path.join(__dirname, '../v8', f)].find(fs.existsSync) || at(f);
const pick = f => LOCAL && fs.existsSync(at('local/' + f)) ? at('local/' + f) : near(f);
const b64 = (f, t) => `data:${t};base64,${fs.readFileSync(f).toString('base64')}`, json = f => JSON.parse(fs.readFileSync(f, 'utf8'));
const brand = f => b64(path.join(__dirname, '../../brand', f), 'image/svg+xml');
const P = json(pick('pack.json')), C = P.cells, TEAM = json(pick('team.json')), parts = require('./parts.js'), map = require('./map.js');
const todo = t => `<span class="ph">${t}</span>`;
// 같은 이름의 mp4 → jpg → 빈 틀 순서. 시뮬레이션 화면에는 딱지, 실물을 local/media에 넣으면 사라진다
const SIM = ['data', 'hmi_lid', 'hmi_ok', 'hmi_alarm'];
const ft = (name, x, y, w, h, cap, need) => {
  const has = e => fs.existsSync(pick(`media/${name}.${e}`)), v = has('mp4'), bx = `left:${x}px;top:${y}px;width:${w}px;height:${h}px`;
  if (!v && !has('jpg')) return need ? `<div class="ft none" style="${bx}"><div>${need}</div></div>` : '';
  const f = pick(`media/${name}.${v ? 'mp4' : 'jpg'}`), sim = SIM.includes(name) && !f.includes(`${path.sep}local${path.sep}`);
  return `<div class="ft" style="${bx}">${v ? `<video src="${b64(f, 'video/mp4')}" muted loop playsinline></video>` : `<img alt="" src="${b64(f, 'image/jpeg')}">`}${sim ? '<span class="sim">시뮬레이션</span>' : ''}${cap ? `<span class="cap">${cap}</span>` : ''}</div>`;
};
// 비전 1 사진 위 라벨. bad = boxes.json에서 잘못된 칸의 순서
const BOX = json(pick('boxes.json')), NM = ['+', '−', '빈칸'], img = f => b64(pick(`media/${f}.jpg`), 'image/jpeg');
const v1 = (f, bad = []) => `<div class="v1"><img alt="" src="${img(f)}">${BOX[f].map(([c, x, y, w, h], i) => `<i class="${bad.includes(i) ? 'bad' : ''}" style="left:${x}%;top:${y}%;width:${w}%;height:${h}%"><b>${NM[c]}</b></i>`).join('')}</div>`;
// 확장자까지 쓴 이름. 없으면 '' (공개판에는 로고 · 실물 사진이 없다 → 장표가 아이콘으로 대신)
const MT = { '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp' };
const pic = f => { const p = pick('media/' + f); return fs.existsSync(p) ? b64(p, MT[path.extname(f)]) : ''; };
const slides = require('./slides.js')({ P, C, TEAM, LOGO: brand('cellpacktory-logo-reverse.svg'), LOGOD: brand('cellpacktory-logo.svg'), INST: b64(near('media/institution-logo.png'), 'image/png'), ft, todo, v1, img, mpic: pic, map, parts });
const esc = s => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;'), mm = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
let t = 0;
const body = slides.map((s, i) => `<section class="slide${s.dark ? ' dark' : ''}" data-title="${esc(s.title)}" data-time="${s.app ? '부록' : `${mm(t)}–${mm(t += s.sec)}`}" data-notes="${esc(s.notes)}"${s.steps ? ` data-steps="${s.steps}"` : ''}${s.todo ? ' data-todo="1"' : ''}${s.app ? ` data-app="${s.app}"` : ''}>${s.html}<div class="pg">${s.app || i + 1}</div></section>`).join('\n');
// 이동 코드는 v8 것. 단계가 바뀔 때마다 data-n과 step 이벤트를 준다
const nav = fs.readFileSync(near('deck.js'), 'utf8').replace('const paint = (el, n) => {', 'const paint = (el, n) => { el.dataset.n = n; el.dispatchEvent(new CustomEvent("step", { detail: n }));');
const out = LOCAL ? at('local/cellpacktory-v11.html') : path.join(__dirname, '../deck/cellpacktory-v11.html');
fs.writeFileSync(out, `<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>CellPacktory 최종 발표 v11</title><style>@font-face{font-family:NK;font-weight:400 900;src:url(${b64(at('media/font.woff2'), 'font/woff2')})}${fs.readFileSync(at('deck.css'), 'utf8')}${map.css}${parts.css}</style></head><body>${body}
<button id="navbtn" title="장 목록 (G) · 발표 노트 (N) · 전체 화면 (F)" aria-label="장 목록">☰</button><div id="nav"><ul id="navlist"></ul></div><div id="notes"></div><script>if(new URLSearchParams(location.search).get('all'))document.body.classList.add('all');(${parts.client})(${JSON.stringify(parts.geo)});</script><script>${nav}</script><script>(${map.client})();</script></body></html>`);
console.log(out, slides.filter(s => !s.app).length, '장', mm(t), Math.round(fs.statSync(out).size / 1024) + ' KB');
