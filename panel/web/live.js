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
  // 구간 정지 ↔ 재개 버튼 (panel.toml [zone.*]). 도는 중 → 정지 (바로), 멈추는 중 → 취소 (바로), 멈춤 · 에러 → 재개 (1초)
  const ZK = { z_r1: "r1", z_r2: "r2", z_r3: "r3" }, ZS = key => ((S && S.zones && S.zones[ZK[key]]) || { st: "off" }).st;
  for (const key in ZK) CMD[key] = { label: ZK[key].toUpperCase(), a: "", f: async () => {
    const st = ZS(key), act = st === "run" ? "stop" : st === "end" ? "cancel" : "go";
    const r = await fetch(`/api/zone/${ZK[key]}/${act}`, { method: "POST", headers: { "X-Panel": "1" } }).then(r => r.json()).catch(() => ({ ok: false, msg: "패널 서버 응답 없음" }));
    sig = ""; if (!r.ok) { say(key, r.msg, true); ev(`${ZK[key].toUpperCase()}: ${r.msg}`, "warn"); } } };
  cmdOk = key => {
    if (ZK[key]) return !!S && Date.now() - lastOk < 3000 && (!S.me || S.me.ok) && ZS(key) !== "off" && !(S.estop && S.estop.on);
    if (!MAP[key]) return true;
    const ids = (MAP[key] || []).filter(id => S && S.cmds[id]);
    if (!S || Date.now() - lastOk > 3000 || !ids.length) return false;
    if (S.me && !S.me.ok) return false;
    return key === "reset" || key === "start" || key === "stop" ? ids.some(id => S.cmds[id].ok) : ids.every(id => S.cmds[id].ok);
  };
  // 1초 누르기 (panel.toml hold): 손을 떼기 전에 시간을 채워야 보낸다
  const HOLD = key => ZK[key] ? (ZS(key) === "run" || ZS(key) === "end" ? 0 : 1000) : Math.max(0, ...(MAP[key] || []).map(id => (CFG.cmds[id] || {}).hold || 0));
  const keyOf = el => { const b = el.closest("[data-key], .ptb"); if (!b) return null; return { b, key: b.dataset.key || "pt" + b.dataset.n }; };
  let down = null;
  document.addEventListener("pointerdown", e => { const k = keyOf(e.target); if (!k) return; down = { ...k, t: Date.now() };
    const h = HOLD(k.key); if (h) { k.b.style.setProperty("--hold", h + "ms"); k.b.classList.add("holding"); } }, true);
  const endHold = () => { if (down) down.b.classList.remove("holding"); };
  document.addEventListener("pointerup", endHold, true); document.addEventListener("pointercancel", () => { endHold(); down = null; }, true);
  document.addEventListener("click", e => {
    const k = keyOf(e.target); if (!k || !(MAP[k.key] || ZK[k.key])) return; const h = HOLD(k.key);
    if (h && !(down && down.b === k.b && Date.now() - down.t >= h)) {
      e.stopImmediatePropagation(); e.preventDefault(); say(k.key, `${(h / 1000).toFixed(0)}초 누르기`, true);
      tell({ ui: "short", key: k.key, why: `${down ? Date.now() - down.t : 0}ms / ${h}ms` });
    }
    else if (!cmdOk(k.key)) { const id = (MAP[k.key] || []).find(i => S && S.cmds[i] && !S.cmds[i].ok);
      const why = !S || Date.now() - lastOk > 3000 ? "패널 서버 응답 없음" : S.me && !S.me.ok ? "보기 전용 패널" : ZK[k.key] ? (S.estop && S.estop.on ? "긴급 정지 중" : "PLC 연결 안 됨") : id ? S.cmds[id].why : "패널에 없음";
      setTimeout(() => say(k.key, why, true), 0); tell({ ui: "blocked", key: k.key, why: String(why).slice(0, 80) }); }
    down = null;
  }, true);




  // ---- 수동 조작 (전체 화면의 '목표' 자리). 로봇 프로그램이 받는 버튼만, 1초 누르기, 그리퍼 열기는 한 번 더 확인 ----
  const MAN = [
    ["R1 셀 넣기", "r1.perm", [["m_r1Open", "그리퍼 열기", 1], ["m_r1Close", "그리퍼 닫기"], ["m_r1Home", "복구 위치로"]]],
    ["R2 뚜껑", "r2.perm", [["m_r2Open", "그리퍼 열기", 1], ["m_r2Pick", "뚜껑 집기"], ["m_r2Ng", "이 팩 NG"]]],
    ["R3 분류", "main.perm", [["m_r3Open", "그리퍼 열기", 1], ["m_r3Close", "그리퍼 닫기"]]],
  ];
  // 전체 화면 아래 줄: '부저 끄기'는 받는 번지가 없는 빈 버튼이라 뺌 (PLC 에 부저 없음). 리셋은 5대 모두에 보내므로 이름을 그렇게
  if (BTNS["01"]) BTNS["01"] = BTNS["01"].filter(b => b[0] !== "ack").map(b => b[0] === "target" ? ["manual", "수동 조작", "resume", "m"] : b[0] === "reset" ? ["reset", "전체 알람 리셋", "reset", "m"] : b);
  // 버튼 줄: 정지와 재개를 하나로. 크기는 긴급 정지 자리(172 px, 모든 화면 같은 곳)를 빼고 나눈다
  const zb = k => [k, "", "hand", "z", null, () => ["stop", "error"].includes(ZS(k))];
  BSZ.z = 1.7;
  BTNS["01"] = BTNS["01"].map(b => b[0] === "start" || b[0] === "stop" || b[0] === "reset" ? [b[0], b[1], b[2], "z", ...b.slice(4)] : b);
  BTNS["02"] = [...BTNS["02"].filter(b => b[0] === "trayP" || b[0] === "trayM"), zb("z_r1"), ...BTNS["02"].filter(b => b[0] === "reset")];
  BTNS["03"] = [...BTNS["03"].filter(b => b[0] === "lidFill"), zb("z_r2"), ...BTNS["03"].filter(b => b[0] === "reset")];
  BTNS["04"] = [...BTNS["04"].filter(b => ["okEmpty", "fngEmpty", "palPut"].includes(b[0])), zb("z_r3"), ...BTNS["04"].filter(b => b[0] === "reset")];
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
  let manLast = "";
  function drawMan() { if (man.hidden || manDown) return; const h = manHtml(); if (h !== manLast) { manLast = h; man.innerHTML = h; } }
  function openMan() { manArm = {}; man.hidden = false; manLast = manHtml(); man.innerHTML = manLast; tell({ ui: "open", key: "manual" }); }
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

  // ---- 알림 창 (오른쪽 위 종). 지금 알람 + 이 화면을 켠 뒤 기록. 화면 안에서만 열고 닫음, PLC 에는 아무것도 안 보냄 ----
  const LOG = [], two2 = n => (n < 10 ? "0" : "") + n;
  const _ev = ev;
  ev = (txt, lvl, page) => { const d = new Date(); LOG.unshift({ t: two2(d.getHours()) + ":" + two2(d.getMinutes()) + ":" + two2(d.getSeconds()), txt, lvl, page }); if (LOG.length > 40) LOG.length = 40; _ev(txt, lvl, page); };
  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const PGN = { "01": "전체", "02": "셀 투입", "03": "뚜껑 결합", "04": "측정 · 분류" };
  const bell = document.createElement("div"); bell.id = "bellw"; bell.hidden = true; document.body.appendChild(bell);
  function bellHtml() {
    const A = alarms().filter(a => a.lvl !== "info"), more = A.length - 5;
    return `<div class="bbox"><div class="bhd"><b>알림</b><span>${A.length ? `지금 알람 ${A.length}건` : "지금 알람 없음"}</span><button class="bx2">닫기</button></div>
      <div class="bcols"><div class="bcol"><h4>지금 알람</h4>${A.length ? A.slice(0, 5).map(a => `<div class="bal ${a.lvl === "stop" ? "st" : "wn"}"><div><b>${esc(a.txt)}</b><small>${esc(a.act)}</small></div>${a.page && a.page !== PN ? `<button class="bgo" data-p="${a.page}">${PGN[a.page] || ""} 화면</button>` : ""}</div>`).join("") + (more > 0 ? `<p class="bno">외 ${more}건</p>` : "") : `<p class="bno">없음</p>`}</div>
      <div class="bcol"><h4>기록 <i>이 화면을 켠 뒤</i></h4>${LOG.length ? LOG.slice(0, 13).map(e => `<div class="blg ${e.lvl === "warn" ? "wn" : ""}"><i>${e.t}</i><span>${esc(e.txt)}</span></div>`).join("") : `<p class="bno">아직 없음</p>`}</div></div></div>`;
  }
  let bellLast = "";
  function drawBell() { if (bell.hidden) return; const h = bellHtml(); if (h !== bellLast) { bellLast = h; bell.innerHTML = h; } }
  document.addEventListener("click", e => { if (e.target.closest && e.target.closest(".nbell, .bell")) { bell.hidden = false; bellLast = ""; drawBell(); tell({ ui: "open", key: "bell" }); } });
  bell.addEventListener("click", e => {
    const g = e.target.closest(".bgo");
    if (g) { bell.hidden = true; GO(g.dataset.p); return; }
    if (e.target.closest(".bx2") || e.target === bell) bell.hidden = true;
  });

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
    const pend = (S.screens && S.screens.pending) || [], lost = (S.screens && S.screens.lost) || [], k = pend.join(",") + "|" + lost.join(",");
    if (k === scrKey) return; scrKey = k; scr.className = "main";
    scr.innerHTML = pend.map(ip => `<div class="si">다른 패널 ${ip} 이 화면을 보는 중 · 버튼을 누르게 할까요?
      <button data-act="allow" data-ip="${ip}">허용</button><button data-act="deny" data-ip="${ip}" class="no">보기만</button></div>`).join("")
      + lost.map(ip => `<div class="si lost">패널 ${ip} 화면이 멈춤 · 그 패널에서 화면을 다시 열기</div>`).join("");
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
        tell({ bye: 1 });
        window.close();                                     // 키오스크로 연 창은 닫힘 (Edge)
        setTimeout(() => bye('화면을 닫으려면 <b>Alt + F4</b><br><small style="font-weight:400;font-size:18px">다시 열기: 바탕화면의 화면_… bat</small>'), 400);
      }
    }, 1000); };
  const qup = () => { clearTimeout(qtm); qb.classList.remove("holding"); if (Date.now() - qt < 1000 && qb.textContent === "종료") { qb.textContent = "1초"; setTimeout(() => qb.textContent = "종료", 1000); } };
  qb.addEventListener("pointerdown", qdown); qb.addEventListener("pointerup", qup); qb.addEventListener("pointerleave", () => { clearTimeout(qtm); qb.classList.remove("holding"); });
  qb.addEventListener("click", e => e.stopPropagation(), true);
  const placeQuit = () => { const h = document.querySelector(".pg:not([hidden]) .nhr, .nhr"); if (h && qb.parentElement !== h) h.appendChild(qb); };
  // ---- 긴급 정지 (모든 화면, 아래 버튼 줄 맨 오른쪽). 닿는 순간 보낸다 (길게 누르기 · 확인 없음) ----
  // 정말 섰는지 · 다시 돌리기 전에 할 일이 남았는지를 PLC에서 읽은 값으로 보여 주고, 할 일이 없으면 그 창에서 한 번에 다시 돌린다
  const sb = document.createElement("button"); sb.id = "estop"; sb.innerHTML = "<b>긴급 정지</b>";
  const sw = document.createElement("div"); sw.id = "esw"; sw.hidden = true; document.body.appendChild(sw);
  // win: "" 닫힘 · "stop" 정지 중 · "again" 다시 돌리기 (긴급 정지가 아닌데 '전체 시작' 을 막는 일이 있을 때도 씀)
  let stopSent = 0, stopErr = "", stopMin = false, stopHtml = "", offT = null, msg = "", win = "", goAt = 0, ranAt = 0;
  const placeStop = () => { const r = document.querySelector(".ubtns"); if (r && sb.parentElement !== r) r.appendChild(sb); };
  const stopPost = p => fetch(p, { method: "POST", headers: { "X-Panel": "1" } }).then(r => r.json());
  function drawStop() {
    placeQuit(); placeStop(); drawZones();
    const e = (S && S.estop) || { on: false, rows: [] }, lost = Date.now() - lastOk > 3000;
    if (!e.on && stopSent && Date.now() - stopSent > 3000) stopSent = 0;
    const on = e.on || !!stopSent || !!stopErr; setA(sb, "on", on ? "1" : "0"); setT(sb.firstChild, on ? "정지 중" : "긴급 정지");
    if (on) { win = "stop"; goAt = 0; } else { stopMin = false; if (win === "stop") win = goAt ? "again" : ""; }
    const run = e.rows.length > 0 && e.rows.every(r => r.st === "run" || (goAt && r.st === "off"));
    if (win === "again" && run) { if (!ranAt) ranAt = Date.now(); if (Date.now() - ranAt > 2500) { win = ""; goAt = 0; } } else ranAt = 0;
    const show = win && !(win === "stop" && stopMin);
    if (sw.hidden === !!show) sw.hidden = !show; if (!show) { stopHtml = ""; return; }
    const left = e.rows.filter(r => r.todo).length, bad = win === "stop" && (stopErr || lost), going = goAt && Date.now() - goAt < 6000;
    const line = r => r.st === "off" ? ["off", "연결 안 됨 · 현장에서 확인"] : r.st === "run" ? (win === "stop" ? ["bad", "아직 도는 중"] : ["ok", "도는 중"]) : r.todo ? [r.wait ? "wait" : "bad", r.todo] : ["ok", "멈춤"];
    const h = `<div class="ebox ${win}"><div class="eh"><b>${win === "stop" ? "긴급 정지" : going || run ? "다시 도는 중" : "다시 돌리기"}</b><button class="emin">${win === "stop" ? "화면 보기" : "닫기"}</button></div>` +
      (bad ? `<div class="ebad"><b>${stopErr ? "보내지 못했습니다" : "서버 응답 없음"}</b><span>현장 비상정지 버튼을 누르세요</span></div>` : "") +
      `<ul>${e.rows.map(r => { const [c, t] = line(r); return `<li data-s="${c}"><span>${r.name}</span><b>${t}</b></li>`; }).join("")}</ul>` +
      (win === "stop" ? `<p>R1 · R2 로봇 팔은 하던 동작을 끝까지 함 · 위험하면 현장 비상정지 버튼</p>` : "") +
      `<button class="eoff" data-do="restart"${left || bad || run || going ? " disabled" : ""}><b>전체 다시 돌리기</b><small>${msg || (left ? `먼저 할 일 ${left}가지` : run || going ? "보냄" : "1초 누르기")}</small></button>` +
      (win === "stop" ? `<button class="erel" data-do="release"${bad ? " disabled" : ""}>돌리지 않고 정지만 풀기 (1초)</button>` : "") + `</div>`;
    if (h !== stopHtml && !offT) { stopHtml = h; sw.innerHTML = h; }
  }
  sb.addEventListener("pointerdown", ev2 => { ev2.stopPropagation(); ev2.preventDefault();
    if (sb.dataset.on === "1" && !stopErr) { stopMin = false; drawStop(); return; }       // 이미 정지 중: 창만 다시 엶
    stopSent = Date.now(); stopErr = ""; stopMin = false; msg = ""; goAt = 0; drawStop();
    stopPost("/api/estop").then(r => { if (!r.ok) stopErr = r.msg || "거절"; else ev("긴급 정지 누름", "warn"); }).catch(() => { stopErr = "서버 응답 없음"; }).then(drawStop); });
  sb.addEventListener("click", ev2 => ev2.stopPropagation(), true);
  sw.addEventListener("pointerdown", ev2 => {
    if (ev2.target.closest(".emin")) { if (win === "stop") { stopMin = true; stopErr = ""; } else { win = ""; goAt = 0; } msg = ""; drawStop(); return; }
    const b = ev2.target.closest("[data-do]"); if (!b || b.disabled) return;
    b.classList.add("holding"); b.style.setProperty("--hold", "1000ms");
    offT = setTimeout(() => { offT = null; b.classList.remove("holding"); const go = b.dataset.do === "restart"; msg = "";
      if (go) goAt = Date.now();
      stopPost(go ? "/api/restart" : "/api/estop/off").then(r => { if (!r.ok) { msg = r.msg; goAt = 0; } else { stopSent = 0; stopErr = ""; if (S) S.estop.on = false; if (go && r.msg !== "보냄") msg = r.msg; ev(go ? "전체 다시 돌리기" : "긴급 정지만 풀음", "info"); if (!go) win = ""; else { win = "again"; goAt = Date.now(); } } })     // 답이 오는 동안 정지 중으로 그려지면서 goAt 이 지워졌을 수 있다
        .catch(() => { msg = "서버 응답 없음"; goAt = 0; }).then(() => { sig = ""; drawStop(); }); }, 1000);
  });
  const offUp = () => { if (offT) { clearTimeout(offT); offT = null; stopHtml = ""; } sw.querySelectorAll(".holding").forEach(b => b.classList.remove("holding")); };
  sw.addEventListener("pointerup", offUp); sw.addEventListener("pointercancel", offUp); sw.addEventListener("pointerleave", offUp);
  // '전체 시작': 먼저 할 일이 남았으면(예: 뚜껑 덮던 팩) 그냥 켜지 않고 같은 창으로 무엇을 할지 보여 준다
  const startF = CMD.start.f;
  CMD.start.f = async () => { if (S && S.estop && !S.estop.on && S.estop.rows.some(r => r.todo)) { win = "again"; goAt = 0; msg = ""; drawStop(); return; } return startF(); };

  // ---- 구간 정지 ↔ 재개: 버튼 하나. 지금 상태는 서버가 PLC 값으로 정해 준다 ----
  function drawZones() {
    for (const key in ZK) for (const b of document.querySelectorAll(`[data-key="${key}"]`)) {
      const st = ZS(key), lab = ZK[key].toUpperCase();
      setT(b.querySelector(".bl"), st === "run" ? `${lab} 정지` : st === "end" ? "끝나면 멈춤" : st === "off" ? `${lab} 연결 안 됨` : `${lab} 재개`);
      if (b.dataset.z !== st) { b.dataset.z = st; b.querySelector(".bi").innerHTML = I(st === "run" ? "hand" : st === "end" ? "clock" : "resume"); }
    }
  }
  setInterval(drawStop, 500);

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
{ const shut = /\[port closed\]/.test(p.error || ""), mute = /\[no answer\]/.test(p.error || "");      // 서버가 까닭을 가려 준다 (server.py PanelDriver)
      A.unshift({ id: "link_" + p.name, k: KOF[p.name], lvl: "warn", txt: `${p.label} PLC ${shut ? "포트 안 열림" : mute ? "대답 없음" : "연결 안 됨"}`,
        act: shut ? "PLC 오픈 설정 확인 · 전원과 랜선은 정상" : mute ? "PLC 전원 · 랜선 확인" : "랜선 · PLC 전원 · 패널 포트(오픈 설정) 확인", a: "", page: "01" }); }
    if (Date.now() - lastOk > 3000) A.unshift({ id: "srv", k: "r1", lvl: "stop", txt: "패널 서버 응답 없음", act: "패널 프로그램 확인", a: "", page: "01" });
    return A;
  };

  // ---- 자리마다 팔레트 · 지금 단계 (센서 · 로봇 단계 워드로만) ----
  const SEN = { r1: "r1.housing", v1: "v1.arrive", r2: "r2.front", v2: "r2.rear", ms: "vt.rear", r3: "main.front", out: "main.exit" };
  const RB_BUSY = { r1: "r1.robot_busy", r2: "r2.robot_busy", r3: "main.robot_busy" };
  const LOAD = { r1: "pe", v1: "pc", r2: "pc", v2: "pl", ms: "pl", r3: "pl", out: "pp" };
  // 비전 판정 (V4.1): 자리에 서 있는 팩의 판정은 PLC 값으로만 정한다. 전에는 'ok' 로 고정이라 NG 여도 PASS 로 보였음
  //   비전 1 = .140 D153, 비전 2 = .130 D155 (1 찍는 중 · 2 PASS · 3 NG · 4 비전 1 NG라 건너뜀). 팩이 떠날 때까지 유지되는 값이다
  //   완료 비트 M461 · M463 은 0.1초도 안 켜져 있어 화면이 놓친다 (12/22 실제 라인에서 확인)
  //   비전 1 NG 까닭은 고르지 않는다. 비전 2 까닭 = D257 (201 뚜껑 없음 · 202 들뜸 / 방향 · 그 밖은 까닭 모름)
  const VST = k => V(k === "v1" ? "v1.judge_state" : "r2.v2_state");
  const VR = k => { const s = VST(k); return s === 2 ? "ok" : s !== 3 ? "" : k === "v1" ? "ng" : { 201: "none", 202: "lift" }[V("r2.v2_ng_code")] || "ng"; };
  function verdict(k, p) {              // 완료가 켜져 있으면 지금 값, 새로 찍는 중이면 비움, 완료가 꺼진 뒤에는 이 팩이 떠날 때까지 마지막 값
    if (VR(k)) p.res = VR(k); else if (VST(k) === 1) p.res = "";
    p[k] = p.res || "";
  }
  function stepIx(k, steps, p) {
    const last = steps.length - 1;
    if (k === "r1") { const s = V("r1.state") || 0; return s === 0 ? 0 : s >= 5 ? last : Math.min(last - 1, 1 + (s - 1) * 3 + 1); }
    if (k === "r2") { const s = V("r2.rstep") || 0; return Math.min(last, s); }
    if (k === "v1") return p.res ? 3 : VST(k) === 1 ? 1 : 0;
    if (k === "v2") return p.res ? 3 : VST(k) === 1 ? 1 : 0;
    if (k === "ms") return B("vt.measured") ? Math.min(last, 3) : B("vt.cylinder") ? Math.min(last, 2) : 0;
    if (k === "r3") return B("main.robot_done") ? 5 : B("main.robot_busy") ? 3 : B("main.robot_start") ? 2 : 0;
    return 0;
  }
  function pallets() {
    const keep = {};
    for (const k of Object.keys(SEN)) {
      if (!B(SEN[k]) && !(RB_BUSY[k] && B(RB_BUSY[k]))) { if (L.st[k]) L.st[k].job = null; continue; }   // 센서가 안 잡혀도 로봇이 일하는 중이면 작업 중
      if (k === "v2" && VST("v2") === 4) { L.st.v2.job = null; continue; }       // 비전 1 NG 팩: 비전 2 를 안 거치고 지나감
      const old = L.st[k] && L.st[k].job, p = old ? old.p : { id: k, n: 0, mode: k === "out" ? "move" : "work", at: k, to: k, load: LOAD[k], cells: k === "r1" ? 0 : L.pt || 4, v1: "ok", v2: "ok", qr: [], qt: [], rot: [], conf: [], pt: L.pt || 4 };
      p.y = AT[k]; keep[k] = p;
      if (k === "out" || !STEPS[k]) continue;
      const steps = old ? old.steps : STEPS[k](p);
      if (k === "v1" || k === "v2") verdict(k, p);
      L.st[k].job = { p, steps, t0: L.T, i: stepIx(k, steps, p), frac: 0.5 };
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
    // 일어난 일 (올라가는 순간만)
    if (rise("r1.housing", B("r1.housing"))) { packN++; ev(`하우징 들어옴 (켠 뒤 ${packN}번째)`, "info", "02"); }
    if (rise("v1.res", !!VR("v1"))) { const ok = VR("v1") === "ok"; L.v1last = { n: packN, res: ok ? "ok" : "ng", t: L.T }; L.v1h.push({ n: packN, r: ok ? "ok" : "ng", conf: 1, ms: 0 }); L.v1h = L.v1h.slice(-12);
      if (!ok) ev("비전 1 NG", "warn", "02"); }
    if (rise("v2.skip", VST("v2") === 4)) { L.v2last = null; L.v2h = []; }
    if (rise("v2.res", !!VR("v2"))) { const r = VR("v2"), ok = r === "ok"; L.v2last = { n: packN, res: r, t: L.T }; L.v2h.push({ n: packN, r, lift: null, fill: null }); L.v2h = L.v2h.slice(-12);
      if (!ok) ev("비전 2 NG", "warn", "03"); }
    if (rise("vt.measured", B("vt.measured")) && V("vt.voltage") != null) { const v = V("vt.voltage") / 1000;   /* .120 래더 12-21: MOV D802(ESP32 mV) → D158 → mV (예전 번지표의 0.01 V 아님) */ L.lastV = { n: packN, v, t: L.T }; L.volts.push({ n: packN, v, t: L.T }); L.volts = L.volts.slice(-12); L.stc.ms++; }
    const fin = (n, k) => rise(n + ".fin", V(n + ".robot_busy") === 0) && !B(n + ".robot_error");      // DONE 비트도 짧아서 놓친다 → 하던 일(BUSY)이 에러 없이 끝난 순간
    if (fin("main")) { const j = V("main.judge") || 0, b = JK[j];
      L.hist.unshift({ n: packN, j, v: L.lastV ? L.lastV.v : null }); L.hist.length = Math.min(L.hist.length, 10);
      L.cnt.done++; if (b) L.cnt[b === "g6" ? "ok" : b]++; }
    if (fin("r1")) L.stc.r1++;
    if (fin("r2")) L.stc.r2++;
    for (const a of S.alarms) if (rise("al:" + a.tag, true)) ev(a.text, a.lv === "a" ? "warn" : "info", a.page);
    for (const k of Object.keys(prev)) if (k.startsWith("al:") && !S.alarms.some(a => "al:" + a.tag === k)) prev[k] = false;
    pallets();
  }

  // 서버가 값에 표시(sig)를 붙여 준다. 같은 표시를 보내면 서버는 {"same":1} 만 답한다 → 읽기 · 그리기를 건너뜀
  let polling = false, sig = "", dirty = true, lastDraw = 0, lastTick = Date.now();
  const draw = () => {
    const now = Date.now();
    if (!dirty && now - lastDraw < 1000) return;
    if (!L.run.line) L.down += (now - lastTick) / 1000;
    lastTick = now; dirty = false; lastDraw = now; L.T = nowT();
    REDRAW(); placeQuit(); drawMan(); drawBell();
  };
  const _redraw = REDRAW; REDRAW = () => { lastDraw = Date.now(); dirty = false; _redraw(); };   // 누른 직후 그리기는 그대로
  async function poll() {
    if (polling) return;                 // 앞 요청이 안 끝났으면 쌓지 않음
    polling = true;
    const ac = window.AbortController ? new AbortController() : null, to = ac && setTimeout(() => ac.abort(), 2500);
    try {
      const r = await fetch("/api/state" + (sig ? "?sig=" + sig : ""), { cache: "no-store", signal: ac ? ac.signal : undefined }), d = await r.json(); lastOk = Date.now();
      if (!d.same) { S = d; sig = d.sig || ""; apply(); screensUi(); dirty = true; }
      if (document.body.classList.contains("off")) { document.body.classList.remove("off"); dirty = true; }
    } catch (e) { if (Date.now() - lastOk > 3000 && !document.body.classList.contains("off")) { document.body.classList.add("off"); sig = ""; dirty = true; } }
    finally { if (to) clearTimeout(to); polling = false; }
    draw(); camTick(); drawStop();                        // 새 사진 · 정지 상태는 다음 박자를 기다리지 않고 바로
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

  // ---- 카메라 칸: 판정 순간의 사진 한 장 (V4.2). 서버(shots.py)가 PLC 완료 신호를 보고 받아 두면 번호가 바뀐다 → 그때만 받아서 그린다 ----
  // <img> 로 넣으면 브라우저가 지나간 사진을 계속 쥐고 있다 (1,000장 · 약 300 MB). 캔버스에 그리고 바로 버린다
  const CAMST = { q: "QR", v1: "V1", r2: "R2", v2: "V2" }, ROBO = {};
  window.ROBOT = ROBO;                                   // 로봇 관절 · 위치 (움직이는 중인지)
  function camBoxes() { return [...document.querySelectorAll(".tcam")].map(e => ({ e, st: CAMST[[...e.classList].find(c => CAMST[c])] })).filter(x => x.st); }
  const setA = (e, k, v) => { if (e.dataset[k] !== v) e.dataset[k] = v; };
  const setT = (e, t) => { if (e.textContent !== t) e.textContent = t; };
  function camTick() {
    const all = (S && S.shots) || {};
    for (const { e, st } of camBoxes()) {
      const v = e.querySelector(".tcv"), x = all[st] || { n: 0, st: "off" }; if (!v || v.offsetParent === null) continue;
      let cv = v.querySelector("canvas.shot"), nb = v.querySelector(".nocam");
      if (!cv) { cv = document.createElement("canvas"); cv.className = "shot"; v.appendChild(cv); nb = document.createElement("span"); nb.className = "nocam"; v.appendChild(nb); }
      if (x.n && cv._n !== x.n && !cv._busy) shotGet(v, cv, st, x.n);
      const d = new Date(x.t * 1000), at = x.n ? `${two2(d.getHours())}:${two2(d.getMinutes())}:${two2(d.getSeconds())}` : "";
      setA(v, "shot", x.st === "off" ? "off" : x.st === "ok" ? "ok" : x.st === "late" ? "late" : "wait");
      setT(nb, x.st === "off" ? "카메라 연결 전" : x.st === "wait" ? "찍는 중" : x.st === "get" ? "사진 받는 중" : x.st === "late" ? "사진 안 옴" : at || "첫 사진 기다림");
    }
  }
  function shotGet(v, cv, st, n) {
    cv._busy = true;
    fetch(`/api/shot/${st}.jpg?n=${n}`, { cache: "no-store" }).then(r => r.ok ? r.blob() : Promise.reject()).then(b => createImageBitmap(b)).then(m => {
      const W = v.clientWidth, H = v.clientHeight, k = Math.min(W / m.width, H / m.height), w = Math.round(m.width * k), h = Math.round(m.height * k);
      if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
      const g = cv.getContext("2d", { alpha: false }); g.imageSmoothingQuality = "high"; g.fillStyle = "#1b2027"; g.fillRect(0, 0, W, H);
      g.drawImage(m, (W - w) >> 1, (H - h) >> 1, w, h); m.close(); cv._n = n;
    }).catch(() => {}).then(() => { cv._busy = false; });
  }
  let roboBusy = false;
  async function robotTick() {
    const have = (S && S.st && S.st.robots) || {};
    if (!Object.keys(have).some(n => have[n].ok)) { for (const n in ROBO) delete ROBO[n]; return; }
    if (roboBusy) return; roboBusy = true;
    try { const r = await fetch("/api/robots", { cache: "no-store" }), all = r.ok ? await r.json() : {};
      for (const n of ["R1", "R2", "R3"]) {
        const x = all[n]; if (!x) { delete ROBO[n]; continue; }
        const o = ROBO[n], q = x.q, oq = o && o.robot && o.robot.q, d = { robot: x, grip: x.grip, movedAt: o && o.movedAt || 0 };
        if (q && oq && q.some((v, i) => Math.abs(v - oq[i]) > 0.3)) { d.movedAt = Date.now(); dirty = true; }   // 관절이 0.3도 넘게 바뀜 = 움직이는 중
        ROBO[n] = d; }
    } catch (e) {} finally { roboBusy = false; }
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
  setInterval(camTick, 250); setInterval(robotTick, 1000);

  // ---- 창 크기 다시 보기: 전체 화면으로 커질 때 브라우저가 알림(resize)을 빠뜨려도 1초 안에 다시 맞춘다 ----
  setInterval(() => { if (fit.w !== window.innerWidth || fit.h !== window.innerHeight) fit(); if (window.scrollY || window.scrollX) window.scrollTo(0, 0); }, 1000);

  // ---- 깜빡임 (V4.1): CSS 움직임으로 하면 1초에 두 번만 바뀌어도 브라우저가 계속 다시 그린다 → 0.5초마다 표시(bk)만 켜고 끈다 ----
  let bk = false;
  setInterval(() => { bk = !bk; document.querySelectorAll(".rbl.ol.on[data-s=alarm],.rbl.ol.on[data-s=stop],.stw.r.on,.npts[data-s=need]").forEach(e => e.classList.toggle("bk", bk)); }, 500);

  // ---- 패널 자기 보고 (1분에 한 번): 이 패널의 메모리 · 켠 시간을 서버가 logs/screens-날짜.jsonl 에 적는다 ----
  // 패널에서 직접 잰 값이라, 메모리가 실제로 느는지 · 멈춘 패널이 있는지를 서버 PC에서 볼 수 있다
  function tell(d) { try { fetch("/api/client", { method: "POST", keepalive: true, headers: { "X-Panel": "1", "Content-Type": "application/json" }, body: JSON.stringify(d) }).catch(() => {}); } catch (e) {} }
  const loads = (() => { try { const n = +(sessionStorage.getItem("loads") || 0) + 1; sessionStorage.setItem("loads", n); return n; } catch (e) { return 0; } })();
  const report = () => { const m = performance.memory || {};
    tell({ page: (new URLSearchParams(location.hash.slice(1))).get("p") || "", up_s: Math.round(performance.now() / 1000), loads,
      heap_mb: m.usedJSHeapSize ? +(m.usedJSHeapSize / 1048576).toFixed(1) : 0, limit_mb: m.jsHeapSizeLimit ? Math.round(m.jsHeapSizeLimit / 1048576) : 0,
      nodes: document.getElementsByTagName("*").length, mem_gb: navigator.deviceMemory || 0, cores: navigator.hardwareConcurrency || 0,
      w: innerWidth, h: innerHeight, ua: navigator.userAgent.replace(/^.*?(Edg|Chrome)\//, "$1/").slice(0, 60) }); };
  setTimeout(report, 5000); setInterval(report, 60000);
})();
