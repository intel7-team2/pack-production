// 장표 내용과 대본. 순서 = 발표 대본 12꼭지 + 시연 6단계. 괄호 안은 말하지 않는 메모
module.exports = ({ TEAM, logo, inst, has, src, parts, map }) => {
const { ic, ig, scene, line: L } = parts, slides = [], add = (title, sec, notes, html, o = {}) => slides.push({ title, sec, notes, html, ...o });
const vd = (f, x, y, w, h, o = {}) => `<div class="vd ${o.cls || ''}" ${o.at || ''} style="left:${x}px;top:${y}px;width:${w}px;height:${h}px;--op:${o.op || '50% 50%'}">${has(f) ? (f.endsWith('mp4') ? `<video src="${src(f)}" muted loop playsinline preload="auto"${o.id ? ` id="${o.id}"` : ''}></video>` : `<img alt="" src="${src(f)}">`) : `<span class="tg">${f} 자리</span>`}${o.t ? `<span class="tg">${o.t}</span>` : ''}${o.sp ? `<span class="sp">${o.sp}</span>` : ''}</div>`;
const hd = (k, t) => `<div class="hd"><em>${k}</em><h1>${t}</h1></div>`, svg = (x, y, w, h, s) => `<svg viewBox="0 0 ${w} ${h}" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px" fill="none">${s}</svg>`;
const tx = (x, y, t, fs, c = '#F2F5F9', o = {}) => `<text x="${x}" y="${y}" font-size="${fs}" font-weight="${o.w || 700}" fill="${c}" text-anchor="${o.a || 'middle'}">${t}</text>`;
const wire = (d, c, k = 0, base = '#3A4759', w = 4) => `<path d="${d}" stroke="${base}" stroke-width="${w}"/><path class="flow d${k % 4}" pathLength="100" d="${d}" stroke="${c}" stroke-width="${w + 3}"/>`;
const J = '#6FB1EA', C = '#58BFAE', R = '#E0AC57', OK = '#4CC38A', NG = '#F0616D', MU = '#93A1B3', Y = '#F4B92D', B = '#3E84D6', LEAD = (TEAM.find(m => m.lead) || {}).name || '(이름)';
const shade = (w, s = '') => `<div style="left:0;top:0;width:${w}px;height:260px;background:linear-gradient(180deg,rgba(8,12,19,.94),transparent);${s}"></div>`;

// ───────── 1 오프닝
add('표지', 30, `안녕하십니까. 2조 CellPacktory 팀장 ${LEAD}입니다.
저희는 배터리 팩을 조립하는 라인을 만들었습니다. 실제 공장에 비하면 아주 단순한 라인입니다. 그래도 만들면서 부딪힌 문제는 현장에서 겪는 문제와 많이 닮아 있었습니다. 오늘은 그 이야기를 하겠습니다.
(뒤 영상: 12/22 실물, 1.5배속)`,
`${vd('cover.mp4', 0, 0, 1600, 900)}<div class="shL"></div><div style="left:72px;top:48px;background:#fff;padding:8px 14px"><img src="${inst}" alt="교육 기관" style="height:40px;display:block"></div>
<img src="${logo}" alt="CellPacktory" style="left:66px;top:270px;width:640px"><div style="left:72px;top:440px;font-size:54px;font-weight:800;letter-spacing:-1.5px">배터리 팩 조립 라인</div>
<div style="left:72px;top:690px;font-size:23px;line-height:1.7;color:#C6D0DC;width:940px">[인텔] AI 융합 DX 마스터 클래스 7기 · 로봇 프로젝트<br>${TEAM.map(m => (m.name || '이름') + (m.lead ? ' (팀장)' : '')).join(' · ')}<br>2026. 12. 23</div>`);

// ───────── 2 배경
add('배경', 75, `한국 제조는 자동화를 넘어 지능화로 가고 있습니다. 로봇은 이미 많습니다. 제조업 직원 만 명당 1,066대로 세계 1위입니다.
(클릭) 그런데 국내 제조기업의 99.6%는 중소기업이고, 중소 제조기업의 AI 전환율은 아직 1% 정도입니다. 비용도 문제지만, 현장에서 이걸 할 수 있는 사람이 부족합니다. 저희가 듣는 이 과정도 그래서 있는 거라고 생각합니다.
그럼 현장에서는 뭘 할 줄 알아야 할까요. (클릭) 중소기업에 AI가 어디에 필요하냐고 물었더니 품질관리, 생산 최적화, 공정 자동화를 꼽았습니다.
(클릭) 저희는 이 중에서 품질관리를 골랐습니다. 그리고 그걸 배터리 팩 라인에서 직접 해 봤습니다.
(1,066대는 제조업 전체, 1%는 중소 제조기업이라 서로 비교하지 않습니다.)`,
`${hd('배경', '현장의 품질관리')}
<div style="left:72px;top:210px"><div class="big num" style="font-size:190px;letter-spacing:-10px">1,066<small style="font-size:58px;letter-spacing:-1px"> 대</small></div><div style="font-size:30px;margin-top:34px">직원 1만 명당 산업용 로봇 <b>세계 1위</b></div></div>
<div data-s="1" style="left:900px;top:210px"><div class="big num" style="font-size:190px;color:var(--j)">1<small style="font-size:100px">%</small></div><div style="font-size:30px;margin-top:34px">중소 제조기업의 AI 전환율</div></div>
<div data-s="2" style="left:72px;top:552px;width:1456px;border-top:2px solid #55657A;padding-top:22px"><div class="mut" style="font-size:24px">중소기업이 AI가 필요하다고 답한 곳</div></div>
<div data-s="2" id="qf" style="left:72px;top:636px;width:1456px;height:170px">${[['품질관리', 'cam'], ['생산 최적화', 'measure'], ['공정 자동화', 'robot']].map(([t, i], k) => `<div class="abs q${k}" style="left:${k * 496}px;top:0;width:464px;height:170px;border:3px solid #3A4759;display:flex;align-items:center;justify-content:center;gap:26px;font-size:46px;font-weight:800">${ic(i, 66)}${t}</div>`).join('')}</div>
<style>#qf>div{transition:.5s}.slide[data-n="3"] #qf .q0{background:#1D5F99;border-color:var(--j)}.slide[data-n="3"] #qf>:not(.q0){opacity:.3}</style>
<div class="src">IFR 2026. 11. 12 (2025년 값) · 중소벤처기업부, 서울경제 2026. 10. 29 · 중소기업중앙회 2025. 10 조사, 세계일보</div>`, { steps: 3 });

// ───────── 3 왜 배터리 팩인가
const cell = (x, y, r, c, s, bad) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${c}"/><circle cx="${x}" cy="${y}" r="${r * .5}" fill="${bad ? NG : '#E8EEF4'}"/>${tx(x, y + 13, s, 38, bad ? '#fff' : '#0B1F3A', { w: 900 })}`;
const CP = [[170, 170], [350, 170], [530, 170], [170, 370], [350, 370], [530, 370]];
add('왜 배터리 팩', 50, `셀은 대기업이 만들지만, 그 셀을 받아서 전기 스쿠터나 ESS에 들어갈 팩을 만드는 중소기업도 많습니다. 저희가 만든 것도 셀이 아니라 팩 라인입니다.
팩은 품질관리가 까다롭습니다. (클릭) 셀 하나만 뒤집혀도 팩 전체가 불량인데, 실제 공정에서는 셀을 용접으로 잇기 때문에 나중에 하나만 빼기가 어렵습니다. 그래서 용접하기 전에 찾아야 합니다.
(클릭) 저희는 용접을 자석 뚜껑으로 단순하게 바꿨습니다. 대신 뚜껑을 덮기 전에 무엇을 확인해야 하는지는 그대로 남겼습니다.
(왼쪽은 설명 그림입니다. 자석 뚜껑이 용접보다 낫다는 말은 하지 않습니다.)`,
`${hd('왜 배터리 팩인가', '덮기 전에')}
<div style="left:72px;top:190px;width:708px;height:640px;background:#111B29"></div>${svg(72, 190, 708, 640, `<rect x="58" y="60" width="584" height="420" rx="26" fill="#1C2A3E" stroke="#55657A" stroke-width="4"/>
${CP.map(([x, y], i) => cell(x, y, 76, (i % 3 + (i > 2)) % 2 ? B : Y, (i % 3 + (i > 2)) % 2 ? '−' : '+')).join('')}
<g opacity=".93"><path d="M170 128H530M170 412H530" stroke="#C9D2DC" stroke-width="26" stroke-linecap="round"/>${[170, 350, 530].map(x => [128, 412].map(y => `<path d="M${x - 12} ${y - 5}l8 10M${x + 4} ${y - 5}l8 10" stroke="#5B6B80" stroke-width="5"/>`).join('')).join('')}</g>
<g data-s="1">${cell(350, 170, 76, NG, '!', 1)}<path d="M170 128H530" stroke="#C9D2DC" stroke-width="26" stroke-linecap="round"/><rect x="58" y="60" width="584" height="420" rx="26" stroke="${NG}" stroke-width="10"/></g>
${tx(58, 552, '실제 팩', 26, MU, { a: 'start' })}${tx(58, 604, '용접', 50, '#fff', { a: 'start', w: 900 })}<g data-s="1">${tx(642, 604, '하나만 빼기 어려움', 34, NG, { a: 'end', w: 800 })}</g>${tx(642, 40, '설명 그림', 18, MU, { a: 'end' })}`)}
<div data-s="2" style="left:820px;top:190px;width:708px;height:640px;background:#111B29">${vd('lidfit.mp4', 0, 0, 708, 498, { cls: 'abs', op: '46% 50%' })}<div class="abs" style="left:40px;top:514px"><div class="mut" style="font-size:26px;font-weight:700">저희 팩</div><b style="font-size:50px;font-weight:900">자석 뚜껑</b></div></div>`);

// ───────── 4 라인 (v11 3D)
const top = (g, dx = 0, dy = -12) => [L.box[g][0] + L.box[g][2] / 2 + dx, L.box[g][1] + dy], up = (p, dy) => [p[0], p[1] + dy];
const ZN = [['투입', 'in', '빈 하우징', up(L.pos.in, -66)], ['R1', 'r1', '셀 넣기', top('r1')], ['비전 1', 'v1', '셀 검사', up(L.at.c4, -30)], ['R2', 'r2', '뚜껑 덮기', top('r2')], ['비전 2', 'v2', '뚜껑 검사', up(L.at.v2, -40)], ['전압', 'ms', '전압 검사', up(L.at.ms, -40)], ['R3', 'r3', '나눠 담기', top('r3', 40)]];
const SH = 470, oy = h => (h - L.box.base[3]) / 2 - L.box.base[1], tagAt = ([x, y], t, dx, dy, c, h = SH) => `<b class="zt" style="left:${x + dx}px;top:${y + oy(h) + dy}px;background:${c}">${t}</b>`;
const LIT = (n, gs) => gs.map(g => `.slide[data-n="${n}"]>.scn[data-mode="zone"] .hl[data-h="${g}"]`).join(',') + '{opacity:1}';
const zone = (y, spec) => `${scene(72, y, 1456, SH, { mode: 'zone', over: ZN.map(([, , , [x, q]], k) => `<b class="nb" data-k="${k + 1}" style="left:${x - 18}px;top:${q + oy(SH) - 18}px">${k + 1}</b>`).join('') })}
<div class="s7" style="top:${y + SH + 40}px">${ZN.map(([a, , d], k) => `<div data-k="${k + 1}"><b>${a}</b><span>${spec ? spec[k] : d}</span></div>`).join('')}</div>`;
const zcss = `<style>.slide:not([data-n="0"])>.scn[data-mode="zone"] .bs{filter:brightness(.42) saturate(.6)}.scn[data-mode="zone"] .hl[data-h="v2"]{z-index:2}.slide:not([data-n="0"]) .nb{opacity:.35}${ZN.map(([, g], i) => `${LIT(i + 1, g === 'r2' ? ['r2', 'c4'] : [g])}.slide[data-n="${i + 1}"] .nb[data-k="${i + 1}"]{opacity:1;background:#7DD3FC;transform:scale(1.25)}.slide[data-n="${i + 1}"]>.s7>[data-k="${i + 1}"]{border-color:#7DD3FC;opacity:1!important}`).join('')}.slide:not([data-n="0"])>.s7>div{opacity:.38}</style>`;
add('라인', 50, `저희 열 명이 디지털 트윈부터 시작해 다섯 주 동안 만든 배터리 팩 라인입니다. 로봇 3대, PLC 5대, 카메라 4대, 직접 만든 전압 모듈이 있습니다.
(클릭: 투입) (클릭) 첫 번째 로봇이 셀을 넣고, (클릭) 비전 1이 셀을 검사합니다. (클릭) 두 번째 로봇이 뚜껑을 덮고, (클릭) 비전 2가 뚜껑을 검사합니다. (클릭) 전압을 재고, (클릭) 세 번째 로봇이 판정대로 나눠 담습니다.
로봇이 만들고, 중간에 세 번 검사합니다. 먼저 이 검사를 어떻게 만들었는지부터 말씀드리겠습니다.`,
`${hd('라인', '저희가 만든 라인')}<div style="right:72px;top:92px;font-size:27px;font-weight:700;color:#C6D0DC">로봇 3<span class="mut"> · </span>PLC 5<span class="mut"> · </span>카메라 4<span class="mut"> · </span>전압 모듈</div>${zone(184)}${zcss}`, { steps: 7 });

// ───────── 5 품질관리 ① 셀 검사
add('셀 검사', 30, `첫 번째 문제입니다. 뚜껑을 덮으면 셀이 안 보입니다. 뒤집힌 셀은 덮기 전에 찾아야 합니다.
어제 라인에서 나온 판정 사진입니다. 정상, (클릭) 두 개가 뒤집힌 팩, (클릭) 하나가 빠진 팩입니다.
사진은 라인에서 직접 찍었고, 163장으로 학습했습니다.
(라벨은 프로그램이 초안을 만들고 사람이 확인했습니다.)`,
`${hd('품질관리 ①', '셀 검사')}${[['v1_ok', '정상', 'OK', OK], ['v1_flip', '뒤집힘', 'NG', NG], ['v1_miss', '빠짐', 'NG', NG]].map(([f, t, r, c], i) => `<div data-s="${i}" style="left:${72 + i * 496}px;top:190px;width:464px;height:560px">${vd(f + '.jpg', 0, 0, 464, 460, { cls: 'abs' })}<div class="abs" style="left:0;top:460px;width:464px;height:8px;background:${c}"></div><div class="abs" style="left:0;top:486px;display:flex;align-items:baseline;gap:22px"><b style="font-size:58px;font-weight:900;color:${c}">${r}</b><b style="font-size:40px">${t}</b></div></div>`).join('')}
<div class="mut" style="right:72px;top:88px;font-size:27px">직접 찍어 학습 <b style="font-size:46px;color:#fff;margin-left:10px">163장</b></div><div class="src">12/22 비전 1 판정 사진</div>`);

const sg = (x, y, s, c) => `<circle cx="${x}" cy="${y}" r="44" fill="none" stroke="${c}" stroke-width="5"/>${tx(x, y + (s === '빈칸' ? 9 : 15), s, s === '빈칸' ? 26 : 44, c, { w: 900 })}`;
add('판정 순서', 45, `위에서 한 장을 찍고, YOLOv8n 모델이 칸마다 플러스, 마이너스, 빈칸을 찾습니다. 빈칸도 하나의 답으로 가르친 게 핵심입니다. 못 찾은 것과 비어 있는 것은 다르기 때문입니다.
모델은 찾기만 합니다. 합격은 규칙이 정합니다. (클릭) 찾은 셀을 왼쪽 위부터 시계 방향으로 세우고, (클릭) 정답 순서와 맞춰 봅니다. 한 칸이라도 비었거나, 뒤집혔거나, 모델의 확신이 85%보다 낮으면 통과시키지 않습니다. 애매하면 불량 쪽으로 보냅니다.`,
`${hd('품질관리 ①', '찾기와 판정')}
<div style="left:72px;top:190px;width:464px"><b style="font-size:40px">① 찾기</b><span class="J k" style="font-size:26px;font-weight:700;margin-left:16px">YOLOv8n</span></div>${vd('v1_miss.jpg', 72, 260, 464, 460)}
<div data-s="1" style="left:568px;top:190px;width:464px"><b style="font-size:40px">② 순서대로</b></div>${svg(568, 260, 464, 460, `<g data-s="1"><rect width="464" height="460" fill="#111B29"/><path d="M150 96H310M352 150V306M310 352H152" stroke="#55657A" stroke-width="5" stroke-dasharray="4 12" stroke-linecap="round"/><path d="M296 84l16 12-16 12M340 292l12 16 12-16M166 340l-16 12 16 12" stroke="${MU}" stroke-width="5"/>${[[110, 100, '−', '#fff'], [352, 100, '+', '#fff'], [352, 350, '−', '#fff'], [110, 350, '빈칸', NG]].map(([x, y, s, c], i) => sg(x, y, s, c) + tx(x + (x > 200 ? 74 : -72), y + 10, i + 1, 28, MU)).join('')}</g>`)}
<div data-s="2" style="left:1064px;top:190px;width:464px"><b style="font-size:40px">③ 맞춰 보기</b></div>${svg(1064, 260, 464, 460, `<g data-s="2"><rect width="464" height="460" fill="#111B29"/>${tx(28, 48, '정답', 24, MU, { a: 'start' })}${tx(28, 384, '찾은 것', 24, MU, { a: 'start' })}${['−', '+', '−', '+'].map((s, i) => sg(74 + i * 105, 118, s, '#fff')).join('')}${['−', '+', '−', '빈칸'].map((s, i) => sg(74 + i * 105, 302, s, i === 3 ? NG : '#fff')).join('')}${[0, 1, 2].map(i => `<path d="M${74 + i * 105} 174V246" stroke="${OK}" stroke-width="6"/>`).join('')}<path d="M375 196l28 28M403 196l-28 28" stroke="${NG}" stroke-width="7"/>${tx(232, 434, 'NG', 58, NG, { w: 900 })}</g>`)}
<div data-s="2" style="left:72px;top:762px;width:1456px;border-top:2px solid #55657A;padding-top:18px;display:flex;justify-content:space-between;align-items:baseline;font-size:32px;font-weight:700"><span class="mut">통과 못 함</span><span>빈칸</span><span>뒤집힘</span><span>확신 <b class="ng" style="font-size:44px">85%</b> 미만</span></div>`);

// ───────── 6 품질관리 ② 뚜껑을 찾아 덮는 로봇
add('뚜껑 찾기', 25, `두 번째 문제는 더 어렵습니다. 셀 검사는 맞다, 틀리다만 답하면 됩니다. 로봇은 어디로, 몇 도 돌려서 가야 하는지까지 알아야 합니다.
(세 번 다 뚜껑 위치와 각도가 다릅니다. 실제 속도입니다.)`,
`${['lidA', 'lidB', 'lidC'].map((f, i) => vd(f + '.mp4', i * 534, 0, 532, 900, { op: '52% 50%', sp: '×1' })).join('')}${shade(1600)}${hd('품질관리 ②', '삐뚤게 놓인 뚜껑')}`);
const lid = (x, y, a, c = '#fff', s = 1) => `<g transform="translate(${x} ${y}) rotate(${a}) scale(${s})"><rect x="-74" y="-52" width="148" height="104" rx="14" fill="#2A3950" stroke="${c}" stroke-width="5"/><circle cx="-18" r="11" stroke="${c}" stroke-width="4"/><circle cx="18" r="11" stroke="${c}" stroke-width="4"/></g>`;
add('세 단계', 60, `세 단계로 풀었습니다. 첫째, 찾기입니다. YOLO11 포즈 모델이 화면에서 뚜껑의 위치와 방향을 찾습니다.
(클릭) 둘째, 좌표로 바꾸기입니다. 화면에서 찾은 위치를 로봇이 갈 수 있는 좌표로 바꿉니다. 뚜껑이 정해진 자리에 있으면 가르친 좌표로 가고, 벗어나 있으면 카메라가 잡은 위치로 갑니다.
(클릭) 셋째, 맞추기입니다. 집을 때 조금 틀어질 수 있습니다. 그래서 덮기 직전에 멈춰서 팩과 뚜껑을 다시 봅니다. 어긋난 만큼 움직이고, 다시 보고, 0.6밀리미터 안에 들어올 때까지 반복합니다. 끝내 맞지 않으면 억지로 누르지 않고 멈춥니다.
모델을 처음부터 만든 건 아닙니다. 공개된 모델에 저희가 찍은 사진을 가르쳤고, 뚜껑은 그게 47장이었습니다. AI를 새로 만드는 사람도 필요하지만, 있는 걸 현장에 맞게 붙이는 사람도 필요하다고 생각합니다.`,
`${hd('품질관리 ②', '뚜껑 덮는 로봇')}<div class="mut" style="right:72px;top:88px;font-size:27px">직접 찍어 학습 <b style="font-size:46px;color:#fff;margin-left:10px">47장</b></div>
${[['① 찾기', 'YOLO11 포즈'], ['② 좌표로 바꾸기', ''], ['③ 맞추기', '']].map(([a, b], i) => `<div data-s="${i}" style="left:${72 + i * 496}px;top:190px;width:464px"><b style="font-size:40px">${a}</b><span class="J k" style="font-size:26px;font-weight:700;margin-left:16px">${b}</span></div>`).join('')}
${vd('r2cam.jpg', 72, 260, 464, 560, { op: '38% 50%', t: 'R2 카메라 화면' })}
${svg(568, 260, 464, 560, `<g data-s="1"><rect width="464" height="560" fill="#111B29"/><rect x="40" y="36" width="384" height="190" stroke="#55657A" stroke-width="3"/>${lid(232, 132, 20, '#fff', .9)}<path d="M40 132H150M232 36V72" stroke="${J}" stroke-width="3" stroke-dasharray="7 7"/>${tx(60, 66, '화면 속 위치', 22, MU, { a: 'start' })}
${wire('M232 240V292', J, 0)}<rect x="40" y="304" width="384" height="72" fill="#1D5F99"/>${tx(232, 352, 'x · y · 각도', 36, '#fff', { w: 900 })}
<path d="M130 376V412M334 376V412" stroke="#55657A" stroke-width="4"/><rect x="40" y="414" width="182" height="116" stroke="#55657A" stroke-width="3"/>${tx(131, 458, '제자리', 24, MU)}${tx(131, 500, '가르친 좌표', 28)}<rect x="242" y="414" width="182" height="116" stroke="${J}" stroke-width="4"/>${tx(333, 458, '벗어남', 24, MU)}${tx(333, 500, '카메라 위치', 28, J)}</g>`)}
<div data-s="2" style="left:1064px;top:260px;width:464px;height:560px;background:#111B29">${vd('lidfit.mp4', 0, 0, 464, 300, { cls: 'abs', op: '46% 50%', sp: '×1.5' })}<svg class="abs" viewBox="0 0 464 260" style="left:0;top:300px;width:464px;height:260px" fill="none">${tx(96, 62, '보기', 34)}${tx(368, 62, '움직이기', 34)}${wire('M146 42C190 14 250 14 288 42', J, 0)}${wire('M288 66C250 94 190 94 146 66', J, 2)}${tx(232, 186, '0.6 mm', 76, J, { w: 900 })}${tx(232, 228, '안에 들 때까지', 26, '#C6D0DC')}</svg></div>`);

// ───────── 7 품질관리 ③ AI 없는 뚜껑 검사
add('뚜껑 검사', 35, `세 번째는 반대로 AI를 쓰지 않았습니다.
저희 뚜껑은 홈과 돌기가 있어서, 방향이 틀리면 끝까지 내려앉지 못합니다. 그러면 옆에서 높이만 재면 됩니다. 정상 뚜껑의 윗선을 기준으로 잡고, 10픽셀 넘게 뜨면 불량입니다. (클릭) 일부러 어긋나게 덮은 팩은 19픽셀이 떠서 걸렸습니다.`,
`${hd('품질관리 ③', 'AI 없이 높이로')}${[['v2_ok', 'OK', OK, '허용', '10 px'], ['v2_ng', 'NG', NG, '들뜸', '19 px']].map(([f, r, c, a, b], i) => `<div data-s="${i}" style="left:${72 + i * 744}px;top:180px;width:712px;height:660px">${vd(f + '.jpg', 0, 0, 712, 560, { cls: 'abs', op: '50% 30%' })}<div class="abs" style="left:0;top:560px;width:712px;height:8px;background:${c}"></div><div class="abs" style="left:0;top:580px;width:712px;display:flex;align-items:baseline"><b style="font-size:64px;font-weight:900;color:${c}">${r}</b><span style="margin-left:auto;font-size:30px;color:#C6D0DC">${a}<b style="font-size:58px;margin-left:18px;color:#fff">${b}</b></span></div></div>`).join('')}<div class="src">12/22 비전 2 판정 사진</div>`);

// ───────── 8 합치기
const H8 = 430;
add('합치기', 35, `여기까지 들으시면 비전이 제일 어려웠을 것 같은데, 사실은 아니었습니다. 제어는 PLC가 하고, 작업은 로봇이 하고, 검사는 비전이 합니다. 따로 돌리면 다 됐습니다.
(클릭) 그런데 12월 19일까지도 로봇 세 대를 모두 거쳐 끝까지 간 정상 팩이 하나도 없었습니다.
(이때 1번 정상 팩의 하우징을 R1에 올려 시작하면 시연이 덜 깁니다.)`,
`${hd('제일 어려웠던 것', '합치기')}${scene(72, 180, 1456, H8, { mode: 'run', over: L.at.plc.map((p, i) => tagAt(p, 'PLC ' + (i + 1), -34, -8, '#0369A1', H8)).join('') })}
<div style="left:72px;top:650px;width:700px"><div class="mut" style="font-size:26px;font-weight:700">따로 돌리면</div><div style="display:flex;gap:52px;margin-top:22px;font-size:46px;font-weight:800">${['PLC', '로봇', '비전'].map(t => `<span>${t} <b class="ok">✓</b></span>`).join('')}</div></div>
<div data-s="1" style="left:860px;top:650px;width:668px;border-left:5px solid var(--ng);padding-left:40px;height:170px"><div class="mut" style="font-size:26px;font-weight:700">12월 19일까지 끝까지 간 정상 팩</div><b class="big ng" style="font-size:130px;display:block;margin-top:14px">0<small style="font-size:52px;letter-spacing:0"> 개</small></b></div>`);

const HS = [['준비', 1, OK], ['시작', 0, '#fff'], ['작업 중', 1, Y], ['완료', 1, OK]];
add('핸드셰이크', 30, `합치려면 먼저 약속이 필요했습니다. 어떤 신호를 주고받을지, 누가 먼저 켜고 누가 언제 끌지입니다.
로봇이 아직 셀을 잡고 있는데 팩이 떠나면 안 되니까, 준비, 시작, 작업 중, 완료를 서로 확인하고 나서야 움직이게 했습니다. 핸드셰이크라고 합니다.
(그림은 저절로 차례대로 나옵니다.)`,
`${hd('합치기', '핸드셰이크')}${svg(72, 190, 1456, 640, `<rect width="280" height="640" fill="#12263D"/>${ig('plc', 80, 210, 120, '#fff', 1.4)}${tx(140, 400, 'PLC', 52, '#fff', { w: 900 })}<rect x="1176" width="280" height="640" fill="#12302D"/>${ig('robot', 1246, 200, 140, '#fff', 1.4)}${tx(1316, 400, '로봇', 52, '#fff', { w: 900 })}
${HS.map(([t, l, c], i) => { const y = 74 + i * 124; return `<g class="rw" style="--i:${i * 2.2 + .6}"><path d="${l ? `M1150 ${y}H306` : `M306 ${y}H1150`}" stroke="${c}" stroke-width="7"/><path d="${l ? `M330 ${y - 18}L304 ${y}l26 18` : `M1126 ${y - 18}l26 18-26 18`}" stroke="${c}" stroke-width="7"/><rect x="608" y="${y - 38}" width="240" height="76" fill="#080C13"/>${tx(728, y + 17, t, 50, c, { w: 900 })}</g>`; }).join('')}
<path d="M306 612H1150" stroke="#55657A" stroke-width="10"/><g id="hsp"><rect x="420" y="540" width="96" height="66" rx="10" fill="#F2F5F9"/>${[[444, Y], [468, B], [492, Y]].map(([x, c]) => `<circle cx="${x}" cy="562" r="9" fill="${c}"/>`).join('')}</g><g class="rw" style="--i:9.2">${tx(1000, 584, '출발', 40, OK, { w: 900 })}</g>`)}<style>#hsp{animation:hsp 1.6s 5s both}@keyframes hsp{to{transform:translateX(380px)}}body.all #hsp{animation:none}</style>`);

add('신호의 길', 50, `(지도: 팩이 멈추면 PLC가 시작을 주고, 장비가 일하고, 완료를 돌려줍니다. 한 바퀴 약 11초. 되풀이됩니다.)
정말 힘들었던 건 고칠 때였습니다. 셀이 하나 빠진 팩은 버리지 말고 따로 모으자고 했습니다. 말로는 간단합니다. 신호 하나만 더 보내면 됩니다.
(클릭 1: 허브와 DB)
(클릭 2: 빨간 신호) 그런데 그 신호가 비전 1에서 마지막 로봇까지 가려면 PLC 네 대를 거쳐야 했고, 네 대를 다 고쳐야 했습니다.
(질문 대비: 실제 통신은 PLC끼리 모두 .110을 거칩니다. 비전 1 → .140 → .110 → .130 → .110 → .120 → .110 → R3)`,
`${hd('합치기', '신호 하나의 길')}<div class="lg"><span><i style="background:#fff"></i>시작</span><span><i style="background:#3DDC97"></i>완료 · 기록</span><span><i style="background:#F4C542"></i>AI · 셀 번호</span><span data-s="2"><i style="background:#E23B4E"></i>불량 신호</span></div>
${map.svg({ ok: ['팩 투입', '셀 4개', 'PASS', '덮음', 'OK', '15.18 V', 'GOOD'], bad: ['팩 투입', '셀 3개', '빈칸', '–', '–', '–', 'RETRY'] }).replace(/data-s="2"/g, 'data-s="1"')}`);

const pk = (x, y, c = '#F2F5F9', s = '#8FA3BA') => `<g transform="translate(${x} ${y})"><rect width="110" height="74" rx="10" fill="${c}" stroke="${s}" stroke-width="5"/>${[[28, Y], [55, B], [82, Y]].map(([a, k]) => `<circle cx="${a}" cy="26" r="11" fill="${k}"/>`).join('')}</g>`;
add('붙어 온 팩', 35, `더 큰 것도 있었습니다. 팩이 붙어서 오면 뒤에 온 팩이 검사를 안 받고 지나갈 수 있었습니다.
(클릭) 그래서 구간마다 팩을 하나씩만 받게 바꿨는데, (클릭) 이번에는 다섯 대를 한꺼번에 바꿔야 했습니다. 첫 번째 PLC만 먼저 바꾸면 다음 자리가 비었다는 신호가 안 와서 라인이 시작도 못 합니다.
(래더를 검토하다 찾은 것입니다. 실물에서 검사 없이 지나간 적이 있는지는 기록으로 확인하지 못했습니다.)`,
`${hd('합치기', '붙어 온 팩')}${svg(72, 190, 1456, 640, `${tx(0, 100, '전', 44, MU, { a: 'start', w: 900 })}<path d="M120 184H1456" stroke="#55657A" stroke-width="12"/>${ig('cam', 700, -6, 72, J)}<path d="M736 66 676 178H796Z" fill="${J}" opacity=".22"/>${pk(682, 102, '#F2F5F9', OK)}${pk(556, 102, '#F2F5F9', NG)}${tx(611, 84, '검사 없이 통과 가능', 26, NG, { a: 'end' })}${wire('M830 140H1010', '#fff', 0)}
<g data-s="1"><path d="M0 236H1456" stroke="#243041" stroke-width="2"/>${tx(0, 340, '후', 44, '#fff', { a: 'start', w: 900 })}<path d="M120 424H1456" stroke="#55657A" stroke-width="12"/>${[0, 1, 2, 3, 4].map(i => `<path d="M${120 + i * 267} 276V424" stroke="#55657A" stroke-width="4" stroke-dasharray="8 8"/>${i === 1 || i === 3 ? pk(198 + i * 267, 342, '#F2F5F9', OK) : tx(253 + i * 267, 394, '빈자리', 26, MU)}`).join('')}<path d="M1454 276V424" stroke="#55657A" stroke-width="4" stroke-dasharray="8 8"/></g>
<g data-s="2">${[0, 1, 2, 3, 4].map(i => `<rect x="${134 + i * 267}" y="476" width="238" height="76" fill="#0369A1"/>${tx(253 + i * 267, 526, 'PLC ' + (i + 1), 34, '#fff', { w: 800 })}`).join('')}<path d="M134 580V596H1440V580" stroke="${R}" stroke-width="5"/>${tx(787, 640, '다섯 대를 한꺼번에', 38, R, { w: 900 })}</g>`)}`, { steps: 2 });

const T0 = 40, PX = 270;   // 0.1초 = 270px
add('놓친 신호', 30, `기록에서도 같은 일이 있었습니다. 로봇이 완료 신호를 켜는 시간은 0.05초가 안 되는데, 읽는 쪽은 0.1초에 한 번씩 읽었습니다.
(클릭) 양쪽 다 정상인데, 합치니까 21팩 중에 2팩만 작업 시간이 남았습니다.
(해결: 작업 중 신호가 꺼지고 에러가 없으면 끝난 것으로 보게 고쳤습니다.)`,
`${hd('합치기', '놓친 신호')}${svg(72, 210, 1456, 400, `${tx(0, 70, '읽기', 34, '#C6D0DC', { a: 'start', w: 800 })}${tx(0, 250, '완료 신호', 34, OK, { a: 'start', w: 800 })}${[0, 1, 2, 3, 4].map(i => `<path d="M${220 + i * PX} 20V330" stroke="${J}" stroke-width="5"/><circle cx="${220 + i * PX}" cy="58" r="17" fill="${J}"/>`).join('')}
<path d="M220 280H${220 + 1.32 * PX}V190H${220 + 1.7 * PX}V280H1420" stroke="${OK}" stroke-width="8" stroke-linejoin="round"/><rect x="${220 + 1.32 * PX}" y="190" width="${.38 * PX}" height="90" fill="${OK}" opacity=".3"/>${tx(220 + 1.51 * PX, 166, '0.05초 미만', 30, OK, { w: 800 })}
<path d="M${220 + 3 * PX} 366H${220 + 4 * PX}M${220 + 3 * PX} 354v24M${220 + 4 * PX} 354v24" stroke="${J}" stroke-width="4"/>${tx(220 + 3.5 * PX, 408, '0.1초', 34, J, { w: 800 })}`)}
<div data-s="1" style="left:72px;top:660px;width:1456px;border-top:2px solid #55657A;padding-top:26px;display:flex;align-items:baseline;gap:34px"><span style="font-size:34px;color:#C6D0DC">작업 시간이 남은 팩</span><b class="big ng" style="font-size:120px">2</b><span style="font-size:44px;font-weight:800">/ 21팩</span></div>`);

add('다시 한다면', 30, `경험이 있었다면 더 쉬운 길이 있었을 겁니다. 다시 한다면 장비를 만들기 전에 신호표부터 맞추고, (클릭) 나중에 쓸 자리도 비워 두겠습니다. (클릭) 그리고 마지막에 몰아서 합치지 않고 매일 조금씩 이어서 돌려 보겠습니다.
그렇게 해서 어제는 정상 팩이 끝까지 갔습니다. 지금 실제로 돌려 보겠습니다.`,
`${hd('합치기', '다시 한다면')}${[['신호표 먼저', `<g stroke="#8FA3BA" stroke-width="3">${[0, 1, 2, 3].map(i => `<path d="M0 ${i * 40}H300"/>`).join('')}<path d="M0 0V120M110 0V120M205 0V120M300 0V120"/></g>${['준비', '시작', '완료'].map((t, i) => tx(55, 29 + i * 40, t, 22)).join('')}`], ['빈자리 남기기', `${[0, 1, 2, 3, 4].map(i => `<rect x="${i * 62}" y="34" width="52" height="52" ${i < 3 ? `fill="${C}"` : `stroke="${C}" stroke-width="4" stroke-dasharray="8 7"`}/>`).join('')}`], ['매일 합치기', `<path d="M0 60H300" stroke="#8FA3BA" stroke-width="5"/>${[0, 1, 2, 3, 4].map(i => `<path d="M${i * 58} 14C${i * 58 + 26} 14 ${i * 58 + 22} 60 ${i * 58 + 46} 60" stroke="${C}" stroke-width="5"/><circle cx="${i * 58 + 46}" cy="60" r="9" fill="${C}"/>`).join('')}`]].map(([t, g], i) => `<div data-s="${i}" style="left:72px;top:${200 + i * 206}px;width:1456px;height:206px;border-top:1px solid var(--ln)"><b class="abs C k" style="left:0;top:58px;font-size:72px;font-weight:900">${i + 1}</b><b class="abs" style="left:120px;top:56px;font-size:66px;font-weight:900;letter-spacing:-2px">${t}</b><svg class="abs" viewBox="0 0 310 122" style="right:40px;top:42px;width:310px;height:122px" fill="none">${g}</svg></div>`).join('')}`);

// ───────── 9 시연 (여섯 단계)
add('실물 시연', 15, `지금 첫 번째 로봇이 셀을 하나씩 집어서 QR을 읽고 넣고 있습니다. 세 가지를 보여드리겠습니다. 정상 팩, 어제 찍은 불량과 6셀, 그리고 셀을 하나 빼고 다시 채우는 팩입니다.
(시연 1단계. 하우징은 미리 R1에. 담당: 투입 / PLC / 화면 / 설명)
(라인에는 팩을 하나씩만 둡니다. 멈추면 30초 기다리고, 안 풀리면 오른쪽 위 "백업 영상")`,
`${vd('r1.mp4', 700, 0, 900, 900, { op: '46% 50%', sp: '12/22 · ×2' })}<div style="left:700px;top:0;width:260px;height:900px;background:linear-gradient(90deg,var(--bg),transparent)"></div>${hd('시연', '실물 시연')}<button class="bk" data-go="부록 · 백업 영상" style="left:72px;right:auto;top:800px;z-index:4">백업 영상</button>
<ol class="ls" style="left:72px;top:250px;width:720px">${['정상 팩', '불량과 6셀', '빼고 다시 채우기'].map((a, i) => `<li style="padding:34px 0;display:flex;align-items:center;gap:34px"><b class="big" style="font-size:80px;color:${[OK, NG, R][i]}">${i + 1}</b><b style="font-size:52px">${a}</b></li>`).join('')}</ol>`);

add('디지털 트윈', 90, `(R1이 셀을 넣는 동안) 여기가 가장 오래 걸려서, 그동안 이 셀들이 어디서 왔는지 말씀드리겠습니다.
저희 조는 이 라인보다 먼저 앞 공정을 디지털 트윈으로 만들었습니다. 셀이 들어오면 번호를 붙이고, 전압과 저항을 검사하고, 등급별로 나눠 네 개씩 담는 공정입니다. 가상 설비지만 움직이는 건 PLC 프로그램입니다.
(클릭) 12월 7일에 89분 동안 이어서 돌렸습니다. 셀 473개를 검사했고, (클릭) 413개를 담아 (클릭) 팔레트 104개를 내보냈습니다. 담은 셀 413개는 전부 번호로 측정 기록을 찾을 수 있었습니다. 측정값은 가상 값이지만, 번호를 잇는 구조는 실제 라인과 같습니다.
지금 로봇이 읽는 QR이 바로 그 번호 체계입니다. 가상 공정에서 받은 번호가 실물 팩까지 이어집니다. 그래서 두 프로젝트가 한 줄의 이력이 됩니다.
(영상 44초: 검사 → 분류 → 담기. 되풀이됩니다.)`,
`${hd('시연 · R1이 셀을 넣는 동안', '셀이 온 곳')}${vd('twin.mp4', 72, 190, 1104, 621, { t: '디지털 트윈 · 앞 공정' })}
<div style="left:1216px;top:190px;width:312px"><div class="mut" style="font-size:26px;font-weight:700">12월 7일 · 89분</div>${[['검사한 셀', '473'], ['담은 셀', '413'], ['팔레트', '104']].map(([a, b], i) => `<div data-s="${i + 1}" style="border-top:1px solid var(--ln);margin-top:18px;padding-top:18px"><div style="font-size:27px">${a}</div><b class="big num" style="font-size:112px;color:${i === 1 ? R : '#fff'}">${b}</b></div>`).join('')}</div><div class="src">측정값은 가상 값</div>`);

add('정상 팩', 90, `(시연 1단계. 팩이 자리에 닿을 때마다 클릭. 클릭 1 투입, 2 R1은 바로 넘깁니다.)
비전 1: 방금 말씀드린 셀 검사입니다. 네 칸의 극성을 보고 통과시켰습니다.
R2: 뚜껑을 찾아서 집었습니다. 지금 덮기 직전에 멈춰서 위치를 다시 맞추는 게 보이실 겁니다.
비전 2: 옆에서 뚜껑 높이를 봅니다.
전압: 직접 만든 모듈입니다. 14.4에서 16.8볼트 사이면 통과입니다.
R3: 판정을 받아서 정상 상자에 담습니다.`,
`${hd('시연 1', '정상 팩')}<button class="bk" data-go="부록 · 백업 영상">백업 영상</button>${zone(184, ['빈 하우징', 'QR 읽고 네 칸', '빈칸 · 극성', '찾고 맞춰 덮기', '10 px 이내', '14.4 ~ 16.8 V', 'GOOD 상자'])}`, { steps: 7 });

add('불량 세 가지', 35, `(시연 2단계. 이 장과 다음 장을 설명하는 동안 다른 팀원이 R1에 다음 하우징을 올립니다.)
정상 팩은 보셨고, 불량은 어제 찍은 영상으로 짧게 보여드리겠습니다.
셀이 뒤집힌 팩입니다. 비전 1에서 걸려서 뚜껑을 덮지 않고 불량 상자로 갑니다.
(클릭) 뚜껑이 들뜬 팩입니다. 비전 2가 찾아서 불량 상자로 보냅니다.
(클릭) 셀이 하나 빠진 팩입니다. 채우면 되는 팩이라 버리지 않고 재작업 상자에 따로 담습니다. 이건 잠시 뒤에 직접 보여드리겠습니다.
(영상은 한 개에 8초쯤이고 되풀이됩니다.)`,
`${[['ng_flip', '뒤집힌 셀', '비전 1', '불량 상자', NG, '50% 50%', '×8 · ×2'], ['ng_lid', '들뜬 뚜껑', '비전 2', '불량 상자', NG, '50% 50%', '×1 ~ ×2'], ['ng_miss', '빠진 셀', '비전 1', '재작업 상자', R, '50% 50%', '×8 · ×4']].map(([f, a, b, c, k, op, sp], i) => `<div data-s="${i}" style="left:${i * 534}px;top:0;width:532px;height:900px">${vd(f + '.mp4', 0, 0, 532, 900, { cls: 'abs', op, sp })}<div class="abs" style="left:0;bottom:0;width:532px;height:330px;background:linear-gradient(0deg,rgba(8,12,19,.97) 45%,transparent)"></div><div class="abs" style="left:40px;bottom:56px"><b style="font-size:52px;letter-spacing:-1px">${a}</b><div style="font-size:30px;font-weight:700;margin-top:8px;color:#C6D0DC">${b} → <span style="color:${k}">${c}</span></div></div></div>`).join('')}${shade(1600)}${hd('시연 2 · 12월 22일', '불량 세 가지')}`);

add('6셀 팩', 30, `화면에서 6셀을 고릅니다. (클릭) 두 번째 로봇이 6셀 뚜껑을 골라 덮고, 전압 기준도 6셀 값으로 바뀝니다. 22.59볼트, 정상입니다.
(6셀은 정상 팩으로만 확인했습니다. 셀 번호는 아직 허브로 보내지 않습니다.)
(R1이 네 번째 셀을 다 넣었는지 확인하고 넘어갑니다.)`,
`${vd('hmi6.mp4', 0, 190, 798, 570, { sp: '×1.3' })}${hd('시연 2 · 12월 22일', '4셀에서 6셀로')}<div data-s="1" style="left:802px;top:0;width:798px;height:900px">${vd('six.mp4', 0, 190, 798, 570, { cls: 'abs', op: '50% 50%', sp: '×3' })}<div class="abs" style="left:30px;top:782px"><b class="big ok" style="font-size:76px">22.59 V</b></div></div><div style="left:72px;top:790px;font-size:36px;font-weight:800">화면에서 한 번 선택</div>`);

const G5 = ['라인 정지', '다시 시작', '셀 하나 빼기', '비전 1', '재작업 상자'];
add('셀 빼기', 80, `(시연 3단계. 셀 4개가 다 들어가고 팩이 비전 1 벨트에 올라간 뒤 멈춥니다. 클릭 1)
이번에는 일부러 셀을 하나 빼 보겠습니다. 라인을 잠깐 세웠습니다.
(클릭 2, 3. 시연 4단계: 벨트가 멈춰 있는 동안 셀을 빼고, 손을 뗀 뒤 다시 시작하는 쪽이 안전합니다. 순서를 바꾸면 "빼고, 다시 시작하겠습니다"라고 말합니다.)
(클릭 4. 시연 5단계) 비전 1이 빈칸을 찾았습니다. 두 번째 로봇은 뚜껑을 덮지 않고, 전압도 재지 않습니다.
(클릭 5) 세 번째 로봇이 재작업 상자에 담습니다.
(비상정지는 안전 장치라 시연 버튼처럼 쓰지 않고 "정지"라고 말합니다. R1이 팩을 잡고 있을 때는 멈추지 않습니다.)`,
`${hd('시연 3', '셀 하나 빼기')}<ol class="go" id="go5" style="left:72px;top:210px;width:640px">${G5.map((t, i) => `<li data-k="${i + 1}"><i>${i + 1}</i>${t}</li>`).join('')}</ol>
<div data-pack="0-4" style="left:780px;top:190px;width:748px;height:640px;background:#111B29"><svg class="abs" viewBox="0 0 748 640" style="left:0;top:0;width:748px;height:640px" fill="none"><rect x="174" y="150" width="400" height="400" rx="46" fill="#E9EEF4"/>${[[274, 250, B, '−'], [474, 250, Y, '+'], [474, 450, B, '−']].map(([x, y, c, s]) => cell(x, y, 80, c, s)).join('')}<circle cx="274" cy="450" r="80" fill="#8B97A5"/><g id="pul">${cell(274, 450, 80, Y, '+')}</g></svg></div>
<div data-pack="4-5" style="left:780px;top:190px;width:748px;height:640px">${vd('v1_miss.jpg', 0, 0, 748, 640, { cls: 'abs', t: '12/22 비전 1 화면' })}</div><div data-pack="5-6" style="left:780px;top:190px;width:748px;height:640px">${vd('ng_miss.mp4', 0, 0, 748, 640, { cls: 'abs', t: '12/22 같은 경우', sp: '×8 · ×4' })}</div>
<style>#pul{transition:transform 1.2s,opacity 1.2s}.slide[data-n="3"] #pul,.slide[data-n="4"] #pul,.slide[data-n="5"] #pul{transform:translate(-120px,-420px);opacity:0}${[1, 2, 3, 4, 5].map(i => `.slide[data-n="${i}"] #go5 [data-k="${i}"]{color:#fff}.slide[data-n="${i}"] #go5 [data-k="${i}"] i{background:${i > 3 ? NG : C};border-color:transparent}`).join('')}</style>`, { steps: 5 });

add('다시 넣기', 90, `(시연 6단계. 하우징을 새로 올리지 않은 상태에서 PLC 담당이 재투입을 켭니다.)
버리지 않은 팩을 다시 넣겠습니다. 세 번째 로봇이 재작업 상자에서 팩을 꺼내 벨트에 올립니다.
(클릭) 원래는 벨트가 거꾸로 돌아 첫 번째 로봇까지 돌아갑니다. 오늘은 시간을 줄이려고 제가 들어서 옮기겠습니다.
(벨트가 거꾸로 도는 동안 R1 센서 자리에 놓습니다. 90초를 넘기면 알람이 납니다.)
(클릭) 첫 번째 로봇은 비전 1이 남긴 기록을 보고 빈칸 하나만 채웁니다. 그리고 검사를 처음부터 다시 받습니다.
(R1이 셀을 채우면 다음 장으로 넘어가도 됩니다. 어제 촬영한 재투입 팩은 13.09 V로 불량이었습니다. 다시 넣은 팩도 같은 기준입니다.)`,
`${[['re1', '꺼내기', '×2', '46% 50%'], ['re2', '되돌리기', '×6', '50% 50%'], ['re3', '빈칸 채우기', '×1.5', '60% 50%']].map(([f, a, sp, op], i) => `<div data-s="${i}" style="left:${i * 534}px;top:0;width:532px;height:900px">${vd(f + '.mp4', 0, 0, 532, 900, { cls: 'abs', op, sp })}<div class="abs" style="left:0;bottom:0;width:532px;height:300px;background:linear-gradient(0deg,rgba(8,12,19,.97) 35%,transparent)"></div><b class="abs" style="left:40px;bottom:60px;font-size:52px;letter-spacing:-1px"><span class="R k">${i + 1}</span>&ensp;${a}</b></div>`).join('')}${shade(1600)}${hd('시연 3 · 영상은 12월 22일', '다시 넣기')}`);

// ───────── 10 이력
add('팩 이력', 20, `방금 만든 팩의 기록입니다. 셀 네 개의 번호, 검사 결과, 전압, 최종 판정이 남아 있습니다.
(실시간 허브 화면을 엽니다. 안 열리면 이 영상으로 설명합니다. 영상은 어제 정상 팩이 지나갈 때의 화면, 15배속입니다.)`,
`${hd('이력 추적', '팩 이력')}${vd('data.mp4', 72, 190, 1456, 659)}<div class="mut" style="right:72px;top:98px;font-size:26px">12/22 18:40 ~ 18:44 · ×15</div>`);
add('역추적', 45, `출하한 뒤에 문제가 나오면 이 기록이 필요합니다. 어제 만든 정상 팩에서 셀 하나가 나중에 문제였다고 가정해 보겠습니다.
(클릭) 번호로 찾아가면 같은 박스에 담겼던 셀이 네 개 나옵니다.
(클릭) 그중 하나는 다른 팩에 들어가 있었습니다.
(클릭) 그러면 전부 의심할 필요 없이 이 네 개부터 확인하면 됩니다.
(박스는 디지털 트윈 2A 값입니다. 실물 박스 기록이라고 말하지 않습니다. 001290과 001301이 다른 팩에 들어갔는지는 아직 조회하지 않았습니다.)`,
`${hd('이력 추적', '셀 하나에서')}
<svg style="left:0;top:0" width="1600" height="900" fill="none"><g data-s="1">${wire('M1050 340C960 340 960 448 884 448', NG, 0, '#7A3640', 5)}</g><g data-s="2">${wire('M556 508C495 508 495 340 434 340', R, 1, '#6B5733', 5)}</g></svg>
<div style="left:1050px;top:212px;width:478px;border-top:4px solid var(--ok);padding-top:18px"><div style="display:flex;align-items:baseline"><b style="font-size:46px">정상 팩</b><b class="ok" style="margin-left:auto;font-size:36px">15.18 V</b></div>${['001294', '001201', '000597', '001274'].map((n, i) => `<div style="display:flex;padding:16px 12px;font-size:32px;border-bottom:1px solid var(--ln);${i ? 'color:#93A1B3' : 'background:rgba(240,97,109,.18);font-weight:800'}"><span class="num">${n}</span>${i ? '' : '<span class="ng" style="margin-left:auto">문제 (가정)</span>'}</div>`).join('')}</div>
<div data-s="1" style="left:560px;top:260px;width:320px;border-top:4px solid var(--r);padding-top:16px"><b style="font-size:42px">같은 박스</b>${['001290', '001294', '001297', '001301'].map(n => `<div class="num" style="font-size:32px;padding:11px 0;border-bottom:1px solid var(--ln);${n === '001294' ? 'color:var(--ng);font-weight:800' : ''}">${n}</div>`).join('')}</div>
<div data-s="2" style="left:72px;top:260px;width:358px;border-top:4px solid var(--ng);padding-top:16px"><b style="font-size:42px">다른 팩</b><div class="num" style="font-size:32px;margin-top:12px">001297</div><div class="ng" style="font-size:36px;font-weight:800;margin-top:8px">14.29 V · NG</div></div>
<div data-s="3" style="left:72px;right:72px;top:660px;border-top:2px solid #55657A;padding-top:28px;display:flex;align-items:baseline;gap:44px"><span style="font-size:36px;color:#C6D0DC">확인할 것</span><b class="big R k" style="font-size:130px">셀 4개</b></div>
<div class="src">팩 · 셀 · 전압: 12/22 허브 기록 · 박스: 디지털 트윈</div>`);

// ───────── 11 결과
add('결과', 35, `어제 결과입니다. 4셀 팩은 15.18볼트, 6셀 팩은 22.59볼트로 둘 다 끝까지 가서 정상 판정을 받았습니다.
(클릭) 일부러 만든 불량 세 가지, 뒤집힌 셀, 빠진 셀, 들뜬 뚜껑도 모두 걸렸습니다.
경우마다 한 번씩 확인한 거라, 불량률이 몇 퍼센트 줄었다고 말씀드릴 수는 없습니다.`,
`${hd('결과', '12월 22일')}${[['4셀', '15.18', 'v1_ok'], ['6셀', '22.59', 'v1_6p']].map(([a, v, f], i) => `<div style="left:${72 + i * 744}px;top:190px;width:712px;height:270px;background:#111B29">${vd(f + '.jpg', 0, 0, 270, 270, { cls: 'abs' })}<div class="abs" style="left:308px;top:36px"><span style="font-size:34px;font-weight:700">${a} 팩</span><b class="ok" style="font-size:34px;margin-left:16px">GOOD</b><div class="big num" style="font-size:116px;margin-top:20px">${v}<small style="font-size:48px;letter-spacing:0"> V</small></div></div></div>`).join('')}
<div data-s="1" style="left:72px;top:500px;width:1456px;height:330px">${[['v1_flip', '뒤집힌 셀'], ['v1_miss', '빠진 셀'], ['v2_ng', '들뜬 뚜껑']].map(([f, t], i) => `<div class="abs" style="left:${i * 496}px;top:0;width:464px;height:330px">${vd(f + '.jpg', 0, 0, 464, 248, { cls: 'abs', op: i > 1 ? '50% 34%' : '50% 42%' })}<div class="abs" style="left:0;top:248px;width:464px;height:6px;background:var(--ng)"></div><div class="abs" style="left:0;top:268px;font-size:36px;font-weight:800">${t} <span class="ng">걸림</span></div></div>`).join('')}</div><div class="src">경우마다 한 번 확인</div>`);
add('현장 효과', 45, `대신 비슷한 방식을 실제로 넣은 회사들의 결과가 있습니다. 중소기업인 해농은 AI 비전검사를 넣고 불량률이 77.5% 줄었고, 검사 시간은 86% 줄었습니다.
(클릭) 아산성우하이텍은 전기차 배터리 무인 제조 시스템으로 품질검사 시간을 90% 줄였습니다.
(클릭) 정부가 성과를 확인한 사업장 42곳은 평균적으로 생산성이 30% 오르고 불량률이 15% 줄었습니다.
이 숫자는 저희 성과가 아닙니다. 다만 그런 시스템이 안에서 어떻게 돌아가는지는 저희가 직접 만들어 봤습니다.
(42곳은 지원받은 170여 곳 가운데 성과가 확인된 곳입니다. 개선율의 기준값은 기사에 없습니다.)`,
`${hd('현장 효과', '먼저 넣은 회사들')}${[['해농', 'AI 비전검사', [['불량률', '−77.5%'], ['검사 시간', '−86%']]], ['아산성우하이텍', '전기차 배터리 무인 제조', [['품질검사 시간', '−90%']]], ['사업장 42곳 평균', '정부 확인', [['생산성', '+30.1%'], ['불량률', '−15.5%']]]].map(([a, b, v], k) => `<div data-s="${k}" style="left:72px;top:${196 + k * 212}px;width:1456px;height:212px;border-top:1px solid var(--ln)"><div class="abs" style="left:0;top:50px"><b style="font-size:46px">${a}</b><div class="mut" style="font-size:27px;margin-top:6px">${b}</div></div>${v.map(([l, n], i) => `<div class="abs" style="left:${600 + i * 450}px;top:34px"><div style="font-size:27px;color:#C6D0DC">${l}</div><b class="big num ${k < 2 ? 'J k' : 'ok'}" style="font-size:104px;display:block;margin-top:8px">${n}</b></div>`).join('')}</div>`).join('')}<div class="src">각 기관 발표값 (저희 성과 아님) · 중소벤처기업부 2026. 11. 19 · 산업통상부 2026. 08. 04</div>`);

// ───────── 12 NEXT
add('NEXT', 50, `다음에 먼저 할 일은 반복 시험입니다. 같은 불량을 수십 번 넣어 봐야 몇 퍼센트를 잡는지 말할 수 있습니다.
(클릭) 그다음은 속도입니다. 첫 번째 로봇이 셀 네 개를 넣는 데 2분에서 3분이 걸려서 라인에서 제일 느립니다.
(클릭) 기록이 쌓이면 조립하기 전에 전압이 낮을 팩을 미리 골라내는 것도 해 보고 싶습니다.
단순한 라인이지만, 따로 돌던 PLC와 로봇과 비전을 합쳐서 끝까지 돌게 만들었습니다. 현장에 가면 장비는 다르겠지만 합치는 일은 똑같이 있을 거라고 생각합니다.`,
`${hd('다음', 'NEXT')}${[['반복 시험', '1번', '수십 번', J], ['R1 속도', '2 ~ 3분', '더 빠르게', C], ['미리 거르기', '조립 뒤 전압', '조립 전 예측', R]].map(([a, b, c, k], i) => `<div data-s="${i}" style="left:72px;top:${200 + i * 210}px;width:1456px;height:210px;border-top:1px solid var(--ln)"><b class="abs" style="left:0;top:62px;font-size:64px;font-weight:900;letter-spacing:-2px;color:${k}">${a}</b><div class="abs mut" style="left:560px;top:74px;width:330px;text-align:right;font-size:44px;font-weight:700">${b}</div><svg class="abs" viewBox="0 0 90 40" style="left:926px;top:86px;width:90px;height:40px" fill="none">${wire('M0 20H76', k, i)}<path d="M66 6l16 14-16 14" stroke="${k}" stroke-width="5"/></svg><b class="abs" style="left:1056px;top:68px;font-size:52px">${c}</b></div>`).join('')}`);
add('감사합니다', 10, `지금까지 2조 CellPacktory였습니다. 감사합니다.`,
`${vd('cover.mp4', 0, 0, 1600, 900)}<div class="shL"></div><div class="big" style="left:72px;top:330px;font-size:136px">감사합니다</div><div style="left:78px;top:500px;font-size:42px;color:#C6D0DC">Q &amp; A</div><img src="${logo}" alt="CellPacktory" style="left:70px;top:760px;width:320px">`);

// ───────── 부록
const ST = ['투입', 'R1', '비전 1', 'R2', '비전 2', '전압', 'R3'], tb = (r, w) => `<table style="top:190px">${r.map(([a, b]) => `<tr><td style="width:${w}px;font-weight:800">${a}</td><td>${b}</td></tr>`).join('')}</table>`;
add('부록 · 백업 영상', 0, `시연이 멈췄을 때만 엽니다. 어제 정상 팩 하나가 끝까지 가는 40초 영상입니다. 배속은 오른쪽 위에 나옵니다. 끝나면 "돌아가기"를 누르면 불량 세 가지로 갑니다.`,
`${vd('journey.mp4', 0, 0, 1600, 900, { id: 'jr' })}<div class="shB"></div>${hd('부록 · 12월 22일', '정상 팩 하나')}<span class="sp" id="jsp" style="right:260px;top:62px;font-size:24px">×4</span><button class="bk" data-go="불량 세 가지">돌아가기</button><div class="st" id="jst">${ST.map(a => `<div>${a}</div>`).join('')}</div>`, { app: 'A0' });
add('부록 · 질문 1', 0, `만들기와 합치기에 관한 질문`, `${hd('부록', '질문 · 라인')}${tb([['허브가 꺼지면?', '라인은 멈추지 않게 설계. 허브는 PLC를 읽기만 하고, 잃는 것은 기록'], ['PLC끼리 통신', '비전 1 → PLC 2 → PLC 5 → PLC 3 → PLC 5 → PLC 4 → PLC 5 → R3. 모두 PLC 5를 거침'], ['붙어 온 팩', '래더 검토에서 발견. 실물에서 검사 없이 지나간 기록은 확인하지 못함'], ['짧은 완료 신호', '작업 중 신호가 꺼지고 에러가 없으면 끝난 것으로 판단하게 수정'], ['다시 넣은 팩', '촬영한 팩은 13.09 V로 불량. 같은 날 16:33의 다른 팩은 GOOD'], ['QR이 안 읽힐 때', '라벨을 키워 앞뒤로 두 장. 안 보이면 로봇이 셀을 돌려 다시 읽음'], ['6셀', '정상 팩으로만 확인. 셀 번호는 아직 허브로 보내지 않음'], ['전압 기준', '4셀 14.4 ~ 16.8 V · 6셀 21.6 ~ 25.2 V'], ['자석 뚜껑과 용접', '공정을 흉내 내려고 단순하게 바꾼 것. 접촉 저항 · 진동은 시험하지 않음']], 300)}`, { app: 'A1' });
add('부록 · 질문 2', 0, `AI와 숫자에 관한 질문`, `${hd('부록', '질문 · AI와 숫자')}${tb([['셀 검사 정확도', '검증 49장: 정밀도 0.995, 재현율 1.0. 같은 날 같은 자리 사진이라 조명이 바뀌면 다시 확인'], ['학습 라벨', '프로그램이 초안을 만들고 사람이 확인'], ['뚜껑 각도 오차', '검증 8장: 중앙값 1.7°, 최대 15.3°. 실물 성공률은 따로 세지 않음'], ['0.6 mm', '카메라로 잰 위치 차이의 목표값. 최대 8번 맞추고, 1.5 mm 넘게 남으면 멈춤'], ['파란 사진', '카메라를 켠 직후 색이 덜 잡혀 가끔 오판. 6 ~ 7초 기다렸다가 촬영'], ['디지털 트윈의 한계', '불량 셀 1개와 재측정 대상 1개가 팔레트에 섞임. 등급이 섞인 팔레트 6개'], ['역추적의 박스', '디지털 트윈 값. 실물 박스 기록 아님'], ['1,066대와 1%', '제조업 전체와 중소 제조기업. 대상이 달라 비교하지 않음'], ['42곳 평균', '지원받은 170여 곳 가운데 성과가 확인된 곳만']], 300)}`, { app: 'A2' });
add('부록 · 출처', 0, '', `${hd('부록', '출처')}${tb([['로봇 1,066대, 세계 1위', 'IFR, 2026. 11. 12 (2025년 제조업 직원 1만 명당)'], ['중소 제조기업 AI 전환율 1%', '중소벤처기업부 · 서울경제 2026. 10. 29'], ['AI가 필요한 분야', '중소기업중앙회 2025년 10월 조사 · 세계일보 2026. 07. 22'], ['셀을 받아 팩을 만드는 중소기업', '전자신문 2023. 07. 11'], ['해농 −77.5%, −86%', '중소벤처기업부 성과공유회 · 인공지능신문 2026. 11. 19'], ['아산성우하이텍 −90%', '산업통상부 · 이투데이'], ['42곳 +30.1%, −15.5%', '산업통상부 · 디지털데일리 2026. 08. 04'], ['현장 역량 (AI 81%, 로봇 69%, 한국 92%)', '세계경제포럼 Future of Jobs Report 2025'], ['라인 영상 · 판정 사진 · 허브 화면', '12/22 촬영']], 560)}`, { app: 'A3' });

const client = cues => {
  document.querySelectorAll('.vd video,.vd img').forEach(e => e.addEventListener('error', () => { const t = document.createElement('span'); t.textContent = '영상 자리: ' + e.getAttribute('src').split('/').pop(); t.style.cssText = 'position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);font-size:20px;color:#93A1B3'; e.replaceWith(t); }));
  // 클릭으로 나타나는 영상은 그때 처음부터
  document.querySelectorAll('.slide').forEach(s => { let was = 0; s.addEventListener('step', e => { if (e.detail > was) s.querySelectorAll(`[data-s="${e.detail}"] video,[data-pack^="${e.detail}-"] video`).forEach(v => { v.currentTime = 0; }); was = e.detail; }); });
  const v = document.getElementById('jr'), st = document.querySelectorAll('#jst>div'), sp = document.getElementById('jsp');
  if (v) v.addEventListener('timeupdate', () => { const c = cues.filter(c => v.currentTime >= c[0] - .05).pop() || cues[0]; st.forEach((e, i) => { e.classList.toggle('dn', i < c[1]); e.classList.toggle('nw', i === c[1]); }); sp.textContent = '×' + c[2]; });
};
return { slides, client };
};
