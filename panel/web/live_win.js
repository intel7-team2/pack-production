  // ===== 팔레트 선반 창 · 리워크 창 (live.js 안에 끼워 넣는다: make_static.py) =====
  // ---- 팔레트 회수 선반 (측정 · 분류 화면, 상자 옆). 실물과 같은 모양: 맨 아래부터 찬다. 칸 전체가 버튼 → 선반 창
  // 빼는 순서는 두 번만 누름: [선반 올리기] → 빼기 → [다 뺐음]. 세어 둔 수가 틀려도 올리기는 늘 된다
  const RK = () => (S && S.rack) || { got: [null, null, null], at: null, next: null, st: "idle", msg: "", why: "", full: "", moving: false }, FLOOR = ["맨 아래 칸", "가운데 칸", "맨 위 칸"];
  const rackSvg = (r, W, H) => { const y = i => 10 + i * ((H - 26) / 2.55), w = W - 34; return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><rect x="${W - 22}" y="4" width="12" height="${H - 8}" rx="3" class="rkm"/>` +
    [2, 1, 0].map((k, i) => { const yy = y(i) + 26, on = !!r.got[k], nx = r.next === k + 1; return `<rect x="20" y="${yy - 25}" width="${w - 22}" height="22" rx="4" class="${on ? "rkp" : "rke" + (nx ? " nx" : "")}"/><rect x="8" y="${yy}" width="${w + 6}" height="8" rx="2" class="rks"/><text x="${20 + (w - 22) / 2}" y="${yy - 9}" class="rkt${on ? " on" : ""}">${on ? "팔레트" : nx ? "다음" : "빔"}</text>`; }).join("") + "</svg>"; };
  RackTile = () => {
    const e = h("button", "grp n-rk"); e.innerHTML = gh("pallet", "팔레트 선반") + `<div class="rkb"></div>`; e.addEventListener("click", () => openRack());
    e.update = () => { const r = RK(), n = r.got.filter(Boolean).length; e.dataset.s = r.st !== "idle" ? "warn" : r.full ? "alarm" : n === 2 ? "warn" : "";
      const t = { wait: "R3 멈추는 중", up: "올라오는 중", out: "지금 빼기", back: "돌아가는 중" }[r.st] || (n === 3 ? "가득 · 눌러서 빼기" : r.full ? "겹침 · 눌러서 빼기" : n ? "눌러서 빼기" : "비었음");
      setH(e.querySelector(".rkb"), `${rackSvg(r, 148, 116)}<div class="r3k"><b>${n}</b><span>/ 3</span></div><em class="r3e">${t}</em>`); };
    return e;
  };
  const rw = mkWin("rackw"); let rkFix = false, rkHtml = "", rkKeep = new Set(), rkBusy = () => false;
  const rkPost = async (a, lab) => { const r = await api("/api/rack/" + a); if (!r.ok) toast(`${lab} · ${r.msg}`, "bad"); rkHtml = ""; drawRack(); };
  openRack = () => { rkFix = false; rkHtml = ""; rw.hidden = false; drawRack(); };
  const STR = { wait: ["wn", "R3 가 하던 팩을 끝내고 서는 중입니다"], up: ["wn", "선반이 올라오는 중 · 손대지 마세요"], out: ["ok", "올라왔습니다 · 팔레트를 모두 빼세요"], back: ["wn", "선반이 돌아가는 중 · 손대지 마세요"] };
  function drawRack() {
    const r = RK(), out = r.st === "out", idle = r.st === "idle"; if (!out && rkKeep.size) rkKeep.clear(); if (rw.hidden || rkBusy()) return;
    const why = lostNow() ? "서버와 끊겨 있음" : ro() ? "보기 전용 화면" : LV.rest ? "라인을 세워 두었음 · '전체 시작' 뒤에 됨" : LV.stopped ? "라인이 정지해 있음 · '정지만 풀기' 뒤에 됨" : r.why, st = STR[r.st];
    const seg = k => `<span class="seg"><button data-mk="${k + 1}" class="${r.got[k] ? "on" : ""}">있음</button><button data-mk="${k + 1}" class="${r.got[k] ? "" : "on"}">없음</button></span>`;
    const rows = [2, 1, 0].map(k => { const g = r.got[k], keep = rkKeep.has(k + 1); return `<li data-s="${g ? "on" : ""}"><div><b>${FLOOR[k]}</b><small>${g ? `팔레트 있음 · ${g} 에 들어옴` : r.next === k + 1 ? "비었음 · 다음에 들어올 칸" : "비었음"}</small></div>${rkFix ? seg(k) : g && out ? `<span class="seg"><button data-keep="${k + 1}" class="${keep ? "" : "on"}">뺐음</button><button data-keep="${k + 1}" class="${keep ? "on" : ""}">안 뺐음</button></span>` : ""}</li>`; }).join("");
    const h2 = `<div class="ebox">${winHd("팔레트 선반", rkFix ? "실물과 다른 칸을 고치세요" : "")}<div class="rkw">${rackSvg(r, 250, 212)}<ol class="eol rk">${rows}</ol></div>` +
      (st ? `<div class="rkst ${st[0]}">${st[1]}</div>` : r.full && !rkFix ? `<div class="rkst al">${esc(r.full)} · 안 빼면 다음 팔레트가 그 위에 겹칩니다</div>` : "") + (r.msg || why && idle ? warn([r.msg || why]) : "") +
      (idle && !rkFix ? big("take", "ego", "선반 올리기", "1초 · R3 를 세우고 선반을 가장 높은 자리로", !why) : "") + (r.st === "wait" ? `<button class="erel" data-do="close">그만두기</button>` : "") +
      (out ? big("close" + (rkKeep.size ? "/" + [...rkKeep].sort().join("") : ""), "ego", rkKeep.size ? "뺄 것은 다 뺐음" : "다 뺐음", `손을 뺀 뒤 1초 · 선반이 돌아가고${r.ours ? " R3 도 다시 돕니다" : " 끝납니다"}`, true) : "") +
      (idle ? `<button class="elink" data-fx="1">${rkFix ? "다 고쳤음" : "그림이 실물과 다르면 고치기"}</button>` : "") + `</div>`;
    if (h2 !== rkHtml) { rkHtml = h2; rw.innerHTML = h2; }
  }
  rw.addEventListener("pointerdown", p => { const q = s => p.target.closest(s); if (p.target === rw || q("[data-x]")) { rw.hidden = true; return; } if (q("[data-fx]")) { rkFix = !rkFix; drawRack(); return; }
    const kp = q("[data-keep]"); if (kp && !kp.classList.contains("on")) { const n = +kp.dataset.keep; rkKeep.has(n) ? rkKeep.delete(n) : rkKeep.add(n); drawRack(); return; } const mk = q("[data-mk]"); if (mk && !mk.classList.contains("on")) rkPost("mark/" + mk.dataset.mk, "고치기"); });
  rkBusy = holdIn(rw, "[data-do]", b => rkPost(b.dataset.do, b.dataset.do === "take" ? "선반 올리기" : "다 뺐음"));
  setInterval(drawRack, 300);

  // ---- 리워크 (R-NG 팩을 다시 넣어 빈 칸만 채움). R-NG 상자를 누르면 열린다 ----
  const RW = () => (S && S.rework) || { st: "idle", n: null, conds: [], hist: [], fill: [], ok: false, why: "" };
  const RWS = [["pull", "상자에서 꺼냄"], ["back", "R1 으로 보냄"], ["r1", "빠진 칸 확인"], ["fill", "셀 채움"], ["check", "다시 검사"]], RWN = { r1: 2, ask: 2, pull: 0, back: 1, fill: 3, check: 4 }, SLN = { 1: ["A", "+"], 2: ["B", "−"], 3: ["C", "+"], 4: ["D", "−"] };
  RwBox = n => { const r = RW(), on = r.st in RWN; return r.ask ? ["ask", "빈 칸 고르기"] : r.st === "fail" ? ["al", "리워크 멈춤"] : on ? ["run", RWS[RWN[r.st]][1]] : n > 0 ? ["has", "눌러서 리워크"] : null; };
  document.addEventListener("click", e => { if (e.target.closest(".r3b.b-rng, .t-box .brow.rng")) openRw(); });
  const wwn = mkWin("rwkw"); let rwPick = null, rwHtml = "", rwAsked = "", rwBusy = () => false;
  const rwPost = async (a, lab) => { const r = await api("/api/rework/" + a); if (!r.ok) toast(`${lab} · ${r.msg}`, "bad"); rwHtml = ""; drawRw(); }, openRw = () => { rwHtml = ""; wwn.hidden = false; drawRw(); };
  function drawRw() {
    const r = RW(), a = r.ask; if (a && rwAsked !== a.t) { rwAsked = a.t; rwPick = (a.hint || []).length === 1 ? a.hint[0] : null; if (PN === "02") { wwn.hidden = false; rwHtml = ""; } } if (!a) { rwAsked = ""; rwPick = null; }
    if (wwn.hidden || rwBusy()) return; const no = lostNow() || ro(), on = r.st in RWN, k = on ? RWN[r.st] : -1, dis = no ? " disabled" : "";
    const steps = `<ol class="rws">${RWS.map(([, t], i) => `<li class="${i < k ? "d" : i === k ? (a ? "q" : "n") : ""}"><i>${i < k ? I("check") : i + 1}</i><span>${t}</span></li>`).join("")}</ol>`; let body;
    if (a) body = `<div class="rkst wn">비전 1 기록이 없어 R1 이 물어봅니다 · 비어 있는 칸을 누르세요</div><div class="rwa"><div class="rwg">${[1, 2, 4, 3].map(n => `<button class="rwb${rwPick === n ? " on" : ""}" data-pick="${n}"><b>${SLN[n].join(" ")}</b><span>${rwPick === n ? "빈 칸" : rwPick ? "셀 있음" : ""}</span></button>`).join("")}</div><div class="rwo"><p>${esc(a.t)}${(a.hint || []).length === 1 ? `<br>비전 1 이 본 빈 칸: <b>${SLN[a.hint[0]][0]}</b>` : ""}</p>` +
      big("fill-" + rwPick, "ego", rwPick ? SLN[rwPick][0] + "칸 채우기" : "빈 칸을 먼저 고르기", "1초 · R1 이 움직입니다", rwPick && !a.sending && !no) + `<button class="erel" data-do="fill-new" data-hold="1"${dis}>빈 하우징이라 네 칸 모두 채우기 · 1초</button>${a.same ? `<button class="erel" data-do="fill-same" data-hold="1"${dis}>넣다 멈춘 그 하우징이라 이어서 · 1초</button>` : ""}</div></div>`;
    else if (on) { const nm = { pull: "R3 가 R-NG 상자에서 팩을 꺼내는 중", back: "벨트가 거꾸로 도는 중 · 손대지 마세요", r1: r.see && r.see.length ? `비전 1 이 본 빈 칸: ${SLN[r.see[0]].join(" ")}` : "R1 자리에 도착했음", fill: `R1 이 빠진 셀을 채우는 중${r.fill.length ? " · " + r.fill.map(n => SLN[n] ? SLN[n].join(" ") : n).join(", ") : ""}`, check: `다시 검사하는 중${r.v1 ? " · 비전 1 " + r.v1 : ""}` }[r.st]; body = `<div class="rkst ${r.st === "back" ? "wn" : "in"}">${nm}<small>${r.s}초</small></div>`; }
    else body = `<div class="rwa"><div class="rwn"><span>R-NG 상자</span><b>${r.n == null ? "–" : r.n}</b><em>팩</em></div><ul class="rwc2">${r.conds.map(c => `<li class="${c.ok ? "ok" : ""}"><i>${c.ok ? I("check") : ""}</i>${esc(c.ok ? c.t : c.n || c.t)}</li>`).join("")}</ul></div>` + (r.st === "fail" ? `<div class="rkst al">${esc(r.msg)}<button class="eok" data-do="clear"${dis}>알겠음</button></div>` : "") +
      big("start", "ego", "리워크 시작", r.ok ? "벨트에 팩이 없는지 보고 1초" : r.n > 0 ? "위가 모두 초록이 되면 눌립니다" : "R-NG 상자가 비어 있습니다", r.ok && !no) + `<div class="rwau"><div><b>자동 리워크</b><small>라인이 20초 비면 스스로 시작합니다</small></div><button class="rwsw${r.auto ? " on" : ""}" data-do="auto-${r.auto ? "off" : "on"}" data-hold="1"${dis}><i></i>${r.auto ? "켜짐" : "꺼짐"}</button></div>`;
    const hist = r.hist.length ? `<div class="rwh"><h4>최근 리워크</h4><ul>${r.hist.slice(0, 3).map(x => `<li><span>${hm(x.t)}</span><span>${x.fill.length ? x.fill.map(n => SLN[n] ? SLN[n][0] : n).join(", ") + "칸 채움" : "–"}</span><span>${dur(x.s)}</span>${okng({ OK: "ok", "R-NG": "rng", "F-NG": "fng" }[x.res])}</li>`).join("")}</ul></div>` : "";
    const h2 = `<div class="ebox">${winHd("리워크", "셀이 빠진 팩을 다시 넣어 그 칸만 채웁니다")}${steps}${body}${r.msg && r.st !== "fail" ? warn([r.msg]) : ""}${a || on ? "" : hist}</div>`; if (h2 !== rwHtml) { rwHtml = h2; wwn.innerHTML = h2; }
  }
  wwn.addEventListener("pointerdown", p => { if (p.target === wwn || p.target.closest("[data-x]")) { wwn.hidden = true; return; } const c = p.target.closest("[data-pick]"); if (c) { rwPick = +c.dataset.pick; rwHtml = ""; drawRw(); } });
  rwBusy = holdIn(wwn, "[data-do]", b => rwPost(b.dataset.do, "리워크"));
  setInterval(drawRw, 300);
