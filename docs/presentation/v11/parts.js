// 여러 장에서 같이 쓰는 그림: 아이콘, 3D 라인, 커밋 흐름. 브라우저에서 도는 코드는 exports.client
const fs = require('fs'), path = require('path');
const L = JSON.parse(fs.readFileSync(path.join(__dirname, 'media/line.json'), 'utf8'));
const I = {
  robot: 'M4 21.5h9M6 21.5V18h5v3.5M8.5 18 7 11.6M8.4 8.4l4.2-2.6M16.2 6.2l2.6 3.6M16.4 12.4l2.4-2.6 3 1.4M16.4 12.4v2.4M21.8 11.2v2.6M7 11.7a2 2 0 1 0 0-4 2 2 0 0 0 0 4ZM14.4 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z',
  plc: 'M2.5 6h19v12h-19ZM7.5 6v12M12 6v12M16.5 6v12M5 9v.01M5 12v.01M5 15v.01M9.7 9.5v5M14.2 9.5v5M19 9.5v5',
  cam: 'M3 8h4l1.6-2.5h6.8L17 8h4v11H3ZM12 16.6a3.4 3.4 0 1 0 0-6.8 3.4 3.4 0 0 0 0 6.8Z',
  volt: 'M6 2.5h12v19H6ZM8.7 5.2h6.6v4.3H8.7ZM12 18.6a2.9 2.9 0 1 0 0-5.8 2.9 2.9 0 0 0 0 5.8ZM12 15.7l1.6-1.6',
  db: 'M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3ZM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
  cloud: 'M7 18.5h10.2a4.1 4.1 0 0 0 .6-8.2A6 6 0 0 0 6.2 9.2 4.7 4.7 0 0 0 7 18.5Z',
  screen: 'M3 4h18v12H3ZM9 20h6M12 16v4M6.5 12.5l3-3.5 2.5 2 4-4.5',
  hub: 'M4 4h16v6H4ZM4 14h16v6H4ZM7.3 7v.01M7.3 17v.01M10.5 7H17M10.5 17H17M12 10v4',
  cell: 'M7 6h10v15H7ZM10 3h4v3h-4ZM12 10v5M9.5 12.5h5',
  pack: 'M4 8h16v12H4ZM7 8V5.5h3V8M14 8V5.5h3V8M8 14h3.4M14 14h3M15.5 12.5v3',
  lot: 'M3 7.5 12 3l9 4.5-9 4.5ZM3 12l9 4.5 9-4.5M3 16.5 12 21l9-4.5',
  pass: 'M5 3h14v18H5ZM9 8h6M9 12h6M9 16h3.5',
  hand: 'M8 12V5.5a1.5 1.5 0 0 1 3 0V11M11 10V4a1.5 1.5 0 0 1 3 0v7M14 11V6a1.5 1.5 0 0 1 3 0v8.5c0 4-2.2 6.5-5.5 6.5S7 19.5 5.6 16.8L3.8 13.4a1.4 1.4 0 0 1 2.4-1.4L8 14',
  hmi: 'M3 3.5h18v13H3ZM6 6.5h12v4H6ZM7.5 13.6v.01M12 13.6v.01M16.5 13.6v.01M10 16.5v4M14 16.5v4M7.5 20.5h9',
  trace: 'M6 8.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4ZM6 20.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4ZM18 20.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4ZM6 8.2v7.6M8.2 6H15a3 3 0 0 1 3 3v6.8',
  test: 'M7 6h10v15H7ZM10 3h4v3h-4ZM9.2 13.8l2 2 3.6-4.4',
  measure: 'M4 18a8 8 0 1 1 16 0ZM12 18l4-5.5M7 18v.01M12 10v1',
  store: 'M3 21V9.5L12 4l9 5.5V21M7 21v-4.5h5V21M12 21v-4.5h5V21M9.5 16.5V12h5v4.5',
  person: 'M12 8.2a3.3 3.3 0 1 0 0-6.6 3.3 3.3 0 0 0 0 6.6ZM5.2 22.4v-5.2a6.8 6.8 0 0 1 13.6 0v5.2',
  car: 'M3 16.5v-4l2.2-5.2A2 2 0 0 1 7 6h10a2 2 0 0 1 1.8 1.3l2.2 5.2v4ZM3 12.5h18M6.5 19.5a1.7 1.7 0 1 0 0-3.4 1.7 1.7 0 0 0 0 3.4ZM17.5 19.5a1.7 1.7 0 1 0 0-3.4 1.7 1.7 0 0 0 0 3.4Z',
};
const ic = (n, s = 48, st = '') => `<svg class="ic" viewBox="0 0 24 24" width="${s}" height="${s}" style="${st}"><path d="${I[n]}"/></svg>`;
const ig = (n, x, y, s, c, w = 1.7) => `<g transform="translate(${x} ${y}) scale(${s / 24})" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"><path d="${I[n]}"/></g>`;

// 휴머노이드: 선 아이콘이 아니라 면으로 (작게 써도 로봇으로 보이게). b = 바탕색
const bot = (x, y, s, c, b = '#fff') => `<g transform="translate(${x} ${y}) scale(${s / 24})"><path d="M12 .2v2" stroke="${c}" stroke-width="1.4"/><rect x="7.6" y="1.6" width="8.8" height="6.2" rx="2.4" fill="${c}"/><rect x="9" y="3.5" width="6" height="2.1" rx="1" fill="${b}"/><path d="M7.4 8.8h9.2l-1 6.8H8.4Z" fill="${c}" stroke="${c}" stroke-width="1.2" stroke-linejoin="round"/><path d="M5.2 9.8 4.4 15M18.8 9.8l.8 5.2" stroke="${c}" stroke-width="2.2" stroke-linecap="round"/><path d="M9.9 17.2v5.3M14.1 17.2v5.3" stroke="${c}" stroke-width="2.9" stroke-linecap="round"/><circle cx="12" cy="11.6" r="1.3" fill="${b}"/></g>`;

// 3D 라인. line3d/scene.html이 그린 그림을 무리별 레이어로 나눈 것 (line3d/render.js → media/line.json)
const GR = ['r1', 'v1', 'c4', 'r2', 'v2', 'ms', 'r3', 'plc', 'belt'], bx = b => `left:${b[0]}px;top:${b[1]}px;width:${b[2]}px;height:${b[3]}px`;
// o: mode run(팩이 계속 지나감) | zone(장표 단계에 맞춰 팩이 멈춤), k 배율, dx·dy 위치, pan 천천히 좌우로, over 위에 얹는 것
const scene = (x, y, w, h, o = {}) => { const k = o.k || w / L.W; return `<div class="scn" data-mode="${o.mode || 'run'}" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px"><div class="mv${o.pan ? ' pan' : ''}" style="--pan:${w - L.W * k}px"><div class="in" style="transform:translate(${o.dx || 0}px,${o.dy ?? (h - L.box.base[3] * k) / 2 - L.box.base[1] * k}px) scale(${k})"><i class="L-base bs" style="${bx(L.box.base)}"></i>${GR.map(g => `<i class="L-${g} hl" data-h="${g}" style="${bx(L.box[g])}"></i>`).join('')}<span class="pals"></span>${o.inner || ''}</div></div>${o.over || ''}</div>`; };
const css = Object.entries(L.img).map(([k, v]) => `.L-${k}{background-image:url(${v})}`).join('');

// 커밋 흐름: 갈래마다 한 줄, 날마다 가운데 줄기로 모인다. 가로축은 아래 일정 막대와 같은 날짜
const LANE = [['twin', '디지털 트윈', '#6F78B8', -3], ['robot', '로봇', '#2F8F7B', -2], ['vision', '비전 · 전압', '#4C86B8', -1], ['plc', 'PLC · HMI', '#B08A2E', 1], ['hub', '허브 · DB', '#A86A8C', 2], ['hw', '3D 하우징', '#B97A48', 3]];
const SAME = { hmi: 'plc', vt: 'vision' };
const commits = (X, x0, x1, H) => {
  const all = JSON.parse(fs.readFileSync(path.join(__dirname, 'commits.json'), 'utf8')), mid = H / 2, gap = H / 7.6;
  let s = '';
  for (const [id, , c, k] of LANE) {
    const y = mid + k * gap, cs = all.filter(([, l]) => (SAME[l] || l) === id), days = {};
    cs.forEach(([t]) => { const d = Math.floor((t + 32400) / 86400); (days[d] = days[d] || []).push(t); });
    const ds = Object.keys(days).map(Number).sort((a, b) => a - b); let runs = [];
    ds.forEach(d => { const r = runs[runs.length - 1]; if (r && d - r[1] <= 2) r[1] = d; else runs.push([d, d]); });
    for (const [a, b] of runs) { const xa = X((a * 86400 - 32400) * 1000), xb = X(((b + 1) * 86400 - 32400) * 1000), r = Math.min(26, (xb - xa) / 2.2);
      s += `<path d="M${xa - 14} ${mid}C${xa + r * .4} ${mid} ${xa - r * .2} ${y} ${xa + r} ${y}H${xb - r}C${xb + r * .2} ${y} ${xb - r * .4} ${mid} ${xb + 14} ${mid}" stroke="${c}" stroke-width="2.6" opacity=".85"/>`;
      for (let d = a + 1; d <= b; d++) if (days[d - 1]) { const q = X((d * 86400 - 32400) * 1000); s += `<path d="M${q - 16} ${y}C${q - 4} ${y} ${q - 6} ${mid} ${q + 6} ${mid}" stroke="${c}" stroke-width="1.5" opacity=".45"/>`; } }
    ds.forEach(d => days[d].forEach((t, i) => { const n = days[d].length, q = X((d * 86400 - 32400) * 1000) + 8 + (i + .5) / n * 24; s += `<circle cx="${q.toFixed(1)}" cy="${y}" r="${n > 12 ? 2.6 : 3.6}" fill="${c}"/>`; }));
  }
  return { html: `<defs><clipPath id="cfc"><rect id="cfr" x="0" y="0" width="${x1}" height="${H}"/></clipPath></defs><g clip-path="url(#cfc)" data-x0="${x0}" data-x1="${x1}" id="cf"><path d="M${x0} ${mid}H${x1}" stroke="#13325A" stroke-width="5"/>${s}</g><circle id="cfh" cx="${x1}" cy="${mid}" r="9" fill="#13325A"/>` };
};

const client = P => {
  const ALL = document.body.classList.contains('all'), still = ALL || matchMedia('(prefers-reduced-motion:reduce)').matches;
  // ── 3D 라인: run = 팩이 차례로 지나가고 일하는 장비에 테두리, zone = 장표 단계에 맞춰 팩이 멈춘다 (밝기는 장표 CSS가)
  const ST = ['r1', 'v1', 'r2', 'v2', 'ms', 'r3'], D = [4200, 1500, 3000, 1500, 1800, 3200];
  document.querySelectorAll('.scn').forEach(sc => {
    const slide = sc.closest('.slide'), box = sc.querySelector('.pals'), els = {}, H = {}; sc.querySelectorAll('.hl').forEach(e => H[e.dataset.h] = e);
    const place = (id, at, done) => { let e = els[id]; const q = P.pos[at], i = ST.indexOf(at), k = i < 0 || (i === 0 && !done) ? 'pe' : i < 2 || (i === 2 && !done) ? 'pc' : 'pl';
      if (!e) { e = els[id] = document.createElement('i'); e.style.opacity = 0; box.append(e); }
      if (e.dataset.k !== k) { e.dataset.k = k; const b = P.box[k]; e.className = 'pal L-' + k; Object.assign(e.style, { left: b[0] + 'px', top: b[1] + 'px', width: b[2] + 'px', height: b[3] + 'px' }); }
      e.style.transform = `translate(${q[0] - P.ref[0]}px,${q[1] - P.ref[1]}px)`; void e.offsetWidth; e.style.opacity = 1; };
    const drop = id => { const e = els[id]; if (e) { delete els[id]; e.style.opacity = 0; setTimeout(() => e.remove(), 500); } };
    if (sc.dataset.mode === 'zone') { slide.addEventListener('step', e => place('z', ['in', 'in', 'r1', 'v1', 'r2', 'v2', 'ms', 'r3'][Math.min(7, e.detail)], e.detail === 2 || e.detail === 4)); return; }
    if (still) { place('a', 'r3'); place('b', 'r2'); place('c', 'r1'); return; }
    let on = false, seq = 0, list = [], T = 0;
    const tick = now => {
      const vis = slide.classList.contains('on'); if (vis && !on) { Object.keys(els).forEach(drop); list = []; } on = vis;
      if (vis) {
        const first = list[list.length - 1], hot = [], busy = new Set(list.map(p => p.i));
        if (list.length < 4 && (!first || first.i > 1 || (first.i === 1 && now - first.t > 900))) list.push({ id: 'p' + seq++, i: 0, t: now });
        list.forEach(p => { const u = now - p.t, d = D[p.i]; if (u > 700 && u < d) hot.push(ST[p.i]); place(p.id, ST[p.i], u > d - 500);
          if (u > d) { if (p.i === 5) { p.out = 1; drop(p.id); } else if (!busy.has(p.i + 1)) { busy.delete(p.i); p.i++; p.t = now; busy.add(p.i); } } });
        list = list.filter(p => !p.out); { const run = sc.dataset.mode !== 'team' || slide.dataset.n === '0'; Object.entries(H).forEach(([k, e]) => e.classList.toggle('on', run && (hot.includes(k) || (k === 'c4' && hot.includes('r2'))))); }
      }
      requestAnimationFrame(tick);
    }; requestAnimationFrame(tick);
  });
  // ── 커밋 흐름: 왼쪽에서 오른쪽으로 3.5초에 그린다
  const cf = document.getElementById('cf');
  if (cf && !still) { const s = cf.closest('.slide'), r = document.getElementById('cfr'), h = document.getElementById('cfh'), a = +cf.dataset.x0, b = +cf.dataset.x1; let t0 = 0, on = false;
    const tick = now => { const v = s.classList.contains('on'); if (v && !on) t0 = now; on = v; if (v) { const p = Math.min(1, (now - t0) / 3540), x = a + (b - a) * p; r.setAttribute('width', x); h.setAttribute('cx', x); } requestAnimationFrame(tick); }; requestAnimationFrame(tick); }
  // ── 숫자 세기: data-count가 보이는 단계가 되면 0부터
  document.querySelectorAll('[data-count]').forEach(e => { const to = +e.dataset.count, dec = (e.dataset.count.split('.')[1] || '').length, at = +(e.dataset.at || 0), show = v => e.textContent = v.toLocaleString('ko-KR', { minimumFractionDigits: dec, maximumFractionDigits: dec }); let prev = -1; if (still) return show(to);
    e.closest('.slide').addEventListener('step', ev => { if (ev.detail === at && prev < at) { const t0 = performance.now(), f = n => { const p = Math.min(1, (n - t0) / 1100); show(to * (1 - (1 - p) ** 3)); if (p < 1) requestAnimationFrame(f); }; requestAnimationFrame(f); } else if (ev.detail > at && prev < at) show(to); prev = ev.detail; }); });
};
module.exports = { ic, ig, bot, scene, line: L, css, commits, client, LANE, geo: { pos: L.pos, ref: L.ref, box: { pe: L.box.pe, pc: L.box.pc, pl: L.box.pl } } };
