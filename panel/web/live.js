// ===== 웹 패널 실물 연결 (12-21) =====
// 시안 12 화면(흉내 라인)을 멈추고, 패널 서버(/api/state)가 PLC에서 읽은 값만 화면 모델 L에 넣는다.
// 버튼은 /api/cmd/<id> 로 보낸다 (서버가 허용 목록 · 연결 · 조건을 다시 확인하고, 켜고 → 확인 → 끈다).
// 지어낸 값은 넣지 않는다: 기록(팩 번호 · 판정 · 전압)은 이 화면을 켠 뒤 PLC에서 본 것만 쌓인다.
(() => {
  RUN = false; AUTO = null;
  // 흉내 기록 비우기 (켠 뒤 본 것만)
  L.pals = []; for (const k of ORDER) L.st[k] = { job: null };
  L.qrh = []; L.v1h = []; L.v2h = []; L.volts = []; L.hist = []; L.ev = []; L.lastV = null;
  L.v1last = null; L.v2last = null; L.pass = {}; L.cnt = { done: 0, ok: 0, fng: 0, rng: 0 }; L.down = 0;
  for (const k in L.cyc) L.cyc[k] = []; L.lastStart = {}; L.stc = { r1: 0, r2: 0, ms: 0 };
  // 화면 시계는 14:22 + L.T 로 그린다 → L.T 를 지금 시각에 맞춘다 (기록 시각도 같은 기준)
  const nowT = () => { const d = new Date(); return ((d.getHours() * 3600 + d.getMinutes() * 60 + d.getSeconds() - (14 * 3600 + 22 * 60)) + 86400) % 86400; };
  L.T = nowT();

  // 화면 버튼 이름 → panel.toml [[cmd]] id (한 화면 버튼이 여러 PLC에 보내는 것은 배열)
  const MAP = { trayP: ["trayP"], trayM: ["trayM"], r1Go: ["r1Resume"], lidFill: ["lidFill"], r2Go: ["r2Resume"], r2Stop: ["r2Stop"],
    okEmpty: ["okE"], fngEmpty: ["fngE"], palPut: ["palPut"], r3Go: ["r3Resume"], r3Stop: ["r3Pause"], pt4: ["pt4"], pt6: ["pt6"],
    reset: ["r1Reset", "v1Reset", "r2Reset", "vtReset", "r3Reset"], start: ["r1Start", "v1Start", "r2Start"], stop: ["r1Stop", "v1Stop", "r2SegStop"] };
  const KOF = { r1: "r1", v1: "v1", r2: "r2", vt: "ms", main: "r3" };
  let S = null, CFG = { cmds: {} }, prev = {}, packN = 0, lastOk = 0;
  const V = q => S && S.v[q] != null ? S.v[q] : null;
  const B = q => !!V(q);
  const rise = (q, on) => { const was = prev[q]; prev[q] = on; return on && was === false; };

  // ---- 버튼 ----
  const post = id => fetch("/api/cmd/" + id, { method: "POST", headers: { "X-Panel": "1" } }).then(r => r.json()).catch(() => ({ ok: false, msg: "패널 서버 응답 없음" }));
  const say = (key, txt, bad) => $$(`[data-key="${key}"] .bst`).forEach(e => { e.textContent = txt; e.parentElement.dataset.s = bad ? "block" : "sent"; });
  for (const key of Object.keys(CMD)) {
    const ids = MAP[key];
    if (!ids) continue;   // 화면 안에서만 하는 것 (부저 끄기 · 목표) 은 그대로
    CMD[key].f = async () => {
      const r = await Promise.all(ids.filter(id => CFG.cmds[id]).map(post));
      const bad = r.find(x => !x.ok); say(key, bad ? bad.msg : "보냄", !!bad);
      if (bad) ev(`${CMD[key].label || key}: ${bad.msg}`, "warn");
    };
  }
  cmdOk = key => {
    if (!MAP[key]) return true;
    const ids = (MAP[key] || []).filter(id => S && S.cmds[id]);
    if (!S || Date.now() - lastOk > 3000 || !ids.length) return false;
    if (S.me && !S.me.ok) return false;
    return key === "reset" || key === "start" || key === "stop" ? ids.some(id => S.cmds[id].ok) : ids.every(id => S.cmds[id].ok);
  };
  // 1초 누르기 (panel.toml hold): 손을 떼기 전에 시간을 채워야 보낸다
  const HOLD = key => Math.max(0, ...(MAP[key] || []).map(id => (CFG.cmds[id] || {}).hold || 0));
  const keyOf = el => { const b = el.closest("[data-key], .ptb"); if (!b) return null; return { b, key: b.dataset.key || "pt" + b.dataset.n }; };
  let down = null;
  document.addEventListener("pointerdown", e => { const k = keyOf(e.target); if (!k) return; down = { ...k, t: Date.now() };
    const h = HOLD(k.key); if (h) { k.b.style.setProperty("--hold", h + "ms"); k.b.classList.add("holding"); } }, true);
  const endHold = () => { if (down) down.b.classList.remove("holding"); };
  document.addEventListener("pointerup", endHold, true); document.addEventListener("pointercancel", () => { endHold(); down = null; }, true);
  document.addEventListener("click", e => {
    const k = keyOf(e.target); if (!k || !MAP[k.key]) return; const h = HOLD(k.key);
    if (h && !(down && down.b === k.b && Date.now() - down.t >= h)) {
      e.stopImmediatePropagation(); e.preventDefault(); say(k.key, `${(h / 1000).toFixed(0)}초 누르기`, true);
    }
    else if (!cmdOk(k.key)) { const id = (MAP[k.key] || []).find(i => S && S.cmds[i] && !S.cmds[i].ok);
      const why = !S || Date.now() - lastOk > 3000 ? "패널 서버 응답 없음" : S.me && !S.me.ok ? "보기 전용 패널" : id ? S.cmds[id].why : "패널에 없음";
      setTimeout(() => say(k.key, why, true), 0); }
    down = null;
  }, true);




  // ---- 수동 조작 (전체 화면의 '목표' 자리). 로봇 프로그램이 받는 버튼만, 1초 누르기, 그리퍼 열기는 한 번 더 확인 ----
  const MAN = [
    ["R1 셀 넣기", "r1.perm", [["m_r1Open", "그리퍼 열기", 1], ["m_r1Close", "그리퍼 닫기"], ["m_r1Home", "복구 위치로"]]],
    ["R2 뚜껑", "r2.perm", [["m_r2Open", "그리퍼 열기", 1], ["m_r2Pick", "뚜껑 집기"], ["m_r2Ng", "이 팩 NG"]]],
    ["R3 분류", "main.perm", [["m_r3Open", "그리퍼 열기", 1], ["m_r3Close", "그리퍼 닫기"]]],
  ];
  if (BTNS["01"]) BTNS["01"] = BTNS["01"].map(b => b[0] === "target" ? ["manual", "수동 조작", "resume", "m"] : b);
  CMD.manual = { label: "수동 조작", a: "", f: () => openMan() };
  try { build(); } catch (e) {}                          // 이미 그려진 아래 버튼 줄을 새 버튼으로
  const man = document.createElement("div"); man.id = "man"; man.hidden = true; document.body.appendChild(man);
  let manArm = {}, manT = null, manDown = null;
  function manHtml() {
    return `<div class="mbox"><div class="mhd"><b>수동 조작</b><span>1초 누르기 · 로봇마다 수동 권한이 켜져 있어야 함</span><button class="mx">닫기</button></div>
      <div class="mcols">${MAN.map(([t, perm, bs]) => {
        const on = B(perm);
        return `<div class="mcol"><div class="mt">${t}<i class="${on ? "ok" : ""}">${on ? "수동 권한 켜짐" : "수동 권한 꺼짐"}</i></div>${bs.map(([id, lab, warn]) => {
          const c = S && S.cmds[id], ok = c && c.ok && !(S.me && !S.me.ok), last = c && c.last && Date.now() / 1000 - c.last.t < 5 ? c.last.msg : "";
          const why = !c ? "패널에 없음" : S.me && !S.me.ok ? "보기 전용 패널" : c.busy ? "처리 중" : c.ok ? (manArm[id] ? "한 번 더 누르면 보냄 (잡은 것을 떨어뜨림)" : last) : c.why;
          return `<button class="mb${warn ? " warn" : ""}${manArm[id] ? " arm" : ""}" data-mid="${id}" data-w="${warn ? 1 : ""}" ${ok ? "" : "disabled"}><b>${lab}</b><small>${why || ""}</small></button>`;
        }).join("")}</div>`;
      }).join("")}</div></div>`;
  }
  function drawMan() { if (!man.hidden && !manDown) man.innerHTML = manHtml(); }
  function openMan() { manArm = {}; man.hidden = false; man.innerHTML = manHtml(); }
  man.addEventListener("pointerdown", e => {
    const b = e.target.closest(".mb"); if (!b || b.disabled) return;
    manDown = b; b.classList.add("holding"); b.style.setProperty("--hold", "1000ms");
    manT = setTimeout(() => { b.classList.remove("holding"); manDown = null;
      const id = b.dataset.mid;
      if (b.dataset.w && !manArm[id]) { manArm[id] = Date.now(); setTimeout(() => { delete manArm[id]; drawMan(); }, 4000); drawMan(); return; }
      delete manArm[id];
      post(id).then(r => { if (!r.ok) ev(`수동 ${id}: ${r.msg}`, "warn"); drawMan(); });
      drawMan();
    }, 1000);
  });
  const manUp = () => { clearTimeout(manT); if (manDown) manDown.classList.remove("holding"); manDown = null; };
  man.addEventListener("pointerup", manUp); man.addEventListener("pointerleave", manUp, true); man.addEventListener("pointercancel", manUp);
  man.addEventListener("click", e => { if (e.target.closest(".mx") || e.target === man) { man.hidden = true; manArm = {}; } });

  // ---- 화면만 패널 (다른 CIMON 패널이 이 화면을 엶) ----
  // 메인 패널 화면: 새 패널이 보이면 위에 "허용 / 막기" 띠. 화면만 패널: 종료 버튼 숨김, 허용 전엔 '보기 전용'
  const scr = document.createElement("div"); scr.id = "scr"; document.body.appendChild(scr);
  const spost = (act, ip) => fetch(`/api/screens/${act}/${ip}`, { method: "POST", headers: { "X-Panel": "1" } }).catch(() => {});
  scr.addEventListener("click", e => { const b = e.target.closest("button[data-act]"); if (b) { spost(b.dataset.act, b.dataset.ip); b.parentElement.remove(); } });
  let scrKey = "";
  function screensUi() {
    if (!S || !S.me) return;
    if (!S.me.local) {
      const k = S.me.ok ? "" : "ro";
      if (k !== scrKey) { scrKey = k; scr.className = "ro"; scr.innerHTML = S.me.ok ? "" : `<div class="si">보기 전용 · 메인 패널 화면에서 이 패널(${S.me.ip})을 '허용'하면 버튼이 됩니다</div>`; }
      return;
    }
    const pend = (S.screens && S.screens.pending) || [], k = pend.join(",");
    if (k === scrKey) return; scrKey = k; scr.className = "main";
    scr.innerHTML = pend.map(ip => `<div class="si">다른 패널 ${ip} 이 화면을 보는 중 · 버튼을 누르게 할까요?
      <button data-act="allow" data-ip="${ip}">허용</button><button data-act="deny" data-ip="${ip}" class="no">보기만</button></div>`).join("");
  }

  // ---- 종료 버튼 (오른쪽 위 알림 옆, 1초 누르기) ----
  // 패널(화면만): 이 화면(Edge)만 닫음. 서버 PC: 패널 서버를 끔 (패널 화면들도 멈춤). 라인 · PLC는 둘 다 그대로
  const qb = document.createElement("button"); qb.id = "quit"; qb.textContent = "종료";
  const isLocal = () => !S || !S.me || S.me.local;
  let qt = 0, qtm = null;
  const bye = html => { const d = document.createElement("div"); d.id = "bye"; d.innerHTML = html; document.body.appendChild(d); };
  const qdown = e => { e.stopPropagation(); qt = Date.now(); qb.classList.add("holding"); qb.style.setProperty("--hold", "1000ms");
    qtm = setTimeout(async () => { qb.classList.remove("holding");
      if (isLocal()) {
        qb.textContent = "끄는 중…";
        try { await fetch("/api/quit", { method: "POST", headers: { "X-Panel": "1" } }); } catch (e) {}
        document.body.innerHTML = '<div style="font:600 28px sans-serif;display:grid;place-items:center;height:100vh;color:#334">패널 서버를 껐습니다 · 라인은 그대로 돕니다<br><small style="font-weight:400;font-size:18px">다시 켜기: 1_PC서버_시작 · 이 창 닫기: Alt + F4</small></div>';
      } else {
        window.close();                                     // 키오스크로 연 창은 닫힘 (Edge)
        setTimeout(() => bye('화면을 닫으려면 <b>Alt + F4</b><br><small style="font-weight:400;font-size:18px">다시 열기: 바탕화면의 화면_… bat</small>'), 400);
      }
    }, 1000); };
  const qup = () => { clearTimeout(qtm); qb.classList.remove("holding"); if (Date.now() - qt < 1000 && qb.textContent === "종료") { qb.textContent = "1초"; setTimeout(() => qb.textContent = "종료", 1000); } };
  qb.addEventListener("pointerdown", qdown); qb.addEventListener("pointerup", qup); qb.addEventListener("pointerleave", () => { clearTimeout(qtm); qb.classList.remove("holding"); });
  qb.addEventListener("click", e => e.stopPropagation(), true);
  const placeQuit = () => { const h = document.querySelector(".pg:not([hidden]) .nhr, .nhr"); if (h && qb.parentElement !== h) h.appendChild(qb); };
  // 번지 보기 (개발용): 왼쪽 위 로고를 2초 누르기
  let lt = null;
  document.addEventListener("pointerdown", e => { if (e.target.closest(".nlogo, .nbrand, .hdn > :first-child")) lt = setTimeout(() => { document.body.classList.toggle("dev"); }, 2000); }, true);
  document.addEventListener("pointerup", () => clearTimeout(lt), true);

  // ---- 알람: 서버 목록 그대로 ----
  alarms = () => {
    if (!S) return [{ id: "srv", k: "r1", lvl: "stop", txt: "패널 서버 연결 안 됨", act: "패널 프로그램을 다시 켜기", a: "", page: "01" }];
    const A = S.alarms.map(a => ({ id: a.tag, k: KOF[a.tag.split(".")[0]] || "r1", lvl: a.lv === "a" ? "stop" : "warn",
      txt: a.text + (a.why ? ` · ${a.why}` : a.code ? ` · 코드 ${a.code}` : ""), act: a.fix.join(" → "), a: "", page: a.page }));
    for (const p of S.plc) if (p.link !== "ONLINE")
      A.unshift({ id: "link_" + p.name, k: KOF[p.name], lvl: "warn", txt: `${p.label} PLC 연결 안 됨`, act: "랜선 · PLC 전원 · 패널 포트(오픈 설정) 확인", a: "", page: "01" });
    if (Date.now() - lastOk > 3000) A.unshift({ id: "srv", k: "r1", lvl: "stop", txt: "패널 서버 응답 없음", act: "패널 프로그램 확인", a: "", page: "01" });
    return A;
  };

  // ---- 자리마다 팔레트 · 지금 단계 (센서 · 로봇 단계 워드로만) ----
  const SEN = { r1: "r1.housing", v1: "v1.arrive", r2: "r2.front", v2: "r2.rear", ms: "vt.rear", r3: "main.front", out: "main.exit" };
  const RB_BUSY = { r1: "r1.robot_busy", r2: "r2.robot_busy", r3: "main.robot_busy" };
  const LOAD = { r1: "pe", v1: "pc", r2: "pc", v2: "pl", ms: "pl", r3: "pl", out: "pp" };
  function stepIx(k, steps) {
    const last = steps.length - 1;
    if (k === "r1") { const s = V("r1.state") || 0; return s === 0 ? 0 : s >= 5 ? last : Math.min(last - 1, 1 + (s - 1) * 3 + 1); }
    if (k === "r2") { const s = V("r2.rstep") || 0; return Math.min(last, s); }
    if (k === "v1") return B("v1.done") ? 3 : B("v1.trigger") ? 1 : 0;
    if (k === "v2") return B("r2.v2_done") ? 3 : B("r2.v2_trigger") ? 1 : 0;
    if (k === "ms") return B("vt.measured") ? Math.min(last, 3) : B("vt.cylinder") ? Math.min(last, 2) : 0;
    if (k === "r3") return B("main.robot_done") ? 5 : B("main.robot_busy") ? 3 : B("main.robot_start") ? 2 : 0;
    return 0;
  }
  function pallets() {
    const keep = {};
    for (const k of Object.keys(SEN)) {
      if (!B(SEN[k]) && !(RB_BUSY[k] && B(RB_BUSY[k]))) { if (L.st[k]) L.st[k].job = null; continue; }   // 센서가 안 잡혀도 로봇이 일하는 중이면 작업 중
      const old = L.st[k] && L.st[k].job, p = old ? old.p : { id: k, n: 0, mode: k === "out" ? "move" : "work", at: k, to: k, load: LOAD[k], cells: k === "r1" ? 0 : L.pt || 4, v1: "ok", v2: "ok", qr: [], qt: [], rot: [], conf: [], pt: L.pt || 4 };
      p.y = AT[k]; keep[k] = p;
      if (k === "out" || !STEPS[k]) continue;
      const steps = old ? old.steps : STEPS[k](p);
      L.st[k].job = { p, steps, t0: L.T, i: stepIx(k, steps), frac: 0.5 };
      if (k === "r1") p.cells = Math.max(0, Math.min(L.pt || 4, (V("r1.state") || 1) - 1));
    }
    L.pals = Object.values(keep);
  }

  // ---- 상태 넣기 ----
  function apply() {
    L.T = nowT();
    const n = (q, d) => V(q) == null ? d : V(q);
    L.tray.p = n("r1.tray_p", L.tray.p); L.tray.m = n("r1.tray_m", L.tray.m);
    L.lids = n("r2.lids", L.lids);
    if (!L.lastV && V("vt.voltage")) L.lastV = { n: 0, v: V("vt.voltage") / 1000, t: L.T };
    L.box.ok = n("main.box_ok", L.box.ok); L.box.fng = n("main.box_fng", L.box.fng); L.box.rng = n("main.box_rng", L.box.rng);
    const pt = B("r1.pack_6p") ? 6 : B("r1.pack_4p") ? 4 : V("r1.cells") === 6 ? 6 : V("r1.cells") === 4 ? 4 : 4;
    if (pt !== L.pt) setPT(pt);
    L.run.line = B("main.running") || B("r1.running"); L.run.v1 = B("v1.running"); L.run.r2 = B("r2.running");
    L.stop.r2 = B("r2.seg_stop"); L.r1err = B("r1.robot_error") ? (V("r1.error_code") || 1) : 0;
    if (!L.run.line) L.down += 0.25;
    // 일어난 일 (올라가는 순간만)
    if (rise("r1.housing", B("r1.housing"))) { packN++; ev(`하우징 들어옴 (켠 뒤 ${packN}번째)`, "info", "02"); }
    if (rise("v1.done", B("v1.done"))) { const ok = B("v1.pass"); L.v1last = { n: packN, res: ok ? "ok" : "ng", t: L.T }; L.v1h.push({ n: packN, r: ok ? "ok" : "ng", conf: 1, ms: 0 }); L.v1h = L.v1h.slice(-12);
      if (!ok) ev("비전 1 NG", "warn", "02"); }
    if (rise("r2.v2_done", B("r2.v2_done"))) { const ok = B("r2.v2_pass"); L.v2last = { n: packN, res: ok ? "ok" : "lift", t: L.T }; L.v2h.push({ n: packN, r: ok ? "ok" : "lift", lift: null, fill: null }); L.v2h = L.v2h.slice(-12);
      if (!ok) ev("비전 2 NG", "warn", "03"); }
    if (rise("vt.measured", B("vt.measured")) && V("vt.voltage") != null) { const v = V("vt.voltage") / 1000;   /* .120 래더 12-21: MOV D802(ESP32 mV) → D158 → mV (예전 번지표의 0.01 V 아님) */ L.lastV = { n: packN, v, t: L.T }; L.volts.push({ n: packN, v, t: L.T }); L.volts = L.volts.slice(-12); L.stc.ms++; }
    if (rise("main.robot_done", B("main.robot_done"))) { const j = V("main.judge") || 0, b = JK[j];
      L.hist.unshift({ n: packN, j, v: L.lastV ? L.lastV.v : null }); L.hist.length = Math.min(L.hist.length, 10);
      L.cnt.done++; if (b) L.cnt[b === "g6" ? "ok" : b]++; }
    if (rise("r1.robot_done", B("r1.robot_done"))) L.stc.r1++;
    if (rise("r2.robot_done", B("r2.robot_done"))) L.stc.r2++;
    for (const a of S.alarms) if (rise("al:" + a.tag, true)) ev(a.text, a.lv === "a" ? "warn" : "info", a.page);
    for (const k of Object.keys(prev)) if (k.startsWith("al:") && !S.alarms.some(a => "al:" + a.tag === k)) prev[k] = false;
    pallets();
  }

  let polling = false;
  async function poll() {
    if (polling) return;                 // 앞 요청이 안 끝났으면 쌓지 않음
    polling = true;
    const ac = window.AbortController ? new AbortController() : null, to = ac && setTimeout(() => ac.abort(), 2500);
    try {
      const r = await fetch("/api/state", { cache: "no-store", signal: ac ? ac.signal : undefined }); S = await r.json(); lastOk = Date.now();
      document.body.classList.toggle("off", false); apply(); screensUi();
    } catch (e) { if (Date.now() - lastOk > 3000) document.body.classList.toggle("off", true); }
    finally { if (to) clearTimeout(to); polling = false; }
    REDRAW(); placeQuit(); drawMan();
  }
  fetch("/api/config").then(r => r.json()).then(c => { CFG = c; }).catch(() => {});
  setInterval(poll, 250); poll();
  // 서버의 화면 파일이 바뀌면 (서버 PC에서 화면을 고치면) 스스로 새로 고침. 누르는 중이면 다음 번에
  let myTag = null;
  setInterval(async () => {
    // 30분마다 스스로 새로 고침 (패널의 Edge를 오래 켜 두면 메모리를 못 돌려받아 'Out of Memory'로 죽는 것 막기)
    if (performance.now() > 30 * 60000 && !down && !document.querySelector(".holding")) return location.reload();
    try {
      // 처음 한 번만 받아 표시(ETag)를 알고, 그 뒤로는 바뀌었는지만 물음 (안 바뀌면 304 · 0 B)
      const r = await fetch("/", { cache: "no-store", headers: myTag ? { "If-None-Match": myTag } : {} });
      if (r.status === 304) return;
      const t = r.headers.get("ETag"); await r.arrayBuffer();
      if (!t) return;
      if (myTag === null) { myTag = t; return; }
      if (t !== myTag && !down && !document.querySelector(".holding")) location.reload();
    } catch (e) {}
  }, 30000);

  // ---- 카메라 칸 · 로봇 위치: 스테이션 중계(tools/station_share)에서. 패널 서버가 찾아서 /api/station/… 로 넘겨 준다 ----
  // 중계가 있으면 실제 사진(시안 그림의 상자는 자리가 안 맞아 숨김), 없으면 그림 없이 판정 글자 · 상자만.
  const CAMST = { q: "QR", v1: "V1", r2: "R2", v2: "V2" }, ROBO = {};
  // 영상은 화면 포트 + 1 (패널 서버가 같이 엶). 화면 값 요청과 브라우저 연결 자리를 나눠 쓴다
  const VBASE = `${location.protocol}//${location.hostname}:${(+location.port || 80) + 1}`;
  const BLANK = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";
  window.ROBOT = ROBO;                                   // 다음 단계(팔 그리기)에서 쓸 로봇 관절 · 위치
  function camBoxes() { return [...document.querySelectorAll(".tcam")].map(e => ({ e, st: CAMST[[...e.classList].find(c => CAMST[c])] })).filter(x => x.st); }
  function camTick() {
    const have = (S && S.st && S.st.cams) || {};
    for (const { e, st: key } of camBoxes()) {
      const st = have[key] ? key : Object.keys(have).find(n => n.replace(/[^A-Z0-9]/g, "").includes(key)) || key;   // 중계 이름이 'V2_R2'처럼 달라도
      const v = e.querySelector(".tcv"); if (!v) continue;
      let im = v.querySelector(".livei"), nb = v.querySelector(".nocam");
      if (!im) { im = document.createElement("img"); im.className = "livei"; im.draggable = false; v.insertBefore(im, v.querySelector(".to"));
        nb = document.createElement("span"); nb.className = "nocam"; nb.textContent = "카메라 연결 전"; v.appendChild(nb); }
      const ok = have[st] && have[st].ok, shown = v.offsetParent !== null;
      // 1) 영상(mjpg): 한 번 열면 중계가 새 사진을 바로 밀어 줌. 칸이 안 보이면 닫는다. 옛 중계(404)면 2)로
      if (!im._nomj) {
        const want = ok && shown ? `${VBASE}/api/station/${st}/cam.mjpg` : "";
        if (im._mj && Date.now() - (im._open || 0) > 90000) { im._mj = ""; im.onload = im.onerror = null; im.src = BLANK; continue; }
        if (want && im._mj !== want) { im._mj = want; im._at = 0; im._open = Date.now(); im.onload = () => { im._at = Date.now(); }; im.onerror = () => { im._mj = ""; im._nomj = Date.now(); im.onload = im.onerror = null; im.src = BLANK; }; im.src = want + "?t=" + Date.now(); }
        if (!want && im._mj) { im._mj = ""; im.onload = im.onerror = null; im.src = BLANK; }   // 빈 그림으로 바꿔야 연결이 바로 끊김
        if (im._mj && im.naturalWidth) im._at = Date.now();
        v.dataset.live = ok && im._mj && im.naturalWidth ? "1" : "0";
        continue;
      }
      if (Date.now() - im._nomj > 60000) im._nomj = 0;     // 1분 뒤 영상 다시 시도 (중계를 새것으로 바꿨을 수 있음)
      // 2) 사진 한 장씩
      if (ok && shown && !im._busy) {
        im._busy = true;
        fetch(`/api/station/${st}/cam.jpg`, { cache: "no-store" }).then(r => r.ok ? r.blob() : null).then(b => {
          if (b) { const u = URL.createObjectURL(b), old = im._blob; im._blob = u; im.onload = () => { if (old) URL.revokeObjectURL(old); im._at = Date.now(); }; im.onerror = null; im.src = u; }
          im._busy = false; }).catch(() => { im._busy = false; });
      }
      v.dataset.live = ok && im._at && Date.now() - im._at < 5000 ? "1" : "0";
    }
  }
  async function robotTick() {
    const have = (S && S.st && S.st.robots) || {};
    for (const n of ["R1", "R2", "R3"]) {
      if (!(have[n] && have[n].ok)) { delete ROBO[n]; continue; }
      try { const r = await fetch(`/api/station/${n}/robot.json`, { cache: "no-store" });
        if (r.ok) { const d = await r.json(), o = ROBO[n], q = d.robot && d.robot.q, oq = o && o.robot && o.robot.q;
          d.movedAt = o && o.movedAt || 0;
          if (q && oq && q.some((x, i) => Math.abs(x - oq[i]) > 0.3)) d.movedAt = Date.now();   // 관절이 0.3도 넘게 바뀜 = 움직이는 중
          ROBO[n] = d; } } catch (e) { delete ROBO[n]; }
    }
    // 카메라 칸 머리(QR 카메라 = R1 쪽, R2 카메라 = R2 쪽)에 손끝 위치 · 그리퍼 한 줄
    for (const { e, st } of camBoxes()) {
      const rn = st === "QR" ? "R1" : st === "R2" ? "R2" : null; if (!rn) continue;
      const hd = e.closest(".tw") && e.closest(".tw").querySelector(".twh"); if (!hd) continue;
      let c = hd.querySelector(".rpos"); if (!c) { c = document.createElement("span"); c.className = "rpos"; hd.appendChild(c); }
      const d = ROBO[rn], p = d && d.robot && d.robot.p;
      const g = d ? (d.grip === true || (d.robot && d.robot.do1) ? " · 잡음" : d.grip === false || (d.robot && d.robot.do0) ? " · 놓음" : "") : "";
      c.textContent = p && p.length >= 3 ? `로봇 ${Math.round(p[0])}, ${Math.round(p[1])}, ${Math.round(p[2])}${g}` : "";
    }
  }
  setInterval(camTick, 120); setInterval(robotTick, 300);   // 사진은 받은 뒤에만 다음을 물음(_busy) → 망 속도만큼, 1초 5 ~ 8장
})();
