// node build.js           → ../deck/cellpacktory-2c-v9.html   올리는 판: 공개 저장소에 있는 것만
// node build.js --local   → local/cellpacktory-2c-v9.html      발표용: local/team.json, local/media/를 먼저 쓴다 (git에 안 올라감)
// 규칙: ai-skills/deck-guidelines.md. 타이틀 3단어 이하 + 명사구 한 줄, 실제 화면 위주, PLC 번지는 부록에만, 하단 한줄요약 없음
const fs = require('fs'), path = require('path'), at = f => path.join(__dirname, f);
const LOCAL = process.argv.includes('--local');
// 찾는 순서: local/ (발표용만) → v9/ → v8/ (v8에 있는 사진과 코드는 복사하지 않고 그대로 쓴다)
const v8 = f => path.join(__dirname, '..', 'v8', f), near = f => fs.existsSync(at(f)) ? at(f) : v8(f);
const pick = f => LOCAL && fs.existsSync(at('local/' + f)) ? at('local/' + f) : near(f);
const b64 = (f, t) => `data:${t};base64,${fs.readFileSync(f).toString('base64')}`;
const LOGO = b64(path.join(__dirname, '..', '..', 'brand', 'cellpacktory-logo-reverse.svg'), 'image/svg+xml'), INST = b64(near('media/institution-logo.png'), 'image/png');
const P = JSON.parse(fs.readFileSync(at('pack.json'), 'utf8')), C = P.cells, TEAM = JSON.parse(fs.readFileSync(pick('team.json'), 'utf8'));
const EX = P.sample ? ' · 예시 값' : '';

// 같은 이름의 mp4 → jpg → 빈 틀 순서로 쓴다. 시뮬레이션 화면에는 딱지가 붙고, 실물 mp4를 넣으면 사라진다
const SIM = ['p_r1', 'p_v2', 'p_volt', 'p_r3', 'data', 'hmi'];
const ft = (name, x, y, w, h, cap, need, pos) => {
  const has = e => fs.existsSync(pick(`media/${name}.${e}`)), v = has('mp4'), box = `left:${x}px;top:${y}px;width:${w}px;height:${h}px`;
  if (!v && !has('jpg')) return need ? `<div class="ft none" style="${box}"><div>${need}</div></div>` : '';
  const real = v || pick(`media/${name}.jpg`).includes(`${path.sep}local${path.sep}`);
  const tag = name.startsWith('twin') ? '디지털 트윈' : SIM.includes(name) && !real ? '시뮬레이션' : '';
  const st = pos ? ` style="object-position:${pos}"` : '';
  return `<div class="ft" style="${box}">${v ? `<video${st} src="${b64(pick(`media/${name}.mp4`), 'video/mp4')}" muted loop playsinline></video>` : `<img alt=""${st} src="${b64(pick(`media/${name}.jpg`), 'image/jpeg')}">`}${tag && `<span class="sim">${tag}</span>`}${cap ? `<span class="cap">${cap}</span>` : ''}</div>`;
};
const todo = t => `<span class="ph">${t}</span>`;
const ST = [['투입', '하우징'], ['R1', '셀 투입'], ['비전 1', '셀 확인'], ['R2', '뚜껑'], ['비전 2', '뚜껑 확인'], ['전압', '4셀 직렬'], ['R3', '분류']];
const line = top => `<div class="lin" style="top:${top}px">${ST.map(([a, b], i) => `<div class="st"><b>${i + 1}</b><span>${a}</span><i>${b}</i></div>`).join('')}</div>`;

const XY = { A: [130, 130], B: [320, 130], C: [320, 320], D: [130, 320] };
const packSvg = () => `<svg class="packv" viewBox="0 0 450 460" role="img" aria-label="위에서 본 팩">
<rect x="20" y="20" width="410" height="410" rx="46" fill="#F3F6F8" stroke="#1B2A41" stroke-width="6"/>
${Object.entries(XY).map(([k, [x, y]]) => `<circle cx="${x}" cy="${y}" r="76" fill="none" stroke="#B8C5D1" stroke-width="3" stroke-dasharray="9 8"/>
<g data-pack="2-" style="transition:opacity .5s"><circle cx="${x}" cy="${y}" r="76" fill="${C[k].pole === '+' ? '#F4B92D' : '#3E84D6'}"/><text x="${x}" y="${y + 2}" text-anchor="middle" font-size="50" font-weight="800" fill="${C[k].pole === '+' ? '#1B2A41' : '#fff'}">${k}</text><text x="${x}" y="${y + 40}" text-anchor="middle" font-size="30" font-weight="700" fill="${C[k].pole === '+' ? '#1B2A41' : '#fff'}">${C[k].pole}</text></g>
<g data-pack="3-4" style="transition:opacity .5s"><circle cx="${x + 56}" cy="${y - 56}" r="22" fill="#22B573" stroke="#fff" stroke-width="4"/><path d="M${x + 46} ${y - 56}l8 8 13-15" fill="none" stroke="#fff" stroke-width="5"/></g>`).join('')}
<g data-pack="4-" style="transition:opacity .5s"><rect x="34" y="34" width="382" height="382" rx="36" fill="#1B2A41" opacity=".9"/><text x="225" y="240" text-anchor="middle" font-size="44" font-weight="800" fill="#fff">${P.pack}</text></g>
<g data-pack="6-" style="transition:opacity .5s"><text x="225" y="300" text-anchor="middle" font-size="36" fill="#9FE3C3" font-weight="700">${P.voltage}</text></g>
<g data-pack="7-" style="transition:opacity .5s"><rect x="135" y="386" width="180" height="66" rx="10" fill="#22B573"/><text x="225" y="431" text-anchor="middle" font-size="36" font-weight="800" fill="#fff">GOOD</text></g></svg>`;

const rows = [
  [1, '투입', 'pack.identified', `팩 번호 <b>${P.pack}</b>가 생깁니다`],
  [2, 'R1', 'pack.cell_placed ×4', `셀 ID 네 개와 칸. A ← <b>${C.A.id}</b>`],
  [3, '비전 1', 'pack.inspected', `<b>OK</b> · ${P.v1} · 사진`],
  [4, 'R2', 'pack.lidded', '뚜껑 <b>체결</b>'],
  [5, '비전 2', 'pack.inspected', '<b>OK</b> · 윗선 높이 · 사진'],
  [6, '전압', 'pack.voltage', `<b>${P.voltage}</b> · 합격 범위 14.4~16.8 V`],
  [7, 'R3', 'pack.sorted', `<b>${P.bin}</b>에 놓음`],
];

// 비전 1 사진 위에 라벨 상자. bad = boxes.json에서 잘못된 칸의 순서
const map = require('./map.js'), BOX = JSON.parse(fs.readFileSync(at('boxes.json'), 'utf8')), NM = ['+', '−', '빈칸'];
const img = f => b64(at(`media/${f}.jpg`), 'image/jpeg');
const v1 = (f, bad = []) => `<div class="v1"><img alt="" src="${img(f)}">${BOX[f].map(([c, x, y, w, h], i) => `<i class="${bad.includes(i) ? 'bad' : ''}" style="left:${x}%;top:${y}%;width:${w}%;height:${h}%"><b>${NM[c]}</b></i>`).join('')}</div>`;

const slides = require('./slides.js')({ v1, img, map, P, C, EX, TEAM, LOGO, INST, LOCAL, ft, todo, line, packSvg, rows });
const esc = s => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
let t = 0; const mm = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
const body = slides.map((s, i) => {
  const time = s.app ? '부록' : s.sec ? `${mm(t)}–${mm(t += s.sec)}` : `${mm(t)}–15:00`;
  return `<section class="slide${s.dark ? ' dark' : ''}" data-title="${esc(s.title)}" data-time="${time}" data-notes="${esc(s.notes)}"${s.steps ? ` data-steps="${s.steps}"` : ''}${s.todo ? ' data-todo="1"' : ''}${s.app ? ` data-app="${s.app}"` : ''}>${s.html}<div class="pg">${s.app || i + 1}</div></section>`;
}).join('\n');
const out = LOCAL ? at('local/cellpacktory-2c-v9.html') : path.join(__dirname, '..', 'deck', 'cellpacktory-2c-v9.html');
fs.writeFileSync(out, `<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>CellPacktory 2C 최종 발표 v9</title><style>${fs.readFileSync(v8('deck.css'), 'utf8') + fs.readFileSync(at('extra.css'), 'utf8') + map.css}</style></head><body>${body}
<button id="navbtn" title="장 목록 (G) · 발표 노트 (N) · 전체 화면 (F)" aria-label="장 목록">☰</button><div id="nav"><ul id="navlist"></ul></div><div id="notes"></div><script>${fs.readFileSync(v8('deck.js'), 'utf8')};(${map.client})()</script></body></html>`);
console.log(out, slides.filter(s => !s.app).length, '장', mm(t), '+ Q&A', mm(900 - t), Math.round(fs.statSync(out).size / 1024) + ' KB');
