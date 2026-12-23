// 아키텍처 장의 움직이는 지도. 그림(svg)과 브라우저에서 도는 코드(client)를 함께 둔다.
// 클릭: 0 현장 → 1 허브 → 2 DB · 화면 → 3 불량 팩. 신호는 실제 순서대로: PLC 시작 → 장비 → 완료 → 허브 → DB → 화면
const X = i => 110 + i * 200;
const PLC = [[40, 340, 'PLC 1'], [440, 140, 'PLC 2'], [640, 340, 'PLC 3'], [1040, 140, 'PLC 4'], [1240, 140, 'PLC 5']];
const DEV = [['센서', '투입'], ['로봇 R1', '셀 · QR'], ['비전 AI', '셀 검사'], ['로봇 R2', '뚜껑 AI'], ['비전 2', '뚜껑 검사'], ['ESP32', '전압'], ['로봇 R3', '분류']];
const SCR = [['라인', 330], ['데이터', 570], ['전압', 810], ['MES', 1050]];
const box = (x, y, w, h, t, o = {}) => `<g${o.id ? ` id="${o.id}"` : ''}><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="10" fill="${o.f || '#22344F'}" stroke="${o.s || '#4A617D'}" stroke-width="3"${o.dash ? ' stroke-dasharray="8 7"' : ''}/><text x="${x + w / 2}" y="${y + (o.sub ? h / 2 - 3 : h / 2 + 8)}" text-anchor="middle" font-size="${o.fs || 24}" font-weight="700" fill="${o.c || '#fff'}">${t}</text>${o.sub ? `<text x="${x + w / 2}" y="${y + h / 2 + 20}" text-anchor="middle" font-size="18" fill="#AFC0D1">${o.sub}</text>` : ''}</g>`;
// 한 길 = 어두운 바탕선 + 그 위를 달리는 빛
const tr = (id, d, c) => `<path class="t0" d="${d}"/><path class="t1" id="m-${id}" d="${d}" stroke="${c}"/>`;
const W = '#FFFFFF', G = '#3DDC97', Y = '#F4C542';

exports.svg = values => `<svg id="map" viewBox="0 0 1420 650" data-v='${JSON.stringify(values)}' fill="none" font-family="inherit">
<g data-s="2">${SCR.map(([, x], i) => tr('s' + i, `M${x} 108V62`, G)).join('')}${tr('a', 'M95 62V108', Y)}<path class="t0" d="M1325 108V62" stroke-dasharray="7 8"/>
${box(0, 4, 190, 58, '셀 검사 · 트윈', { f: '#1B2A41', dash: 1, fs: 22 })}${SCR.map(([t, x], i) => box(x - 90, 4, 180, 58, t, { id: 'scr' + i, fs: 22 })).join('')}${box(1230, 4, 190, 58, '출하 · 트윈', { f: '#1B2A41', dash: 1, fs: 22 })}
${DEV.map((_, i) => tr('b' + i, `M${X(i)} 248V194`, G)).join('')}
<rect x="0" y="108" width="1420" height="86" rx="12" fill="#12402F" stroke="#22B573" stroke-width="3"/><text x="20" y="136" font-size="19" font-weight="700" fill="#5BD39D">팩 이력 · 허브와 공용 DB</text>
${DEV.map((_, i) => `<text id="v${i}" x="${X(i)}" y="174" text-anchor="middle" font-size="25" font-weight="800" fill="#fff" opacity="0"></text>`).join('')}</g>
<g data-s="1">${DEV.map((_, i) => tr('h' + i, `M${X(i)} 366V300`, G)).join('')}
${[1, 2, 4, 6].map(i => tr('d' + i, `M${X(i) + 72} 507H${X(i) + 84}L${X(i) + 92} 499V300`, Y)).join('')}
<rect x="0" y="248" width="1420" height="52" rx="12" fill="#178A56"/><text x="710" y="282" text-anchor="middle" font-size="24" font-weight="800" fill="#fff">허브</text></g>
${PLC.slice(0, 4).map(([x, w], i) => tr('n' + i, `M${x + w} 393H${PLC[i + 1][0]}`, W)).join('')}
${DEV.map((_, i) => tr('c' + i, `M${X(i) - 16} 420V480`, W) + tr('r' + i, `M${X(i) + 16} 480V420`, G)).join('')}
${PLC.map(([x, w, t]) => box(x, 366, w, 54, t, { f: '#fff', s: '#fff', c: '#1B2A41' })).join('')}
${DEV.map(([t, s], i) => box(X(i) - 72, 480, 144, 62, t, { id: 'dev' + i, sub: s, fs: 22 })).join('')}
<path d="M20 630H1400" stroke="#53677E" stroke-width="8" stroke-linecap="round"/><path id="belt" d="M20 630H1400" stroke="#8FA0B3" stroke-width="3" stroke-dasharray="4 22"/>
<g id="mpack"><rect x="-34" y="-58" width="68" height="54" rx="10" fill="#F3F6F8"/>${[[-16, -43, '#F4B92D'], [16, -43, '#3E84D6'], [16, -19, '#F4B92D'], [-16, -19, '#3E84D6']].map(([x, y, c], i) => `<circle id="mc${i}" cx="${x}" cy="${y}" r="10" fill="${c}" opacity="0"/>`).join('')}<rect id="mlid" x="-34" y="-58" width="68" height="54" rx="10" fill="#C7D3DE" opacity="0"/><rect id="mring" x="-39" y="-63" width="78" height="64" rx="14" stroke="${G}" stroke-width="6" opacity="0"/></g></svg>`;

exports.css = `#map{left:90px;top:176px;width:1420px;height:650px;overflow:visible}#map .t0{stroke:#34495F;stroke-width:4}#map .t1{stroke-width:8;stroke-linecap:round;opacity:0;filter:drop-shadow(0 0 7px currentColor)}#map{color:#8FF0C4}#map [data-s].off{opacity:.16;transform:none}
#map [id^=dev] rect,#map [id^=scr] rect{transition:fill .25s,stroke .25s}#map .hot,#map .ai,#map .bad{filter:drop-shadow(0 0 14px rgba(61,220,151,.45))}#map .hot rect{fill:#178A56;stroke:#3DDC97}#map .ai rect{fill:#8A6A00;stroke:#F4C542}#map .bad rect{fill:#8E2231;stroke:#E23B4E}
.lg{left:818px;top:88px;width:710px;display:flex;justify-content:flex-end;gap:28px;font-size:20px;color:#C7D3DE}.lg i{display:inline-block;width:34px;height:7px;border-radius:9px;margin-right:10px;vertical-align:middle}
.flow{stroke-dasharray:10 100;stroke-linecap:round;animation:flow 1.8s linear infinite}.flow.d1{animation-delay:-.45s}.flow.d2{animation-delay:-.9s}.flow.d3{animation-delay:-1.35s}@keyframes flow{from{stroke-dashoffset:10}to{stroke-dashoffset:-100}}`;

exports.client = () => {
  const M = document.getElementById('map'); if (!M) return;
  const slide = M.closest('.slide'), $ = id => M.querySelector('#' + id), X = i => 110 + i * 200, V = JSON.parse(M.dataset.v);
  const paths = {}; M.querySelectorAll('.t1').forEach(p => paths[p.id.slice(2)] = [p, p.getTotalLength()]);
  const LINK = { 1: 0, 2: 1, 4: 2, 5: 3 };       // 이 자리가 끝나면 다음 PLC로 건너가는 선
  const REPORT = [1, 2, 4, 6], AI = [2, 3], SC = { 2: [0, 1], 5: [0, 1, 2], 6: [0, 1, 3] };
  const ease = p => p < .5 ? 2 * p * p : 1 - (2 - 2 * p) ** 2 / 2;
  const run = bad => { let t = 0; const st = []; for (let i = 0; i < 7; i++) { const skip = bad && i > 2 && i < 6, d = skip ? 900 : i === 1 ? 3400 : 2700; st.push({ i, t, d, skip, bad }); t += d; } return { st, end: t, bad }; };
  const good = run(false), ng = run(true);
  let lit = {};                                 // 이미 지나간 길은 은은하게 켜 둔다
  // 빛 한 줄기: 길 k를 [a, b]초 사이에 지나간다
  const pulse = (k, u, a, b, red) => { const q = paths[k]; if (!q) return; const p = (u - a) / (b - a), [el, L] = q; if (p <= 0) return; if (p >= 1) { lit[k] = red ? '#E23B4E' : ''; return; } const n = Math.max(14, L * .45); el.style.opacity = 1; el.style.strokeDasharray = `${n} ${L + n}`; el.style.strokeDashoffset = n - p * (L + n); if (red) el.style.stroke = '#E23B4E'; else el.style.stroke = ''; };
  const draw = (R, t) => {
    lit = {}; Object.values(paths).forEach(([p]) => p.style.opacity = 0);
    const cls = {}; let px = X(0) - 130, cells = 0, lid = 0, ring = 0;
    for (const s of R.st) {
      const u = t - s.t, i = s.i, done = u >= s.d, late = u > s.d - 700, red = R.bad && i >= 2, vals = R.bad ? V.bad : V.ok, txt = $('v' + i);
      txt.textContent = vals[i]; txt.style.opacity = late || done ? 1 : 0; txt.style.fill = R.bad && (i === 2 || i === 6) ? '#FF8A98' : s.skip ? '#7C92A8' : '#fff';
      if (u < 0) continue;
      const mv = s.skip ? s.d : 600; px = X(i) + (i ? -200 : -130) * (1 - ease(Math.min(1, u / mv)));
      if (i === 1) cells = done ? 4 : Math.max(0, Math.min(4, Math.floor((u - 900) / 380))); else if (i > 1) cells = 4;
      if (i === 3 && !R.bad) lid = done ? 1 : Math.max(0, Math.min(1, (u - 1100) / 400));
      if (i === 2 && R.bad && u > 1500) ring = 1; if (i === 6 && u > 1500) ring = 1;
      const hot = (id, c) => { if (!done) cls[id] = c; };
      if (s.skip) { if (i in LINK) pulse('n' + LINK[i], u, 250, 850, true); continue; }
      const e = s.d - 1150;                       // 장비가 끝나는 때
      pulse('c' + i, u, 560, 880); if (u > 840 && u < e) hot('dev' + i, AI.includes(i) ? 'ai' : 'hot');
      if (red && i === 2 && u >= e) hot('dev2', 'bad');
      pulse('r' + i, u, e, e + 320, red); if (i in LINK) pulse('n' + LINK[i], u, e + 300, e + 800, red);
      pulse('h' + i, u, e + 300, e + 560, red); if (REPORT.includes(i)) pulse('d' + i, u, e, e + 560);
      if (i === 1) pulse('a', u, 700, 1300);
      pulse('b' + i, u, e + 520, e + 760, red); (SC[i] || [0, 1]).forEach(k => { pulse('s' + k, u, e + 720, e + 960, red); if (u > e + 900) hot('scr' + k, 'hot'); });
    }
    // 허브는 일이 없을 때도 계속 읽는다: 잔잔한 빛이 모든 PLC에서 올라간다
    Object.entries(paths).forEach(([k, [p, L]]) => { const b = p.previousElementSibling; b.style.stroke = k in lit ? lit[k] || p.getAttribute('stroke') : ''; b.style.opacity = k in lit ? .5 : 1;
      if (k[0] === 'h' && p.style.opacity === '0') { const q = ((t + k[1] * 130) % 900) / 900; p.style.opacity = .32; p.style.stroke = ''; p.style.strokeDasharray = `9 ${L + 9}`; p.style.strokeDashoffset = 9 - q * (L + 9); } });
    M.querySelectorAll('[id^=dev],[id^=scr]').forEach(g => g.setAttribute('class', cls[g.id] || ''));
    $('mpack').setAttribute('transform', `translate(${px} 626)`); [0, 1, 2, 3].forEach(k => $('mc' + k).style.opacity = cells > k && !(R.bad && k === 1) ? 1 : 0); $('mlid').style.opacity = lid;
    $('mring').style.opacity = ring; $('mring').style.stroke = R.bad ? '#E23B4E' : '#3DDC97';
  };
  if (document.body.classList.contains('all')) return draw(good, good.end);
  const SPEED = 1.8;   // 말 속도에 맞춘 배속: 정상 팩 한 바퀴 약 11초, 불량 팩 약 8초
  const still = matchMedia('(prefers-reduced-motion:reduce)').matches;   // 움직임을 끈 PC: 끝 장면만
  let t0 = 0, was = false, mode = good;
  const step = () => [...slide.querySelectorAll('[data-s]')].filter(e => !e.classList.contains('off')).reduce((m, e) => Math.max(m, +e.dataset.s), 0);
  const tick = now => {
    const on = slide.classList.contains('on');
    if (on) {
      const R = step() >= 3 ? ng : good; if (!was || R !== mode) { t0 = now; mode = R; }
      let t = still ? R.end : (now - t0) * SPEED; if (t > R.end + 1600 * SPEED) { t0 = now; t = 0; }
      draw(R, Math.min(t, R.end)); if (!still) $('belt').style.strokeDashoffset = -now / 22 % 26;
    }
    was = on; requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
};
