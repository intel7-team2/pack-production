// node build.js            → local/cellpacktory-v12.html (local/media/의 영상을 옆에 두고 연다)
// node build.js --single   → local/cellpacktory-v12-single.html (영상까지 한 파일. 전체 시연 영상은 빠진다)
const fs = require('fs'), path = require('path'), at = f => path.join(__dirname, f), ONE = process.argv.includes('--single');
const b64 = (f, t) => `data:${t};base64,${fs.readFileSync(f).toString('base64')}`, MT = { mp4: 'video/mp4', png: 'image/png', jpg: 'image/jpeg' };
const has = f => fs.existsSync(at('local/media/' + f)), src = f => ONE ? b64(at('local/media/' + f), MT[f.split('.').pop()]) : 'media/' + f;
const TEAM = JSON.parse(fs.readFileSync(fs.existsSync(at('local/team.json')) ? at('local/team.json') : at('../v10/team.json'), 'utf8'));
const { ic } = require('../v11/parts.js'), logo = b64(at('../../brand/cellpacktory-logo-reverse.svg'), 'image/svg+xml'), inst = b64(['../v11', '../v10', '../v9', '../v8'].map(v => at(v + '/media/institution-logo.png')).find(fs.existsSync), 'image/png');
const cues = has('cues.json') ? JSON.parse(fs.readFileSync(at('local/media/cues.json'))) : [];
const { slides, client } = require('./slides.js')({ TEAM, ic, logo, inst, has, src, ONE });
const esc = s => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;'), mm = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; let t = 0;
const body = slides.map((s, i) => `<section class="slide ${s.cls || ''}" data-title="${esc(s.title)}" data-time="${s.app ? '부록' : `${mm(t)}–${mm(t += s.sec)}`}" data-notes="${esc(s.notes)}"${s.steps ? ` data-steps="${s.steps}"` : ''}${s.todo ? ' data-todo="1"' : ''}${s.app ? ` data-app="${s.app}"` : ''}>${s.html}<div class="pg">${s.app || i + 1}</div></section>`).join('\n');
const nav = fs.readFileSync(at('../v8/deck.js'), 'utf8').replace('const paint = (el, n) => {', 'const paint = (el, n) => { el.dataset.n = n; el.dispatchEvent(new CustomEvent("step", { detail: n }));');
fs.mkdirSync(at('local'), { recursive: true }); const out = at(`local/cellpacktory-v12${ONE ? '-single' : ''}.html`);
fs.writeFileSync(out, `<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>CellPacktory 최종 발표 v12</title><style>@font-face{font-family:NK;font-weight:400 900;src:url(${b64(at('../v11/media/font.woff2'), 'font/woff2')})}${fs.readFileSync(at('deck.css'), 'utf8')}</style></head><body>${body}<button id="navbtn" title="장 목록 (G) · 대본 (N) · 전체 화면 (F)" aria-label="장 목록">☰</button><div id="nav"><ul id="navlist"></ul></div><div id="notes"></div><script>(${client})(${JSON.stringify(cues)});</script><script>${nav}</script></body></html>`);
console.log(out, slides.filter(s => !s.app).length + '장', mm(t), Math.round(fs.statSync(out).size / 1e6 * 10) / 10 + ' MB');
