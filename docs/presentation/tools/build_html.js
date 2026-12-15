// CellPacktory 2C deck: one self-contained HTML (1600x900 slides).
// usage (from docs/presentation): node tools/build_html.js deck/cellpacktory-2c-v3.html
// view: click / → / Space = next, ← = back, G or the bottom-left button = slide list.
//       ?all=1 shows every slide stacked (review, print). ?s=N&capture=1 is for tools/make_pptx.sh.
const fs = require("fs");
const path = require("path");
const OUT = process.argv[2];
const BRAND = path.join(__dirname, "..", "..", "brand");
const svgData = (f) => "data:image/svg+xml;base64," + fs.readFileSync(path.join(BRAND, f)).toString("base64");
const LOGO = svgData("cellpacktory-logo.svg");
const LOGO_R = svgData("cellpacktory-logo-reverse.svg");

// ---------- pieces ----------
// empty frame for a real screen or photo; filled in later
const slot = (x, y, w, h, label, hint = "", dark = false) =>
  `<div class="slot${dark ? " dark" : ""}" data-slot="${label}" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px"><b>이미지 자리</b><span>${label}</span>${hint ? `<i>${hint}</i>` : ""}</div>`;
const head = (kicker, title, sub) => `<div class="kicker">${kicker}</div><h1>${title}</h1><div class="sub">${sub}</div>`;
const wip = `<div class="wip">작성 중 · 팀 취합 후 채움</div>`;
// invisible jump area (HTML click + PPTX hyperlink)
const jump = (to, x, y, w, h) => `<a class="jump" data-to="${to}" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px"></a>`;

const ICON = {
  robot: '<path d="M4 21h10M9 21v-5"/><circle cx="9" cy="14.5" r="1.8"/><path d="M10.3 13.2 15 8"/><circle cx="16" cy="7" r="1.6"/><path d="M17.4 6.2 20 4M17 8.5l2.5 2"/>',
  camera: '<rect x="3" y="7" width="18" height="13" rx="2"/><circle cx="12" cy="13.5" r="3.5"/><path d="M8 7l1.5-3h5L16 7"/>',
  bolt: '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
  plc: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 7h8M8 11h8M8 15h3"/><circle cx="15.5" cy="15.5" r="1"/>',
  monitor: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
  hub: '<circle cx="12" cy="12" r="3"/><circle cx="4" cy="5" r="2"/><circle cx="20" cy="5" r="2"/><circle cx="4" cy="19" r="2"/><circle cx="20" cy="19" r="2"/><path d="M5.6 6.4 9.8 10M18.4 6.4 14.2 10M5.6 17.6 9.8 14M18.4 17.6 14.2 14"/>',
  db: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-5-5"/>',
  chart: '<path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 5-6"/>',
};
const icon = (name, x, y, s, color) =>
  `<svg x="${x}" y="${y}" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${ICON[name]}</svg>`;

// station strip: same place on every process slide; now = highlighted stations
const STATIONS = ["투입", "R1", "Vision 1", "R2", "Vision 2", "전압", "R3"];
const strip = (now) => {
  const first = Math.min(...now);
  return `<div class="strip">${STATIONS.map((s, i) => {
    const n = i + 1;
    const st = now.includes(n) ? "now" : n < first ? "done" : "";
    return `<div class="${st}"><b>${n}</b>${s}</div>`;
  }).join('<span>→</span>')}</div>`;
};

// 4S housing seen from above: A(+) B(−) / D(−) C(+); state grows slide by slide
const pack = (state, caption) => {
  const cells = [["A", "+", 70, 70], ["B", "−", 190, 70], ["D", "−", 70, 190], ["C", "+", 190, 190]];
  const filled = state !== "empty";
  let g = `<rect x="10" y="10" width="240" height="240" rx="36" fill="#fff" stroke="#1B2A41" stroke-width="5"/>`;
  for (const [l, sign, cx, cy] of cells) {
    const plus = sign === "+";
    g += filled
      ? `<circle cx="${cx}" cy="${cy}" r="44" fill="${plus ? "#22B573" : "#E3E9E6"}"/>`
      : `<circle cx="${cx}" cy="${cy}" r="44" fill="none" stroke="#A9B8C7" stroke-width="3" stroke-dasharray="8 6"/>`;
    g += `<text x="${cx}" y="${cy + 12}" text-anchor="middle" font-size="34" font-weight="800" fill="${filled ? (plus ? "#fff" : "#1B2A41") : "#A9B8C7"}">${l}<tspan font-size="24">${sign}</tspan></text>`;
    if (state === "checked") g += `<circle cx="${cx + 32}" cy="${cy - 32}" r="15" fill="#1B2A41"/><path d="M${cx + 25} ${cy - 32}l5 5 9-10" stroke="#fff" stroke-width="3.5" fill="none" stroke-linecap="round"/>`;
  }
  if (state === "lid" || state === "ok") {
    g += `<rect x="22" y="22" width="216" height="216" rx="28" fill="#1B2A41" opacity="0.88"/><text x="130" y="140" text-anchor="middle" font-size="30" font-weight="800" fill="#fff">뚜껑</text>`;
  }
  if (state === "ok") {
    g += `<rect x="150" y="214" width="110" height="46" rx="23" fill="#22B573"/><text x="205" y="245" text-anchor="middle" font-size="24" font-weight="800" fill="#fff">OK</text>`;
  }
  return `<div class="pack"><svg width="200" height="200" viewBox="0 0 270 270">${g}</svg><div class="pc">팩 상태 · ${caption}</div></div>`;
};
const bullets = (items) => `<div class="bl">${items.map(([k, v]) => `<div><b>${k}</b><span>${v}</span></div>`).join("")}</div>`;
// process slides share one frame: strip, photo slot left, pack state + bullets right
const stationSlide = (title, sub, now, slotLabel, slotHint, state, cap, items) =>
  `${head("02 실물 공정", title, sub)}${strip(now)}${slot(90, 330, 780, 500, slotLabel, slotHint)}
  <div class="side">${pack(state, cap)}${bullets(items)}</div>`;

// ---------- slides ----------
const slides = [];
const add = (title, html, notes, opts = {}) => slides.push({ title, html, notes, ...opts });

add("표지", `
<img class="logo" src="${LOGO_R}" style="left:90px;top:80px;width:420px">
<div class="cover-t">실물 팩 조립 라인</div>
<div class="cover-s">셀 선별 이력에서 팩 검사 기록까지</div>
<div class="cover-m">인텔 과정 B 프로젝트 · 2C</div>
${slot(90, 650, 720, 150, "팀원 카드", "이름 · 담당 · 팀장 표시", true)}
${slot(900, 120, 610, 680, "완성 팩 실물 사진", "4S 하우징, 뚜껑 덮은 상태", true)}`,
`0:00–0:20 (20초)
팩 실물을 들고 시작합니다. 이 팩의 어느 슬롯에 어떤 셀이 들어갔고 어떤 검사를 거쳤는지, 팩 하나로 보여드리겠습니다.
시연에서 쓸 팩 ID는 영상(또는 실물)과 시험 DB에서 같은 값으로 맞춥니다.`, { cls: "dark", sec: "" });

const TOC = [["01", "개요", "Why · Team", 3], ["02", "실물 공정", "공정 · 셀 박스 · R1 → R3", 5], ["03", "운전과 이력", "아키텍처 · 모니터링 · 시연", 11], ["04", "결과와 다음", "검증 · 회고 · NEXT", 14]];
add("목차", `
<h1 style="top:80px">목차</h1>
<div class="sub" style="top:156px">2A → 2C → 2B · 공용 DB</div>
<div class="ov">
  <div class="ovb"><b>2A</b><span>Cellect</span><i>셀 검사 · 선별 · 키트</i></div>
  <div class="ova">→</div>
  <div class="ovb on"><b>2C</b><span>CellPacktory</span><i>실물 팩 조립 · 검사</i></div>
  <div class="ova">→</div>
  <div class="ovb"><b>2B</b><span>후공정</span><i>디지털 트윈</i></div>
</div>
<div class="ovdb">공용 DB · 셀 이력 · 팩 이력</div>
<div class="toc">${TOC.map(([n, t, d]) => `<div><b>${n}</b><span>${t}</span><i>${d}</i></div>`).join("")}</div>
${TOC.map(([, , , to], k) => jump(to, 1010, 300 + k * 130, 500, 110)).join("")}
<img class="logo" src="${LOGO}" style="left:90px;top:760px;width:260px">`,
`0:20–0:35 (15초)
왼쪽이 전체 흐름입니다. 2A에서 선별한 셀이 키트로 넘어오고, 2C가 실물 팩으로 조립·검사한 뒤 2B 후공정으로 넘깁니다. 이력은 공용 DB 하나에 쌓입니다.
(목차 항목을 누르면 그 장으로 갑니다.)`, { sec: "" });

add("Why", `${head("01 개요", "Why", "팩 하나 → 셀 → 검사 기록")}
<div class="card" style="left:90px;top:250px;width:440px;height:480px">
  <div class="big">1.2<small> TWh</small></div>
  <div class="cl">2025년 세계 전기차<br>배터리 탑재량</div>
  <div class="pill g">전년 대비 약 30% ↑</div>
</div>
<div class="card" style="left:580px;top:250px;width:440px;height:480px">
  <div class="big" style="font-size:76px;line-height:1.1">배터리<br>여권</div>
  <div class="cl">EU 배터리 규정<br>(EU) 2023/1542 제77조</div>
  <div class="pill">배터리마다 전자 이력 기록</div>
</div>
<div class="card navy" style="left:1070px;top:250px;width:440px;height:480px">
  <div class="q">이 팩에<br>어떤 셀이<br>들어갔고,<br>어떤 검사를<br>거쳤나?</div>
</div>
<div class="src">자료: IEA, Global EV Outlook 2026 · EU 배터리 규정 (EU) 2023/1542 제77조</div>`,
`0:35–1:40 (65초)
IEA 수치는 2025년 세계 전기차에 탑재된 배터리 용량의 합입니다. 전기차가 배터리의 대규모 적용처라는 점만 짚습니다.
EU 배터리 여권은 적용 대상 배터리에 이력 기록을 요구하는 사례입니다.
저희 범위는 팩 ID로 셀과 검사 기록을 조회하는 것입니다. 이상이 나오면 어느 공정, 어느 셀을 먼저 볼지가 핵심입니다.
출처: https://www.iea.org/reports/global-ev-outlook-2026/electric-vehicle-batteries
https://eur-lex.europa.eu/eli/reg/2023/1542/oj`, { sec: "01 개요" });

add("Team", `${head("01 개요", "Team", "2C 실물 팩 조립 · 검사")}
${slot(90, 240, 860, 590, "라인 전경 (위에서 본 사진)", "담당 구역을 색 박스로 표시")}
<div class="roles">
  <div><b>PLC · 이송</b><span>팔레트 정지 · 송출</span><em>이름</em></div>
  <div><b>로봇 · 치공구</b><span>셀 · 뚜껑 조립 · 적재</span><em>이름</em></div>
  <div><b>비전 · 전압</b><span>조립 상태 · 팩 판정</span><em>이름</em></div>
  <div><b>HMI · DB</b><span>공정 상태 · 팩 이력</span><em>이름</em></div>
</div>`,
`1:40–2:15 (35초)
2C 안의 네 구역을 사진 위에서 짚습니다. (최종본: 실제 분장표로 이름을 채웁니다.)
출처: pack-production/docs/README.md`, { sec: "01 개요" });

const st = [["팔레트 진입"], ["셀 투입"], ["셀 확인"], ["뚜껑 장착"], ["뚜껑 확인"], ["팩 전압"], ["OK/NG 적재"]];
add("공정", `${head("02 실물 공정", "공정", "팔레트 정지 위치별 7개 스테이션")}
${slot(90, 230, 1420, 380, "라인 전경 사진", "스테이션 번호 1–7 라벨을 얹을 자리")}
<div class="flow7">${STATIONS.map((s, i) => `<div><b>${i + 1}</b><span>${s}</span><i>${st[i][0]}</i></div>`).join('<div class="a">→</div>')}</div>`,
`2:15–3:00 (45초)
팩은 팔레트 하나에 실려 7개 위치에 차례로 멈춥니다. 다음 장부터 이 순서대로 한 스테이션씩 따라갑니다.
출처: pack-production/docs/process.md, docs/robot-control.md`, { sec: "02 실물 공정" });

const box = (sign) => `<div class="cbox ${sign === "+" ? "plus" : "minus"}"><div class="ct">${sign} 셀 박스 <i>16셀</i></div>
${[1, 2, 3, 4].map((k) => `<div class="kit"><em>키트 ${k}</em>${[1, 2, 3, 4].map(() => `<span>${sign}</span>`).join("")}</div>`).join("")}</div>`;
add("셀 박스", `${head("02 실물 공정", "셀 박스", "2A 키트 → R1 옆 +/− 박스")}${strip([2])}
${slot(90, 330, 470, 500, "2A 키트 포장 화면", "키트 ID · 4셀 묶음")}
<div class="arr" style="left:582px;top:540px">→</div>
<div class="boxes">${box("+")}${box("−")}</div>
<div class="chips" style="left:650px;top:760px"><div><b>2A 키트</b>4셀 박스 · run 16 A등급</div><div><b>셀 QR</b>2A 셀 ID (R0016-…)</div></div>`,
`3:00–3:50 (50초)
2A에서 포장한 키트 하나는 셀 4개 묶음입니다. 이 키트 4개가 R1 옆의 + 박스 16칸, 다른 4개가 − 박스 16칸이 됩니다. 박스마다 셀 방향이 정해져 있어서 R1은 +와 −를 번갈아 집습니다.
시연용 셀은 run 16 A등급 키트로 고정했고, 셀 QR에는 2A 셀 ID를 그대로 씁니다. 그래서 셀 하나를 읽으면 2A 검사 이력까지 바로 이어집니다.
(키트가 박스 안에 놓이는 실제 배치는 현장 사진으로 맞춥니다.)
출처: pack-production/docs/process.md "결정된 것", qr/README.md`, { sec: "02 실물 공정" });

add("R1", stationSlide("R1", "픽업 · QR 판독 · 슬롯 투입", [2], "R1 QR 판독 장면", "셀 ID 말풍선 라벨", "cells", "셀 4개 투입",
  [["픽업", "+/− 박스, 레시피 순서"], ["QR 판독", "최대 90° 회전 · 실패 시 미판독 트레이"], ["투입", "A+ · B− · C+ · D−"], ["기록", "팩 ID · 슬롯 · 셀 ID"]]),
`3:50–4:55 (65초)
팔레트 QR로 팩 ID를 잡고, 박스에서 집은 셀은 카메라 앞에서 QR을 읽습니다. 라벨이 앞뒤 두 장이라 최대 90°만 돌리면 읽힙니다. 못 읽으면 버리지 않고 미판독 트레이로 보내고, 같은 박스의 다음 칸을 집습니다.
읽은 셀은 A(+) B(−) C(+) D(−) 순서로 넣고, 어느 셀이 어느 슬롯에 들어갔는지 남깁니다.
출처: pack-production/docs/process.md "셀 ID 확인"`, { sec: "02 실물 공정" });

add("Vision 1", stationSlide("Vision 1", "뚜껑 닫기 전 셀 확인", [3], "Vision 1 화면", "셀 판정 표시", "checked", "셀 4개 확인",
  [["보는 것", "셀 유무 · 극성 · 들뜸"], ["빈칸 NG", "라인 위 재작업"], ["방향 NG", "R3에서 NG 적재"]]),
`4:55–5:30 (35초)
뚜껑을 덮으면 셀을 볼 수 없어서, 여기서 셀 유무와 극성, 들뜸을 마지막으로 확인합니다.
출처: pack-production/docs/process.md "판정 규칙"`, { sec: "02 실물 공정" });

add("R2 · Vision 2", stationSlide("R2 · Vision 2", "뚜껑 장착 · 확인", [4, 5], "R2 뚜껑 장착 · Vision 2 화면", "뚜껑 판정 표시", "lid", "뚜껑 장착",
  [["R2", "자석 뚜껑 장착 (용접 대신)"], ["Vision 2", "뚜껑 유무 · 방향 · 들뜸 · 기울기"]]),
`5:30–6:05 (35초)
실제 팩의 용접 대신 자석 뚜껑을 덮습니다. 뚜껑 방향이 틀리면 전압 측정 위치가 어긋나서 Vision 2가 방향과 기울기를 확인합니다.
출처: pack-production/docs/robot-control.md R2`, { sec: "02 실물 공정" });

add("전압 · R3", stationSlide("전압 · R3", "팩 판정 · OK/NG 적재", [6, 7], "전압 측정 · R3 적재 장면", "", "ok", "판정 · 적재",
  [["전압", "실린더 프로브 · 아두이노 측정"], ["판정", "기준 안 OK · 밖 NG"], ["R3", "OK / NG 트레이로 적재"]]),
`6:05–6:45 (40초)
전압은 로봇이 아니라 라인 위에서 실린더 프로브와 아두이노로 잽니다. PLC가 판정하고 R3는 그 결과대로 팩을 OK 또는 NG 트레이로 옮깁니다.
출처: pack-production/docs/robot-control.md "측정 스테이션과 R3 분류"`, { sec: "02 실물 공정" });

// architecture: three layers from bridge/README.md (line independence), icons + short bullets
const node = (x, y, w, h, ic, label, sub, fill, fg) =>
  `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="16" fill="${fill}"${fill === "#fff" ? ' stroke="#DFE6E2" stroke-width="2"' : ""}/>${icon(ic, x + 16, y + (h - 38) / 2, 38, fg)}<text x="${x + 66}" y="${y + h / 2 - (sub ? 4 : -8)}" font-size="21" font-weight="800" fill="${fg}">${label}</text>${sub ? `<text x="${x + 66}" y="${y + h / 2 + 21}" font-size="15" fill="${fg}" opacity=".75">${sub}</text>` : ""}`;
const line = (x1, y1, x2, y2, dash = false, both = false, color = "#4C5967") =>
  `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${color}" stroke-width="3" ${dash ? 'stroke-dasharray="8 7"' : ""} marker-end="url(#ah)" ${both ? 'marker-start="url(#ah)"' : ""}/>`;
const lbl = (x, y, t, anchor = "start", color = "#4C5967") => `<text x="${x}" y="${y}" font-size="15" font-weight="700" fill="${color}" text-anchor="${anchor}">${t}</text>`;
const band = (y, h, fill, num, name, sub, color) =>
  `<rect x="0" y="${y}" width="1000" height="${h}" rx="20" fill="${fill}"/><text x="22" y="${y + 40}" font-size="22" font-weight="800" fill="${color}">${num}</text><text x="22" y="${y + 68}" font-size="19" font-weight="800" fill="#1B2A41">${name}</text><text x="22" y="${y + 92}" font-size="14" fill="#4C5967">${sub}</text>`;
const arch = `<svg class="arch" width="1000" height="620" viewBox="0 0 1000 620">
<defs><marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0 10 5 0 10z" fill="#4C5967"/></marker></defs>
${band(0, 170, "#EEF2F6", "①", "라인", "필수", "#1B2A41")}
${band(190, 170, "#F2F5F3", "②", "스테이션", "필수 · Python", "#1B2A41")}
${band(380, 240, "#E8F6EF", "③", "기록", "덧붙임", "#1B8F5B")}
${node(220, 35, 560, 100, "plc", "PLC 6대", "래더 · 센서 · 컨베이어 · 스토퍼", "#1B2A41", "#fff")}
${node(840, 35, 145, 100, "monitor", "HMI", "터치 패널", "#fff", "#1B2A41")}
${line(782, 85, 836, 85, false, true)}
${node(230, 225, 175, 100, "robot", "로봇", "R1 · R2 · R3", "#fff", "#1B2A41")}
${node(420, 225, 175, 100, "camera", "비전", "V1 · V2", "#fff", "#1B2A41")}
${node(610, 225, 175, 100, "bolt", "전압", "측정 · 판정", "#fff", "#1B2A41")}
${line(317, 223, 317, 138, false, true)}${line(507, 223, 507, 138, false, true)}${line(697, 223, 697, 138, false, true)}
${lbl(712, 186, "핸드셰이크 (MC)")}
${line(205, 135, 205, 438, true, false, "#1B8F5B")}
${lbl(215, 375, "읽기만", "start", "#1B8F5B")}
${line(317, 327, 300, 438, true, false, "#1B8F5B")}${line(507, 327, 360, 438, true, false, "#1B8F5B")}${line(697, 327, 400, 438, true, false, "#1B8F5B")}
${lbl(560, 400, "결과 보고 (hub_client)", "start", "#1B8F5B")}
${node(190, 440, 280, 120, "hub", "Python 브리지", "라인 허브 · 팔레트 추적", "#22B573", "#fff")}
${line(472, 500, 498, 500)}
${lbl(485, 488, "API", "middle")}
${node(500, 440, 240, 120, "db", "battery-db", "PostgreSQL", "#fff", "#1B2A41")}
${line(742, 500, 798, 500)}
${lbl(770, 488, "SQL", "middle")}
${node(800, 440, 180, 120, "chart", "Grafana", "대시보드", "#fff", "#1B2A41")}
<text x="330" y="595" font-size="15" fill="#4C5967" text-anchor="middle">+ 라인 화면 (웹)</text>
</svg>`;
add("아키텍처", `${head("03 운전과 이력", "아키텍처", "라인 · 스테이션 · 기록 3층")}
<div style="position:absolute;left:90px;top:225px">${arch}</div>
<div class="bl arch-bl">
  <div><b>① 라인</b><span>PLC 래더 운전 · HMI 조작</span></div>
  <div><b>② 스테이션</b><span>로봇 · 비전 · 전압 Python<br>PLC와 직접 핸드셰이크</span></div>
  <div><b>③ 기록</b><span>브리지: PLC 읽기 + 스테이션 보고<br>→ 팔레트별 이벤트 → DB → Grafana</span></div>
</div>
<div class="pill g" style="position:absolute;left:1120px;top:735px;font-size:20px">③이 꺼져도 ①②는 그대로</div>`,
`6:45–7:45 (60초)
위에서부터 세 층입니다.
① PLC 래더가 라인을 운전하고, HMI 터치 패널로 조작합니다.
② 로봇, 비전, 전압 스테이션은 각자 Python 프로그램이 PLC와 직접 신호를 주고받습니다.
③ Python 브리지가 PLC 6대를 읽기만 하고, 스테이션이 보낸 결과(셀 QR, NG 사유, 전압값)를 그 시각의 팔레트에 붙여 API로 battery-db에 보냅니다. Grafana는 DB를 읽어 대시보드로 보여 줍니다.
③이 꺼져도 ①②는 그대로 돕니다. 잃는 것은 기록의 빈칸이지 생산이 아닙니다.
(현재: 브리지는 가짜 라인으로만 시험했고 실물 PLC 연결은 아직입니다. 팩 Grafana 대시보드는 준비 중입니다.)
출처: pack-production/bridge/README.md, battery-db/docs/architecture-proposal.md`, { sec: "03 운전과 이력" });

add("모니터링", `${head("03 운전과 이력", "모니터링", "HMI · 라인 화면 · Grafana · 팩 조회")}
${slot(90, 230, 695, 290, "HMI 화면 (사진)", "현장 터치 패널")}
${slot(815, 230, 695, 290, "브리지 라인 화면", "PLC 값 · 팔레트 번호 실시간")}
${slot(90, 545, 695, 290, "Grafana 대시보드", "수율 · NG율 · 알람 (팩 대시보드 준비 중)")}
${slot(815, 545, 695, 290, "팩 ID 조회", "A–D 슬롯 · 셀 ID · 2A 이력")}`,
`7:45–8:15 (30초)
같은 팩을 네 화면에서 봅니다. HMI는 현장 조작, 라인 화면은 브리지가 읽은 PLC 값과 팔레트 번호, Grafana는 누적 지표, 팩 조회는 한 팩의 셀 이력입니다.
(캡처 확보 후 채웁니다.)`, { sec: "03 운전과 이력" });

const tl = [["0:00", "라인 전경"], ["0:07", "2A 키트"], ["0:20", "투입 + HMI"], ["0:39", "R1 QR · 투입"], ["0:59", "검사 · R3 분류"], ["1:18", "2B 디지털 트윈"], ["1:28", "팩 ID로 DB 조회"], ["1:48", "이상 팩 추적 예"]];
add("시연", `${head("03 운전과 이력", "시연", "실물 시연 또는 영상")}
${slot(90, 235, 1040, 585, "시연 영상 1분 55초 (16:9)", "실물 시연이면 이 장에서 라인으로 전환 · 영상은 예비")}
<div class="tline">${tl.map((t) => `<div><b>${t[0]}</b><span>${t[1]}</span></div>`).join("")}</div>`,
`8:15–10:10 (115초)
(방식 확인 필요: 실물 시연인지 영상인지.)
실물 시연이면 이 장에서 라인으로 넘어가고, 오른쪽 순서대로 팩 하나를 따라갑니다. 라인이 멈추면 영상으로 대신합니다.
영상이면 1분 55초를 한 번 재생합니다. 우선 촬영: 투입과 HMI 동시 녹화, QR을 읽은 셀의 슬롯 안착, 같은 팩 ID 시험 DB 조회.`, { sec: "03 운전과 이력" });

const blank = (n) => Array.from({ length: n }, () => `<td><div class="blank"></div></td>`).join("");
add("검증 기준", `${head("04 결과와 다음", "검증 기준", "계획 기준 → 조정 기준")}${wip}
<table class="tb" style="left:90px;top:250px;width:1420px">
<tr><th style="width:250px">항목</th><th>계획 기준</th><th>왜</th><th>조정 기준</th><th>왜 바꿨나</th></tr>
${["R1 셀 투입", "검사 (비전 · 전압)", "R3 분류", "팩 이력 추적"].map((r) => `<tr><td><b>${r}</b></td>${blank(4)}</tr>`).join("")}
</table>`,
`10:10–10:40 (30초)
(작성 중: 계획서의 검증 기준과, 바뀐 경우 왜 바꿨는지를 팀에서 모아 채웁니다.)`, { sec: "04 결과와 다음", wip: true });

const res = [
  ["R2 뚜껑 공정", "달성", "ok", "PLC ↔ 로봇 신호 주고받기", "12/9 현장 검증"],
  ["R1 셀 투입", "확인 예정", "tbd", "가상 사이클 슬롯 기록 4/4", "실물은 로봇 PC ↔ PLC 통신까지"],
  ["허브 · 팩 조회", "확인 예정", "tbd", "가상 라인 스테이션 보고", "실물 팩 조회 화면 확보 예정"],
  ["R3 분류 · 전체 라인", "확인 예정", "tbd", "미시험", "로봇 완료 신호를 타이머로 대신하는 중"],
];
add("검증 결과", `${head("04 결과와 다음", "검증 결과", "12/15 저장소 · 시험 기록 기준")}${wip}
<div class="legend"><span class="st ok">달성</span><span class="st adj">조정</span><span class="st ng">미달</span><span class="st tbd">확인 예정</span></div>
<table class="tb" style="left:90px;top:270px;width:1420px">
<tr><th style="width:300px">항목</th><th style="width:200px">상태</th><th style="width:460px">결과</th><th>내용</th></tr>
${res.map((r) => `<tr><td><b>${r[0]}</b></td><td><span class="st ${r[2]}">${r[1]}</span></td><td>${r[3]}</td><td class="m">${r[4]}</td></tr>`).join("")}
</table>
<div class="src">자료: pack-production/AGENTS.md · bridge/README.md · 12/14 R1 가상 사이클 기록</div>`,
`10:40–11:20 (40초)
(작성 중: 현장 통합 시험 뒤 '확인 예정'을 달성 / 조정 / 미달 중 하나로 바꿉니다.)
현장 확인과 가상 확인을 나눠 읽습니다. R2는 PLC와 로봇의 신호 주고받기를 현장에서 확인했습니다.
R1 가상 시험: 팩 번호 1401, A:+1 B:−1 C:+2 D:−2, 투입 기록 4건, 결과 OK. 시연용 실물 팩 ID는 아닙니다.`, { sec: "04 결과와 다음", wip: true });

add("회고", `${head("04 결과와 다음", "회고", "어려웠던 점 · 배운 점")}${wip}
<div class="dif">${[1, 2, 3].map(() => `<div class="dr"><div class="dc e"><i>증상</i></div><div class="a">→</div><div class="dc e"><i>원인</i></div><div class="a">→</div><div class="dc e g"><i>조치</i></div></div>`).join("")}</div>
<div class="learn"><i>배운 점</i></div>`,
`11:20–12:15 (55초)
(작성 중: 팀원별 내용을 모아 채웁니다.)
후보 1. QR 판독 — 증상: 같은 라벨도 놓침 / 원인: 셀 곡면 · 회전으로 판독 각도가 바뀜 / 조치: 거리 · 조명 · 자세 고정, 라벨 1.5 cm, 앞뒤 두 장.
후보 2. 기록 수집 — 증상: 기록 · 통신 장애가 장비를 멈출 수 있음 / 원인: 제어와 기록이 같은 경로 / 조치: PLC가 제어, 허브는 읽기만.
출처: pack-production/qr/README.md, bridge/README.md`, { sec: "04 결과와 다음", wip: true });

const nx = [
  ["R1 실물 사이클", "로봇과 실물 사이클 시험", "시작 → 작업 중 → 완료"],
  ["R3 분류", "완료 · 에러 신호를 래더에 추가", "실제 완료 신호로 송출"],
  ["실물 팩 조회", "현장 라인에 허브 연결", "같은 팩 ID로 A–D 셀 조회"],
  ["같은 LOT 추적", "LOT로 팩 목록 조회 추가", "NG 셀 LOT의 다른 팩 목록"],
];
add("NEXT", `${head("04 결과와 다음", "NEXT", "NG 팩 → 셀 → 2A 이력")}
<div class="trace"><div><b>팩 ID</b><i>전압 · 판정</i></div><div class="a">→</div><div><b>슬롯 A–D</b><i>실물 셀 ID</i></div><div class="a">→</div><div><b>2A 셀 이력</b><i>등급 · 검사값</i></div><div class="a">→</div><div class="dash"><b>같은 LOT 팩</b><i>다음 검증</i></div></div>
<table class="tb lg" style="left:90px;top:400px;width:1420px">
<tr><th style="width:360px">남은 것</th><th style="width:560px">조치</th><th>풀리는 기준</th></tr>
${nx.map((r) => `<tr><td><b>${r[0]}</b></td><td>${r[1]}</td><td>${r[2]}</td></tr>`).join("")}
</table>
<div class="plan">고친 뒤 같은 팩 ID 조회로 다시 판정</div>`,
`12:15–13:10 (55초)
전압 NG는 예시입니다. DB에서 팩의 전압과 판정을 열고, 슬롯별 실물 셀 ID와 2A 등급 · 검사값까지 확인합니다. 다음 검증은 같은 LOT가 어느 팩에 들어갔는지 범위를 보는 것입니다. 운영 리콜 기능이 완성됐다고 말하지 않습니다.
마무리: 팩 ID 하나로 조립 위치와 셀 검사 이력을 같이 확인하는 구조를 만들었습니다.
출처: battery-db/api/README.md, schema/11_phys_cell.sql, pack-production/AGENTS.md`, { sec: "04 결과와 다음" });

add("감사합니다", `
<div class="cover-t" style="top:300px;font-size:110px">감사합니다</div>
<div class="cover-s" style="top:450px">Q&amp;A</div>
<img class="logo" src="${LOGO_R}" style="left:90px;top:730px;width:340px">
${slot(900, 120, 610, 680, "마지막 장면 한 장", "라인 전경이나 완성 팩", true)}`,
`13:10–15:00 Q&A (1분 50초: 시연 전환 · 발표자 교대 포함)`, { cls: "dark", sec: "" });

// ---------- page ----------
const css = fs.readFileSync(path.join(__dirname, "deck.css"), "utf8");
const esc = (s) => s.replace(/&(?!amp;)/g, "&amp;").replace(/</g, "&lt;");
const body = slides.map((s, i) =>
  `<section class="slide ${s.cls || ""}" id="s${i + 1}" data-title="${s.title}" data-sec="${s.sec}"${s.wip ? ' data-wip="1"' : ""}>${s.html}<div class="pg">${i + 1}</div><aside class="notes">${esc(s.notes)}</aside></section>`).join("\n");
const html = `<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><title>CellPacktory 2C 발표</title>
<style>${css}</style></head>
<body>
${body}
<button id="navbtn" title="장 목록 (G)">☰ <span id="pgn"></span></button>
<div id="nav"><div class="navin"><div class="navh">장 목록 <i>클릭해서 이동 · Esc 닫기</i></div><ol id="navlist"></ol></div></div>
<script>${fs.readFileSync(path.join(__dirname, "deck_nav.js"), "utf8")}</script>
</body></html>`;
fs.writeFileSync(OUT, html);
console.log("wrote", OUT, slides.length, "slides");
