/* Parts of the hub's own pages (/, /data, /voltage, /mes): header, steps, lamps, log, signal trace.
   Hub only: started from ROBOT/static/watch.js, and the HMI and robot watch pages keep that one.
   Read-only: nothing here sends a command. */
'use strict';
window.Watch = (() => {
  const ICONS = {
    next: '<path d="M4.5 12h14m-5.5-6 6 6-6 6"/>',
    robot: '<path d="M4.5 21h9M6.5 21v-2.5h5V21"/><path d="M9 18.5 7.6 11l7.2-3.4"/><circle cx="7.6" cy="11" r="1.7"/><circle cx="15" cy="7.4" r="1.7"/><path d="m16.6 8.2 2.6 1.4m0 0 1.6-2.2m-1.6 2.2.5 2.7"/>',
    line: '<rect x="2.5" y="14.5" width="19" height="5" rx="2.5"/><path d="M6.5 17h.01M12 17h.01M17.5 17h.01"/><rect x="4.5" y="6.5" width="6" height="6" rx="1"/><rect x="13.5" y="6.5" width="6" height="6" rx="1"/>',
    pack: '<rect x="4" y="4.5" width="16" height="16" rx="2.2"/><circle cx="9" cy="10" r="2.2"/><circle cx="15" cy="10" r="2.2"/><circle cx="9" cy="16" r="2.2"/><circle cx="15" cy="16" r="2.2"/>',
    box: '<path d="M3.5 7.8 12 3.8l8.5 4v8.4L12 20.2l-8.5-4z"/><path d="M3.5 7.8 12 11.8l8.5-4M12 11.8v8.4"/>',
    bolt: '<path d="M13.2 2.8 5.5 13.4h6.1l-1 7.8 7.9-10.8h-6.2z"/>',
    check: '<path d="m5 12.6 4.4 4.4L19 7.4"/>',
    x: '<path d="M6.5 6.5l11 11m0-11-11 11"/>',
    alert: '<path d="M10.3 4.2 2.7 17.6A2 2 0 0 0 4.4 20.6h15.2a2 2 0 0 0 1.7-3L13.7 4.2a2 2 0 0 0-3.4 0z"/><path d="M12 9.5v4.5M12 17.2v.1"/>',
    octa: '<path d="M8.2 2.8h7.6l5.4 5.4v7.6l-5.4 5.4H8.2l-5.4-5.4V8.2z"/><path d="M12 7.5v5.6M12 16.4v.1"/>',
    checkc: '<circle cx="12" cy="12" r="9"/><path d="m8 12.4 2.8 2.8L16.2 9.6"/>',
    ng: '<circle cx="12" cy="12" r="9"/><path d="m9 9 6 6m0-6-6 6"/>',
    idle: '<circle cx="12" cy="12" r="5.2"/>',
    stop: '<rect x="6" y="6" width="12" height="12" rx="1.6" fill="currentColor" stroke="none"/>',
    play: '<path d="M7.5 5.2v13.6L18.6 12z" fill="currentColor" stroke="none"/>',
    clock: '<circle cx="12" cy="12" r="8.8"/><path d="M12 7v5.2l3.4 2"/>',
    plug: '<rect x="9" y="3" width="6" height="5" rx="1"/><rect x="3" y="16" width="6" height="5" rx="1"/><rect x="15" y="16" width="6" height="5" rx="1"/><path d="M12 8v4M6 16v-4h12v4"/>',
    eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
    list: '<path d="M9 6.5h11M9 12h11M9 17.5h11"/><path d="M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01" stroke-width="2.6"/>',
    sort: '<path d="M4 6h10M4 12h7M4 18h4"/><path d="M17.5 4v16m-3.2-3.2 3.2 3.2 3.2-3.2"/>',
    find: '<circle cx="10.8" cy="10.8" r="6.3"/><path d="m15.6 15.6 5 5"/>',
    track: '<circle cx="5.5" cy="5.5" r="2"/><circle cx="18.5" cy="18.5" r="2"/><path d="M7.5 5.5H15a3.3 3.3 0 0 1 0 6.6H9a3.3 3.3 0 0 0 0 6.6h7.5"/>',
    cam: '<path d="M3 8.6A1.6 1.6 0 0 1 4.6 7h2.2l1.7-2.5h7l1.7 2.5h2.2A1.6 1.6 0 0 1 21 8.6v9a1.6 1.6 0 0 1-1.6 1.6H4.6A1.6 1.6 0 0 1 3 17.6z"/><circle cx="12" cy="13" r="3.6"/>',
    lid: '<rect x="4" y="10.5" width="16" height="9" rx="1.6"/><path d="M2.8 7.5h18.4M9 7.5V5h6v2.5"/>',
  };
  const $ = s => document.querySelector(s);
  const esc = x => String(x).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const icon = (n, c = '') => `<svg class="i ${c}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[n]}</svg>`;
  const put = (el, html) => { if (el._h !== html) { el._h = html; el.innerHTML = html; } };   // no repaint when nothing changed
  const num = (v, d = 1) => v == null || isNaN(v) ? '–' : Number(v).toFixed(d);
  const PILL = { run: 'play', wait: 'idle', warn: 'alert', bad: 'octa', off: 'stop' };

  /* header({id, title, icon, state:[kind,text], msg, msgKind, links:[[name, ok|null]], tabs:[[name, href]]}) */
  function header(h) {
    const [k, t] = h.state;
    put($('#hd'), `${icon(h.icon, 'lg')}<span class="id">${h.id}</span><h1>${esc(h.title)}</h1>${h.tabs ? `<nav class="tabs">${h.tabs.map(([n, u]) => `<a href="${u}" ${u === location.pathname ? 'class="cur" aria-current="page"' : ''}>${esc(n)}</a>`).join('')}</nav>` : ''}
      <span class="pill p-${k}">${k === 'work' ? '<i class="spin"></i>' : icon(PILL[k])}${esc(t)}</span>
      <span class="msg ${h.msgKind || ''}">${esc(h.msg || '')}</span>
      <span class="links">${h.links.map(([n, ok]) => `<span class="${ok == null ? 'na' : ok ? 'on' : 'no'}"><i></i>${esc(n)}</span>`).join('')}</span>
      <span class="clk num" id="clk"></span>`);
    $('#clk').textContent = new Date().toTimeString().slice(0, 8);
  }

  /* steps([{t, s}], cur, bad): cur = index of the step under way, length = all done, -1 = none */
  const steps = (list, cur, bad) => `<ol class="stp">${list.map((x, i) => {
    const c = i < cur ? 'sd' : i === cur ? (bad ? 'sx' : 'scu') : '';
    return `<li class="${c}"><span class="n num">${i < cur ? icon('check') : i + 1}</span><b>${esc(x.t)}</b><span class="r num">${esc(x.s || '')}</span></li>`;
  }).join('')}</ol>`;

  const HUB = [['라인', '/'], ['데이터', '/data'], ['이력', '/trace'], ['전압', '/voltage'], ['MES', '/mes']];

  const lamp = (n, on, yes, no, kind = 'ok') => `<div class="lp ${on ? 'on ' + kind : ''}"><i></i><span>${esc(n)}</span><b>${esc(on ? yes : no)}</b></div>`;

  /* Signal trace: every change at its own time, drawn like a logic analyser.
     lanes: {dev, name, color} for bits, {dev, name, word:true, tone(v), text(v)} for registers */
  class Trace {
    constructor(canvas, lanes, span = 30) { this.c = canvas; this.lanes = lanes; this.span = span; this.clear(); }
    clear() { this.h = {}; this.lanes.forEach(l => { this.h[l.dev] = []; }); }
    set(dev, v, t) {
      const h = this.h[dev];
      if (!h || (h.length && h[h.length - 1][1] === v)) return;
      h.push([t, v]);
      while (h.length > 400) h.shift();
    }
    draw(now) {
      const c = this.c, r = window.devicePixelRatio || 1, w = c.clientWidth, H = c.clientHeight;
      if (!w || !H) return;
      if (c.width !== Math.round(w * r) || c.height !== Math.round(H * r)) { c.width = Math.round(w * r); c.height = Math.round(H * r); }
      const g = c.getContext('2d'), em = parseFloat(getComputedStyle(document.documentElement).fontSize), fam = getComputedStyle(c).fontFamily;
      const left = 9.4 * em, foot = 1.5 * em, lh = (H - foot) / this.lanes.length;
      const X = t => left + (w - left - 2) * (1 - (now - t) / this.span), font = (z, b) => `${b ? 700 : 400} ${z * em}px ${fam}`;
      g.setTransform(r, 0, 0, r, 0, 0); g.clearRect(0, 0, w, H);
      g.textBaseline = 'middle'; g.strokeStyle = '#E3E9F0'; g.fillStyle = '#536277'; g.font = font(.82); g.lineWidth = 1;
      for (let s = 0; s <= this.span; s += 5) {
        const x = X(now - s);
        g.beginPath(); g.moveTo(x, 0); g.lineTo(x, H - foot); g.stroke();
        g.textAlign = s === 0 ? 'right' : s === this.span ? 'left' : 'center';
        if (s % 10 === 0) g.fillText(s ? `-${s}초` : '지금', x, H - foot / 2);
      }
      g.textAlign = 'left';
      this.lanes.forEach((l, i) => {
        const y = i * lh, hi = y + lh * .2, lo = y + lh * .82, h = this.h[l.dev], cur = h.length ? h[h.length - 1][1] : null;
        g.fillStyle = cur && l.color ? l.color : '#38475D'; g.font = font(1, 1); g.fillText(l.name, 0, y + lh / 2);
        g.fillStyle = '#536277'; g.font = font(.86); g.fillText(l.dev, 5.6 * em, y + lh / 2);
        if (!h.length) return;
        g.save(); g.beginPath(); g.rect(left, y, w - left, lh); g.clip();
        h.forEach(([t, v], k) => {
          const a = Math.max(X(t), left), b = k + 1 < h.length ? X(h[k + 1][0]) : X(now);
          if (b < left) return;
          if (l.word) {
            if (!v) { g.strokeStyle = '#9AA8B8'; g.lineWidth = 1.5; g.beginPath(); g.moveTo(a, lo); g.lineTo(b, lo); g.stroke(); return; }
            g.fillStyle = l.tone(v); g.fillRect(a, hi, Math.max(b - a, 3), lo - hi);
            g.save(); g.beginPath(); g.rect(a, hi, b - a, lo - hi); g.clip();
            g.fillStyle = '#fff'; g.font = font(.86, 1); g.fillText(l.text ? l.text(v) : v, a + .5 * em, (hi + lo) / 2); g.restore();
            return;
          }
          if (v) { g.fillStyle = l.color; g.globalAlpha = .16; g.fillRect(a, hi, Math.max(b - a, 2), lo - hi); g.globalAlpha = 1; }
          g.strokeStyle = v ? l.color : '#9AA8B8'; g.lineWidth = v ? 2.5 : 1.5; g.beginPath();
          if (k) { g.moveTo(X(t), v ? lo : hi); g.lineTo(X(t), v ? hi : lo); } else g.moveTo(a, v ? hi : lo);
          g.lineTo(Math.max(b, a + 2), v ? hi : lo); g.stroke();
        });
        g.restore();
      });
    }
  }

  /* Event log, newest on top like a SCADA event list. While the reader is at the top it shows each new line;
     scrolled down to read, the view stays on the same lines and a button counts what came in above. */
  const KIND = { plc_r: 'PLC →', plc_w: '→ PLC', io: '그리퍼', move: '이동', cmd: '조작', err: '에러', stop: '정지', info: '순서' };
  class Console {
    constructor(el, max = 500) {
      this.el = el; this.max = max; this.unread = 0;
      this.btn = document.createElement('button');
      this.btn.className = 'jump'; this.btn.hidden = true;
      this.btn.onclick = () => { this.el.scrollTop = 0; };
      el.before(this.btn);
      el.addEventListener('scroll', () => { if (this.atTop()) { this.unread = 0; this.btn.hidden = true; } });
    }
    atTop() { return this.el.scrollTop < 24; }
    clear() { this.el.textContent = ''; this.unread = 0; this.btn.hidden = true; }
    add(t, kind, text, tag) {
      const top = this.atTop(), d = document.createElement('div');
      d.className = 'ln k-' + kind;
      d.title = text;
      d.innerHTML = `<span class="num">${esc(t)}</span><b>${esc(tag || KIND[kind] || kind)}</b><span>${esc(text)}</span>`;
      this.el.prepend(d);
      while (this.el.children.length > this.max) this.el.lastChild.remove();
      if (top) { this.el.scrollTop = 0; return; }
      this.el.scrollTop += d.offsetHeight;   // keep the lines being read where they are
      this.unread++; this.btn.hidden = false; this.btn.textContent = `새 이벤트 ${this.unread}개 ↑`;
    }
  }
  return { $, esc, icon, put, num, HUB, header, steps, lamp, Trace, Console };
})();
