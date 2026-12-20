// 여러 장에서 같이 쓰는 그림: 아이콘, 3D 라인, 커밋 흐름. 브라우저에서 도는 코드는 exports.client
const fs = require('fs'), path = require('path');
const L = JSON.parse(fs.readFileSync(path.join(__dirname, 'media/line.json'), 'utf8'));
const I = {
  robot: 'M4 21h8M8 21v-5M5.5 16h5M8 16l-2.4-6.2M5.6 9.8a2 2 0 1 0-.1 0ZM7.4 8.3l6.6-3.6M14.2 4.8a1.8 1.8 0 1 0 1.6-1.6M16.3 6.2l2.2 4.6M16.5 14v-2.2l2-1 2 1V14',
  plc: 'M3 4h18v16H3ZM8 4v16M11.5 8h6M11.5 12h6M11.5 16h3M5.5 8v.01M5.5 12v.01M5.5 16v.01',
  cam: 'M3 8h4l1.6-2.5h6.8L17 8h4v11H3ZM12 16.6a3.4 3.4 0 1 0 0-6.8 3.4 3.4 0 0 0 0 6.8Z',
  volt: 'M13 2 5 13.5h5.5L9.5 22 19 9.8h-6Z',
  db: 'M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3ZM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
  cloud: 'M7 18.5h10.2a4.1 4.1 0 0 0 .6-8.2A6 6 0 0 0 6.2 9.2 4.7 4.7 0 0 0 7 18.5Z',
  screen: 'M3 4h18v12H3ZM9 20h6M12 16v4M6.5 12.5l3-3.5 2.5 2 4-4.5',
  hub: 'M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7ZM12 8.5V3M12 21v-5.5M8.9 10.2 4.2 7.5M19.8 16.5l-4.7-2.7M15.1 10.2l4.7-2.7M4.2 16.5l4.7-2.7',
  cell: 'M7 6h10v15H7ZM10 3h4v3h-4ZM12 10v5M9.5 12.5h5',
  pack: 'M4 8h16v12H4ZM7 8V5.5h3V8M14 8V5.5h3V8M8 14h3.4M14 14h3M15.5 12.5v3',
  lot: 'M3 7.5 12 3l9 4.5-9 4.5ZM3 12l9 4.5 9-4.5M3 16.5 12 21l9-4.5',
  pass: 'M5 3h14v18H5ZM9 8h6M9 12h6M9 16h3.5',
  hand: 'M8 12V5.5a1.5 1.5 0 0 1 3 0V11M11 10V4a1.5 1.5 0 0 1 3 0v7M14 11V6a1.5 1.5 0 0 1 3 0v8.5c0 4-2.2 6.5-5.5 6.5S7 19.5 5.6 16.8L3.8 13.4a1.4 1.4 0 0 1 2.4-1.4L8 14',
  human: 'M12 6.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4ZM8 8.5h8v6H8ZM8 9l-3 5M16 9l3 5M10 14.5V22M14 14.5V22',
  measure: 'M4 18a8 8 0 1 1 16 0ZM12 18l4-5.5M7 18v.01M12 10v1',
  store: 'M3 9 12 4l9 5v11H3ZM7 20v-7h10v7M7 16.5h10',
};
const ic = (n, s = 48, st = '') => `<svg class="ic" viewBox="0 0 24 24" width="${s}" height="${s}" style="${st}"><path d="${I[n]}"/></svg>`;
const ig = (n, x, y, s, c, w = 1.7) => `<g transform="translate(${x} ${y}) scale(${s / 24})" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"><path d="${I[n]}"/></g>`;

// 3D 라인 (HMI 디지털 트윈 그림을 레이어로 나눈 것). 좌표는 1024×360
const at = (k, dx = 0, dy = 0) => { const [x, y, w, h] = L.box[k]; return `left:${x + dx}px;top:${y + dy}px;width:${w}px;height:${h}px`; };
const lay = (k, c = '', d = '') => `<i class="L-${k} ${c}" ${d} style="${at(k)}"></i>`;
const scene = (x, y, w, h, o = {}) => { const k = w / 1024, off = o.off ?? (h - 360 * k) / 2; return `<div class="scn" data-mode="${o.mode || 'run'}" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px"><div class="in" style="transform:translateY(${off}px) scale(${k})">${lay('base')}<span class="pals"></span>${lay('ms_up')}${['r1', 'r2', 'r3'].map(r => lay(`rob_${r}_1`)).join('')}${['r1', 'r2', 'r3'].map(r => lay(`hl_rob_${r}_1_g`, 'hl', `data-h="${r}g"`) + lay(`hl_rob_${r}_1_r`, 'hl', `data-h="${r}r"`)).join('')}${['v1', 'v2'].map(v => lay(`hl_cam_${v}_g`, 'hl', `data-h="${v}g"`) + lay(`hl_cam_${v}_r`, 'hl', `data-h="${v}r"`)).join('')}${lay('hl_ms_down_g', 'hl', 'data-h="msg"')}${o.inner || ''}</div>${o.over || ''}</div>`; };
const css = Object.entries(L.img).map(([k, v]) => `.L-${k}{background-image:url(${v})}`).join('') + `.pe{width:29px;height:20px}.pf{width:29px;height:26.5px}.pl,.pr{width:29px;height:26.5px}`;

// 커밋 흐름: 갈래마다 한 줄, 날마다 가운데 줄기로 모인다. 가로축은 아래 일정 막대와 같은 날짜
const LANE = [['twin', '디지털 트윈', '#8F7BFF', -3], ['robot', '로봇', '#5AE6C3', -2], ['vision', '비전 · 전압', '#3FA9FF', -1], ['plc', 'PLC · HMI', '#FFD84A', 1], ['hub', '허브 · DB', '#FF7FC8', 2], ['hw', '3D 하우징', '#FF9D3C', 3]];
const SAME = { hmi: 'plc', vt: 'vision' };
const commits = (X, x0, x1, H) => {
  const all = JSON.parse(fs.readFileSync(path.join(__dirname, 'commits.json'), 'utf8')), mid = H / 2, gap = H / 7.6;
  let s = '', dots = [];
  for (const [id, , c, k] of LANE) {
    const y = mid + k * gap, cs = all.filter(([, l]) => (SAME[l] || l) === id), days = {};
    cs.forEach(([t]) => { const d = Math.floor((t + 32400) / 86400); (days[d] = days[d] || []).push(t); });
    const ds = Object.keys(days).map(Number).sort((a, b) => a - b); let runs = [];
    ds.forEach(d => { const r = runs[runs.length - 1]; if (r && d - r[1] <= 2) r[1] = d; else runs.push([d, d]); });
    for (const [a, b] of runs) { const xa = X((a * 86400 - 32400) * 1000), xb = X(((b + 1) * 86400 - 32400) * 1000), r = Math.min(26, (xb - xa) / 2.2);
      s += `<path d="M${xa - 14} ${mid}C${xa + r * .4} ${mid} ${xa - r * .2} ${y} ${xa + r} ${y}H${xb - r}C${xb + r * .2} ${y} ${xb - r * .4} ${mid} ${xb + 14} ${mid}" stroke="${c}" stroke-width="2.6" opacity=".85"/>`;
      for (let d = a + 1; d <= b; d++) if (days[d - 1]) { const q = X((d * 86400 - 32400) * 1000); s += `<path d="M${q - 16} ${y}C${q - 4} ${y} ${q - 6} ${mid} ${q + 6} ${mid}" stroke="${c}" stroke-width="1.5" opacity=".45"/>`; } }
    ds.forEach(d => days[d].forEach((t, i) => { const n = days[d].length, q = X((d * 86400 - 32400) * 1000) + 8 + (i + .5) / n * 24; dots.push([t, q]); s += `<circle cx="${q.toFixed(1)}" cy="${y}" r="${n > 12 ? 2.6 : 3.6}" fill="${c}"/>`; }));
  }
  return { n: all.length, html: `<defs><clipPath id="cfc"><rect id="cfr" x="0" y="0" width="${x1}" height="${H}"/></clipPath></defs><g clip-path="url(#cfc)" data-x0="${x0}" data-x1="${x1}" id="cf" data-t='${JSON.stringify(dots.map(d => Math.round(d[1])).sort((a, b) => a - b))}'><path d="M${x0} ${mid}H${x1}" stroke="#EAFFF9" stroke-width="5" style="filter:drop-shadow(0 0 8px #5AE6C3)"/>${s}</g><circle id="cfh" cx="${x1}" cy="${mid}" r="9" fill="#5AE6C3" style="filter:drop-shadow(0 0 12px #5AE6C3)"/>` };
};

const client = P => {
  const ALL = document.body.classList.contains('all'), still = ALL || matchMedia('(prefers-reduced-motion:reduce)').matches;
  // ── 3D 라인: mode run = 팩 세 개가 차례로, ng = 정상 다음 불량, zone = 장표 단계에 맞춰 팩이 멈춘다
  const ST = ['r1', 'v1', 'r2', 'v2', 'ms', 'r3'], D = [4200, 1500, 3000, 1500, 1800, 3200];
  document.querySelectorAll('.scn').forEach(sc => {
    const slide = sc.closest('.slide'), box = sc.querySelector('.pals'), mode = sc.dataset.mode, els = {}, H = {}; sc.querySelectorAll('[data-h]').forEach(e => H[e.dataset.h] = e);
    const place = (id, at, bad) => { let e = els[id]; const q = P.pos[at], full = !['in', 'r1', 'v1'].includes(at) && !bad; if (!e) { e = els[id] = document.createElement('i'); e.className = 'pal'; e.style.opacity = 0; box.append(e); }
      const k = full ? 'pal_full' : 'pal_empty'; if (e.dataset.k !== k) { e.dataset.k = k; const b = P.box[k]; e.className = 'pal L-' + k; Object.assign(e.style, { left: b[0] + 'px', top: b[1] + 'px', width: b[2] + 'px', height: b[3] + 'px' }); }
      e.style.filter = bad === 2 ? 'sepia(1) saturate(9) hue-rotate(-50deg)' : ''; e.style.transform = `translate(${q[0] - P.ref[0]}px,${q[1] - P.ref[1]}px)`; void e.offsetWidth; e.style.opacity = 1; };
    const drop = id => { const e = els[id]; if (e) { delete els[id]; e.style.opacity = 0; setTimeout(() => e.remove(), 500); } };
    const light = on => Object.entries(H).forEach(([k, e]) => e.classList.toggle('on', on.includes(k)));
    const label = on => sc.querySelectorAll('.zt[data-z]').forEach(e => e.style.opacity = !on || on === e.dataset.z ? 1 : .35);
    P.pos.in = [P.pos.r1[0] - 60, P.pos.r1[1] + 5.6];
    if (mode === 'zone') { const go = n => { Object.keys(els).filter(k => k !== 'z').forEach(drop); const at = ['in', 'in', 'r1', 'v1', 'r2', 'v2', 'ms', 'r3'][n] || 'r3'; place('z', at); light(n ? [at + 'g'] : ['r1g', 'r2g', 'r3g']); };
      slide.addEventListener('step', e => go(Math.min(7, e.detail))); return; }
    if (still) { place('a', 'r3'); place('b', 'r2'); place('c', 'r1'); light(['r1g', 'r2g', 'r3g']); return; }
    let on = false, seq = 0, list = [], T = 0;
    const tick = now => {
      const vis = slide.classList.contains('on'); if (vis && !on) { Object.keys(els).forEach(drop); list = []; seq = 0; T = now - 9e9; } on = vis;
      if (vis) {
        const first = list[list.length - 1];
        if (list.length < 4 && (!first || first.i > 1 || (first.i === 1 && now - first.t > 900))) { const bad = mode === 'ng' && seq % 2 === 1; list.push({ id: 'p' + seq++, i: 0, t: now, bad }); }
        const hot = [], busy = new Set(list.map(p => p.i));
        list.forEach((p, k) => { const u = now - p.t, skip = p.bad && p.i > 1 && p.i < 5, d = skip ? 950 : D[p.i]; const red = p.bad && p.i >= 1; if (u > 700 && !skip && u < d) hot.push(ST[p.i] + (red && (p.i > 1 || u > 1100) ? 'r' : 'g'));
          place(p.id, ST[p.i], p.bad ? (p.i > 1 || (p.i === 1 && u > 1100) ? 2 : 1) : 0);
          if (u > d) { if (p.i === 5) { p.out = 1; drop(p.id); } else if (!busy.has(p.i + 1)) { busy.delete(p.i); p.i++; p.t = now; busy.add(p.i); } } });
        list = list.filter(p => !p.out); light(hot);
      }
      requestAnimationFrame(tick);
    }; requestAnimationFrame(tick);
  });
  // ── 커밋 흐름: 왼쪽에서 오른쪽으로 7초에 그린다
  const cf = document.getElementById('cf');
  if (cf && !still) { const s = cf.closest('.slide'), r = document.getElementById('cfr'), h = document.getElementById('cfh'), n = document.getElementById('cfn'), X = JSON.parse(cf.dataset.t), a = +cf.dataset.x0, b = +cf.dataset.x1; let t0 = 0, on = false;
    const tick = now => { const v = s.classList.contains('on'); if (v && !on) t0 = now; on = v; if (v) { const p = Math.min(1, (now - t0) / 7000), x = a + (b - a) * p; r.setAttribute('width', x); h.setAttribute('cx', x); n.textContent = X.filter(q => q <= x).length; } requestAnimationFrame(tick); }; requestAnimationFrame(tick); }
  // ── 숫자 세기: data-count가 보이는 단계가 되면 0부터
  document.querySelectorAll('[data-count]').forEach(e => { const to = +e.dataset.count, dec = (e.dataset.count.split('.')[1] || '').length, at = +(e.dataset.at || 0), show = v => e.textContent = v.toLocaleString('ko-KR', { minimumFractionDigits: dec, maximumFractionDigits: dec }); let prev = -1; if (still) return show(to);
    e.closest('.slide').addEventListener('step', ev => { if (ev.detail === at && prev < at) { const t0 = performance.now(), f = n => { const p = Math.min(1, (n - t0) / 1100); show(to * (1 - (1 - p) ** 3)); if (p < 1) requestAnimationFrame(f); }; requestAnimationFrame(f); } else if (ev.detail > at && prev < at) show(to); prev = ev.detail; }); });
};
module.exports = { ic, ig, scene, css, commits, client, LANE, geo: { pos: L.pos, ref: L.ref, box: { pal_empty: L.box.pal_empty, pal_full: L.box.pal_full } } };
