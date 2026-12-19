// → ↓ Space click: next step, then next slide · ← : back · G: list · N: notes · F: full screen · ?all=1: every slide stacked
(() => {
  const S = [...document.querySelectorAll('.slide')], $ = q => document.querySelector(q), q = new URLSearchParams(location.search);
  const max = el => Math.max(0, +(el.dataset.steps || 0), ...[...el.querySelectorAll('[data-s]')].map(e => +e.dataset.s));
  const paint = (el, n) => {
    el.querySelectorAll('[data-s]').forEach(e => e.classList.toggle('off', +e.dataset.s > n));
    el.querySelectorAll('.lin .st').forEach((s, i) => { if (!el.dataset.steps) return; s.classList.toggle('done', i + 1 < n); s.classList.toggle('now', i + 1 === n); });
    el.querySelectorAll('.led .row').forEach(r => { r.classList.toggle('off', +r.dataset.n > n); r.classList.toggle('hot', +r.dataset.n === n); });
    ['k1', 'k2', 'k3'].forEach((c, i) => el.classList.toggle(c, n > i));
    el.querySelectorAll('.ps').forEach((p, i) => p.classList.toggle('on', i + 1 === Math.max(1, n)));
    el.querySelectorAll('[data-pack]').forEach(e => { const [a, b] = e.dataset.pack.split('-').map(Number); e.style.opacity = n >= a && (!b || n < b) ? 1 : 0; });
  };
  if (q.get('all')) { document.body.classList.add('all'); S.forEach(el => paint(el, max(el))); return; }
  let cur = 0, step = 0;
  const fit = () => { const k = Math.min(innerWidth / 1600, innerHeight / 900); S.forEach(e => e.style.transform = `scale(${k}) translate(-50%,-50%)`); };
  const show = (i, last) => {
    cur = Math.max(0, Math.min(S.length - 1, i)); step = last ? max(S[cur]) : 0;
    S.forEach((e, k) => { e.classList.toggle('on', k === cur); e.querySelectorAll('video').forEach(v => k === cur ? (v.currentTime = 0, v.play().catch(() => {})) : v.pause()); });
    [...$('#navlist').children].forEach((l, k) => l.classList.toggle('cur', k === cur));
    $('#notes').innerHTML = ''; const b = document.createElement('b'); b.textContent = `${S[cur].dataset.time} · ${S[cur].dataset.title}`; $('#notes').append(b, S[cur].dataset.notes);
    paint(S[cur], step); history.replaceState(null, '', '#' + (cur + 1));
  };
  const next = () => step < max(S[cur]) ? paint(S[cur], ++step) : cur < S.length - 1 && show(cur + 1);
  const prev = () => step > 0 ? paint(S[cur], --step) : cur > 0 && show(cur - 1, true);
  S.forEach((e, i) => { const l = document.createElement('li'); l.innerHTML = `<b>${e.dataset.app || i + 1}</b><span>${e.dataset.title}</span>${e.dataset.todo ? '<em>채울 것</em>' : ''}`; l.onclick = x => { x.stopPropagation(); show(i); $('#nav').classList.remove('open'); }; $('#navlist').append(l); });
  $('#navbtn').onclick = e => { e.stopPropagation(); $('#nav').classList.toggle('open'); };
  $('#nav').onclick = e => { e.stopPropagation(); $('#nav').classList.remove('open'); };
  $('#notes').onclick = e => e.stopPropagation();
  document.querySelectorAll('[data-cell]').forEach(b => b.onclick = e => { e.stopPropagation(); trace(b.dataset.cell); });
  const trace = c => { document.querySelectorAll('[data-cell]').forEach(b => b.classList.toggle('sel', b.dataset.cell === c)); document.querySelectorAll('.tr path').forEach(p => p.classList.toggle('sel', p.dataset.c === c)); document.querySelectorAll('[data-of]').forEach(d => d.hidden = d.dataset.of !== c); };
  trace('A');
  document.querySelectorAll('[data-go]').forEach(b => b.onclick = e => { e.stopPropagation(); show(S.findIndex(x => x.dataset.title === b.dataset.go)); });
  document.addEventListener('click', next);
  document.addEventListener('contextmenu', e => { e.preventDefault(); prev(); });
  document.addEventListener('keydown', e => {
    const k = e.key.toLowerCase();
    if (k === 'escape') return $('#nav').classList.remove('open');
    if (k === 'g') return $('#nav').classList.toggle('open');
    if (k === 'n') return $('#notes').classList.toggle('open');
    if (k === 'f') return document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen();
    if (['arrowright', 'arrowdown', 'pagedown', ' ', 'enter'].includes(k)) { e.preventDefault(); next(); }
    if (['arrowleft', 'arrowup', 'pageup', 'backspace'].includes(k)) { e.preventDefault(); prev(); }
    if (k === 'home') show(0); if (k === 'end') show(S.length - 1);
  });
  addEventListener('resize', fit); fit(); show((parseInt(location.hash.slice(1)) || 1) - 1);
})();
