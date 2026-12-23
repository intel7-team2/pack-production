// node build.js            → local/cellpacktory-v15.html         (local/media/를 옆에 두고 연다)
// node build.js --single   → local/cellpacktory-v15-single.html  (영상까지 한 파일)
// node build.js --public   → cellpacktory-v15.html               (저장소용: 이름 없음, 영상은 local/media/에서 읽음)
const fs = require('fs'), path = require('path'), at = f => path.join(__dirname, f), ONE = process.argv.includes('--single'), PUB = process.argv.includes('--public');
const MT = { mp4: 'video/mp4', png: 'image/png', jpg: 'image/jpeg', svg: 'image/svg+xml' }, b64 = (f, t) => `data:${t};base64,${fs.readFileSync(f).toString('base64')}`;
const has = f => PUB || fs.existsSync(at('local/media/' + f)), src = f => ONE ? b64(at('local/media/' + f), MT[f.split('.').pop()]) : (PUB ? 'local/media/' : 'media/') + f;
const TP = ['local/team.json', '../v11/local/team.json'].map(at).find(fs.existsSync), TEAM = PUB || !TP ? Array.from({ length: 10 }, () => ({ name: '' })) : JSON.parse(fs.readFileSync(TP, 'utf8'));
const parts = require('../v11/parts.js'), map = require('../v11/map.js');
const logo = b64(at('../../brand/cellpacktory-logo-reverse.svg'), 'image/svg+xml'), inst = b64(at('../v8/media/institution-logo.png'), 'image/png');
const ci = logo, HU = !PUB && fs.existsSync(at('local/hmi.txt')) ? fs.readFileSync(at('local/hmi.txt'), 'utf8').trim() : ''; // HMI 주소는 local/에만
const cues = [[0, 0, 4], [3.27, 1, 5], [8.47, 1, 20], [12.57, 2, 2], [17.57, 3, 3], [23.9, 4, 3], [27.9, 5, 3], [32.23, 6, 3]]; // journey.mp4: [시작 초, 자리, 배속]
const SC = fs.existsSync(at('local/script.md')) ? fs.readFileSync(at('local/script.md'), 'utf8').split('# 질문 대비')[0].split(/\r?\n## /).slice(1) : [];
const talk = n => (SC.find(s => s.startsWith(n + '.')) || '').split(/\r?\n/).slice(1).filter(l => l.trim() && !/^(`화면`|\||---)/.test(l)).join('\n\n').replace(/▶/g, '(클릭)'); // 대본
const { slides, client } = require('./slides.js')({ TEAM, ci, logo, inst, has, src, parts, map, talk });
const esc = s => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;'), mm = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; let t = 0;
const body = slides.map((s, i) => `<section class="slide ${s.cls || ''}" data-title="${esc(s.title)}" data-time="${s.app ? '부록' : `${mm(t)}–${mm(t += s.sec)}`}" data-notes="${esc(s.notes)}"${s.steps ? ` data-steps="${s.steps}"` : ''}${s.app ? ` data-app="${s.app}"` : ''}>${s.html}<div class="pg">${s.app || i + 1}</div></section>`).join('\n');
const nav = fs.readFileSync(at('../v8/deck.js'), 'utf8').replace('const paint = (el, n) => {', 'const paint = (el, n) => { el.dataset.n = n; el.dispatchEvent(new CustomEvent("step", { detail: n }));');
fs.mkdirSync(at('local'), { recursive: true }); const out = at(PUB ? 'cellpacktory-v15.html' : `local/cellpacktory-v15${ONE ? '-single' : ''}.html`);
fs.writeFileSync(out, `<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>CellPacktory 최종 발표 v15</title><style>@font-face{font-family:NK;font-weight:400 900;src:url(${b64(at('../v11/media/font.woff2'), 'font/woff2')})}${fs.readFileSync(at('deck.css'), 'utf8')}${map.css}${parts.css}</style></head><body>${body}<button id="navbtn" title="장 목록 (G) · 대본 (N) · 전체 화면 (F)" aria-label="장 목록">☰</button><div id="nav"><ul id="navlist"></ul></div><div id="hmi" inert><div><iframe tabindex="-1" sandbox="allow-scripts allow-same-origin" title="HMI"></iframe><b>실시간</b></div></div><div id="notes"></div><script>if(new URLSearchParams(location.search).get('all'))document.body.classList.add('all');(${parts.client})(${JSON.stringify(parts.geo)});(${client})(${JSON.stringify(cues)}, ${JSON.stringify(HU)});</script><script>${nav}</script><script>(${String(map.client).replace('step() >= 3', 'step() >= 1')})();</script></body></html>`);
t = 0; slides.filter(s => !s.app).forEach((s, i) => { console.log(String(i + 1).padStart(2), mm(t), s.title); t += s.sec; });
console.log(out, slides.filter(s => !s.app).length + '장', mm(t), Math.round(fs.statSync(out).size / 1e5) / 10 + ' MB');
