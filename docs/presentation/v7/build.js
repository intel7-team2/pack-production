// node build.js  → ../deck/cellpacktory-2c-v7.html (한 파일. 그림은 안에 들어가고, 영상은 media/*.mp4를 옆에서 읽는다)
const fs = require('fs'), path = require('path'), at = f => path.join(__dirname, f);
const b64 = (f, t) => `data:${t};base64,${fs.readFileSync(f).toString('base64')}`;
const BR = path.join(__dirname, '..', '..', 'brand');
const LOGO = b64(path.join(BR, 'cellpacktory-logo-reverse.svg'), 'image/svg+xml');
const P = JSON.parse(fs.readFileSync(at('pack.json'), 'utf8')), C = P.cells;
const EX = P.sample ? ' · 예시 값' : '';

// 영상이 있으면 영상, 없으면 같은 이름의 그림(시뮬레이션), 그것도 없으면 찍을 장면을 적은 빈 틀
const ft = (name, x, y, w, h, cap, need) => {
  const mp4 = fs.existsSync(at(`media/${name}.mp4`)), jpg = fs.existsSync(at(`media/${name}.jpg`));
  const box = `left:${x}px;top:${y}px;width:${w}px;height:${h}px`;
  if (!mp4 && !jpg) return `<div class="ft none" style="${box}"><div>${need}</div></div>`;
  return `<div class="ft" style="${box}">${mp4 ? `<video src="../v7/media/${name}.mp4" muted loop playsinline></video>` : `<img alt="" src="${b64(at(`media/${name}.jpg`), 'image/jpeg')}"><span class="sim">시뮬레이션</span>`}${cap ? `<span class="cap">${cap}</span>` : ''}</div>`;
};
const todo = t => `<span class="ph">${t}</span>`;
const ST = [['투입', '하우징'], ['R1', '셀 4개'], ['비전 1', '유무·극성'], ['R2', '뚜껑'], ['비전 2', '들뜸'], ['전압', '4셀 직렬'], ['R3', '분류']];
const line = (top, cls = '') => `<div class="lin ${cls}" style="top:${top}px">${ST.map(([a, b], i) => `<div class="st"><b>${i + 1}</b><span>${a}</span><i>${b}</i></div>`).join('')}</div>`;

const XY = { A: [130, 130], B: [320, 130], C: [320, 320], D: [130, 320] };
const packSvg = () => `<svg class="packv" viewBox="0 0 450 460" role="img" aria-label="위에서 본 팩">
<rect x="20" y="20" width="410" height="410" rx="46" fill="#F3F6F8" stroke="#1B2A41" stroke-width="6"/>
${Object.entries(XY).map(([k, [x, y]]) => `<circle cx="${x}" cy="${y}" r="76" fill="none" stroke="#B8C5D1" stroke-width="3" stroke-dasharray="9 8"/>
<g data-pack="2-" style="transition:opacity .5s"><circle cx="${x}" cy="${y}" r="76" fill="${C[k].pole === '+' ? '#F4B92D' : '#3E84D6'}"/><text x="${x}" y="${y + 2}" text-anchor="middle" font-size="50" font-weight="800" fill="${C[k].pole === '+' ? '#1B2A41' : '#fff'}">${k}</text><text x="${x}" y="${y + 40}" text-anchor="middle" font-size="30" font-weight="700" fill="${C[k].pole === '+' ? '#1B2A41' : '#fff'}">${C[k].pole}</text></g>
<g data-pack="3-4" style="transition:opacity .5s"><circle cx="${x + 56}" cy="${y - 56}" r="22" fill="#22B573" stroke="#fff" stroke-width="4"/><path d="M${x + 46} ${y - 56}l8 8 13-15" fill="none" stroke="#fff" stroke-width="5"/></g>`).join('')}
<g data-pack="4-" style="transition:opacity .5s"><rect x="34" y="34" width="382" height="382" rx="36" fill="#1B2A41" opacity=".9"/><text x="225" y="240" text-anchor="middle" font-size="44" font-weight="800" fill="#fff">${P.pack}</text></g>
<g data-pack="6-" style="transition:opacity .5s"><text x="225" y="300" text-anchor="middle" font-size="36" fill="#9FE3C3" font-weight="700">${P.voltage}</text></g>
<g data-pack="7-" style="transition:opacity .5s"><rect x="135" y="386" width="180" height="66" rx="10" fill="#22B573"/><text x="225" y="431" text-anchor="middle" font-size="36" font-weight="800" fill="#fff">GOOD</text></g></svg>`;

const slides = [], add = (title, sec, notes, html, o = {}) => slides.push({ title, sec, notes, html, ...o });

add('표지', 15, `완성 팩을 손에 들고 시작합니다.
"이 팩에 셀 네 개가 들어 있습니다. 어떤 셀인지, 어떤 검사를 거쳤는지 이따가 이 팩으로 보여 드리겠습니다."
이 팩은 시연 때 조회할 팩과 같은 것이어야 합니다.`,
`${ft('cover', 0, 0, 1600, 900, '', '')}
<div style="inset:0;background:linear-gradient(90deg,#1B2A41 35%,rgba(27,42,65,.25))"></div>
<img src="${LOGO}" alt="CellPacktory" style="left:90px;top:84px;width:400px">
<div style="left:90px;top:330px;font-size:88px;font-weight:800;letter-spacing:-3px;line-height:1.15">팩마다 기록이 남는<br>배터리 조립 라인</div>
<div class="mut" style="left:94px;top:590px;font-size:30px">인텔 과정 B 프로젝트 · 2C · 2026년 12월</div>`, { dark: 1 });

add('공장은 어디로 가나', 45, `지금 공장이 어디까지 왔는지부터 짧게 보겠습니다.
자동화는 사람이 정한 순서를 기계가 반복하는 단계입니다. 전 세계 공장에서 도는 산업용 로봇이 2025년에 500만 대를 넘었습니다.
그다음이 설비가 기록을 남기는 단계, 그 기록으로 판단하는 단계입니다. 요즘 말하는 피지컬 AI가 여기 있습니다.
출처: IFR World Robotics 2026 (2026-09-24)`,
`<h1>공장은 시킨 일을 반복하는 곳에서<br>스스로 판단하는 곳으로 가고 있습니다</h1>
<div class="ages"><div><b>자동화</b><p>사람이 정한 순서를<br>기계가 반복합니다.</p></div><div data-s="1" class="now"><b>스마트 공장</b><p>설비가 서로 연결되고<br>한 일이 기록으로 남습니다.</p></div><div data-s="2"><b>피지컬 AI</b><p>쌓인 기록으로 배운 AI가<br>로봇과 설비를 움직입니다.</p></div></div>
<div style="left:90px;top:640px;font-size:30px">전 세계 공장의 산업용 로봇 <b class="num" style="font-size:72px;letter-spacing:-2px;margin:0 8px;color:#5BD39D">500만 대</b> 2025년, 1년 새 9% 증가</div>
<div class="src">IFR, World Robotics 2026</div>`, { dark: 1 });

add('한국의 빈칸', 45, `한국은 직원 1만 명당 산업용 로봇이 1,066대로 세계 1위입니다.
그런데 공장을 가진 중소·중견 제조기업 중에 AI를 활용한다고 답한 곳은 1.5%였습니다.
스마트공장을 도입한 곳도 다섯 곳 중 하나이고, 그중 73.8%는 기초 단계입니다.
두 숫자는 조사 대상이 다릅니다. 앞은 제조업 전체 로봇 밀도, 뒤는 중소·중견 제조기업 설문입니다. 질문이 나오면 그렇게 답합니다.
출처: IFR 2026-11-12 / 중소벤처기업부 2025년 스마트제조혁신 실태조사 (2026-11-06 등록, 2024년 기준)`,
`<h1>한국은 로봇이 가장 촘촘한 나라인데,<br>AI를 쓰는 공장은 아직 드뭅니다</h1>
<div class="vs"><div><div class="n num">1,066<small>대</small></div><div class="bar"><i style="width:100%"></i></div><p>직원 1만 명당 산업용 로봇<br><b>세계 1위</b></p></div>
<div data-s="1"><div class="n num g">1.5<small>%</small></div><div class="bar"><i class="g" style="width:1.5%;min-width:10px"></i></div><p>AI를 활용하는 중소·중견 제조기업<br>스마트공장 도입 <b>19.8%</b>, 그중 <b>73.8%</b>가 기초 단계</p></div></div>
<div class="src">IFR, Robot Density 2026 (2025년 값) · 중소벤처기업부, 2025년 스마트제조혁신 실태조사 (2024년 기준)</div>`);

add('저희가 고른 문제', 45, `저희도 로봇으로 팩을 조립해 보여 드리는 데서 끝낼 수 있었습니다.
그런데 완성된 팩에 문제가 생겼을 때 어느 셀, 어느 공정부터 봐야 하는지 답하려면 만드는 동안 기록이 남아 있어야 합니다.
그래서 조립과 기록을 처음부터 같이 만들었습니다.
배터리는 이 질문이 곧 법이 됩니다. EU는 2027년 2월 18일부터 전기차 배터리 등에 배터리 여권을 의무화합니다. 저희가 여권을 만든 것은 아니고, 같은 방향의 예로만 말씀드립니다.
출처: 유럽연합 집행위원회 Digital Product Passport – Batteries`,
`<div style="left:90px;top:150px;font-size:76px;font-weight:800;line-height:1.28;letter-spacing:-2.5px">이 팩에 문제가 생기면<br>어느 셀, 어느 공정부터<br>봐야 할까요?</div>
<div data-s="1" style="left:90px;top:540px;width:1420px;display:grid;grid-template-columns:1fr 1fr;gap:80px;font-size:27px;line-height:1.55"><div style="border-top:4px solid var(--g);padding-top:20px"><b>저희가 만든 것</b><br><span class="mut">팩을 조립하면서 셀, 검사값, 판정, 작업자 조작을 팩 번호에 묶어 남기는 라인</span></div><div style="border-top:4px solid #3B506B;padding-top:20px"><b>2027년 2월 18일</b><br><span class="mut">EU, 전기차·산업용 배터리에 배터리 여권 의무화. 배터리마다 이력을 요구합니다.</span></div></div>
<div class="src">European Commission, Digital Product Passport: Batteries</div>`, { dark: 1 });

const g0 = Date.UTC(2026, 10, 16), gx = (m, d) => (Date.UTC(2026, m - 1, d) - g0) / 864e5 * 21;
const G = [['설계', [11, 20], [12, 10], '#8A9BAC'], ['PLC · 로봇 · HMI', [12, 2], [12, 19], '#1B2A41'], ['비전 · 전압 · 셀 QR', [12, 3], [12, 19], '#3E84D6'], ['허브 · DB · 화면', [12, 2], [12, 19], '#22B573'], ['통합 시험 · 촬영', [12, 21], [12, 22], '#F4B92D']];
add('팀과 일정', 35, `11월 20일에 공정 설계로 시작해서 12월 초부터 네 갈래를 동시에 진행했습니다.
(이름을 채웁니다. 최종 발표일도 확인합니다.)
막대는 저장소 커밋 날짜 기준입니다.`,
`<h1>네 갈래를 한 달 동안 동시에 만들었습니다</h1>
<table style="top:220px"><tr><th style="width:290px">맡은 일</th><th style="width:270px">이름</th><th style="padding-left:20px"><div style="position:relative;height:24px">${[[11, 16], [11, 23], [11, 30], [12, 7], [12, 14], [12, 21]].map(([m, d]) => `<span class="num" style="position:absolute;left:${gx(m, d)}px">${m}/${d}</span>`).join('')}</div></th></tr>
${G.map(([n, a, b, c], i) => `<tr><td class="k" style="height:104px;vertical-align:middle">${n}</td><td style="vertical-align:middle">${todo('이름')}</td><td style="padding-left:20px;vertical-align:middle"><div style="position:relative;height:34px"><i style="position:absolute;left:${gx(...a)}px;width:${gx(...b) - gx(...a) + 21}px;height:34px;border-radius:6px;background:${c}"></i></div></td></tr>`).join('')}</table>
<div class="src">막대: pack-production · battery-db 커밋 기록</div>`, { todo: 1 });

add('디지털 트윈에서 시작', 20, `(5초 클립이 자동으로 돕니다. 길게 설명하지 않습니다.)
앞 과정에서 셀 검사 라인을 디지털 트윈으로 만들었고, 거기서 검사한 셀의 ID와 검사값이 DB에 있습니다.
오늘 실물 셀에 붙은 QR이 그 셀 ID입니다. 이제 실물 라인으로 넘어가겠습니다.`,
`${ft('twin', 0, 0, 1600, 900, '', '디지털 트윈 5초<br>2A 셀 검사 → 2B 포장')}
<div style="left:0;right:0;bottom:0;padding:70px 90px 60px;background:linear-gradient(transparent,#0E1622 60%);color:#fff"><div style="font-size:50px;font-weight:800;letter-spacing:-1px">디지털 트윈에서 검사한 셀을 실물 라인으로 가져왔습니다</div></div>`, { dark: 1, todo: 1 });

add('실물 라인', 35, `하우징 하나가 일곱 자리에 차례로 섭니다.
PLC 다섯 대가 컨베이어와 스토퍼를 맡고, 자리마다 로봇이나 카메라에 시작 신호를 줍니다.
(영상에 맞춰 왼쪽부터 짚습니다.)`,
`<h1>하우징 하나가 일곱 자리를 지나 팩이 됩니다</h1>
${ft('line_real', 90, 180, 1420, 470, '', '라인 전체 · 실물 15초<br>R1 쪽 끝에서 비스듬히, 팩 하나가 끝까지')}
${line(690)}`, { todo: 1 });

add('로봇과 비전이 하는 일', 55, `네 화면은 각 PC에서 실제로 도는 프로그램입니다. 실물 영상과 같은 시각입니다.
R1은 셀을 집어 QR을 읽고, 극성에 맞는 자리에 넣습니다.
비전 1은 네 칸의 셀 유무와 극성, 비전 2는 뚜껑 윗선의 높이를 봅니다.
전압은 실린더가 핀을 내려 4셀 직렬 전압을 잽니다.
(월요일 촬영본으로 바뀌면 왼쪽 실물, 오른쪽 화면으로 나옵니다.)`,
`<h1 style="top:44px;font-size:46px">집고, 읽고, 확인하고, 잽니다</h1>
${ft('r1', 90, 130, 700, 340, 'R1 셀 QR을 읽고 넣기')}${ft('v1', 810, 130, 700, 340, '비전 1 셀 유무와 극성')}
${ft('v2', 90, 490, 700, 340, '비전 2 뚜껑 들뜸')}${ft('volt', 810, 490, 700, 340, '전압 4셀 직렬')}`, { todo: 1 });

add('신호가 기록이 되는 길', 50, `맨 아래 설비가 움직이면 PLC 신호가 바뀝니다. 허브가 그 신호를 0.1초마다 읽어서 이벤트로 바꿉니다.
셀 QR이나 NG 사유처럼 PLC가 모르는 값은 로봇과 비전 프로그램이 허브에 보고합니다.
허브는 PLC에 쓰지 않습니다. 허브나 DB를 꺼도 라인은 그대로 돕니다. 잃는 것은 기록뿐입니다.
그래서 이미 돌고 있는 공장에도 같은 방식으로 붙일 수 있다고 봅니다.`,
`<h1>설비를 바꾸지 않고 읽기만 해서 기록을 만듭니다</h1>
<div class="lay" style="top:200px"><b>화면</b><div class="it"><span>라인<i>지금 무슨 일이</i></span><span>데이터<i>팩마다 이력</i></span><span>MES<i>계획 대비 실적</i></span><span>HMI<i>작업자 조작</i></span></div></div>
<div class="lay" style="top:346px"><b>DB</b><div class="it"><span style="background:#E4F6ED">PostgreSQL 공용 DB<i>2A 셀 검사 · 2C 팩 조립 · 2B가 같은 DB를 씁니다</i></span></div></div>
<div class="lay" style="top:492px" data-s="1"><b>허브</b><div class="it"><span class="hub">PLC 신호를 0.1초마다 읽어 이벤트로<i>팩 번호를 매기고 센서 순서로 따라갑니다. PLC에는 쓰지 않습니다</i></span></div></div>
<div class="lay" style="top:638px;border-bottom:2px solid var(--line)"><b>현장</b><div class="it"><span>PLC 5대<i>컨베이어 · 스토퍼</i></span><span>Indy7 3대<i>셀 · 뚜껑 · 분류</i></span><span>비전 2대<i>셀 · 뚜껑</i></span><span>ESP32<i>팩 전압</i></span></div></div>`);

const rows = [
  [1, '투입', 'pack.identified', `팩 번호 <b>${P.pack}</b>가 생깁니다`],
  [2, 'R1', 'pack.cell_placed ×4', `셀 ID 네 개와 칸. A ← <b>${C.A.id}</b>`],
  [3, '비전 1', 'pack.inspected', `<b>OK</b> · ${P.v1} · 사진`],
  [4, 'R2', 'pack.lidded', '뚜껑 <b>체결</b>'],
  [5, '비전 2', 'pack.inspected', '<b>OK</b> · 윗선 높이 · 사진'],
  [6, '전압', 'pack.voltage', `<b>${P.voltage}</b> · 합격 범위 14.4~16.8 V`],
  [7, 'R3', 'pack.sorted', `<b>${P.bin}</b>에 놓음`],
];
add('팩 하나의 기록', 90, `가장 보여 드리고 싶은 장입니다. 한 번 누를 때마다 팩이 다음 자리로 갑니다.
투입: 허브가 팩 번호를 매깁니다.
R1: 셀 네 개의 ID가 칸마다 묶입니다. 이 ID로 2A 검사값을 찾을 수 있습니다.
비전 1, 뚜껑, 비전 2, 전압: 판정과 값이 같은 팩 번호에 붙습니다.
R3: 어느 박스 몇 번 칸에 있는지까지 남습니다.
이 일곱 줄이 자동으로 생깁니다. 사람이 적는 것은 없습니다.
(실물 팩을 돌린 뒤 pack.json을 그 팩 값으로 바꿉니다.)`,
`<h1>자리를 지날 때마다 팩에 기록이 한 줄씩 붙습니다</h1>
${line(176)}${packSvg()}
<div class="led"><div class="row hd" style="font-size:18px"><span>자리</span><span>이벤트</span><span>남는 값${EX}</span></div>
${rows.map(([n, a, b, c]) => `<div class="row off" data-n="${n}"><b>${a}</b><code>${b}</code><span>${c}</span></div>`).join('')}</div>`, { steps: 7 });

const cy = { A: 20, B: 160, C: 300, D: 440 };
add('거꾸로 찾기', 50, `앞에서 드린 질문으로 돌아가겠습니다. 이 팩에 문제가 생기면 어디부터 볼까요?
팩 번호를 넣으면 셀 네 개가 나옵니다. (C를 누릅니다.)
C는 2A에서 3,540 mV, 28 mΩ으로 통과한 셀입니다. 네 셀 중 전압이 가장 낮고 저항이 가장 높습니다. 이 팩이 의심되면 저는 C부터 봅니다.
같은 키트에서 나온 셀이 어느 팩에 갔는지 자동으로 찾는 기능은 다음 단계입니다.
셀 ID와 검사값은 2A run 16의 기록 그대로입니다. 2A는 디지털 트윈이라 검사값은 시뮬레이션 값입니다. 질문이 나오면 이렇게 답합니다.`,
`<h1>팩 번호 하나로 셀의 검사값까지 거슬러 갑니다</h1>
<div class="tr"><svg viewBox="0 0 1420 560">${Object.entries(cy).map(([k, y]) => `<path data-c="${k}" d="M290 280C370 280 350 ${y + 55} 430 ${y + 55}"/><path data-c="${k}" d="M850 ${y + 55}C930 ${y + 55} 910 280 990 280"/>`).join('')}</svg>
<div class="node" style="left:0;top:200px;width:290px;height:160px;background:#1B2A41;color:#fff;border:0"><span style="color:#AFC0D1">팩</span><b style="font-size:46px">${P.pack}</b><span style="color:#AFC0D1">${P.voltage} · ${P.bin}</span></div>
${Object.entries(cy).map(([k, y]) => `<button class="node" data-cell="${k}" style="left:430px;top:${y}px;width:420px;height:112px"><b>${k} (${C[k].pole}) ${C[k].id}</b><span>R1이 QR로 읽음</span></button>`).join('')}
${Object.keys(cy).map(k => `<div class="node" data-of="${k}" hidden style="left:990px;top:140px;width:430px;height:280px;border-color:#1B2A41"><span>2A 셀 검사 · run 16</span><b class="num" style="font-size:52px;margin-top:6px">${C[k].ocv.toLocaleString()} mV</b><b class="num" style="font-size:52px">${C[k].ir} mΩ</b><span style="margin-top:12px">키트 ${C[k].box}</span></div>`).join('')}</div>
<div class="src">셀 ID · 검사값: 2A 디지털 트윈 run 16 기록 (검사값은 시뮬레이션)${P.sample ? ' · 팩 번호, 전압, 칸은 예시' : ''}</div>`);

add('실물 시연', 150, `0:00 하우징을 올립니다. 화면은 /data (라인 데이터).
0:20 R1이 셀 네 개를 넣는 동안, 셀 ID가 팩 이력에 채워지는 것을 짚습니다.
1:00 비전 1 → 뚜껑 → 비전 2.
1:40 전압, R3 분류.
2:10 방금 만든 팩의 줄을 읽고, 손에 든 팩을 내려놓습니다.
라인이 멈추면: 30초 안에 안 풀리면 backup 영상으로 넘어갑니다. 멈춘 이유가 HMI와 허브에 남는 것을 보여 주고 다음 장(멈춤도 기록)으로 이어도 됩니다.
담당: 투입 __ / HMI __ / 화면 __ / 설명 __`,
`${ft('backup', 0, 0, 1600, 900, '', '')}
<div style="left:90px;top:300px;font-size:150px;font-weight:800;letter-spacing:-5px">실물 시연</div>
<div class="mut" style="left:98px;top:510px;font-size:34px">하우징을 올린 순간부터 이력이 다 찰 때까지, 팩 하나</div>`, { dark: 1, todo: 1 });

const stop = [['멈춤', '노랑 트레이가 비어<br>R1이 멈추고 이유를 씀'], ['표시', 'HMI에 알람,<br>허브에 같은 이유'], ['사람', '트레이를 채우고<br>교체 확인 → 재개'], ['기록', '어떤 버튼을<br>몇 시 몇 분에 눌렀는지']];
add('멈춤도 기록', 30, `라인은 멈춥니다. 중요한 건 왜 멈췄고 사람이 무엇을 했는지가 남는 것입니다.
트레이가 비면 R1이 이유를 쓰고, HMI와 허브에 같이 뜹니다.
작업자가 HMI에서 교체 확인을 누르면 그 조작도 이벤트로 남습니다.
(12/21에 실물 HMI로 확인한 뒤 씁니다. 확인이 안 되면 이 장은 뺍니다.)`,
`<h1>멈춘 이유와 사람이 한 조작도 같은 곳에 남습니다</h1>
<div style="left:90px;top:210px;width:1420px;display:grid;grid-template-columns:repeat(4,1fr);gap:40px">${stop.map(([a, b], i) => `<div data-s="${i}" style="border-top:5px solid ${i === 3 ? 'var(--g)' : 'var(--navy)'};padding-top:20px"><b style="font-size:34px">${a}</b><div class="mut" style="font-size:24px;line-height:1.5;margin-top:8px">${b}</div></div>`).join('')}</div>
${ft('hmi', 90, 440, 900, 390, '', 'HMI에서 교체 확인을 누르는 손 · 실물 8초')}${ft('data', 1010, 440, 500, 390, '허브 실시간 이벤트')}`, { todo: 1 });

const R = [['셀 추적률', '기록된 셀 / 넣은 셀'], ['QR 한 번에 읽기', '첫 시도 성공 / 전체'], ['팩 하나 만드는 시간', '투입 → 분류'], ['불량 검출', '일부러 넣은 불량 중 잡은 수'], ['기록 누락', '빠진 이벤트 / 있어야 할 이벤트'], ['허브를 껐을 때', '라인이 계속 돈 팩 수']];
add('결과', 60, `(12/21~22 시험 값으로 채웁니다. 시험한 팩 수를 꼭 같이 말합니다.)
측정: 추적률·QR·누락은 허브 이벤트, 시간은 투입과 분류 이벤트의 시각 차, 불량과 허브 끄기는 현장 시험.
목표에 못 미친 것도 그대로 말합니다.`,
`<h1>측정한 것</h1><div class="mut" style="left:90px;top:156px;font-size:26px">시험한 팩 ${todo('몇 개')}</div>
<div class="res">${R.map(([a, b]) => `<div><div class="v tbd">–</div><b>${a}</b><p>${b}</p></div>`).join('')}</div>`, { todo: 1 });

add('배운 점', 40, `두 가지만 말씀드립니다.
QR: 셀이 둥글고 돌아가서 같은 라벨도 놓쳤습니다. 라벨을 1.5 cm로 키우고 앞뒤로 두 장 붙이고, 읽을 때 셀을 돌렸습니다.
기록: 처음에는 기록이 라인을 세울 수 있다는 걱정이 있었습니다. 그래서 허브는 읽기만 하게 했습니다.
(팀원 이야기를 하나 더 넣습니다.)`,
`<h1>만들면서 바꾼 것</h1>
<table style="top:210px"><tr><th style="width:250px"></th><th style="width:390px">막힌 것</th><th style="width:390px">이유</th><th>바꾼 것</th></tr>
<tr><td class="k">셀 QR</td><td>같은 라벨도 어떤 때는 안 읽힘</td><td>셀이 둥글고, 집을 때마다 돌아간 각도가 다름</td><td>라벨 1.5 cm, 앞뒤 두 장, 카메라 앞에서 셀을 돌리며 읽기</td></tr>
<tr><td class="k">기록과 제어</td><td>기록하다 라인이 설 수 있음</td><td>제어와 기록이 같은 길을 쓰면 하나가 막힐 때 같이 막힘</td><td>PLC가 제어하고, 허브는 읽기만</td></tr>
<tr><td class="k">${todo('팀원 이야기')}</td><td></td><td></td><td></td></tr></table>`, { todo: 1 });

const N = [['1', '영향 범위 찾기', '문제 셀 → 같은 키트의 셀이 들어간 팩', '셀 ID, 키트, 칸', '1명 · 2주'], ['2', '주문 단위 생산', '주문 → 작업 지시 → 4셀·6셀 레시피', '사이클 시간, 계획 대비 실적', '2명 · 3주'], ['3', '미리 거르기', '셀 검사값으로 팩 전압과 NG를 예측', '셀 검사값 ↔ 팩 전압 짝', '2명 · 4~6주'], ['4', '로봇에 되돌리기', '비전 결과로 집는 위치와 힘을 스스로 보정', '사진, 실패 이유, 사람이 한 조작', '2명 · 이후']];
add('이 기록으로 할 수 있는 것', 60, `지금까지는 기록을 모으는 일이었습니다. 이제 그 기록으로 할 수 있는 일입니다.
첫째, 문제 셀 하나로 영향받은 팩을 바로 찾습니다.
둘째, 주문부터 작업 지시까지 잇습니다. MES 화면은 지금 기록 재생으로 돌고 있습니다.
셋째, 셀 검사값과 팩 전압이 짝으로 쌓이면 조립 전에 위험한 조합을 거를 수 있습니다.
넷째, 사진과 실패 이유, 사람이 고친 방법은 로봇이 배울 자료가 됩니다. 처음에 말씀드린 피지컬 AI가 이 자리입니다.
인원과 기간은 저희 팀 속도로 어림한 값입니다.`,
`<h1>기록이 쌓이면 할 수 있는 일이 늘어납니다</h1>
<table style="top:210px"><tr><th style="width:60px"></th><th style="width:300px">다음</th><th style="width:520px">하는 일</th><th>이미 쌓고 있는 기록</th><th style="width:170px">인원 · 기간</th></tr>
${N.map(([n, a, b, c, d], i) => `<tr${i === 3 ? ' style="background:#EAF8F1"' : ''}><td class="k num" style="color:#178A56;padding-left:12px">${n}</td><td class="k" style="font-size:27px">${a}</td><td>${b}</td><td class="mut">${c}</td><td class="num">${d}</td></tr>`).join('')}</table>
<div class="src">인원 · 기간은 지금 팀 속도로 어림한 값</div>`);

add('감사합니다', 0, `팩을 다시 듭니다. "이 팩의 기록은 지금도 조회할 수 있습니다. 질문 받겠습니다."`,
`${ft('end', 0, 0, 1600, 900, '', '')}<div style="inset:0;background:rgba(27,42,65,.72)"></div>
<div style="left:90px;top:310px;font-size:120px;font-weight:800;letter-spacing:-4px">감사합니다</div><img src="${LOGO}" alt="CellPacktory" style="left:90px;top:760px;width:340px">`, { dark: 1 });

// ---- 부록 (질문이 나오면)
add('부록 · PLC 신호 연결', 0, `"PLC끼리는 어떻게 통하나요?" 질문용.
다섯 대가 서로 직접 잇지 않고 모두 .110을 거칩니다. 그래서 .110을 맨 먼저 켭니다.`,
`<h1>PLC 다섯 대는 .110을 거쳐 신호를 주고받습니다</h1>
<table style="top:220px"><tr><th style="width:380px">구간</th><th>보낼게</th><th>받을 수 있어</th><th>NG 표시</th></tr>
${[['.150 R1 → .140 비전 1', 'B203 → B240 → B140', '–', '–'], ['.140 비전 1 → .130 R2', 'B202 → B230 → B130', 'B209 → B241 → B141', 'B212 → B232 → B132'], ['.130 R2 → .120 전압', 'B201 → B220 → B120', 'B208 → B231 → B131', 'B211 → B222 → B122'], ['.120 전압 → .110 R3', 'B200 → B300', 'B223 → B123', 'B20D → B30D']].map(r => `<tr>${r.map((c, i) => `<td${i ? ' class="num"' : ' class="k"'}>${c}</td>`).join('')}</tr>`).join('')}</table>
<div class="src">래더 12/18~12/19</div>`, { app: 'A1' });

add('부록 · 비전 보정 픽', 0, `(R2 팀이 실물로 확인한 경우에만 본문으로 옮깁니다. 위치는 8번 장 다음.)`,
`<h1>집을 자리가 어긋나도 카메라가 맞춰 줍니다</h1>
${ft('pick', 90, 200, 900, 620, '', '보정 전과 후 · 같은 각도에서 10초<br>뚜껑을 일부러 돌려 놓고 집기')}
<div style="left:1040px;top:220px;width:470px;font-size:26px;line-height:1.6">${todo('R2 팀 확인 필요')}<br><br>몇 mm, 몇 도까지 맞추는지<br>몇 번 중 몇 번 성공했는지</div>`, { app: 'A2', todo: 1 });

add('부록 · 출처', 0, '', `<h1>출처</h1>
<table style="top:200px;font-size:22px"><tr><th style="width:560px">쓴 내용</th><th>자료</th></tr>
<tr><td>산업용 로봇 500만 대, 9% 증가 (2025)</td><td>IFR, World Robotics 2026, 2026-09-24<br><span class="mut">ifr.org/ifr-press-releases/news/five-million-robots-now-operate-in-factories-globally</span></td></tr>
<tr><td>한국 1,066대, 세계 1위 (2025)</td><td>IFR, 2026-11-12<br><span class="mut">ifr.org/ifr-press-releases/news/robot-density-highest-in-south-korea-singapore-and-germany</span></td></tr>
<tr><td>AI 활용 1.5%, 스마트공장 19.8%, 기초 73.8%</td><td>중소벤처기업부, 2025년 스마트제조혁신 실태조사 (2024년 기준), 2026-11-06<br><span class="mut">mss.go.kr 통계 reSeq=2229</span></td></tr>
<tr><td>배터리 여권 2027-02-18</td><td>European Commission, Digital Product Passport: Batteries<br><span class="mut">single-market-economy.ec.europa.eu/single-market/digital-product-passport/batteries_en</span></td></tr></table>`, { app: 'A3' });

const esc = s => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
let t = 0; const mm = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
const body = slides.map((s, i) => {
  const time = s.app ? '부록' : s.sec ? `${mm(t)}–${mm(t += s.sec)}` : `${mm(t)}–15:00`;
  return `<section class="slide${s.dark ? ' dark' : ''}" data-title="${esc(s.title)}" data-time="${time}" data-notes="${esc(s.notes)}"${s.steps ? ` data-steps="${s.steps}"` : ''}${s.todo ? ' data-todo="1"' : ''}${s.app ? ` data-app="${s.app}"` : ''}>${s.html}<div class="pg">${s.app || i + 1}</div></section>`;
}).join('\n');
const out = path.join(__dirname, '..', 'deck', 'cellpacktory-2c-v7.html');
fs.writeFileSync(out, `<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>CellPacktory 2C 발표 v7</title><style>${fs.readFileSync(at('deck.css'), 'utf8')}</style></head><body>${body}
<button id="navbtn" title="장 목록 (G) · 발표 노트 (N) · 전체 화면 (F)" aria-label="장 목록">☰</button><div id="nav"><ul id="navlist"></ul></div><div id="notes"></div><script>${fs.readFileSync(at('deck.js'), 'utf8')}</script></body></html>`);
console.log(out, slides.length, '장', mm(t), '+ Q&A', mm(900 - t), Math.round(fs.statSync(out).size / 1024) + ' KB');
