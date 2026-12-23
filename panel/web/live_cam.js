  // ===== 카메라 칸 (live.js 안에 끼워 넣는다: make_static.py) =====
  // 판정 순간의 사진 한 장 (V4.2), R2 는 일하는 동안 실시간 (V4.4). 서버(shots.py)가 받아 두면 번호가 바뀐다 → 그때만 받아서 그린다
  // <img> 로 넣으면 브라우저가 지나간 사진을 계속 쥐고 있다 (1,000장 · 약 300 MB). 캔버스에 그리고 바로 버린다
  const CAMST = { q: "QR", v1: "V1", r2: "R2", v2: "V2" }, ROBO = {}; window.ROBOT = ROBO;                                   // 로봇 관절 (움직이는 중인지)
  const camBoxes = () => [...document.querySelectorAll(".tcam")].map(e => ({ e, st: CAMST[[...e.classList].find(c => CAMST[c])] })).filter(x => x.st);
  const CAMFIX = { V1: ["R1", "v1"], R2: ["R2", "camera"], V2: ["R2", "camera"] };
  document.addEventListener("click", async e => { const v = e.target.closest && e.target.closest(".tcv"); if (!v || !["off", "late"].includes(v.dataset.shot)) return; const st = CAMST[[...v.closest(".tcam").classList].find(c => CAMST[c])], f = CAMFIX[st]; if (!f || !PEN(f[0]) || ro()) return;
    toast("카메라를 다시 연결하는 중", "wait"); const r = await api(`/api/pen/${f[0]}/${f[1]}`); toast(r.ok ? "다시 연결했음 · 다음 사진부터 보임" : `카메라 · ${r.msg}`, r.ok ? "ok" : "bad"); });
  function camTick() {
    const all = (S && S.shots) || {};
    for (const { e, st } of camBoxes()) {
      const v = e.querySelector(".tcv"), x = all[st] || { n: 0, st: "off" }; if (!v || v.offsetParent === null) continue; let cv = v.querySelector("canvas.shot"), nb = v.querySelector(".nocam");
      if (!cv) { cv = document.createElement("canvas"); cv.className = "shot"; v.appendChild(cv); nb = document.createElement("span"); nb.className = "nocam"; v.appendChild(nb); }
      if (x.st === "live") { if (!cv._busy && mono() - (cv._at || -9e9) >= 190) { cv._at = mono(); shotGet(v, cv, st, x.n + "." + Math.round(cv._at), null); } }      // 실시간: 받아서 그리고 바로 버린다 (쌓지 않음)
      else if (x.n && cv._n !== x.n && !cv._busy) shotGet(v, cv, st, x.n, x.info);
      if (st === "QR") { let q = v.querySelector(".qrl"); if (!q) { q = document.createElement("div"); q.className = "qrl"; v.appendChild(q); } const f = x.info || {}; setA(q, "s", f.hit ? "ok" : f.ng ? "ng" : ""); setT(q, f.hit ? f.code || "읽었음" : f.ng ? "QR 을 못 읽음" : ""); }
      const fix = CAMFIX[st] && PEN(CAMFIX[st][0]) ? " · 눌러서 다시 연결" : "";
      setA(v, "shot", LV.lost ? "off" : { off: "off", live: "live", ok: "ok", late: "late" }[x.st] || "wait");
      setT(nb, x.st === "live" ? "● 실시간" : x.st === "off" ? "카메라 끊김" + fix : x.st === "wait" ? (st === "QR" ? "다음 셀 읽는 중" : "찍는 중") : x.st === "get" ? "사진 받는 중" : x.st === "late" ? "사진이 안 옴" + fix : x.n ? hms(x.t) : "첫 사진 기다리는 중");
    }
  }
  // QR: 읽은 QR 둘레를 확대해서 보이고, R1 관제가 계산한 네 꼭짓점에 초록 테두리. 그 밖의 카메라는 사진 전체
  function qrView(m, f, W, H) {
    const b = f.box || [0, 0, 1, 1], px = f.hit.map(([x, y]) => [(x - b[0]) / (b[2] - b[0]) * m.width, (y - b[1]) / (b[3] - b[1]) * m.height]);
    const xs = px.map(p => p[0]), ys = px.map(p => p[1]), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    let h = Math.min(m.height, Math.max((x1 - x0) * H / W, y1 - y0) / 0.36), w = h * W / H; if (w > m.width) { w = m.width; h = w * H / W; }
    const cl = (v, hi) => Math.max(0, Math.min(hi, v)); return { px, x: cl((x0 + x1) / 2 - w / 2, m.width - w), y: cl((y0 + y1) / 2 - h / 2, m.height - h), w, h };
  }
  function shotGet(v, cv, st, n, f) {
    cv._busy = true;
    fetch(`/api/shot/${st}.jpg?n=${n}`, { cache: "no-store" }).then(r => r.ok ? r.blob() : Promise.reject()).then(b => createImageBitmap(b)).then(m => {
      const W = v.clientWidth, H = v.clientHeight; if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
      const g = cv.getContext("2d", { alpha: false }); g.imageSmoothingQuality = "high"; g.fillStyle = "#141D30"; g.fillRect(0, 0, W, H);
      if (f && f.hit) {
        const q = qrView(m, f, W, H), k = W / q.w; g.drawImage(m, q.x, q.y, q.w, q.h, 0, 0, W, H);
        g.beginPath(); q.px.forEach(([x, y], i) => g[i ? "lineTo" : "moveTo"]((x - q.x) * k, (y - q.y) * k)); g.closePath();
        g.lineJoin = "round"; g.fillStyle = "rgba(60,214,140,.16)"; g.fill(); g.lineWidth = 7; g.strokeStyle = "rgba(10,30,20,.55)"; g.stroke(); g.lineWidth = 4; g.strokeStyle = "#3CD68C"; g.stroke();
      } else { const c0 = Math.min(W / m.width, H / m.height), k = Math.min(Math.max(W / m.width, H / m.height), c0 * 1.22), w = Math.round(m.width * k), h = Math.round(m.height * k); g.drawImage(m, (W - w) >> 1, (H - h) >> 1, w, h); }
      m.close(); cv._n = n;
    }).catch(() => {}).then(() => { cv._busy = false; });
  }
  let roboBusy = false;
  async function robotTick() {
    const have = (S && S.st && S.st.robots) || {}; if (LV.lost || !Object.keys(have).some(n => have[n].ok)) { for (const n in ROBO) delete ROBO[n]; return; } if (roboBusy) return; roboBusy = true;
    try { const r = await fetch("/api/robots", { cache: "no-store" }), all = r.ok ? await r.json() : {};
      for (const n of ["R1", "R2", "R3"]) { const x = all[n]; if (!x) { delete ROBO[n]; continue; } const o = ROBO[n], q = x.q, oq = o && o.robot && o.robot.q, d = { robot: x, movedAt: o && o.movedAt || 0 };
        if (q && oq && q.some((v, i) => Math.abs(v - oq[i]) > 0.3)) { d.movedAt = Date.now(); dirty = true; } ROBO[n] = d; }      // 관절이 0.3도 넘게 바뀜 = 움직이는 중
    } catch (e) {} finally { roboBusy = false; }
  }
  setInterval(camTick, 100); setInterval(robotTick, 1000);
