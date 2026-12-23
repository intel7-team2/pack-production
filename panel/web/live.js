// ===== 웹 패널 실물 연결 (12-21, V4.5 에서 다시 짬 12-23) =====
// 시안 12 화면(흉내 라인)을 멈추고, 패널 서버(/api/state)가 PLC · 로봇에서 읽은 값만 화면 모델 L 과 LV(parts45.js)에 넣는다.
// 누른 것은 서버로만 간다 (서버가 허용 목록 · 연결 · 조건을 다시 확인한다). 결과는 늘 같은 자리 — 아래 버튼 바로 위에 한 줄로 크게 보인다.
// 지어낸 값은 넣지 않는다. 판정 · 알람 기록은 서버가 적어 둔 것이라 화면을 새로 고쳐도 남고 네 화면이 같다.
let RwBox = () => null, RackTile = null, openRack = () => {};                      // 측정 · 분류 화면이 부른다 (live_win.js 에서 채움)
(() => {
  RUN = false; AUTO = null;
  L.pals = []; for (const k of ORDER) L.st[k] = { job: null };
  Object.assign(L, { qrh: [], v1h: [], v2h: [], volts: [], hist: [], ev: [], lastV: null, v1last: null, v2last: null, pass: {}, cnt: { ok: 0, fng: 0, rng: 0 }, stop: {}, r1err: 0, stc: { r1: 0, r2: 0, ms: 0 }, lastStart: {} });
  // ---- 시각: 전부 서버 PC의 벽시계 (패널 윈도우의 시계 · 시간대가 틀려도 네 화면이 같은 시각). 기다리는 시간은 mono() 로 (벽시계가 뛰어도 흔들리지 않게)
  const mono = () => performance.now(), zone = () => new Date().getTimezoneOffset() * 60000;
  let srv0 = 0, srv1 = 0;
  const syncT = d => { if (d.now == null) return; srv0 = d.now; srv1 = mono(); if (d.tz != null) SRV.tz = d.tz; const o = (d.now + SRV.tz) * 1000 + zone() - Date.now(); if (Math.abs(o - SRV.off) > 700) SRV.off = o; };
  const nowS = () => srv0 + (mono() - srv1) / 1000, srvAt = t => new Date((t + SRV.tz) * 1000 + zone()), two2 = n => (n < 10 ? "0" : "") + n;
  const hm = t => { const d = srvAt(t); return `${two2(d.getHours())}:${two2(d.getMinutes())}`; }, hms = t => `${hm(t)}:${two2(srvAt(t).getSeconds())}`;
  const dur = s => s < 60 ? `${Math.max(1, Math.round(s))}초` : s < 3600 ? `${Math.floor(s / 60)}분 ${Math.round(s % 60)}초` : `${Math.floor(s / 3600)}시간 ${Math.floor(s % 3600 / 60)}분`;
  const nowT = () => { const d = SRV.now(); return ((d.getHours() * 3600 + d.getMinutes() * 60 + d.getSeconds() - (14 * 3600 + 22 * 60)) + 86400) % 86400; };      // 화면 시계는 14:22 + L.T 로 그린다
  L.T = nowT();

  const KOF = { r1: "r1", v1: "v1", r2: "r2", vt: "ms", main: "r3" };
  let S = null, CFG = { cmds: {} }, lastOk = 0, sig = "";
  const V = q => S && S.v[q] != null ? S.v[q] : null, B = q => !!V(q);
  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const setA = (e, k, v) => { if (e.dataset[k] !== v) e.dataset[k] = v; }, setT = (e, t) => { if (e.textContent !== t) e.textContent = t; };
  const sleep = ms => new Promise(r => setTimeout(r, ms)), lostNow = () => !lastOk || mono() - lastOk > 3000, ro = () => !!(S && S.me && !S.me.ok);
  const api = path => fetch(path, { method: "POST", headers: { "X-Panel": "1" } }).then(r => r.json()).catch(() => ({ ok: false, msg: "서버가 대답하지 않음" })).then(r => { sig = ""; return r; });
  function tell(d) { try { fetch("/api/client", { method: "POST", keepalive: true, headers: { "X-Panel": "1", "Content-Type": "application/json" }, body: JSON.stringify(d) }).catch(() => {}); } catch (e) {} }

  // ---- 누른 결과: 늘 같은 자리에 한 줄 (ok 됐음 · bad 안 됐음 · info 알림 · wait 하는 중) ----
  const tb = document.createElement("div"); tb.id = "toast"; tb.hidden = true; document.body.appendChild(tb); let tbT = null;
  const toast = (txt, kind = "info", ms) => { clearTimeout(tbT); tb.className = kind; tb.innerHTML = `${kind === "wait" ? '<i class="spin"></i>' : I({ ok: "check", bad: "warn" }[kind] || "hold")}<b>${esc(txt)}</b>`; tb.hidden = false; tbT = setTimeout(() => { tb.hidden = true; }, ms || { ok: 2600, bad: 9000, info: 3200, wait: 40000 }[kind]); };
  tb.addEventListener("pointerdown", () => { tb.hidden = true; });
  const shake = b => { if (!b) return; b.classList.remove("shk"); void b.offsetWidth; b.classList.add("shk"); };
  // 로봇이 읽는 버튼은 보낸 것과 받은 것이 다르다 → 로봇이 정말 받았는지까지 보고 말한다 (전에는 안 받아도 초록 '보냄' 이었음. 12/22 현장에서 세 번)
  async function sendCmd(ids, lab) {
    toast(`${lab} · 보내는 중`, "wait"); const t0 = nowS(), rs = await Promise.all(ids.map(id => api("/api/cmd/" + id))), bad = rs.find(r => !r.ok && r.msg !== "보내는 중");
    if (bad || !ids.length) { toast(`${lab} · ${bad ? bad.msg : "보낼 곳이 없음"}`, "bad"); return false; }
    for (let i = 0; i < 45; i++) { await sleep(150); const cs = ids.map(id => S && S.cmds[id]);
      if (cs.every(c => c && !c.busy && c.last && c.last.t > t0 - 1)) { const f = cs.find(c => c.last.res !== "done"); toast(f ? `${lab} · ${f.last.msg}` : `${lab} · ${cs[0].last.msg === "받음" ? "로봇이 받았음" : "됐음"}`, f ? "bad" : "ok"); return !f; } }
    toast(`${lab} · 대답이 없음`, "bad"); return false;
  }
  async function sendZone(k, a, lab) { toast(`${lab} · 하는 중`, "wait"); const r = await api(`/api/zone/${k}/${a}`); toast(r.ok && r.msg === "보냄" ? `${lab} · 됐음` : r.ok ? r.msg : `${lab} · ${r.msg}`, r.ok ? "ok" : "bad"); return r; }

  // ---- 버튼 ----
  const ZK = { z_r1: "r1", z_r2: "r2", z_r3: "r3" }, ZS = key => ((S && S.zones && S.zones[ZK[key]]) || { st: "off" }).st, ZB = key => ((S && S.zones && S.zones[ZK[key]]) || {}).busy;
  const CK = { trayP: ["trayP"], trayM: ["trayM"], okEmpty: ["okE"], fngEmpty: ["fngE"], palPut: ["palPut"], pt4: ["pt4"], pt6: ["pt6"], reset: ["r1Reset", "v1Reset", "r2Reset", "vtReset", "r3Reset"] };
  const LAB = { trayP: "+ 트레이 채웠음", trayM: "− 트레이 채웠음", okEmpty: "OK 상자 비웠음", fngEmpty: "F-NG 상자 비웠음", palPut: "빈 팔레트 놓았음", pt4: "4P 로 바꾸기", pt6: "6P 로 바꾸기", reset: "알람 리셋" };
  for (const k in CK) CMD[k] = { label: LAB[k], a: "", f: () => sendCmd(CK[k].filter(id => S && S.cmds[id] && (k !== "reset" || S.cmds[id].ok)), LAB[k]) };
  const zones = () => ["r1", "r2", "r3"].map(k => ((S && S.zones && S.zones[k]) || { st: "off" }).st);
  const zAct = key => { const st = ZS(key); return st === "run" ? ["stop", "정지"] : st === "end" ? ["now", "바로 정지"] : ["go", "이어서"]; };
  for (const key in ZK) CMD[key] = { label: ZK[key].toUpperCase(), a: "", f: () => { const [a, t] = zAct(key); return sendZone(ZK[key], a, `${ZK[key].toUpperCase()} ${t}`); } };
  // 전체 시작: 라인이 정지해 있으면 막지 않고 다시 돌리는 창을 연다 (12/22 현장: '긴급 정지 중 · 먼저 풀기' 로 여덟 번 막혀 4분을 헤맴)
  CMD.start = { label: "전체 시작", a: "", f: async () => { if (LV.stopped && !LV.rest) { openStop(); return; } toast("전체 시작 · 켜는 중", "wait"); const r = await api("/api/all/start"); if (r.open) { tb.hidden = true; openStop(); } else toast(r.ok ? "라인을 켰음" : `전체 시작 · ${r.msg}`, r.ok ? "ok" : "bad"); } };
  CMD.stop = { label: "전체 정지", a: "", f: async () => { toast("전체 정지 · 보내는 중", "wait"); const r = await api("/api/all/stop"); toast(r.ok ? "하던 것까지 하고 로봇 · 벨트가 멈춥니다" : `전체 정지 · ${r.msg}`, r.ok ? "ok" : "bad"); } };
  CMD.manual = { label: "수동 조작", a: "", f: () => openMan() };
  CMD.toinit = { label: "처음 상태로", a: "", f: () => openInit() };
  // 지금 못 누르면 까닭, 누를 수 있으면 ""
  const whyNot = key => {
    if (lostNow()) return "서버와 끊겨 있음"; if (key === "manual") return "";
    if (ro()) return "보기 전용 화면입니다"; if (key === "toinit") return "";
    if (key === "start") { if (LV.stopped) return ""; if (S.all) return S.all === "start" ? "켜는 중" : "멈추는 중"; return L.run.r1 && L.run.v1 && L.run.r2 && L.run.ms && L.run.r3 && zones().every(z => z === "run") ? "이미 도는 중" : ""; }
    if (key === "stop") return LV.stopped ? "이미 정지해 있음" : zones().some(z => z === "run" || z === "man") && L.run.any ? "" : zones().some(z => z === "end") ? "하던 것까지 하고 멈추는 중" : L.run.belt ? "" : "이미 서 있음";
    if (ZK[key]) return LV.rest ? "라인을 세워 두었음 · '전체 시작' 으로 켜기" : LV.stopped ? "라인이 정지해 있음 · '정지 중' 누르기" : ZS(key) === "off" ? "PLC 가 끊겼음" : ZS(key) === "fault" ? "'수동' 칸의 '충돌 풀기' 먼저" : ZB(key) && ZS(key) !== "run" ? "하는 중" : "";
    const cs = (CK[key] || []).map(id => S.cmds[id]).filter(Boolean); if (!cs.length) return "없는 버튼";
    if (key === "reset") return cs.some(c => c.ok) ? "" : cs[0].why; const c = cs.find(c => !c.ok); return c ? c.why : "";
  };
  cmdOk = key => !whyNot(key);
  // 1초 눌러야 하는 것: 로봇 · 라인을 움직이는 것, 로봇이 세는 수를 바꾸는 것. 세우는 것은 바로
  const HOLD = key => ZK[key] ? (["run", "end"].includes(ZS(key)) ? 0 : 1000) : key === "start" ? (LV.stopped && !LV.rest ? 0 : 1000) : ["trayP", "trayM", "okEmpty", "fngEmpty", "palPut"].includes(key) ? 1000 : 0;
  // 한 번 더 묻는 것: 상자에 팩이 남았는데 '비웠음' 이라고 하면 R3 가 그 위에 또 놓는다. 트레이도 남은 셀 수가 16 으로 바뀐다
  const ASK2 = { okEmpty: () => L.box.ok > 0 && L.box.ok < 4 ? `OK 상자에 ${L.box.ok}팩 있음 · 정말 비웠으면 한 번 더 1초` : "", fngEmpty: () => L.box.fng > 0 && L.box.fng < 4 ? `F-NG 상자에 ${L.box.fng}팩 있음 · 정말 비웠으면 한 번 더 1초` : "",
    trayP: () => L.tray.p > 0 ? `+ 트레이에 ${L.tray.p}개 남아 있음 · 16개로 채웠으면 한 번 더 1초` : "", trayM: () => L.tray.m > 0 ? `− 트레이에 ${L.tray.m}개 남아 있음 · 16개로 채웠으면 한 번 더 1초` : "" };
  const asked = {}, zAt = {};
  const act = key => {
    const q = ASK2[key] && ASK2[key](); if (q && !(mono() - (asked[key] || -9e9) < 7000)) { asked[key] = mono(); toast(q, "ask", 7000); return; } delete asked[key];
    if (ZK[key] && ZS(key) === "end" && mono() - (zAt[key] || -9e9) < 900) { toast("하던 것까지 하고 멈춥니다 · 바로 세우려면 한 번 더", "info"); return; }      // 두 번 톡톡 눌러도 '바로 정지' 까지 가지 않게
    CMD[key].f();
  };
  const KEYS = new Set([...Object.keys(CK), ...Object.keys(ZK), "start", "stop", "manual", "toinit"]);
  const keyOf = el => { const b = el.closest && el.closest(".ubtns [data-key], .ptb"); if (!b) return null; const key = b.dataset.key || "pt" + b.dataset.n; return KEYS.has(key) ? { b, key } : null; };
  let dn = null;
  const letGo = () => { if (dn) { clearTimeout(dn.tm); dn.b.classList.remove("holding"); } };
  document.addEventListener("pointerdown", e => { const k = keyOf(e.target); if (!k) return; letGo(); dn = { ...k, t: mono(), h: HOLD(k.key), x: e.clientX, y: e.clientY, fired: false };
    if (!dn.h || whyNot(k.key)) return; const d = dn; d.b.style.setProperty("--hold", d.h + "ms"); d.b.classList.add("holding"); d.tm = setTimeout(() => { d.fired = true; d.b.classList.remove("holding"); const w = whyNot(d.key); if (w) toast(w, "info"); else act(d.key); }, d.h); }, true);
  document.addEventListener("pointermove", e => { if (dn && dn.h && !dn.fired && Math.hypot(e.clientX - dn.x, e.clientY - dn.y) > 60) { letGo(); dn.fired = true; } }, true);      // 손가락이 밖으로 미끄러짐 = 그만둠
  document.addEventListener("pointerup", letGo, true); document.addEventListener("pointercancel", () => { letGo(); dn = null; }, true);
  document.addEventListener("click", e => { const k = keyOf(e.target); if (!k) return; e.stopImmediatePropagation(); e.preventDefault(); const d = dn; dn = null; if (d && d.fired) return;
    const why = whyNot(k.key); if (why) { shake(k.b); toast(why, "info"); tell({ ui: "blocked", key: k.key, why: String(why).slice(0, 80) }); return; }
    if (HOLD(k.key)) { shake(k.b); toast("1초 동안 누르고 계세요", "info"); tell({ ui: "short", key: k.key, why: `${d ? Math.round(mono() - d.t) : 0}ms / 1000ms` }); return; }
    act(k.key); }, true);
  document.addEventListener("contextmenu", e => e.preventDefault());                        // 길게 눌러도 메뉴가 뜨지 않게
  // 창 안의 버튼: data-hold 가 붙어 있으면 1초
  const holdIn = (root, sel, fn) => { let t = null, b = null; const off = () => { const early = !!t; clearTimeout(t); t = null; if (b) b.classList.remove("holding"); b = null; return early; };
    root.addEventListener("pointerdown", p => { const x = p.target.closest(sel); if (!x || x.disabled) return; off(); if (x.dataset.hold !== "1") { fn(x); return; } b = x; x.style.setProperty("--hold", "1000ms"); x.classList.add("holding"); t = setTimeout(() => { t = null; const y = b; off(); fn(y); }, 1000); });
    root.addEventListener("pointerup", () => { if (off()) toast("1초 동안 누르고 계세요", "info"); }); for (const n of ["pointercancel", "pointerleave"]) root.addEventListener(n, off);
    return () => !!t; };
  const mkWin = id => { const d = document.createElement("div"); d.id = id; d.className = "w45"; d.hidden = true; document.body.appendChild(d); return d; };
  const winHd = (t, sub, x = "닫기") => `<div class="eh"><b>${t}</b><small>${sub || ""}</small><button class="emin" data-x="1">${x}</button></div>`;
  const big = (a, cls, t, small, ok) => `<button class="${cls}" data-do="${a}" data-hold="1"${ok ? "" : " disabled"}><b>${t}</b><small>${small}</small></button>`;
  const warn = A => A.length ? `<div class="ewarn">${A.map(t => `<p>${esc(t)}</p>`).join("")}</div>` : "";

  // ---- [수동] 칸 (공정 화면 · 전체 화면의 '수동 조작' 창이 같은 것을 쓴다). 위: 지금 상태 · 가운데: 문제 풀기 (지금 눌러야 할 것만 노랑) · 아래: 손으로 움직이기 (그 로봇을 세워야 눌림) ----
  // 손으로 움직이기는 래더가 허가한다: 그 PLC 가 서 있거나 로봇이 ERROR 면. R1 · R2 · R3 는 스위치로 그 로봇만 세워서 켠다. 전압 탐침은 라인이 정지해 있을 때만
  const PEN = n => S && S.pen && S.pen[n] && !S.pen[n].old ? S.pen[n] : null;
  const FIX = k => [["z:" + k + ".free", "충돌 풀기", "warn"], ["z:" + k + ".go", "이어서", "resume"], ...(k === "r2" ? [["z:r2.ng", "이 팩 넘기기", "arrow", 1]] : k === "r1" ? [["z:r1.new", "새로 시작", "reset", 1]] : [])];
  const TP = { r1: { perm: "r1.perm", z: "r1", mv: [["m_r1Open", "그리퍼 열기", "grip", 1], ["m_r1Close", "그리퍼 닫기", "grip"], ["m_r1Home", "홈으로", "home"]] },
    r2: { perm: "r2.perm", z: "r2", mv: [["t:r2.open", "그리퍼 열기", "grip", 1], ["t:r2.close", "그리퍼 닫기", "grip"], ["t:r2.home", "홈으로", "home"]] },
    r3: { perm: "main.perm", z: "r3", mv: [["m_r3Open", "그리퍼 열기", "grip", 1], ["m_r3Close", "그리퍼 닫기", "grip"]] },
    ms: { run: "vt.running", mv: [["t:vt.cyDn", "탐침 내리기", "down"], ["t:vt.cyUp", "탐침 올리기", "up"]] } };
  const WHAT = { r1: "하우징", r2: "팩", r3: "팩" }, FZ = k => (S && S.zones && S.zones[k] ? S.zones[k].st : "off");
  const iga = N => N + (N === "R1" ? " 이" : " 가");                              // 알원이 · 알투가 · 알쓰리가
  const FZT = k => LV.stopped ? ["wn", LV.rest ? "라인을 세워 두었음" : "라인이 정지해 있음"] : ({ run: ["ok", "정상 운전 중"], end: ["wn", `하던 ${WHAT[k]}까지 하고 멈추는 중`], stop: ["wn", "세워 둠 · '이어서' 를 누르면 다시 돎"], fault: ["al", "부딪혀서 멈췄음 · 걸린 것 치우고 '충돌 풀기'"],
    halt: ["al", k === "r1" ? "바로 세웠음 · 이어서 할지, 새로 시작할지" : k === "r2" ? "바로 세웠음 · 이어서 할지, 이 팩을 넘길지" : "바로 세웠음 · 주변을 보고 '이어서'"], error: ["al", k === "r2" ? "멈췄음 · 이어서 할지, 이 팩을 넘길지" : k === "r1" ? "멈췄음 · 이어서 할지, 새로 시작할지" : "멈췄음 · 까닭을 치우고 '이어서'"], man: ["wn", "자동 운전이 꺼져 있음 · '이어서'"], off: ["", "PLC 가 끊겼음"] })[FZ(k)] || ["", ""];
  const FIXON = { free: ["fault"], go: ["error", "halt", "man", "stop"], new: ["error", "halt"], ng: ["error", "halt"] };
  const fixSt = id => { const [k, a] = id.slice(2).split("."), on = !LV.stopped && FIXON[a].includes(FZ(k)); return { ok: on, why: LV.stopped ? "라인이 정지해 있음" : FZ(k) === "fault" ? "'충돌 풀기' 먼저" : FZ(k) === "run" ? "정상 운전 중이라 누를 필요 없음" : "지금은 누를 필요 없음", on: on && (a === "free" || a === "go") }; };
  const btnSt = id => { if (!S) return null; if (id.slice(0, 2) === "z:") return fixSt(id); if (id.slice(0, 2) !== "t:") return S.cmds[id]; const T = S.test, t = id.slice(2), w = T && T.why[t]; return T ? { ok: !w, why: w, busy: T.last[t] && T.last[t].st === "run", on: T.on[t] } : null; };
  async function sendTest(id, lab) { toast(`${lab} · 하는 중`, "wait"); const t = id.slice(2), r = await api("/api/test/" + t); if (!r.ok) return toast(`${lab} · ${r.msg}`, "bad"); for (let i = 0; i < 240; i++) { await sleep(150); const x = S && S.test && S.test.last[t]; if (!x || x.st !== "run") return toast(x && x.st === "failed" ? `${lab} · ${x.msg}` : `${lab} · 됐음`, x && x.st === "failed" ? "bad" : "ok"); } }
  TestPad = k => {
    const D = TP[k], z = D.z, e = h("div", "tpad"), arm = {}, b45 = (bs, c) => `<div class="tpr ${c}">${bs.map(b => `<button class="tpb" data-k="${b[0]}" data-w="${b[3] || ""}" data-hold="${b[0] === "t:vt.cyUp" ? "" : 1}">${I(b[2])}<span>${b[1]}</span></button>`).join("")}</div>`;
    e.innerHTML = `<div class="tpf"></div>${z ? b45(FIX(z), "fx") : ""}<div class="tpm">${z ? `<button class="tsw" data-k="man"><i></i><span></span></button>` : ""}<span class="tst"></span></div>${b45(D.mv, "mv")}`;
    const perm = () => D.perm ? B(D.perm) : V(D.run) === 0, N = z && z.toUpperCase();
    const hint = () => ro() ? "보기 전용 화면" : LV.rest ? "'전체 시작' 뒤에 됨" : LV.stopped ? "'정지만 풀기' 뒤에 됨" : z ? (FZ(z) === "end" ? "하던 것이 끝나면 켜짐" : perm() ? "아래 버튼을 1초 누르기" : `켜면 ${iga(N)} 하던 것까지 하고 멈춤`) : perm() ? "내리기는 1초 누르기" : "움직이려면 긴급 정지 → '돌리지 않고 정지만 풀기'";
    const ASK = { new: `${WHAT[z]}을 뺐으면 한 번 더 1초`, ng: "뚜껑이 없으면 비전 2 가 NG 로 거름 · 한 번 더 1초" };
    const go = b => { const id = b.dataset.k, lab = b.querySelector("span").textContent, za = id.slice(0, 2) === "z:" ? id.slice(2).split(".") : null, c = btnSt(id);
      if (lostNow() || ro() || !c || !c.ok) { shake(b); toast(lostNow() ? "서버와 끊겨 있음" : ro() ? "보기 전용 화면입니다" : c ? c.why : "없는 버튼", "info"); return; } if (c.busy) { toast("하는 중", "info"); return; }
      if (b.dataset.w && !arm[id]) { arm[id] = 1; setTimeout(() => { delete arm[id]; e.update(); }, 6000); e.update(); toast(za ? ASK[za[1]] : "물고 있던 것이 떨어짐 · 받치고 한 번 더 1초", "ask", 6000); return; }
      delete arm[id]; if (za) sendZone(za[0], za[1], `${N} ${lab}`); else if (id.slice(0, 2) === "t:") sendTest(id, N ? `${N} ${lab}` : lab); else sendCmd([id], `${N} ${lab}`); e.update(); };
    const sw2 = e.querySelector(".tsw");
    if (sw2) sw2.addEventListener("pointerdown", p => { p.stopPropagation(); if (lostNow() || ro() || LV.stopped) { shake(sw2); toast(hint(), "info"); return; } const st = FZ(z); if (st === "run" || st === "man") sendZone(z, "stop", `${N} 정지`); else if (st === "end") sendZone(z, "cancel", `${N} 계속`); else toast(`다시 돌리려면 '이어서' 를 1초`, "info"); });
    // 못 누르는 버튼은 누르는 순간 까닭을, 누를 수 있는 것은 1초 뒤에
    let t = null, cur = null; const off = () => { const early = !!t; clearTimeout(t); t = null; if (cur) cur.classList.remove("holding"); cur = null; return early; };
    e.addEventListener("pointerdown", p => { const b = p.target.closest(".tpb"); if (!b) return; p.stopPropagation(); off(); const c = btnSt(b.dataset.k); if (b.dataset.hold !== "1" || lostNow() || ro() || !c || !c.ok || c.busy) { go(b); return; } cur = b; b.style.setProperty("--hold", "1000ms"); b.classList.add("holding"); t = setTimeout(() => { t = null; const y = cur; off(); go(y); }, 1000); });
    e.addEventListener("pointerup", () => { if (off()) toast("1초 동안 누르고 계세요", "info"); }); for (const n of ["pointercancel", "pointerleave"]) e.addEventListener(n, off);
    e.update = () => { const on = perm() && !LV.stopped, st = z ? FZ(z) : ""; e.dataset.man = on ? "1" : "";
      const [c, tx] = z ? FZT(z) : LV.stopped ? ["wn", "라인이 정지해 있음"] : V(D.run) == null ? ["", "PLC 가 끊겼음"] : on ? ["ok", "움직여도 됨 · 라인이 서 있음"] : ["", "라인이 도는 중에는 못 움직임"], f = e.querySelector(".tpf"); setA(f, "s", c); setT(f, tx);
      if (sw2) { sw2.classList.toggle("on", on); sw2.classList.toggle("wait", st === "end"); setT(sw2.querySelector("span"), st === "end" ? "수동 켜는 중" : on ? "수동 켜짐" : "수동 꺼짐"); }
      setT(e.querySelector(".tst"), hint());
      e.querySelectorAll(".tpb").forEach(b => { const c = btnSt(b.dataset.k); b.classList.toggle("lock", lostNow() || ro() || !c || !c.ok); b.classList.toggle("lit", !!(c && c.on)); b.classList.toggle("arm", !!arm[b.dataset.k]); }); };
    return e;
  };
  // 로봇이 서면 그 칸이 저절로 [수동] 으로 (한 번만. 사람이 [운전] 으로 돌리면 그대로 둔다)
  const fzWas = {}; const autoMan = () => { for (const k of ["r1", "r2", "r3"]) { const bad = !LV.stopped && ["fault", "halt", "error", "man"].includes(FZ(k)); if (bad && !fzWas[k]) TMODE[k] = true; if (!bad && fzWas[k]) TMODE[k] = false; fzWas[k] = bad; } };
  // 전체 화면의 [수동 조작] 창: 로봇 셋의 같은 칸을 나란히
  const man = mkWin("man"); man.innerHTML = `<div class="ebox wide">${winHd("수동 조작", "로봇마다 따로 세우고 움직입니다")}<div class="m3">${[["r1", "R1 셀 넣기"], ["r2", "R2 뚜껑"], ["r3", "R3 분류"]].map(([k, t]) => `<section data-r="${k}"><h4>${t}</h4></section>`).join("")}</div></div>`;
  const mpads = ["r1", "r2", "r3"].map(k => { const p = TestPad(k); man.querySelector(`[data-r=${k}]`).appendChild(p); return p; });
  const drawMan = () => { if (!man.hidden) mpads.forEach(p => p.update()); }, openMan = () => { man.hidden = false; drawMan(); tell({ ui: "open", key: "manual" }); };
  man.addEventListener("click", e => { if (e.target.closest("[data-x]") || e.target === man) man.hidden = true; });

//@include live_win.js
  // ---- 알림 창 (종 · 알람 줄을 누르면). 기록은 서버가 적은 것: 화면을 새로 고쳐도 남고 네 화면이 같다 ----
  const PGN = { "01": "전체", "02": "셀 투입", "03": "뚜껑 결합", "04": "측정 · 분류" }, bell = mkWin("bellw"); let bellLast = "";
  function drawBell() { if (bell.hidden) return; const A = alarms().filter(a => a.lvl !== "info"), R = ((S && S.log) || []).filter(r => r.e).slice(-9).reverse();
    const h2 = `<div class="ebox wide">${winHd("알림", A.length ? `지금 ${A.length}건` : "")}<div class="b2"><section><h4>지금</h4>${A.length ? A.slice(0, 6).map(a => `<div class="bal" data-s="${a.lvl}"><div><b>${esc(a.txt)}</b>${a.act ? `<small>${esc(a.act)}</small>` : ""}</div>${PGN[a.page] && a.page !== PN ? `<button class="bgo" data-p="${a.page}">${PGN[a.page]}<br>화면</button>` : ""}</div>`).join("") + (A.length > 6 ? `<p>그 밖에 ${A.length - 6}건 · 위의 것부터 푸세요</p>` : "") : `<p class="ok">${I("check")}모두 정상</p>`}</section>` +
      `<section><h4>지나간 알람</h4>${R.length ? R.map(r => `<div class="blg" data-s="${r.lv}"><i>${hm(r.t)}</i><span>${esc(r.text)}</span><em>${dur(r.e - r.t)}</em></div>`).join("") : "<p>아직 없음</p>"}</section></div></div>`;
    if (h2 !== bellLast) { bellLast = h2; bell.innerHTML = h2; } }
  const openBell = () => { bell.hidden = false; bellLast = ""; drawBell(); tell({ ui: "open", key: "bell" }); };
  document.addEventListener("bell", openBell); document.addEventListener("click", e => { if (e.target.closest && e.target.closest(".nbell")) openBell(); });
  bell.addEventListener("click", e => { const g = e.target.closest(".bgo"); if (g) { bell.hidden = true; GO(g.dataset.p); } else if (e.target.closest("[data-x]") || e.target === bell) bell.hidden = true; });

  // ---- 다른 패널 허용 (서버 PC 화면에만) · 보기 전용 표시 ----
  const scr = document.createElement("div"); scr.id = "scr"; document.body.appendChild(scr); let scrKey = null;
  scr.addEventListener("click", e => { const b = e.target.closest("button[data-act]"); if (b) { api(`/api/screens/${b.dataset.act}/${b.dataset.ip}`); b.parentElement.remove(); } });
  function screensUi() {
    if (!S || !S.me) return; const P = (S.screens && S.screens.pending) || [], X = (S.screens && S.screens.lost) || [], k = S.me.local ? P.join() + "|" + X.join() : S.me.ok ? "" : "ro"; if (k === scrKey) return; scrKey = k;
    scr.innerHTML = !S.me.local ? (S.me.ok ? "" : `<div class="si">보기 전용 화면 (${esc(S.me.ip)}) · 긴급 정지만 됩니다</div>`) : P.map(ip => `<div class="si">새 패널 ${esc(ip)} 이 화면을 열었음 · 버튼을 쓰게 할까요?<button data-act="allow" data-ip="${esc(ip)}">허용</button><button data-act="deny" data-ip="${esc(ip)}" class="no">보기만</button></div>`).join("") + X.map(ip => `<div class="si lost">패널 ${esc(ip)} 의 화면이 멈췄음 · 그 패널에서 다시 열기</div>`).join("");
  }

  // ---- 종료 (오른쪽 위, 1초). 패널: 이 화면만 닫음 · 서버 PC: 패널 서버를 끔. 라인 · PLC 는 둘 다 그대로 ----
  const qb = document.createElement("button"); qb.id = "quit"; qb.textContent = "종료"; qb.dataset.hold = "1"; const qh = document.createElement("span"); qh.className = "qh"; qh.appendChild(qb);
  const bye = (t, s) => { const d = document.createElement("div"); d.id = "bye"; d.innerHTML = `<div>${t}<small>${s}</small></div>`; document.body.appendChild(d); };
  holdIn(qh, "#quit", async () => { if (!S || !S.me || S.me.local) { await api("/api/quit"); bye("패널 서버를 껐습니다 · 라인은 그대로 돕니다", "다시 켜기: 1_PC서버_시작 · 이 창 닫기: Alt + F4"); } else { tell({ bye: 1 }); window.close(); setTimeout(() => bye("화면을 닫으려면 Alt + F4", "다시 열기: 바탕화면의 화면 bat"), 400); } });
  const placeQuit = () => { const p = document.querySelector(".nhr"); if (p && qh.parentElement !== p) p.appendChild(qh); };

  // ---- 긴급 정지 · 이어서 돌리기 · 처음 상태로 ----
  // 정지: 네 화면 모두 맨 오른쪽 아래. 닿는 순간 보낸다. 못 보냈으면 10초 동안 될 때까지 다시 보낸다. 정말 섰는지는 PLC · 로봇에서 읽은 값으로 보인다
  // 다시 돌리기는 둘: 멈춘 자리에서 그대로(이어서) / 벨트를 비우고 새로(처음 상태로). 사람이 확인 칸을 누른 뒤 1초
  const sb = document.createElement("button"); sb.id = "estop"; sb.innerHTML = "<b>긴급 정지</b><small></small>"; const sw = mkWin("esw");
  let stopSent = 0, stopErr = "", stopHtml = "", msg = "", win = "", min = false, tick = {}, doneAt = 0, tryT = null;      // win: "" 닫힘 · stop · init · go(다시 도는 중)
  const placeStop = () => { const r = document.querySelector(".ubtns"); if (r && sb.parentElement !== r) r.appendChild(sb); };
  const openInit = () => { win = "init"; min = false; tick = {}; msg = ""; stopHtml = ""; drawStop(); }, openStop = () => { win = S && S.estop && S.estop.fresh ? "init" : "stop"; min = false; tick = {}; msg = ""; stopHtml = ""; drawStop(); };
  const ARM = { r1: "R1", r2: "R2", main: "R3", vt: "탐침" }, BELT = { stop: ["ok", "벨트 멈춤"], run: ["bad", "벨트 도는 중"], off: ["off", "PLC 끊김"] };
  const armTxt = r => { if (r.arm === undefined) return ["", ""]; const n = ARM[r.k], u = r.k === "vt"; return { stop: ["ok", u ? "탐침 올림" : `${n} 멈춤`], wait: ["wait", u ? "탐침 올리는 중" : `${n} 멈추는 중`], free: ["bad", `${n} 움직임!`], nolink: ["off", `${n} 모름`], off: ["off", `${n} 끊김`], run: ["", ""] }[r.arm] || ["", ""]; };
  const askHtml = A => A.length ? `<div class="eask">${A.map(t => `<button data-ask="${esc(t)}" class="${tick[t] ? "on" : ""}"><i>${tick[t] ? I("check") : ""}</i>${esc(t)}</button>`).join("")}</div>` : "";
  const stepsHtml = e => e.steps.length ? `<ul class="est">${e.steps.map(x => `<li data-s="${x.st}"><span>${esc(x.name)}</span><b>${esc(x.msg)}</b></li>`).join("")}</ul>` : "";
  const noSend = t => `<div class="ebad"><b>${t}</b><span>현장 비상정지 버튼을 누르세요</span></div>`;
  function stopBody(e, lost) {
    if (stopErr || lost || !e.on) return winHd("긴급 정지", "", "화면 보기") + (stopErr || lost ? noSend(tryT ? "아직 못 보냈습니다 · 다시 보내는 중" : "보내지 못했습니다") + `<div class="etwo"><button class="ego" data-now="stop"><b>다시 보내기</b><small>누르면 바로</small></button></div>` : `<div class="rkst wn">정지를 보내는 중</div>`);
    const run = e.rows.some(r => r.belt === "run"), N = e.need, can = !run && !e.doing && !N.bad.length && N.ask.every(t => tick[t]), ic = c => I(c === "ok" ? "check" : c === "bad" ? "warn" : "clock");
    return winHd(e.rest ? "라인을 세워 두었습니다" : "라인이 정지했습니다", "", "화면 보기") + `<div class="e5">${e.rows.map(r => { const [c, t] = BELT[r.belt], [c2, t2] = armTxt(r); return `<div data-s="${c === "bad" || c2 === "bad" ? "bad" : c === "off" || c2 === "off" ? "off" : c2 === "wait" ? "wait" : "ok"}"><h5>${r.name}</h5><p data-s="${c}">${ic(c)}${t}</p>${t2 ? `<p data-s="${c2}">${ic(c2)}${t2}</p>` : ""}</div>`; }).join("")}</div>` +
      warn([...e.rows.filter(r => r.why).map(r => `${ARM[r.k]} · ${r.why} → ${ARM[r.k]} 본체 비상정지 버튼`), ...(N.bad.length ? N.bad.map(x => x.t + (x.reset ? " → '처음 상태로'" : "")) : e.msg || msg ? [e.msg || msg] : [])]) + (e.doing ? stepsHtml(e) : askHtml(N.ask)) +
      `<div class="etwo">${big("go", "ego", "이어서 돌리기", e.doing === "go" ? "하는 중" : can ? "1초 · 멈춘 자리에서 그대로" : run ? "아직 도는 벨트가 있음" : N.bad.length ? "지금은 안 됨" : "위 칸을 먼저 누르기", can)}<button class="eini" data-open="init"${e.doing ? " disabled" : ""}><b>처음 상태로</b><small>벨트를 비우고 새로 시작</small></button></div>` +
      `<button class="erel" data-do="off" data-hold="1"${e.doing ? " disabled" : ""}>돌리지 않고 정지만 풀기 · 1초</button>`;
  }
  const CLEAR = "벨트의 팩 · 하우징과 팔레트 선반을 모두 비웠음", LEFT = "그냥 지우기 · 첫 팩은 NG 가 되어도 됨";
  function initBody(e, lost) {
    if (lost) return winHd("처음 상태로") + noSend("서버와 끊겨 있습니다 · 급하면");
    const stopped = e.on && !e.rows.some(r => r.belt === "run"), arms = !e.rows.some(r => r.arm === "wait" || r.arm === "free"), A = e.need.ask.filter(t => t !== CLEAR);
    if (e.fresh) { const can = !e.doing && !e.need.bad.length && A.every(t => tick[t]); return winHd("처음 상태가 됐습니다", "이제 라인을 켜면 됩니다", "화면 보기") + stepsHtml(e) + warn(e.need.bad.map(x => x.t)) + askHtml(A) + big("go", "ego", "라인 시작", can ? "1초" : e.need.bad.length ? "지금은 안 됨" : "위 칸을 먼저 누르기", can); }
    const s1 = stopped && arms, s2 = s1 && !e.belt.length, s3 = s2 && !e.hold.length, left = s1 && e.left, can = s3 && tick[CLEAR] && (!left || tick[LEFT]) && !e.doing;
    // R1 관제는 넣다 만 하우징을 스스로 기억하고, 밖에서 지울 수 없다 → 세울 때 하던 하우징까지 끝내게 하고(전체 정지), 이미 긴급 정지로 세웠으면 먼저 알린다
    const soft = !e.on && (e.soft || zones().some(z => z === "end")); let k = 0;
    const st = (n, on, ok, t, sub, x = "") => `<li data-s="${ok ? "ok" : on ? "now" : ""}"><i>${ok ? I("check") : n}</i><div><b>${t}</b><small>${sub}</small></div>${x}</li>`;
    return winHd("처음 상태로", "멈춘 팩을 다 빼고 새로 시작할 때", e.on ? "화면 보기" : "닫기") + (e.doing === "reset" || e.steps.some(x => x.st === "bad") && !e.doing ? stepsHtml(e) : `<ol class="eol">` +
      st(++k, true, s1, "라인 세우기", s1 ? "벨트 · 로봇 모두 멈춤" : e.on ? "멈추는 중" : soft ? "로봇이 하던 것까지 하고 멈추는 중 · R1 은 길면 1분 40초" : "로봇이 하던 것까지 하고 섭니다 · 급하면 '긴급 정지'", s1 || e.on || soft ? "" : `<button class="estp" data-soft="1">세우기</button>`) +
      (left ? st(++k, true, false, "R1 이 넣다 만 하우징", `<em>그냥 지우면 다음 하우징을 하던 칸부터 넣어 NG 가 됩니다</em>`, `<button class="estp" data-back="1">이어서 돌리기로</button>`) : "") +
      st(++k, s1, s2, "벨트 비우기", !s1 ? "팩과 하우징을 모두 빼기" : e.belt.length ? `<em>아직 있음: ${e.belt.map(esc).join(" · ")}</em>` : "센서에 걸린 것 없음") +
      st(++k, s2, s3, "로봇이 문 것 빼기", e.hold.length ? `<em>${e.hold.map(h => esc(h.text)).join(" · ")}${s1 && e.hold.some(h => h.k !== "R1") ? " · 손으로 받치고 열기" : ""}</em>` : s1 ? "문 것 없음" : "뚜껑 · 팩을 물고 있으면 받치고 열기", s1 ? e.hold.filter(h => h.k !== "R1").map(h => `<button class="estp" data-do="open/${h.k}" data-hold="1">${h.k} 열기 · 1초</button>`).join("") : "") + `</ol>`) +
      warn(msg || e.msg ? [msg || e.msg] : []) + askHtml(left ? [CLEAR, LEFT] : [CLEAR]) + big("reset", "ego", "처음 상태로", e.doing === "reset" ? "지우는 중" : can ? "1초" : !s1 ? (soft || e.on ? "멈추는 중" : "'세우기' 먼저") : !s2 ? "벨트 비우기 먼저" : !s3 ? "로봇이 문 것 먼저" : "위 칸을 먼저 누르기", can) + `<p class="ekeep">자재 수량 · 생산 수량 · 4P 6P 는 그대로 둡니다</p>`;
  }
  const E0 = { on: false, soft: false, left: false, doing: "", msg: "", fresh: false, rows: [], need: { bad: [], ask: [] }, hold: [], belt: [], steps: [] };
  let wasOn = false, wasGo = false, swBusy = () => false;
  function drawStop() {
    placeQuit(); placeStop(); drawZones();
    const e = (S && S.estop) || E0, lost = LV.lost, now = mono(); if (!e.on && stopSent && now - stopSent > 3000) stopSent = 0;
    if (e.on) stopErr = "";
    const on = e.on && !e.rest || !!stopSent || !!stopErr;       // 전체 정지로 세워 둔 것(rest)은 창을 띄우지 않는다. 긴급 정지 버튼도 그대로 긴급 정지다 setA(sb, "on", on && !stopErr ? "1" : "0"); setT(sb.firstChild, on && !stopErr ? "정지 중" : "긴급 정지"); setT(sb.lastChild, lost ? "지금은 현장 버튼으로" : on && !stopErr ? "눌러서 다시 돌리기" : "");
    if (on && !wasOn && !win) { win = e.fresh ? "init" : "stop"; min = false; tick = {}; }
    if (e.doing === "go" && win) { wasGo = true; win = "go"; min = false; doneAt = 0; }          // 다시 돌리는 동안에는 진행만 보인다
    else if (e.on && win === "go" && !e.doing) { wasGo = false; win = "stop"; }                    // 중간에 안 됨 → 정지 창으로 (까닭과 함께)
    if (wasOn && !on && win) { if (wasGo) { win = "go"; doneAt = 0; } else win = win === "init" ? win : ""; }
    if (!on && !e.doing && wasGo && win === "go") { if (!doneAt) doneAt = now; if (now - doneAt > (e.msg ? 60000 : 2500)) { win = ""; wasGo = false; } }
    wasOn = on; const show = win && !min; if (sw.hidden === !!show) sw.hidden = !show; if (!show) { stopHtml = ""; return; }
    const cls = "w45" + (win === "go" || !on ? " pass" : ""); if (sw.className !== cls) sw.className = cls;        // 라인이 돌 수 있는 동안에는 창 뒤의 긴급 정지 버튼을 바로 누를 수 있게
    const h2 = `<div class="ebox ${win}">` + (win === "stop" ? stopBody(e, lost) : win === "init" ? initBody(e, lost) : winHd(e.doing ? "다시 돌리는 중" : e.msg ? "일부가 안 됐습니다" : "다시 돌고 있습니다") + stepsHtml(e) + warn(e.msg ? [e.msg] : [])) + `</div>`;
    if (h2 !== stopHtml && !swBusy()) { stopHtml = h2; sw.innerHTML = h2; }
  }
  const sendStop = () => { clearTimeout(tryT); tryT = null; const end = mono() + 10000; stopSent = mono(); stopErr = ""; min = false; msg = ""; drawStop();
    const once = () => fetch("/api/estop", { method: "POST", headers: { "X-Panel": "1" } }).then(r => r.json()).then(r => { if (!r.ok) throw new Error(r.msg); stopErr = ""; stopSent = mono(); tryT = null; sig = ""; }).catch(() => { stopErr = "1"; tryT = mono() < end ? setTimeout(once, 700) : null; }).then(drawStop); once(); };
  sb.addEventListener("pointerdown", p => { p.stopPropagation(); p.preventDefault(); const E = S && S.estop && S.estop.on; if (sb.dataset.on !== "1" || win === "go") tick = {}; win = E && (S.estop.fresh || win === "init") ? "init" : "stop"; wasGo = false; sendStop(); });      // 언제 누르든 무조건 보낸다. 이미 서 있으면 서버가 한 번 더 확인만 한다
  sb.addEventListener("click", p => p.stopPropagation(), true);
  sw.addEventListener("pointerdown", p => { const q = s => p.target.closest(s);
    if (q("[data-x]")) { if (sb.dataset.on === "1") { min = true; if (win === "init" && !(S.estop && S.estop.fresh)) win = "stop"; } else { win = ""; wasGo = false; } stopErr = ""; clearTimeout(tryT); tryT = null; msg = ""; drawStop(); return; }
    const a = q("[data-ask]"); if (a) { tick[a.dataset.ask] = !tick[a.dataset.ask]; drawStop(); return; } if (q("[data-now=stop]")) { sendStop(); return; }
    if (q("[data-soft]")) { api("/api/all/stop").then(r => { msg = r.ok ? "" : r.msg; drawStop(); }); return; } if (q("[data-back]")) { win = "stop"; tick = {}; msg = "이어서 돌린 뒤 '전체 정지' 를 누르면 R1 이 마저 넣고 섭니다 · 그다음 '처음 상태로'"; stopHtml = ""; drawStop(); return; } const o = q("[data-open]"); if (o && !o.disabled) openInit(); });
  swBusy = holdIn(sw, "[data-do]", async b => { const a = b.dataset.do, r = await api("/api/line/" + a); msg = r.ok ? "" : r.msg; if (r.ok) { stopSent = 0; if (a === "go" || a === "off") tick = {}; if (a === "off") { win = ""; toast("정지를 풀었음 · 라인은 서 있음 · '전체 시작' 으로 켜기", "ok", 6000); } } stopHtml = ""; drawStop(); });

  // ---- R# 정지 ↔ 바로 정지 ↔ 이어서: 버튼 하나. 지금 상태는 서버가 PLC 값으로 정해 준다 ----
  function drawZones() {
    for (const key in ZK) { const st = ZS(key), n = ZK[key].toUpperCase(), bz = ZB(key); if (zAt["_" + key] !== st) { zAt["_" + key] = st; zAt[key] = mono(); }
      for (const b of document.querySelectorAll(`[data-key="${key}"]`)) { setT(b.querySelector(".bl"), bz && st !== "run" ? `${n} 하는 중` : st === "run" ? `${n} 정지` : st === "end" ? `${n} 바로 정지` : st === "off" ? `${n} 끊김` : `${n} 이어서`); setT(b.querySelector(".bh"), HOLD(key) && st !== "off" && !LV.stopped ? "1초" : "");
        if (b.dataset.z !== st) { b.dataset.z = st; b.querySelector(".bi").innerHTML = I(st === "run" || st === "end" ? "hand" : "resume"); } } }
    const g = document.querySelector('.ubtns [data-key="start"]'); if (g) { const rs = LV.stopped && !LV.rest; setT(g.querySelector(".bl"), rs ? "다시 돌리기" : "전체 시작"); setT(g.querySelector(".bh"), rs ? "" : "1초"); }
  }

  // ---- 서버와 끊김: 화면 가운데에 크게 (멈춘 값을 지금 값으로 보지 않게) ----
  const lostB = document.createElement("div"); lostB.id = "lost45"; lostB.hidden = true; document.body.appendChild(lostB);
  const drawLost = on => { LV.lost = on; lostB.hidden = !on; document.body.classList.toggle("off", on); if (on) lostB.innerHTML = `${I("link")}<div><b>서버와 연결이 끊겼습니다</b><p>${srv0 ? `화면의 값은 ${hms(srv0)} 에 멈춘 것입니다 · ` : ""}이 화면이 끊겨도 라인은 멈추지 않습니다</p><p class="r">세워야 하면 현장 비상정지 버튼을 누르세요</p></div>`; };

  // ---- 알람: 서버 목록 그대로 ----
  let AC = null, ACS = 0;
  alarms = () => { if (LV.lost || !S) return [{ id: "srv", k: "", lvl: S ? "stop" : "info", txt: S ? "서버와 끊겼음 · 멈춘 값" : "서버에 연결하는 중", act: S ? "서버 PC 와 랜선 살펴보기" : "", page: "*" }];
    if (ACS !== S) { ACS = S; AC = S.alarms.map(a => ({ id: a.tag, k: KOF[a.tag.split(".")[0]] || "", lvl: { a: "stop", w: "warn" }[a.lv] || "info", txt: a.text + (a.why ? ` · ${a.why}` : a.code ? ` · 코드 ${a.code}` : ""), act: a.fix.join(" → "), page: a.page })); } return AC; };

  // ---- 자리마다 팩 · 지금 단계 ----
  const SEN = { r1: "r1.housing", v1: "v1.arrive", r2: "r2.front", v2: "r2.rear", r3: "main.front", out: "main.exit" }, RBZ = { r1: "r1.robot_busy", r2: "r2.robot_busy", r3: "main.robot_busy" }, LOAD = { r1: "pe", v1: "pc", r2: "pc", v2: "pl", ms: "pl", r3: "pl", out: "pp" };
  // 자리에 서 있는 팩의 판정: 비전 1 = .140 D153, 비전 2 = .130 D155 (1 찍는 중 · 2 OK · 3 NG · 4 비전 1 NG 라 건너뜀). 팩이 떠날 때까지 붙잡혀 있는 값이다
  const VST = k => V(k === "v1" ? "v1.judge_state" : "r2.v2_state"), VR = k => { const s = VST(k); return s === 2 ? "ok" : s === 3 ? "ng" : ""; };
  const CELLS = () => { const c = S.cells, n = L.pt || 4; return c && c.of === n ? c : { of: n, in: Array(n).fill(0), now: 0 }; };      // R1 이 넣은 칸 (panel/cells.py)
  const MSI = { in: 0, down: 1, meas: 2, done: 3 };
  const here = k => k === "ms" ? (LV.look.volt || "") in MSI : B(SEN[k]) || !!RBZ[k] && B(RBZ[k]);                      // 센서가 안 잡혀도 로봇이 일하는 중이면 작업 중. 전압은 재는 자리에 있는 동안
  function stepIx(k, steps, p) { const last = steps.length - 1;
    if (k === "r1") { const c = CELLS(), ph = { pick: 0, scan: 1, back: 1 }[LV.look.r1]; return c.now ? 1 + (c.now - 1) * 3 + (ph == null ? 2 : ph) : c.in.every(Boolean) ? last : 0; }
    if (k === "r2") return Math.min(last, V("r2.rstep") || 0); if (k === "v1" || k === "v2") return p.res ? 3 : VST(k) === 1 ? 1 : 0;
    if (k === "ms") return Math.min(last, MSI[LV.look.volt] || 0); if (k === "r3") return B("main.robot_done") ? 5 : B("main.robot_busy") ? (LV.look.r3 === "put" ? 5 : LV.look.r3 === "hold" ? 3 : 2) : B("main.robot_start") ? 1 : 0; return 0; }
  function pallets() { const keep = {};
    for (const k of Object.keys(LOAD)) {
      if (!here(k) || k === "v2" && VST("v2") === 4) { if (L.st[k]) L.st[k].job = null; continue; }
      const old = L.st[k] && L.st[k].job, p = old ? old.p : { id: k, n: 0, mode: k === "out" ? "move" : "work", at: k, to: k, load: LOAD[k], cells: k === "r1" ? 0 : L.pt || 4, v1: "ok", v2: "ok", qr: [], qt: [], rot: [], conf: [], pt: L.pt || 4 };
      p.y = AT[k]; keep[k] = p; if (k === "out" || !STEPS[k]) continue; const steps = old ? old.steps : STEPS[k](p);
      if (k === "v1" || k === "v2") { if (VR(k)) p.res = VR(k); else if (VST(k) === 1) p.res = ""; }
      if (k === "r1") { p.in = CELLS().in; p.cells = p.in.filter(Boolean).length; }
      if (k === "r3") p.j = JK[V("main.judge")] ? V("main.judge") : B("main.robot_busy") ? p.j : null;
      L.st[k].job = { p, steps, t0: L.T, i: stepIx(k, steps, p), frac: 0.5, busy: !RBZ[k] || B(RBZ[k]) };
    } L.pals = Object.values(keep); }

  // ---- 상태 넣기 ----
  let voltKey = "";
  function apply() {
    L.T = nowT(); const n = (q, d) => V(q) == null ? d : V(q), D = S.look || {}, R3 = PEN("R3");
    Object.assign(LV, { look: D, zones: S.zones || {}, all: S.all || "", stopped: !!(S.estop && (S.estop.on || S.estop.doing)), rest: !!(S.estop && S.estop.rest && S.estop.on), boxLast: S.count && S.count.last }); LV.off = {}; for (const p of S.plc) if (p.link !== "ONLINE") LV.off[p.name] = 1;
    LV.nopt = !LV.off.r1 && !B("r1.pack_4p") && !B("r1.pack_6p");
    L.tray.p = n("r1.tray_p", L.tray.p); L.tray.m = n("r1.tray_m", L.tray.m); L.pseat = n("main.pallet_seat", L.pseat); L.r2hold = B("r2.holding");
    L.lids = D.lids ? D.lids.seat.reduce((a, b) => a + b, 0) : 4; L.lid6 = D.lids ? D.lids.six : 1;                            // 라인 그림용. 모르면 찬 것으로 그려 둔다 (숫자 칸은 '?' 로 나온다)
    L.box.ok = n("main.box_ok", L.box.ok); L.box.fng = n("main.box_fng", L.box.fng); L.box.rng = n("main.box_rng", L.box.rng); L.box.g6 = R3 && R3.boxes && R3.boxes.good_6p != null ? R3.boxes.good_6p : null;
    if (S.count) Object.assign(L.cnt, { ok: S.count.ok, fng: S.count.fng, rng: S.count.rng });      // 오늘 생산: 서버가 센 것 (panel/count.py)
    const vk = JSON.stringify(S.volts || []); if (vk !== voltKey) { voltKey = vk; L.volts = (S.volts || []).map(x => ({ n: x.id, v: x.mv / 1000, ok: x.j ? x.j === 1 : null, pt: x.cells, at: x.t == null ? "–" : hm(x.t), t: L.T })); L.lastV = L.volts[L.volts.length - 1] || null; }      // 서버가 팩마다 하나씩 적어 준 것만 (panel/volts.py)
    const pt = B("r1.pack_6p") ? 6 : B("r1.pack_4p") ? 4 : V("r1.cells") === 6 ? 6 : V("r1.cells") === 4 ? 4 : L.pt || 4; if (pt !== L.pt) { setPT(pt); GO(PN); }       // 정상 범위 글자까지 다시 그린다
    const z = k => (LV.zones[k] || {}).st, held = ["r1", "r2", "r3"].every(k => z(k) === "stop");
    L.run = { r1: B("r1.running"), v1: B("v1.running"), r2: B("r2.running"), ms: B("vt.running"), r3: B("main.running") }; L.run.belt = Object.values(L.run).some(Boolean); L.run.any = L.run.belt && !held; L.run.line = L.run.any;
    // 지금 눌러야 할 것 (노랑). 알람이 하라는 것과 같다
    const al = S.alarms, has = t => al.some(a => a.tag === t), wait = k => !LV.stopped && !held && ["stop", "halt", "error", "man"].includes(z(k));
    LV.need = { start: LV.stopped || !L.run.any || al.some(a => a.fix.some(f => f.includes("'전체 시작'"))), trayP: L.tray.p <= 0 || has("r1.a_tray_p"), trayM: L.tray.m <= 0 || has("r1.a_tray_m"), okEmpty: L.box.ok >= 4, fngEmpty: L.box.fng >= 4, palPut: V("main.pallet_seat") === 0, reset: !LV.stopped && al.some(a => a.lv !== "i" && a.fix.some(f => f.includes("'알람 리셋'"))), z_r1: wait("r1"), z_r2: wait("r2"), z_r3: wait("r3") };
    pallets(); autoMan();
  }

  // 서버가 값에 표시(sig)를 붙여 준다. 같은 표시를 보내면 서버는 {"same":1} 만 답한다 → 읽기 · 그리기를 건너뜀
  let polling = false, dirty = true, lastDraw = 0;
  const draw = () => { const now = mono(); if (!dirty && now - lastDraw < 1000) return; dirty = false; lastDraw = now; L.T = nowT(); REDRAW(); placeQuit(); drawMan(); drawBell(); };
  const _redraw = REDRAW; REDRAW = () => { lastDraw = mono(); dirty = false; _redraw(); };   // 누른 직후 그리기는 그대로
  async function poll() {
    if (polling) return; polling = true;                 // 앞 요청이 안 끝났으면 쌓지 않음
    const ac = window.AbortController ? new AbortController() : null, to = ac && setTimeout(() => ac.abort(), 2500);
    try { const r = await fetch("/api/state" + (sig ? "?sig=" + sig : ""), { cache: "no-store", signal: ac ? ac.signal : undefined }), d = await r.json(); lastOk = mono(); syncT(d); if (LV.lost) { drawLost(false); ACS = 0; dirty = true; }
      if (!d.same) { S = d; sig = d.sig || ""; apply(); screensUi(); dirty = true; }
    } catch (e) { if (lostNow() && !LV.lost && (lastOk || mono() > 5000)) { drawLost(true); sig = ""; dirty = true; } }
    finally { if (to) clearTimeout(to); polling = false; }
    draw(); camTick(); drawStop();                        // 새 사진 · 정지 상태는 다음 박자를 기다리지 않고 바로
  }
  // 서버의 화면 파일이 바뀌면 스스로 새로 고침. 30분마다도 한 번 (패널의 Edge 를 오래 켜 두면 메모리를 못 돌려받아 죽는 것 막기)
  // 단 사람이 쓰는 중에는 안 한다: 창이 열려 있거나, 1분 안에 만졌거나, 라인이 정지해 있으면 미룬다
  let myTag = null, touched = -9e9; document.addEventListener("pointerdown", () => { touched = mono(); }, true);
  const calm = () => mono() - touched > 60000 && !LV.stopped && !LV.lost && !document.querySelector(".holding") && ![...document.querySelectorAll(".w45")].some(w => !w.hidden);
  setInterval(async () => { if (mono() > 30 * 60000 && calm()) return location.reload();
    try { const r = await fetch("/", { cache: "no-store", headers: myTag ? { "If-None-Match": myTag } : {} }); if (r.status === 304) return; const t = r.headers.get("ETag"); await r.arrayBuffer(); if (!t) return; if (myTag === null) { myTag = t; return; } if (t !== myTag && calm()) location.reload(); } catch (e) {} }, 30000);      // 처음 한 번만 받아 표시(ETag)를 알고, 그 뒤로는 바뀌었는지만 묻는다

//@include live_cam.js
  // ---- 창 크기 다시 보기: 전체 화면으로 커질 때 브라우저가 알림(resize)을 빠뜨려도 1초 안에 다시 맞춘다 ----
  setInterval(() => { if (fit.w !== window.innerWidth || fit.h !== window.innerHeight) fit(); if (window.scrollY || window.scrollX) window.scrollTo(0, 0); }, 1000);
  // ---- 깜빡임: CSS 움직임으로 하면 브라우저가 계속 다시 그린다 → 0.5초마다 표시(bk)만 켜고 끈다. 알람만 깜빡인다 ----
  let bk = false; setInterval(() => { bk = !bk; document.querySelectorAll(".rbl.ol.on[data-s=alarm],.stw.r.on,.npts[data-s=need]").forEach(e => e.classList.toggle("bk", bk)); }, 500);

  // ---- 패널 자기 보고 (1분에 한 번): 이 패널의 메모리 · 켠 시간을 서버가 logs/screens-날짜.jsonl 에 적는다 ----
  const loads = (() => { try { const n = +(sessionStorage.getItem("loads") || 0) + 1; sessionStorage.setItem("loads", n); return n; } catch (e) { return 0; } })();
  const report = () => { const m = performance.memory || {}; tell({ page: PN, up_s: Math.round(mono() / 1000), loads, heap_mb: m.usedJSHeapSize ? +(m.usedJSHeapSize / 1048576).toFixed(1) : 0, limit_mb: m.jsHeapSizeLimit ? Math.round(m.jsHeapSizeLimit / 1048576) : 0, nodes: document.getElementsByTagName("*").length, mem_gb: navigator.deviceMemory || 0, cores: navigator.hardwareConcurrency || 0, w: innerWidth, h: innerHeight, ua: navigator.userAgent.replace(/^.*?(Edg|Chrome)\//, "$1/").slice(0, 60) }); };
  setTimeout(report, 5000); setInterval(report, 60000);

  fetch("/api/config").then(r => r.json()).then(c => { CFG = c; }).catch(() => {});
  // 화면을 바꾸면 긴급 정지 · 종료 버튼도 그 자리에서 바로 붙인다 (다음 박자를 기다리면 0.25초 동안 긴급 정지가 없는 화면이 된다)
  GO = p => { PN = p; try { build(); } catch (e) { (window.PART_ERR = window.PART_ERR || []).push(String(e && e.stack || e)); } placeQuit(); placeStop(); drawZones(); camTick(); };
  GO(PN);
  setInterval(drawStop, 500); setInterval(poll, 250); poll();
})();
