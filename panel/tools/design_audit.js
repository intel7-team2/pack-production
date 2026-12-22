// 화면 디자인 자동 점검 (12-21 V4). 브라우저 창을 1024 × 768 로 맞춘 뒤 화면에서 실행한다.
//   결과 = designAudit()                 지금 보이는 화면 한 장.  designAudit({mark: true}) 는 못 미친 곳에 테두리도 그림
// 기준 (공개 기준에서 가져온 숫자, 15인치 1024 × 768 패널 = 1 px 0.298 mm, 보는 거리 60 cm 가정)
//   글자 대비  WCAG 2.1 1.4.3: 보통 글자 4.5 : 1, 큰 글자(24 px 또는 굵은 18.7 px 이상) 3 : 1
//   글자 크기  ISO 9241-303 글자 높이 16분각 이상(권장 20 ~ 22) → 60 cm 에서 글꼴 약 13 px 이상(권장 16 px)
//   누름 크기  WCAG 2.5.8 최소 24 px(7 mm), 손가락 기준 MIL-STD-1472 13 mm(장갑 19 mm) → 10 mm 미만 '작음', 13 mm 미만 '주의'
window.designAudit = function (opt) {
  opt = opt || {};                                        // {mark: true} 면 못 미친 곳에 테두리를 그린다 (분홍 = 글자, 주황 점선 = 누르는 곳)
  const MM = 304.8 / 1024;
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const parse = s => { const m = /rgba?\(([^)]+)\)/.exec(s); if (!m) return null; const p = m[1].split(",").map(parseFloat); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const over = (top, bot) => { const a = top[3]; return [top[0] * a + bot[0] * (1 - a), top[1] * a + bot[1] * (1 - a), top[2] * a + bot[2] * (1 - a), 1]; };
  const bgOf = el => {            // 위로 올라가며 배경색을 겹침. 그림 · 그라데이션을 만나면 '모름'
    let stack = [], n = el, img = false;
    while (n && n.nodeType === 1) { const cs = getComputedStyle(n), c = parse(cs.backgroundColor), bi = cs.backgroundImage;
      if (bi && bi !== "none") {
        const g = /gradient/.test(bi) && !/url\(/.test(bi) ? (bi.match(/rgba?\([^)]+\)/g) || []).map(parse).filter(x => x && x[3] >= 0.9) : [];
        if (g.length) { stack.push([0, 1, 2].map(i => g.reduce((s, x) => s + x[i], 0) / g.length).concat(1)); break; }   // 그라데이션: 색들의 평균으로 어림
        img = true; }                                                                                                  // 사진 바탕: 모름
      if (c && c[3] > 0) { stack.push(c); if (c[3] >= 1) break; }
      n = n.parentElement; }
    let out = [255, 255, 255, 1]; for (let i = stack.length - 1; i >= 0; i--) out = over(stack[i], out);
    return { c: out, img };
  };
  const vis = el => { const r = el.getBoundingClientRect(), cs = getComputedStyle(el); return r.width > 1 && r.height > 1 && cs.visibility !== "hidden" && cs.display !== "none" && +cs.opacity > 0.05 && r.bottom > 0 && r.top < innerHeight; };
  const name = el => { const t = (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 24); return `${el.tagName.toLowerCase()}${el.className && typeof el.className === "string" ? "." + el.className.trim().split(/\s+/).slice(0, 2).join(".") : ""}${t ? ` "${t}"` : ""}`; };
  const out = { text: [], touch: [], clip: [], sizes: {}, n: { text: 0, touch: 0 } };
  // 1) 글자: 자기 글자 노드를 가진 요소만
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const seen = new Set();
  for (let t = tw.nextNode(); t; t = tw.nextNode()) {
    const el = t.parentElement; if (!el || seen.has(el) || !t.data.trim() || !vis(el)) continue; seen.add(el);
    if (el.closest("svg")) continue;
    const cs = getComputedStyle(el), fs = parseFloat(cs.fontSize), fw = +cs.fontWeight || 400, fg = parse(cs.color); if (!fg) continue;
    let op = 1; for (let n = el; n && n.nodeType === 1; n = n.parentElement) op *= +getComputedStyle(n).opacity;
    if (fg[3] * op < 0.05) continue;                       // 일부러 숨긴 글자 (빈 칸 번호 등)
    const bg = bgOf(el), fgc = over([fg[0], fg[1], fg[2], fg[3] * op], bg.c);
    const L1 = lum(fgc), L2 = lum(bg.c), ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    const big = fs >= 24 || (fs >= 18.66 && fw >= 700), need = big ? 3 : 4.5;
    out.n.text++; const k = Math.round(fs); out.sizes[k] = (out.sizes[k] || 0) + 1;
    const dis = el.closest("[disabled], .dis, .lock, .off");
    if ((ratio < need && !bg.img) || fs < 13) out.text.push({ el: name(el), px: +fs.toFixed(1), mm: +(fs * MM).toFixed(1), ratio: +ratio.toFixed(2), need, img: bg.img, dis: !!dis, why: (fs < 13 ? "작음 " : "") + (ratio < need ? "대비 " : "") }), opt.mark && !dis && (el.style.outline = "2px solid #ff00aa", el.style.outlineOffset = "1px");
    if (el.scrollWidth > el.clientWidth + 1 && cs.overflow !== "visible") out.clip.push({ el: name(el), over: el.scrollWidth - el.clientWidth });
  }
  // 2) 누르는 곳
  const hit = new Set([...document.querySelectorAll("button, [data-key], [role=button], a[href], .ptb, input, select")]);
  for (const el of document.querySelectorAll("*")) if (getComputedStyle(el).cursor === "pointer" && ![...hit].some(h => h.contains(el))) hit.add(el);
  const rects = [];
  for (const el of hit) { if (!vis(el)) continue; const r = el.getBoundingClientRect(); out.n.touch++;
    const w = r.width * MM, h = r.height * MM, m = Math.min(w, h); rects.push({ el, r });
    if (m < 13) out.touch.push({ el: name(el), w: +w.toFixed(1), h: +h.toFixed(1), px: `${Math.round(r.width)}×${Math.round(r.height)}`, lvl: m < 10 ? "작음" : "주의" }), opt.mark && m < 10 && (el.style.outline = "2px dashed #ff7a00", el.style.outlineOffset = "2px"); }
  out.text.sort((a, b) => a.ratio - b.ratio); out.touch.sort((a, b) => Math.min(a.w, a.h) - Math.min(b.w, b.h));
  return out;
};
