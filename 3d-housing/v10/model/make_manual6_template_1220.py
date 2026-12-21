"""viewer_manual_template.html → viewer_manual6_template.html (2026-12-20).
고친 것 (메모: 뷰어는 휴대폰에서도 · 조립 시뮬엔 바로 넘기기 토글):
  - 페이지 고정: 화면 전체가 내려가지 않음. 휴대폰 = 위 3D · 아래 탭(각자 안에서만 스크롤)
  - 오른쪽(아래) 칸을 탭 3개로: 조립 순서 · 준비물 · 확인 · 주의
  - 재생 막대에 [과정 보기 | 바로]: 바로 = 단계 끝 모습으로 바로 넘어감 (자동 재생은 2.6초마다)
  - 두 손가락 벌려 확대 · 오므려 축소
"""
from pathlib import Path
HERE = Path(__file__).resolve().parent
s = (HERE / "viewer_manual_template.html").read_text(encoding="utf-8")


def rep(a, b, n=1):
    global s
    assert s.count(a) == n, (a[:60], s.count(a))
    s = s.replace(a, b)


rep("html,body{height:100%;margin:0}", "html,body{height:100%;margin:0;overflow:hidden;overscroll-behavior:none}")
rep("#app{display:grid;grid-template-columns:minmax(0,1fr) 430px;height:100vh}",
    "#app{display:grid;grid-template-columns:minmax(0,1fr) 430px;height:100vh;height:100dvh}")
rep("#side{background:var(--panel);border-left:1px solid var(--line);overflow:auto;padding:16px 16px 28px}",
    "#side{background:var(--panel);border-left:1px solid var(--line);display:flex;flex-direction:column;min-height:0}\n"
    "#shead{padding:14px 16px 0}\n"
    ".tabs{display:flex;gap:6px;padding:10px 16px 8px;border-bottom:1px solid var(--line)}\n"
    ".tabs button{flex:1;padding:6px 4px;font-weight:600}\n"
    ".pane{flex:1;overflow:auto;padding:12px 16px 28px;min-height:0;-webkit-overflow-scrolling:touch}\n"
    ".pane[hidden]{display:none}")
rep("@media (max-width:900px){#app{grid-template-columns:1fr;grid-template-rows:68vh auto;height:auto}#side{border-left:0;border-top:1px solid var(--line)}}",
    "@media (max-width:900px){#app{grid-template-columns:minmax(0,1fr);grid-template-rows:54% 46%}#side{min-width:0}td:nth-child(3){white-space:normal}td:first-child,th:first-child{white-space:nowrap}.tabs button{font-size:13px}#side{border-left:0;border-top:1px solid var(--line)}"
    "#view{min-height:0}#cap{display:none}#shead .sub{display:none}#shead{padding:8px 12px 0}h1{font-size:15px}.tabs{padding:6px 10px}.pane{padding:10px 12px 24px}"
    "#bar{left:6px;right:6px;top:6px;gap:5px}.box{padding:3px 6px;gap:4px}button{padding:3px 8px}}")
rep("@media print{#app{display:block;height:auto}#view{display:none}#side{border:0}}",
    "@media print{html,body{overflow:visible;height:auto}#app{display:block;height:auto}#view{display:none}#side{border:0}.pane[hidden]{display:block}.tabs{display:none}}")
rep('<div class="box"><button id="play" class="big">▶ 처음부터 재생</button></div>',
    '<div class="box"><button id="play" class="big">▶ 처음부터 재생</button></div>\n'
    '      <div class="box"><button id="mAnim" class="on" title="부품이 들어가는 과정을 움직여 보여 줌">과정 보기</button><button id="mInst" title="과정 없이 단계 끝 모습으로 바로">바로</button></div>')
rep("""  <div id="side">
    <h1 id="title"></h1>
    <p class="sub" id="subtitle"></p>""", """  <div id="side">
   <div id="shead">
    <h1 id="title"></h1>
    <p class="sub" id="subtitle"></p>
   </div>
   <div class="tabs"><button data-p="p1" class="on">조립 순서</button><button data-p="p2">준비물</button><button data-p="p3">확인 · 주의</button></div>
   <div class="pane" id="p1">""")
rep("""    <h2>조립 순서</h2>
    <ol id="steps"></ol>
    <h2>준비물 (팩 1개)</h2>
    <table id="tools"></table>
    <h2>다 조립한 뒤 확인</h2>""", """    <ol id="steps"></ol>
   </div>
   <div class="pane" id="p2" hidden>
    <h2 style="margin-top:4px">준비물 (팩 1개)</h2>
    <table id="tools"></table>
   </div>
   <div class="pane" id="p3" hidden>
    <h2 style="margin-top:4px">다 조립한 뒤 확인</h2>""")
rep("""    <div class="note" id="unv"></div>
  </div>
</div>""", """    <div class="note" id="unv"></div>
   </div>
  </div>
</div>""")
rep("'▶ 처음부터 재생'을 누르면 9단계를 차례로 보여 줍니다. 단계를 누르면 그 단계만 움직입니다. ← → 키로 한 단계씩, 스페이스로 다시 봅니다. 화면은 끌어서 돌리고, 휠로 확대합니다.",
    "'▶ 처음부터 재생'을 누르면 9단계를 차례로 보여 줍니다. 단계를 누르면 그 단계만 움직입니다. '바로'를 켜면 움직임 없이 단계 끝 모습으로 넘어갑니다. ← → 키로 한 단계씩, 스페이스로 다시 봅니다. 화면은 끌어서 돌리고, 휠이나 두 손가락으로 확대합니다.")
rep('<p class="sub">\'▶', '<p class="sub" id="howto">\'▶')
# 상태
rep("anim: null, auto: null, autoT: 0 };", "anim: null, auto: null, autoT: 0, instant: false, force: false, real0: 0 };")
# 단계 시작 시각: 바로면 끝난 모습
rep("st.now = now; if (st.t0 === null) st.t0 = now;",
    "st.now = now; if (st.t0 === null) { st.t0 = (st.instant && !st.force) ? now - 1e6 : now; st.real0 = now; }")
rep("if (st.auto && st.step && T() > cur().ms) {",
    "if (st.auto && st.step && ((st.instant && !st.force) ? now - st.real0 > 2600 : T() > cur().ms)) {")
rep('$("#prog").style.width = st.step ? (Math.min(1, T() / cur().ms) * 100).toFixed(1) + "%" : "0";',
    '$("#prog").style.width = st.step ? (Math.min(1, ((st.instant && !st.force) ? (now - st.real0) / 2600 : T() / cur().ms)) * 100).toFixed(1) + "%" : "0";')
rep("function setStep(k, keepAuto) { if (!keepAuto) stopAuto(true); const was = st.step; st.step = Math.max(0, Math.min(NSTEP, k)); st.t0 = null;",
    "function setStep(k, keepAuto) { if (!keepAuto) stopAuto(true); const was = st.step; st.step = Math.max(0, Math.min(NSTEP, k)); st.t0 = null; st.force = false;")
rep("function restart() { if (!st.step) { setStep(1); return; } st.t0 = null;",
    "function restart() { if (!st.step) { setStep(1); return; } st.t0 = null; st.force = true;")
# 탭 · 바로 토글 · 단계 고르면 순서 탭
rep("const li = document.querySelectorAll(\"#steps>li\")[st.step - 1]; if (li) li.scrollIntoView({ block: \"nearest\", behavior: \"smooth\" }); }",
    "const li = document.querySelectorAll(\"#steps>li\")[st.step - 1]; if (li && !$(\"#p1\").hidden) li.scrollIntoView({ block: \"nearest\", behavior: \"smooth\" }); }")
rep('  $("#done").addEventListener("click", () => setStep(0));',
    '''  $("#done").addEventListener("click", () => setStep(0));
  const mode = v => { st.instant = v; $("#mAnim").classList.toggle("on", !v); $("#mInst").classList.toggle("on", v); if (st.step) { st.t0 = null; st.force = false; } };
  $("#mAnim").addEventListener("click", () => mode(false)); $("#mInst").addEventListener("click", () => mode(true));
  document.querySelectorAll(".tabs button").forEach(b => b.addEventListener("click", () => {
    document.querySelectorAll(".tabs button").forEach(x => x.classList.toggle("on", x === b));
    document.querySelectorAll(".pane").forEach(p => { p.hidden = p.id !== b.dataset.p; }); }));''')
# 두 손가락 확대
rep("""  let drag = null;
  canvas.addEventListener("contextmenu", e => e.preventDefault());
  canvas.addEventListener("pointerdown", e => { canvas.setPointerCapture(e.pointerId); st.anim = null; drag = { id: e.pointerId, x: e.clientX, y: e.clientY, pan: e.button !== 0 || e.shiftKey }; });
  canvas.addEventListener("pointermove", e => { if (!drag || drag.id !== e.pointerId) return;""",
    """  let drag = null; const pts = new Map(); let pinch = null;
  const pd = () => { const a = [...pts.values()]; return Math.hypot(a[0].x - a[1].x, a[0].y - a[1].y); };
  canvas.addEventListener("contextmenu", e => e.preventDefault());
  canvas.addEventListener("pointerdown", e => { canvas.setPointerCapture(e.pointerId); st.anim = null; pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pts.size === 2) { drag = null; pinch = { d: pd(), dist: st.cam.dist }; return; }
    drag = { id: e.pointerId, x: e.clientX, y: e.clientY, pan: e.button !== 0 || e.shiftKey }; });
  canvas.addEventListener("pointermove", e => { if (pts.has(e.pointerId)) pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pinch && pts.size === 2) { st.cam.dist = Math.max(15, Math.min(2500, pinch.dist * pinch.d / Math.max(10, pd()))); return; }
    if (!drag || drag.id !== e.pointerId) return;""")
rep("""  canvas.addEventListener("pointerup", () => { drag = null; });
  canvas.addEventListener("pointercancel", () => { drag = null; });""",
    """  const up = e => { pts.delete(e.pointerId); if (pts.size < 2) pinch = null; drag = null; };
  canvas.addEventListener("pointerup", up); canvas.addEventListener("pointercancel", up);""")
rep("button.on{background:var(--accent);color:var(--accent-ink);border-color:var(--accent)}",
    "button.on{background:var(--accent);color:var(--accent-ink);border-color:var(--accent)}\n.tabs button.on{background:var(--accent);color:var(--accent-ink)}")
# 주소 #step=N → 그 단계 끝 모습 (바로) — 링크로 특정 단계 보여 주기 · 화면 점검용
rep('try { initGL(); await loadMeshes(); $("#msg").style.display = "none"; camTo(stepCam(DONE_CAM), 1); requestAnimationFrame(frame); }',
    'try { initGL(); await loadMeshes(); $("#msg").style.display = "none"; camTo(stepCam(DONE_CAM), 1); requestAnimationFrame(frame);\n'
    '    const q = /step=(\d+)/.exec(location.hash); if (q) { $("#mInst").click(); setStep(+q[1]); } }')
(HERE / "viewer_manual6_template.html").write_text(s, encoding="utf-8")
print("ok", len(s))
