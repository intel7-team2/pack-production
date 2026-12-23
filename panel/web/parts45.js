// ===== V4.5 화면 부품 (12-23) =====
// 시안 12 의 새 형식(n) 화면 배치와 부품을 여기서 다시 정한다. 값은 live.js 가 L 과 LV 에 넣어 준다.
// 정한 것
//   자리   아래 줄 오른쪽 세 개는 네 화면 모두 같은 자리 · 같은 크기: [R# 정지 · 이어서] [알람 리셋] [긴급 정지]
//   색     초록 정상 · 파랑 지금 하는 것 · 노랑 지금 눌러야 할 것 · 주황 한 번 더 누르면 바로 섬 · 빨강 알람 · NG · 회색 쉬는 중 / 끊김
//   말     판정은 어디서나 OK · NG (R-NG · F-NG). 사람이 알리는 버튼은 '~ 했음', 시키는 버튼은 '이어서 · 정지 …'. 1초 눌러야 하는 버튼에는 '1초' 라고 적는다
//   끊김   PLC 가 끊기면 그 값을 쓰는 칸을 흐리게 하고 '끊김' 을 붙인다 (멈춘 값을 지금 값으로 보지 않게)
const LV = { look: {}, off: {}, zones: {}, all: "", need: {}, stopped: false, rest: false, lost: false, boxLast: null };
Object.assign(JN, { 111: "6P OK", 112: "F-NG", 113: "R-NG" }); Object.assign(JK, { 112: "fng", 113: "rng" }); BOXN.g6 = "6P OK";
Object.assign(STW, { work: "작업 중", come: "오는 중", idle: "기다림", alarm: "멈춤", stop: "세워 둠", warn: "확인" });
Object.assign(IC, { link: '<path d="M9 15l6-6M8 11l-2 2a3.5 3.5 0 0 0 5 5l2-2M16 13l2-2a3.5 3.5 0 0 0-5-5l-2 2"/>', hold: '<circle cx="12" cy="12" r="8"/><path d="M12 7.5V12l3 2"/>' });
const PLC_OF = { in: "r1", r1: "r1", v1: "v1", r2: "r2", v2: "r2", ms: "vt", r3: "main", out: "main" }, isOff = k => LV.lost || !!LV.off[PLC_OF[k] || k];
const pill = (t, c) => `<span class="pl45 ${c || ""}">${t}</span>`, okng = r => r === "ok" ? pill("OK", "ok") : r === "rng" ? pill("R-NG", "wn") : r ? pill(r === "fng" ? "F-NG" : "NG", "ng") : pill("–", "");
const lastJ = k => { const h2 = (LV.look.judge || {})[k] || []; return h2[h2.length - 1] || null; };
// 그 칸의 PLC 가 끊기면 흐리게 + '끊김'
const offMark = (e, ...ks) => { const on = ks.some(isOff) ? "1" : ""; if ((e.dataset.off || "") !== on) e.dataset.off = on; };

// ---------- 지금 무엇을 하나 ----------
const VOLT = { "": ["off", "팩 기다리는 중", -1], in: ["in", "팩 들어오는 중", 0], down: ["in", "탐침 내리는 중", 1], meas: ["in", "재는 중", 2], done: ["ok", "다 쟀음", 3], out: ["ok", "분류로 보내는 중", 3], skip: ["off", "앞에서 NG · 재지 않음", -1], off: ["off", "연결 기다리는 중", -1] };
const volt = () => VOLT[LV.look.volt || ""] || VOLT[""];
stState = function (k) {
  const J = L.st[k].job, a = alarmsOf(k), z = (LV.zones[k] || {}).st;
  if (LV.stopped && !LV.rest || isOff(k) || a.some(x => x.lvl === "stop")) return "alarm";
  if (z === "stop" || LV.rest) return "stop";
  if (k === "ms") return ["in", "down", "meas", "done", "out"].includes(LV.look.volt) ? "work" : "idle";
  if (J) { (L.wk = L.wk || {})[k] = Date.now(); return "work"; }
  const RO = window.ROBOT && window.ROBOT[k.toUpperCase()];
  return RO && Date.now() - (RO.movedAt || 0) < 2500 || L.wk && Date.now() - (L.wk[k] || 0) < 1500 ? "work" : "idle";
};
// 라인 그림의 꼬리표: 자리마다 짧은 말 하나. 색이 '작업 중' 이면 말도 하는 일을 말한다
val = function (k) {
  if (isOff(k)) return { t: "끊김", tone: "ng" };
  const J = L.st[k].job, st = stState(k), s = curStep(k);
  if (k === "v1" || k === "v2") { const r = J ? J.p.res && (J.p.res === "ok" ? "ok" : "ng") : (lastJ(k) || {}).r; return J && !r ? { t: "찍는 중", tone: "" } : r ? { t: r === "ok" ? "OK" : "NG", tone: r === "ok" ? "ok" : "ng" } : { t: "–", tone: "" }; }
  if (k === "ms") { if (LV.look.volt === "meas" || LV.look.volt === "down") return { t: "재는 중", tone: "" }; const x = L.lastV; return x ? { t: x.v.toFixed(2) + " V", tone: x.ok === false ? "ng" : "ok" } : { t: "–", tone: "" }; }
  if (LV.stopped) return { t: "정지", tone: "" };
  const z = (LV.zones[k] || {}).st; if (["fault", "halt", "error"].includes(z)) return { t: "멈춤", tone: "ng" }; if (z === "stop") return { t: "세워 둠", tone: "" };
  if (!J) return { t: st === "work" ? "돌아오는 중" : "기다림", tone: "" };
  if (k === "r1") return { t: `셀 ${J.p.cells || 0}/${SLOT.length}`, tone: "" };
  if (k === "r2") return { t: ["뚜껑 찾기", "뚜껑 찾기", "집기", "옮기기", "맞추기", "붙이기", "돌아오는 중"][Math.min(6, J.i)] || "작업 중", tone: "" };
  if (k === "r3") return { t: J.p.j ? `${BOXN[JK[J.p.j]] || ""} 상자로` : "팩 도착", tone: "" };
  return { t: "", tone: "" };
};
nowOf = function (k) {
  const J = L.st[k].job, al = alarmsOf(k).find(a => a.lvl === "stop"), z = (LV.zones[k] || {}).st, s = curStep(k);
  if (isOff(k)) return ["al", "PLC 가 끊겼음"];
  if (LV.stopped) return LV.rest ? ["off", "라인을 세워 두었음"] : ["al", "라인이 정지해 있음"];
  if (al) return ["al", al.txt];
  if (z === "stop") return ["off", "세워 둠"];
  if (k === "ms") return volt().slice(0, 2);
  if (!J) return ["off", k === "r1" ? "하우징 기다리는 중" : "팩 기다리는 중"];
  if (k === "r1") {
    if (J.p.in && J.p.in.every(Boolean)) return ["ok", "다 넣었음 · 비전 1 로"];
    const [c, g] = SLOT[s && s.c] || [], ph = LV.look.r1; if (!s || s.k === "arr") return ["in", "하우징 도착"];
    return ["in", ph === "scan" ? `${c}칸 셀의 QR 읽는 중` : ph === "back" ? "QR 을 못 읽어 다시 하는 중" : ph === "pick" ? `${g} 셀 집는 중 → ${c}칸` : `${c}칸에 ${g} 셀 넣는 중`];
  }
  if (k === "r2") return ({ arr: ["in", "팩 도착"], find: ["in", "카메라로 뚜껑 찾는 중"], pick: ["in", "뚜껑 집는 중"], move: ["in", "팩 위로 옮기는 중"], align: ["in", "카메라로 맞추는 중"], press: ["in", "눌러 붙이는 중"], done: ["ok", "붙였음 · 돌아오는 중"], rel: ["ok", "비전 2 로 보내는 중"] })[s && s.k] || ["in", "작업 중"];
  if (k === "r3") { const b = BOXN[JK[J.p.j]]; if (!J.busy) return ["in", b ? "판정 받음 · 곧 집음" : "팩 도착 · 판정 기다림"];
    return LV.look.r3 === "put" ? ["ok", "놓고 돌아오는 중"] : LV.look.r3 === "hold" ? ["in", "옮기는 중"] : ["in", "팩 집는 중"]; }
  return ["off", ""];
};
stepV = (f => k => { if (k !== "r3") return f(k); const J = L.st.r3.job; return !J ? 0 : !J.busy ? (J.p.j ? 1 : 0) : LV.look.r3 === "put" ? 3 : 2; })(stepV);
runState = function () { const A = alarms(); if (LV.lost) return ["끊김", "alarm"]; if (LV.stopped) return ["정지", "stop"]; if (A.some(a => a.lvl === "stop")) return ["알람", "alarm"]; if (!L.run.any) return ["정지", "stop"]; if (A.some(a => a.lvl === "warn")) return ["주의", "warn"]; return ["가동", "run"]; };

// ---------- 알람 줄: 무슨 일 · 무엇을 하면 되나 · 다른 알람 수. 누르면 알림 창 ----------
AlarmMini = function (pn) {
  const e = h("button", "alm"); e.addEventListener("click", () => document.dispatchEvent(new CustomEvent("bell")));
  e.update = () => { const mine = alarms().filter(a => pn === "01" || a.page === pn || a.page === "*"), hot = mine.filter(a => a.lvl !== "info"), a = hot[0] || mine[0], more = nAl() - (hot.length ? 1 : 0);
    e.dataset.s = a ? a.lvl : "ok";
    setH(e, (a ? `${I(a.lvl === "info" ? "hand" : "warn")}<span><b>${a.txt}</b>${a.act ? `<small>${a.act}</small>` : ""}</span>` : `${I("check")}<span><b>정상</b></span>`) + (more > 0 ? `<em>${a && a.lvl !== "info" ? "외 " : "다른 화면 "}${more}건</em>` : "")); };
  return e;
};
ZoneStrip = function (pn, U) {
  const i = ["02", "03", "04"].indexOf(pn), e = div("zs"), ks = [["r1", "v1"], ["r2", "v2"], ["ms", "r3"]][i];
  e.innerHTML = `<div class="zsn"><i>${i + 1}</i><b>${["셀 투입", "뚜껑 결합", "측정 · 분류"][i]}</b><span class="zsp"></span></div>`; add(U, e, AlarmMini(pn));
  U.push(() => { const st = zoneState(ks), c = e.querySelector(".zsp"); c.dataset.s = st; const t = ks.some(isOff) ? "끊김" : LV.stopped ? "정지" : STW[st]; if (c.textContent !== t) c.textContent = t; });
  return e;
};

// ---------- 아래 버튼 줄 ----------
// [이름, 글자, 그림, 1초인가]. 오른쪽 세 자리는 늘 같다
const ROW45 = {
  "01": [["start", "전체 시작", "play", 1], ["stop", "전체 정지", "stop", 0], ["toinit", "처음 상태로", "home", 0], ["manual", "수동 조작", "hand", 0]],
  "02": [["trayP", "+ 트레이 채웠음", "tray", 1], ["trayM", "− 트레이 채웠음", "tray", 1]],
  "03": [],
  "04": [["okEmpty", "OK 상자 비웠음", "box", 1], ["fngEmpty", "F-NG 상자 비웠음", "box", 1], ["palPut", "빈 팔레트 놓았음", "pallet", 1]],
};
const btn45 = (key, label, icon, hold) => { const b = h("button", "btn"); b.dataset.key = key; b.dataset.a = (CMD[key] || {}).a || "";
  b.innerHTML = `<span class="bi">${I(icon)}</span><span class="bl">${label}</span><span class="bh">${hold ? "1초" : ""}</span>`; b.addEventListener("click", () => { const c = CMD[key]; if (c && cmdOk(key)) c.f(); }); return b; };
BtnRowU = function (pn, U) {
  const row = div("ubtns"), zone = { "02": "z_r1", "03": "z_r2", "04": "z_r3" }[pn];
  const put = (b, key, w) => { if (w) b.style.flex = `0 0 ${w}px`; row.appendChild(b); U.push(() => { b.classList.toggle("need", !!LV.need[key]); b.classList.toggle("dis", !cmdOk(key)); }); };
  if (pn === "03") { const t = div("bnote", `${I("cam")}<span>뚜껑을 채우면 R2 카메라가 저절로 셉니다</span>`); row.appendChild(t); }
  for (const [key, lab, ic, hd] of ROW45[pn]) put(btn45(key, lab, ic, hd), key);
  if (zone) put(btn45(zone, "", "hand", 0), zone, 176);
  put(btn45("reset", "알람 리셋", "reset", 0), "reset", 144);
  return row;                                                  // 긴급 정지(172)는 live.js 가 맨 오른쪽에 붙인다
};

// ---------- 카메라 두 칸 (02 · 03): 이름 · 지금 하는 일이나 직전 판정 · 사진 자리(live_cam.js 가 그림) ----------
CamSlots = function (pn) {
  const A = pn === "02" ? [["q", "QR 카메라"], ["v1", "비전 1"]] : [["r2", "R2 카메라"], ["v2", "비전 2"]], e = div("cam45");
  e.innerHTML = A.map(([c, t]) => `<div class="cs45"><div class="ch45">${I("cam")}<b>${t}</b><span class="cj45"></span></div><div class="tcam ${c}"><div class="tcv"></div></div></div>`).join("");
  const S2 = [...e.children];
  e.update = () => S2.forEach((w, i) => { const c = A[i][0], v = c === "v1" || c === "v2", off = LV.lost || isOff(c === "q" ? "r1" : c), now = !off && (c === "q" ? LV.look.r1 === "scan" : c === "r2" ? !!(L.st.r2.job && L.st.r2.job.busy) : judging(c)), last = v && lastJ(c);
    w.classList.toggle("act", now); setH(w.querySelector(".cj45"), off ? "" : now ? pill(c === "q" ? "읽는 중" : c === "r2" ? "보는 중" : "찍는 중", "in") : last ? okng(last.r) : ""); });
  return e;
};
// 단계: 네 화면이 같은 모양. dn 끝남 · on 지금 (i = 지금 단계, 없으면 -1)
const steps45 = (A, i) => A.map((t, n) => `<span class="${n < i ? "dn" : n === i ? "on" : ""}">${n < i ? I("check") : ""}${t}</span>`).join("");

// ---------- 02 셀 투입 ----------
TrayGrid = function (pol) {
  const e = h("div", "tgrid " + (pol === "p" ? "p" : "m"));
  e.innerHTML = `<div class="tgh"><b>${pol === "p" ? "+" : "−"} 트레이</b><span class="tgn"></span></div><div class="tgg">${[13, 14, 15, 16, 9, 10, 11, 12, 5, 6, 7, 8, 1, 2, 3, 4].map(n => `<i data-n="${n}">${n}</i>`).join("")}</div>`;
  const T = [...e.querySelectorAll(".tgg i")];
  e.update = () => { const left = L.tray[pol], nx = 17 - left; setH(e.querySelector(".tgn"), `<b>${left}</b> / 16`);
    T.forEach(t => { const n = +t.dataset.n, c = n === nx && left > 0 ? "f nx" : n >= nx ? "f" : ""; if (t.className !== c) t.className = c; }); e.dataset.s = left <= 0 ? "alarm" : left <= 2 ? "warn" : ""; };
  return e;
};
// 최근 판정 다섯 (오른쪽이 방금)
const hist5 = k => `<span class="h5">${((LV.look.judge || {})[k] || []).length ? "<small>최근</small>" : ""}${((LV.look.judge || {})[k] || []).map((x, i, a) => `<i class="${x.r === "ok" ? "ok" : x.r === "rng" ? "wn" : "ng"}${i === a.length - 1 ? " now" : ""}">${I(x.r === "ok" ? "check" : "x")}</i>`).join("")}</span>`;
const judging = k => { const J = L.st[k].job; return !!J && !J.p.res; };
V1Result = function () {
  const e = div("vres");
  e.update = () => { offMark(e, "v1"); const last = lastJ("v1"), now = judging("v1"), r = now ? "" : last ? last.r : "", N = SLOT.length;
    e.dataset.s = now ? "in" : r === "ok" ? "ok" : r === "rng" ? "wn" : r ? "al" : "off";
    setH(e, `<div class="vrh">${I("cam")}<b>비전 1 판정</b>${hist5("v1")}</div><div class="vrb"><b class="vrv">${now ? "찍는 중" : r === "ok" ? "OK" : r ? "NG" : "–"}</b><ul class="vrk">` +
      [["ok", "check", `셀 ${N}개 · 방향 맞음`, "뚜껑 결합으로"], ["rng", "x", "셀이 빠짐", "R-NG · 리워크"], ["fng", "x", "셀 방향이 반대이거나 못 알아봄", "F-NG"]].map(([k, ic, a, b]) => `<li class="${r === k ? "on " + k : ""}">${I(ic)}<span>${a}</span><em>${b}</em></li>`).join("") + `</ul></div>`); };
  return e;
};

// ---------- 03 뚜껑 결합 ----------
V2Result = function () {
  const e = div("vres"), K = { ok: [1, 1, 1, 1], 201: [0, 2, 2, 2], 202: [1, 0, 0, 2] };
  e.update = () => { offMark(e, "v2"); const last = lastJ("v2"), now = judging("v2"), r = now ? "" : last ? last.r : "", C = r === "ok" ? K.ok : r ? K[last.code] || [2, 2, 2, 2] : [2, 2, 2, 2];
    e.dataset.s = now ? "in" : r === "ok" ? "ok" : r ? "al" : "off";
    setH(e, `<div class="vrh">${I("cam")}<b>비전 2 판정</b>${hist5("v2")}</div><div class="vrb"><b class="vrv">${now ? "찍는 중" : r === "ok" ? "OK" : r ? "NG" : "–"}</b><ul class="vrc">` +
      ["뚜껑 있음", "방향", "들뜸 없음", "기울기"].map((n, i) => `<li class="${["al", "ok", ""][C[i]]}">${C[i] === 2 ? "<i>–</i>" : I(C[i] ? "check" : "x")}<span>${n}</span></li>`).join("") + `</ul></div>`); };
  return e;
};
// 뚜껑 상자: 실물 그대로 네 귀퉁이에 4셀 뚜껑, 가운데에 6셀 뚜껑. 집는 순서 1 뒤왼 · 2 뒤오 · 3 앞오 · 4 앞왼. st: f 있음 · e 빔 · nx 다음에 집을 것 · q 모름
const lid45 = (x, y, w, hh, st, n, dim) => { const cx = x + w / 2, cy = y + hh / 2;
  return `<g class="ld45 ${st}${dim ? " dim" : ""}"><rect x="${x}" y="${y}" width="${w}" height="${hh}" rx="8"/>` + (st === "e" || st === "q" ? `<text x="${cx}" y="${cy + 6}">${st === "q" ? "?" : "빔"}</text>` :
    `<circle cx="${cx - 11}" cy="${cy + 4}" r="5.5"/><circle cx="${cx + 11}" cy="${cy + 4}" r="5.5"/><text x="${cx - 11}" y="${cy - 7}" class="p">+</text><text x="${cx + 11}" y="${cy - 7}" class="m">−</text>`) +
    (n ? `<circle cx="${x + 1}" cy="${y + 1}" r="10" class="no"/><text x="${x + 1}" y="${y + 6}" class="nt">${n}</text>` : "") + `</g>`; };
function magSvg(W, H, small) {
  const D = LV.look.lids, six = L.pt === 6, S = D ? D.seat : null, nx = S && !six ? S.indexOf(1) : -1, w = W * .3, hh = H * .35, p = small ? 6 : 14, cw = W * .29, ch = H * .34;
  let g = `<rect x="1" y="1" width="${W - 2}" height="${H - 2}" rx="12" class="mt45"/>`;
  g += MAGPOS.map(([c, r], i) => lid45(c ? W - w - p : p, r ? H - hh - p : p, w, hh, !S ? "q" : !S[i] ? "e" : i === nx ? "nx" : "f", small ? 0 : i + 1, six)).join("");
  return `<svg class="mg45${small ? " sm" : ""}" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${g}${lid45((W - cw) / 2, (H - ch) / 2, cw, ch, !D ? "q" : D.six ? (six ? "nx" : "f") : "e", 0, !six)}</svg>`;
}
MagInfo = function () {
  const e = div("mgi45");
  e.update = () => { const D = LV.look.lids, six = L.pt === 6, n4 = D ? D.seat.reduce((a, b) => a + b, 0) : null, n6 = D ? D.six : null, nx = D && !six ? D.seat.indexOf(1) : -1;
    const row = (t, v, mx, on) => `<div class="lr45${on ? " on" : ""}" data-s="${on && v === 0 ? "al" : on && v === 1 && mx > 1 ? "wn" : ""}"><span>${t}</span><b>${v == null ? "?" : v}<small> / ${mx}</small></b><u>${Array.from({ length: mx }, (_, i) => `<i class="${v != null && i < v ? "f" : ""}"></i>`).join("")}</u></div>`;
    setH(e, magSvg(292, 182) + `<div class="lc45">${row("4셀 뚜껑", n4, 4, !six)}${row("6셀 뚜껑", n6, 1, six)}<p>${D ? six ? (n6 ? "다음: 가운데" : "가운데에 6셀 뚜껑 놓기") : nx >= 0 ? `다음: ${nx + 1}번` : "네 귀퉁이에 뚜껑 놓기" : "R2 카메라가 아직 안 보임"}</p></div>`); };
  return e;
};

// ---------- 지금 팩 (02 · 03) ----------
PackCard = function (k) {
  const e = h("section", "nc pk2 pk-" + k);
  e.innerHTML = `<div class="gh"><span class="gi">${I("box")}</span><b>지금 팩</b><span class="pkn"></span><span class="ghr"></span></div><div class="tnow"></div><div class="pkb"><div class="pkd"></div><dl class="pki"></dl></div><div class="st45"></div>`;
  const tp = TestPad(k), ms = modeSeg(k, e); e.querySelector(".ghr").appendChild(ms); e.appendChild(tp);
  const row = (a, b) => `<div><dt>${a}</dt><dd>${b}</dd></div>`;
  e.update = () => { const test = !!TMODE[k]; offMark(e, k); e.dataset.mode = test ? "test" : "run"; ms.querySelectorAll("button").forEach(b => b.classList.toggle("on", (b.dataset.m === "test") === test));
    const N = SLOT.length;
    if (k === "r1") { const [, n] = pkTop(); setH(e.querySelector(".pkn"), `${ptGlyph(N)}<b>${n}</b> / ${N}`); } else setH(e.querySelector(".pkn"), ptGlyph(L.pt));
    if (test) { tp.update(); return; }
    const [tn, tx] = nowOf(k), tw = e.querySelector(".tnow"); setH(tw, `${ICN(tn)}<b>${tx}</b>`); tw.className = "tnow " + tn;
    const v1 = lastJ("v1");
    if (k === "r1") {
      const [svg, n, v, J] = pkTop(), nx = J && n < N && v >= 1 && v <= N ? SLOT[v - 1] : null;
      setH(e.querySelector(".pkd"), svg); setH(e.querySelector(".pki"), row("다음 칸", nx ? `${nx[0]} ${nx[1]}` : "–") + row("직전 팩", okng(v1 && v1.r)));
      setH(e.querySelector(".st45"), SLOT.map(([c, pm], i) => { const got = J && J.p.in ? J.p.in[i] : 0; return `<span class="${got ? "dn" : J && v === i + 1 ? "on" : ""}">${got ? I("check") : ""}${c} ${pm}</span>`; }).join(""));
    } else {
      const J = L.st.r2.job, v = stepV("r2"), six = L.pt === 6, st = !J ? 0 : Math.min(Math.max(v, 1), 6), D = LV.look.lids, nx = D ? (six ? (D.six ? "가운데" : "없음") : D.seat.indexOf(1) >= 0 ? D.seat.indexOf(1) + 1 + "번" : "없음") : "?";
      setH(e.querySelector(".pkd"), pkSide(st, six));
      setH(e.querySelector(".pki"), row("비전 1", J ? okng("ok") : pill("–")) + row("R2 손", L.r2hold ? "뚜껑 잡음" : "비었음") + row("다음 뚜껑", nx));
      setH(e.querySelector(".st45"), steps45(["찾기", "집기", "옮기기", "맞추기", "붙이기"], st - 1));
    } };
  return e;
};

// ---------- 04 전압 · R3 ----------
VoltCard3 = function (o = {}) {
  const e = h("section", "nc vc3 wide");
  e.innerHTML = `<div class="gh"><span class="gi">${I("bolt")}</span><b>전압 측정</b><span class="ghr"></span></div><div class="tnow"></div><div class="v3b"><div class="v3g"></div><div class="st45 v"></div></div>`;
  const tp = TestPad("ms"), ms = modeSeg("ms", e); e.querySelector(".ghr").appendChild(ms); e.appendChild(tp);
  e.update = () => { const test = !!TMODE.ms, ph = LV.look.volt || ""; offMark(e, "ms"); e.dataset.mode = test ? "test" : "run"; ms.querySelectorAll("button").forEach(b => b.classList.toggle("on", (b.dataset.m === "test") === test));
    if (test) { tp.update(); return; }
    const [tn, tx] = nowOf("ms"), x = L.lastV, live = ph === "meas" || ph === "down", i = volt()[2];
    setH(e.querySelector(".v3g"), vGauge(o.gw, o.gh, live ? "재는 중" : x ? x.v : null, !!x && x.ok === false).replace("</svg>", live || !x ? "</svg>" : `<text x="${o.gw / 2}" y="78" class="gw45">${ph === "done" || ph === "out" ? "이 팩" : "직전 팩"}</text></svg>`));
    const tw = e.querySelector(".tnow"); setH(tw, `${ICN(tn)}<b>${tx}</b>`); tw.className = "tnow " + tn;
    setH(e.querySelector(".st45"), steps45(["팩 들어옴", "탐침 내림", "전압 재기", "분류로 보냄"], ph === "out" ? 4 : i)); };
  return e;
};
r3Ban = function () {
  const [tn, tx] = nowOf("r3"), J = L.st.r3.job, tg = tn !== "al" && J && JK[J.p.j];
  if (tg) return ["b-" + tg, `${I("arrow")}<b>${tg === "g6" ? "6P OK 자리로" : `${BOXN[tg]} 상자 ${Math.min(4, (L.box[tg] | 0) + 1)}번 자리로`}</b><span class="r3st">${tx}</span>`];
  return [tn, `${ICN(tn)}<b>${tx}</b>${LV.boxLast && tn === "off" ? `<span class="r3st">직전 ${JN[LV.boxLast] || ""}</span>` : ""}`];
};
// R3 분류: 지금 하는 일(어느 상자 몇 번으로) · 단계 · 나누는 기준
R3Card = function () {
  const e = h("section", "nc r3c");
  e.innerHTML = `<div class="gh"><span class="gi">${I("robot")}</span><b>R3 분류</b><span class="ghr"></span></div><div class="tnow"></div><div class="st45"></div><div class="r3lg"><p><b>NG 나누는 기준</b></p><ul><li>${pill("R-NG", "wn")}<span>셀이 빠진 팩 → 리워크</span></li><li>${pill("F-NG", "ng")}<span>셀 방향 반대 · 뚜껑 NG · 전압 범위 밖</span></li></ul></div><div class="r3sq"></div>`;
  const tp = TestPad("r3"), ms = modeSeg("r3", e); e.querySelector(".ghr").appendChild(ms); e.appendChild(tp);
  e.update = () => { const test = !!TMODE.r3; e.dataset.mode = test ? "test" : "run"; ms.querySelectorAll("button").forEach(b => b.classList.toggle("on", (b.dataset.m === "test") === test));
    if (test) { tp.update(); return; }
    const [c, t] = r3Ban(), J = L.st.r3.job, tw = e.querySelector(".tnow"); tw.className = "tnow " + c; setH(tw, t);
    setH(e.querySelector(".st45"), steps45(["팩 도착", "판정 받음", "옮기기", "놓기"], J ? stepV("r3") : -1));
    setH(e.querySelector(".r3sq"), `<span>빈 팔레트 자리</span>${L.pseat ? pill("있음", "ok") : pill("없음 · 놓아야 함", "ng")}`); };
  return e;
};
const RW45 = n => { try { return RwBox(n); } catch (e) { return null; } };
r3Boxes = function () {
  const J = L.st.r3.job, tg = J && JK[J.p.j], six = L.pt === 6, M = { ok: six ? "4P 때 씀" : "양품", rng: "셀만 다시 넣으면 됨", fng: "다시 못 씀" };
  return ["ok", "rng", "fng"].map(b => { const n = L.box[b] | 0, to = tg === b, rw = b === "rng" ? RW45(n) : null;
    return `<div class="r3b b-${b}${to ? " to" : ""}${six && b === "ok" ? " off" : ""}" data-s="${n >= 4 && !(six && b === "ok") ? "alarm" : ""}"${rw ? ` data-rw="${rw[0]}"` : ""}><b class="r3n">${BOXN[b]}</b><small class="r3m">${M[b]}</small><div class="r3g">${BOXSEAT.map(([c, r], i) => `<i style="grid-column:${c + 1};grid-row:${r + 1}" class="${i < n ? "f" : to && i === n ? "nx" : ""}">${i < n ? "<s></s><s></s><s></s><s></s>" : i + 1}</i>`).join("")}</div>` +
      `<div class="r3k"><b>${n}</b><span>/ 4</span></div><em class="r3e">${rw ? rw[1] : n >= 4 ? "가득 · 비우기" : `${4 - n}자리 남음`}</em></div>`; }).join("") +
    (() => { const n = L.box.g6, to = tg === "g6"; return `<div class="r3b b-g6${to ? " to" : ""}${six ? "" : " off"}" data-s="${n >= 1 ? "alarm" : ""}"><b class="r3n">6P OK</b><small class="r3m">${six ? "6P 양품" : "6P 때 씀"}</small><div class="r3g g1"><i class="${n ? "f" : to ? "nx" : ""}">${n ? "<s></s>".repeat(6) : "1"}</i></div><div class="r3k"><b>${n == null ? "?" : n}</b><span>/ 1</span></div><em class="r3e">${n == null ? "R3 PC 끊김" : n ? "가득 · 비우기" : "1자리 남음"}</em></div>`; })();
};

// ---------- 4P · 6P 고르기 ----------
PTSel = function () {
  const e = div("npts");
  e.innerHTML = `<span class="ptl"></span>${[4, 6].map(n => `<button class="ptb" data-n="${n}">${ptGlyph(n)}<b>${n}P</b><i class="lp"></i>${I("lock", "lk")}</button>`).join("")}`;
  e.querySelectorAll(".ptb").forEach(b => b.onclick = () => { const k = "pt" + b.dataset.n; if (cmdOk(k)) { CMD[k].f(); REDRAW(); } });
  e.update = () => { offMark(e, "r1"); e.dataset.s = LV.nopt ? "need" : ""; e.classList.toggle("lock", !!L.run.r1);
    e.querySelectorAll(".ptb").forEach(b => b.classList.toggle("on", !LV.nopt && +b.dataset.n === L.pt));
    const l = e.querySelector(".ptl"), t = LV.nopt ? "팩 종류 고르기" : "팩 종류"; if (l.textContent !== t) l.textContent = t; };
  return e;
};

// ---------- 화면 배치 (1024 × 768, 여백 8) ----------
TH.n = function (pn) {
  const el = div("pg nn p" + pn), U = [], band = div("nband"); el.appendChild(band); band.appendChild(hdN(pn, U));
  const card = (cls, x, y, w, hh, ic, t, right = "") => { const g = pos(div("grp " + cls), x, y, w, hh); g.innerHTML = gh(ic, t, right); el.appendChild(g); return g; };
  if (pn === "01") {
    const bp = BoardPanel(U, 8, 60, 1008, true); band.appendChild(bp); band.style.height = "376px";
    pos(add(U, el, AlarmMini("01")), 8, 384, 520, 64).classList.add("nalm"); pos(add(U, el, PTSel()), 536, 384, 480, 64);
    const y = 456, T = 222, W4 = 246, tile = (i, cls, get, ks) => { const t = pos(add(U, el, BigT(get)), 8 + i * (W4 + 8), y, W4, T); t.classList.add(cls); if (ks) U.push(() => offMark(t, ...ks)); };
    tile(0, "t-prod", () => { const d = L.cnt.ok, t = L.target; return { ic: "box", lab: "오늘 만든 양품", v: d, u: `/ ${t} 팩`, sub: `<span class="pseg">${Array.from({ length: t }, (_, i) => `<i class="${i < d ? "f" : ""}"></i>`).join("")}</span><span class="okng"><span class="ok">OK <b>${L.cnt.ok}</b></span><span class="ng">NG <b>${L.cnt.fng + L.cnt.rng}</b></span></span>` }; }, ["r3"]);
    const row = (cls, nm, v, mx, st, rw) => `<div class="brow ${cls}" data-s="${st}"${rw ? ` data-rw="${rw[0]}"` : ""}><span class="brn">${nm}${rw ? `<small>${rw[0] === "has" ? "리워크 ›" : rw[1]}</small>` : ""}</span><b>${v == null ? "?" : v}</b><small>/ ${mx}</small>${ndots(v, mx, cls)}</div>`;
    tile(1, "t-tray", () => { const p = L.tray.p, m = L.tray.m; return { ic: "tray", lab: "셀 트레이", v: "", sub: row("p", "+", p, 16, matS("p", p, 16)) + row("m", "−", m, 16, matS("m", m, 16)) }; }, ["r1"]);
    tile(2, "t-lid", () => { const D = LV.look.lids, six = L.pt === 6, v = LV.look.left, mx = six ? 1 : 4; return { ic: "lid", lab: `${six ? 6 : 4}셀 뚜껑`, s: v === 0 ? "alarm" : "", v: v == null ? "?" : v, u: `/ ${mx} 개`, sub: magSvg(212, 116, true) }; });
    tile(3, "t-box", () => { const B = L.pt === 6 ? ["g6", "rng", "fng"] : ["ok", "rng", "fng"]; return { ic: "box", lab: "상자", v: "", sub: B.map(b => { const n = L.box[b], mx = b === "g6" ? 1 : 4; return row(b === "g6" ? "ok" : b, BOXN[b], n, mx, n >= mx ? "alarm" : "", b === "rng" ? RW45(n) : null); }).join("") }; }, ["r3"]);
  } else {
    band.style.height = "424px"; const zs = pos(ZoneStrip(pn, U), 8, 60, 1008, 44); zs.classList.add("dk"); band.appendChild(zs);
    const y = 432, T = 246;
    if (pn !== "04") {
      const cg = pos(div("ncam"), 8, 112, 604, 304); band.appendChild(cg); add(U, cg, CamSlots(pn));
      pos(add(U, band, PackCard(pn === "02" ? "r1" : "r2")), 620, 112, 396, 304).classList.add("dk");
      if (pn === "02") { const g = card("n-tr", 8, y, 604, T, "tray", "셀 트레이"); add(U, g, TrayPair()); U.push(() => offMark(g, "r1")); }
      else { const g = card("n-mg", 8, y, 604, T, "lid", "뚜껑 상자"); add(U, g, MagInfo()); }
      pos(add(U, el, pn === "02" ? V1Result() : V2Result()), 620, y, 396, T).classList.add("n-vr");
    } else {
      pos(add(U, band, VoltCard3({ gw: 300, gh: 200 })), 8, 112, 500, 304).classList.add("dk");
      const r3 = pos(add(U, band, R3Card({ boxes: false, steps: true })), 516, 112, 500, 304); r3.classList.add("dk"); U.push(() => offMark(r3, "r3"));
      const v = card("n-vl", 8, y, 316, T, "bolt", "최근 전압", `<span class="ghn">OK ${VLO.toFixed(2)} ~ ${VHI.toFixed(2)} V</span>`), vl = h("ul", "v3r"); v.appendChild(vl); U.push(() => { offMark(v, "ms"); setH(vl, vRows(5) || `<li class="no45">아직 잰 팩이 없음</li>`); });
      const b = card("n-bx", 332, y, 500, T, "box", "상자"); add(U, b, BoxTile(true)); U.push(() => offMark(b, "r3"));
      if (RackTile) { const k = pos(add(U, el, RackTile()), 840, y, 176, T); U.push(() => offMark(k, "r3")); }
    }
  }
  el.appendChild(pos(BtnRowU(pn, U), 8, 686, 1008, 74));
  return { el, upd: () => U.forEach(f => { try { f(); } catch (err) { (window.PART_ERR = window.PART_ERR || []).push(String(err && err.stack || err).split(String.fromCharCode(10)).slice(0, 3).join(" | ")); } }) };
};
