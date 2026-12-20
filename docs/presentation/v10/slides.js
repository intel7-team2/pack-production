// 장표 내용. 순서 = 발표 순서. 노트 = 발표 대본 (발표자가 쓴 말 바탕, 괄호 안은 말하지 않는 메모)
module.exports = ({ P, C, TEAM, LOGO, LOGOD, INST, ft, todo, v1, img, map, parts }) => {
const { ic, ig, scene, commits } = parts;
const slides = [], add = (title, sec, notes, html, o = {}) => slides.push({ title, sec, notes, html, ...o });
const SEC = { 1: '01 배경', 2: '02 시스템', 3: '03 판단', 4: '04 시연', 5: '05 결과 · 과제' };
const head = (s, t, sub = '') => `<div class="hdr"><em>${SEC[s] || s}</em><h1>${t}</h1><p>${sub}</p></div>`;
const G = '#22B573', N = '#13325A', R = '#E23B4E', Y = '#F4B92D', B = '#3E84D6';
const wire = (d, c, k = 0, base = '#C3CEDC', w = 4, f = w + 3) => `<path d="${d}" stroke="${base}" stroke-width="${w}"/><path class="flow d${k % 4}" pathLength="100" d="${d}" stroke="${c}" stroke-width="${f}"/>`;
const txt = (x, y, t, fs, o = {}) => `<text x="${x}" y="${y}" font-size="${fs}" font-weight="${o.w || 700}" fill="${o.c || '#0F172A'}" text-anchor="${o.a || 'middle'}">${t}</text>`;
const svg = (x, y, w, h, s, st = '') => `<svg viewBox="0 0 ${w} ${h}" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px;overflow:visible;${st}" fill="none">${s}</svg>`;

// ───────── 표지
add('표지', 25, `안녕하십니까. 2조 CellPacktory 발표를 맡은 팀장 최예현입니다.
저희는 이번 프로젝트에서 뉴로메카 Indy7 협동로봇 3대, PLC 5대, 비전 카메라 4개, 직접 만든 전압 측정 모듈, 그리고 상위 DB와 시스템을 구축해서 배터리 팩 공정을 가동시켰습니다. 그 내용을 오늘 공유드리고자 합니다.
("가동시켰습니다"는 12/21에 팩 하나가 끝까지 간 뒤에 이렇게 말합니다. 안 되면 "구축했습니다"까지만.)
(비전 4개 = 비전 1, 비전 2, R1 QR 카메라, R2 뚜껑 카메라)
(인사하는 동안 다음 하우징을 R1에 올려 둡니다.)`,
`<div style="left:72px;top:48px;font-size:22px;font-weight:700;color:#7DD3FC">[인텔] AI 융합 DX 마스터 클래스 7기 · 로봇 프로젝트</div>
<div style="right:72px;top:36px;background:#fff;border-radius:8px;padding:8px 14px"><img src="${INST}" alt="교육 기관" style="height:42px;display:block"></div>
<img src="${LOGO}" alt="CellPacktory" style="left:66px;top:150px;width:640px">
<div style="left:72px;top:312px;font-size:46px;font-weight:800;letter-spacing:-1px">배터리 팩 스마트팩토리</div>
<div style="left:72px;top:418px;display:flex;gap:34px;color:#7DD3FC">${['robot', 'plc', 'cam'].map(n => ic(n, 92)).join('')}</div>
${ft('cover', 800, 140, 728, 420, '', '') || scene(800, 140, 728, 420, { mode: 'run' })}
<div style="left:72px;top:640px;width:1456px;display:grid;grid-template-columns:130px 1fr;row-gap:13px;font-size:24px">${[['프로젝트명', 'CellPacktory'], ['구성', 'Indy7 로봇 3대 · PLC 5대 · 비전 4개 · 전압 측정 · 허브 · 공용 DB'], ['팀원', TEAM.map(m => m.name ? m.name + (m.lead ? ' (팀장)' : '') : todo('이름')).join(' · ')], ['발표', '2026. 12. 23']].map(([a, b]) => `<b style="color:#7DD3FC">${a}</b><span>${b}</span>`).join('')}</div>`, { dark: 1, todo: 1 });

// ───────── 목차 (2A 덱의 틀)
const step3 = (y, h, t, s, i, c = '#94A3B8') => `<g transform="translate(0 ${y})"><rect width="500" height="${h}" rx="12" fill="#fff" stroke="#C3CEDC" stroke-width="1.5"/><rect width="8" height="${h}" rx="4" fill="${c}"/>${txt(32, h / 2 - 8, t, 30, { a: 'start', w: 800 })}${txt(32, h / 2 + 28, s, 20, { a: 'start', w: 400, c: '#5B6B80' })}${ig(i, 410, h / 2 - 32, 64, '#64748B')}</g>`;
add('목차', 25, `이번 프로젝트는 2조가 두 팀으로 나눠 만든 디지털 트윈과 이어지는 실물 공정입니다. (한 문장만. 길게 하지 않습니다.)
(클릭) 우선 이 프로젝트를 왜 이 방향으로 선택했는지 배경을 설명드리고,
이후 어떤 시스템을 구축하려고 했는지, 그 시스템 안의 판단을 어떻게 구현했는지 말씀드리겠습니다.
그리고 전체를 묶어서 시연으로 보여드린 뒤, 결과와 앞으로 남아 있는 과제들을 말씀드리려고 합니다.
그럼 시작하겠습니다.`,
`${head('AGENDA', '목차')}
<div class="card" style="left:72px;top:178px;width:720px;height:664px"><img src="${LOGOD}" alt="CellPacktory" style="position:absolute;left:28px;top:20px;height:58px">
<svg viewBox="0 0 660 540" width="660" height="540" style="position:absolute;left:30px;top:100px" fill="none">${step3(0, 136, '셀 검사 · 분류', '디지털 트윈', 'measure')}${step3(366, 136, '팩 보관 · 출하', '디지털 트윈', 'store')}
<rect y="183" width="500" height="136" rx="12" fill="#0B1F3A"/><rect y="183" width="8" height="136" rx="4" fill="#38BDF8"/>${txt(32, 243, '팩 조립 · 검사', 32, { a: 'start', w: 800, c: '#fff' })}${txt(32, 279, '실물 라인', 20, { a: 'start', w: 400, c: '#C7D6E6' })}${ig('robot', 404, 216, 72, '#38BDF8')}
${wire('M250 138V181', '#38BDF8', 0, '#13325A', 3)}${wire('M250 321V364', '#38BDF8', 1, '#13325A', 3)}
<rect x="552" width="108" height="502" rx="12" fill="#F0FDFA" stroke="#5EEAD4" stroke-width="1.5"/>${ig('db', 578, 196, 56, '#0F766E')}${txt(606, 286, '공용 DB', 21, { c: '#0F766E' })}${[68, 251, 434].map((y, i) => wire(`M502 ${y}H550`, '#14B8A6', i, '#99D5CC', 3)).join('')}</svg></div>
<ul class="ag" data-s="1">${[['배경', '배경', '#0B1F3A'], ['시스템', '공정', '#0284C7'], ['판단', '셀 검사 AI', '#0F766E'], ['시연', '실물 시연', '#15803D'], ['결과 · 과제', '결과', '#D97706']].map(([a, go, c], i) => `<li data-go="${go}" style="--c:${c}"><b>0${i + 1}</b>${a}</li>`).join('')}</ul>`);

// ───────── 01 배경
add('배경', 55, `배경입니다.
저희가 지금 듣는 교육이 어째서 지원을 받고 있을까, 생각해 봤습니다.
(클릭) 한국은 로봇 밀도 세계 1위의 강력한 제조 국가입니다. 그리고 이 제조 기반은 최근까지도 잘 작동해 왔습니다.
(클릭) 하지만 AI와 로봇 기술이 도약하는 지금, 제조는 자동화를 넘어 지능화의 영역으로 가고 있습니다. 그런데 중소 제조기업에서 AI를 쓰는 곳은 1% 수준입니다.
(클릭) 정부는 2030년까지 10%로 올리겠다고 했고, 5조 원 이상을 씁니다. 대규모 공장뿐 아니라 중소기업 현장에도 지능화를 넣겠다는 흐름이고, 저희는 여기에 주목했습니다.
결국 과제는 어떻게, 잘, 기술을 들여와 생산성을 키울 것인가라고 생각했습니다.
(질문 대비: 1,066대는 제조업 전체, 1%는 중소 제조기업입니다. 대상이 달라서 두 숫자를 나눠서 비교하지는 않습니다.)`,
`${head(1, '배경', '자동화 → 지능화')}
<div data-pack="0-1" style="left:72px;top:210px;width:1456px;height:600px;text-align:center"><div class="card" style="display:inline-block;padding:44px 70px;margin-top:30px"><img src="${INST}" alt="교육 기관" style="height:110px;display:block"></div><div style="font-size:52px;font-weight:800;margin-top:46px;letter-spacing:-1px">AI 융합 DX 마스터 클래스</div><div style="display:flex;justify-content:center;gap:26px;margin-top:44px">${[['robot', '로봇'], ['plc', 'PLC'], ['cam', '비전 AI'], ['cloud', '엣지 · DX']].map(([i, t]) => `<div class="card" style="width:200px;padding:22px 0 18px;color:${N}">${ic(i, 60, 'margin:0 auto 8px')}<b style="font-size:25px">${t}</b></div>`).join('')}</div></div>
<div data-s="1" class="card" style="left:72px;top:196px;width:700px;height:620px;padding:34px 44px"><span class="pill n">자동화</span><div style="font-size:176px;font-weight:900;letter-spacing:-8px;line-height:1.2;margin:26px 0 18px" class="num"><span data-count="1066" data-at="1"></span><small style="font-size:50px;letter-spacing:0;margin-left:14px">대</small></div><div style="font-size:30px">직원 1만 명당 산업용 로봇</div><div style="display:flex;align-items:center;gap:18px;margin-top:46px"><span class="pill g" style="font-size:34px;padding:10px 32px">세계 1위</span><span style="color:${N};display:flex;gap:10px">${[1, 2, 3, 4, 5].map(() => ic('robot', 52)).join('')}</span></div></div>
<div data-s="2" class="card" style="left:828px;top:196px;width:700px;height:620px;padding:34px 44px"><span class="pill s">지능화</span><div style="font-size:176px;font-weight:900;letter-spacing:-8px;line-height:1.2;margin:26px 0 18px;color:${G}" class="num"><span data-count="1" data-at="2"></span><small style="font-size:90px">%</small></div><div style="font-size:30px">AI를 쓰는 중소 제조기업</div>
<div data-s="3" style="margin-top:40px"><div style="height:44px;border-radius:10px;background:#E2E8F0;position:relative"><i style="position:absolute;inset:0 90% 0 0;background:${G};opacity:.4;border-radius:10px"></i><i style="position:absolute;inset:0 99% 0 0;background:${G};border-radius:10px 0 0 10px"></i></div><div style="display:flex;justify-content:space-between;align-items:baseline;margin-top:14px;font-size:27px"><span><b style="font-size:44px">10%</b>&nbsp; 2030년 정부 목표</span><span>정부 투자 <b style="font-size:36px">5조 원</b> 이상</span></div></div></div>
<div class="src" data-s="1">로봇: IFR, 2025년 값 (제조업) · AI: 중소벤처기업부 발표, 서울경제 2026. 10. 29</div>`, { steps: 3 });

const chain = [['robot', '로봇', '2.3만 → 5,330만 대', '휴머노이드 누적<br>2025 → 2040 전망'], ['cell', '배터리 종류', '원통형 · 파우치 · 전고체', '로봇마다 다른<br>크기와 무게'], ['pack', '팩 생산', '종류는 많게<br>수량은 그때그때', ''], ['pass', '배터리 여권', '2027. 02. 18', 'EU · 배터리마다<br>전자 이력']];
add('배터리', 40, `그중에서 왜 배터리 팩이었나.
로봇, 피지컬 AI가 늘면 거기 들어갈 배터리도 늘어납니다. SNE리서치는 휴머노이드가 2040년에 누적 5,330만 대까지 늘 것으로 봅니다.
(클릭) 로봇마다 크기와 무게가 다르니 배터리도 한 종류가 아닙니다. 원통형, 파우치, 전고체까지 갈라지고 있습니다.
(클릭) 그러면 팩을 만드는 공장은 여러 종류를 바꿔 가며 만들어야 합니다.
(클릭) 거기에 EU는 2027년 2월부터 배터리마다 전자 이력, 배터리 여권을 요구합니다.
(클릭) 그래서 저희는 두 가지를 잡았습니다. 생산성과 추적성입니다.
("수량은 그때그때"는 앞의 두 흐름에서 저희가 추론한 것이고, 통계가 있는 말은 아닙니다. 질문 대비: 여권 대상은 전기차, 전동 킥보드 같은 이동수단, 2 kWh 넘는 산업용 배터리입니다. 저희 팩은 대상이 아니고 같은 방식을 작게 해 본 것입니다.)`,
`${head(1, '왜 배터리 팩', '로봇이 늘면 달라지는 것')}
${svg(72, 196, 1456, 400, [0, 1, 2].map(i => `<g data-s="${i + 1}">${wire(`M${329 + i * 376} 196H${373 + i * 376}`, G, i, '#9FB0C3', 5)}</g>`).join(''))}
${chain.map(([i, t, n, d], k) => `<div class="card"${k ? ` data-s="${k}"` : ''} style="left:${72 + k * 376}px;top:196px;width:328px;height:400px;padding:34px 20px;text-align:center"><span style="color:${[N, B, '#0F766E', '#B45309'][k]}">${ic(i, 104, 'margin:0 auto')}</span><b style="display:block;font-size:34px;margin-top:20px">${t}</b><div style="font-size:25px;font-weight:700;margin-top:18px;line-height:1.4;color:${[N, B, '#0F766E', '#B45309'][k]}">${n}</div><div class="mut" style="font-size:21px;line-height:1.45;margin-top:8px">${d}</div></div>`).join('')}
<div data-s="4" style="left:72px;top:636px;width:1456px;display:grid;grid-template-columns:1fr 1fr;gap:28px">${[['생산성', '멈추지 않고, 바꿔 만드는 라인', G, 'measure'], ['추적성', '셀 하나까지 찾아가는 기록', '#38BDF8', 'hub']].map(([a, b, c, i]) => `<div style="background:var(--nv);color:#fff;border-radius:14px;height:176px;display:flex;align-items:center;gap:30px;padding:0 44px;border-left:10px solid ${c}"><span style="color:${c}">${ic(i, 84)}</span><div><b style="font-size:46px">${a}</b><div style="font-size:26px;color:#C7D6E6;margin-top:4px">${b}</div></div></div>`).join('')}</div>
<div class="src">SNE리서치 전망, ZDNet Korea 2026. 02. 04 · EU 2023/1542 제77조</div>`, { steps: 4 });

const DIR = [['정해진 순서대로', '보고 판단', '비전 AI', 'cam'], ['검사하고 끝', '셀마다 기록', '셀 ID · 판정 · 사진', 'pass'], ['설비마다 따로', '한 라인으로 연결', '로봇 · PLC · 비전 · DB', 'hub']];
add('설계 방향', 35, `저희는 자동화를 넘어 지능화 시대에 대응할 역량을 기르기 위해, 프로젝트를 이렇게 설계했습니다.
기존의 자동화는 정해진 순서대로 움직이고, 검사하면 끝이고, 설비마다 따로였습니다.
(클릭) 앞으로는 보고 판단하는 것,
(클릭) 셀마다 기록이 남는 것,
(클릭) 설비가 한 라인으로 이어지는 것이 기반이 될 거라고 봤습니다.
하나씩은 이미 있는 기술입니다. 어려운 건 이걸 한 줄로 잇는 일이었습니다.`,
`${head(1, '설계 방향', '생산성 · 추적성')}
<b style="left:72px;top:182px;width:560px;font-size:26px;color:var(--mut);text-align:center">기존</b><b style="left:768px;top:182px;width:760px;font-size:26px;color:var(--good);text-align:center">앞으로</b>
${DIR.map(([a, b, c, i], k) => `<div class="card" style="left:72px;top:${228 + k * 208}px;width:560px;height:184px;display:flex;align-items:center;justify-content:center;font-size:36px;font-weight:700;color:#5B6B80;background:#F6F8FB">${a}</div>${svg(640, 228 + k * 208, 120, 184, `<g data-s="${k + 1}">${wire('M6 92H98', G, k, '#9FB0C3', 5)}<path d="M92 76l20 16-20 16" stroke="${G}" stroke-width="6"/></g>`)}<div class="card" data-s="${k + 1}" style="left:768px;top:${228 + k * 208}px;width:760px;height:184px;display:flex;align-items:center;gap:34px;padding:0 40px;border-left:9px solid ${G}"><span style="color:var(--good)">${ic(i, 96)}</span><div><b style="font-size:42px">${b}</b><div style="font-size:25px;margin-top:4px" class="mut">${c}</div></div></div>`).join('')}`, { steps: 3 });

// 공급망: 로트 3 → 셀 → 팩 8 → 로봇 8. 로트 2의 셀은 팩 3과 6에
const LT = [100, 310, 520], PX = k => 660 + (k % 4) * 0, PY = k => 44 + k * 76, LOT = [0, 0, 1, 0, 2, 1, 2, 2], CX = 400;
const cellOf = k => [CX, 44 + k * 76];
const edge = (a, b, c, d) => `M${a} ${b}C${(a + c) / 2} ${b} ${(a + c) / 2} ${d} ${c} ${d}`;
const bad2 = [2, 5];
add('불량 셀 하나', 40, `만약 배터리 팩 공정이 지능화된다면, 어떤 게 가능해질까요?
로봇 여덟 대가 나갔는데, 한 대가 멈췄다고 해 보겠습니다.
(클릭) 어느 팩이 들었는지 찾고, (클릭) 그 안의 셀을 찾고, (클릭) 그 셀이 어느 생산 로트에서 왔는지까지 거슬러 올라갑니다.
(클릭) 그러면 다시 내려올 수 있습니다. 같은 로트의 셀이 들어간 팩, 그 팩이 들어간 로봇. 한 대 더 있습니다.
(클릭) 기록이 있으면 두 대만 부르면 됩니다. 기록이 없으면 여덟 대를 다 불러야 합니다.
(여덟 대와 로트는 설명용 예입니다.)`,
`${head(1, '불량 셀 하나', '로봇 한 대가 멈췄을 때')}
${['생산 로트', '셀', '팩', '로봇'].map((t, i) => `<b style="left:${[72, 380, 660, 940][i]}px;top:172px;width:200px;text-align:center;font-size:24px;color:var(--mut)">${t}</b>`).join('')}
<svg id="chain" viewBox="0 0 1456 640" style="left:72px;top:204px;width:1456px;height:640px;overflow:visible" fill="none">
${LOT.map((l, k) => { const b = bad2.includes(k), f = k === 2; const ds = [edge(140, LT[l], 364, PY(k)), `M452 ${PY(k)}H644`, `M732 ${PY(k)}H924`]; return ds.map((d, i) => `<path d="${d}" stroke="#C3CEDC" stroke-width="3"/>${b ? `<path class="tc" data-s="${f ? [3, 2, 1][i] : 4}" d="${d}" stroke="${f ? R : '#F59E0B'}" stroke-width="7"/><path class="flow d${i}${f ? ' up' : ''}" data-s="${f ? [3, 2, 1][i] : 4}" pathLength="100" d="${d}" stroke="#fff" stroke-width="4"/>` : ''}`).join(''); }).join('')}
${LT.map((y, l) => `<g>${`<rect x="60" y="${y - 44}" width="88" height="88" rx="14" fill="#fff" stroke="#9FB0C3" stroke-width="2.5"/>${ig('lot', 78, y - 26, 52, '#5B6B80')}`}${l === 1 ? `<g data-s="3"><rect x="56" y="${y - 48}" width="96" height="96" rx="16" fill="${R}"/>${ig('lot', 78, y - 26, 52, '#fff')}</g>` : ''}</g>`).join('')}
${LOT.map((l, k) => { const y = PY(k), f = k === 2, b = bad2.includes(k), nd = (x, n, s, c) => `<rect x="${x}" y="${y - 31}" width="88" height="62" rx="12" fill="#fff" stroke="#9FB0C3" stroke-width="2.5"/>${ig(n, x + 22, y - 22, 44, '#5B6B80')}${b ? `<g data-s="${s}"><rect x="${x - 3}" y="${y - 34}" width="94" height="68" rx="14" fill="${c}"/>${ig(n, x + 22, y - 22, 44, '#fff')}</g>` : `<g data-s="5"><rect x="${x - 2}" y="${y - 33}" width="92" height="66" rx="13" fill="#E9F9F1" stroke="${G}" stroke-width="2.5"/>${ig(n, x + 22, y - 22, 44, '#15803D')}</g>`}`; return nd(364, 'cell', f ? 2 : 4, f ? R : '#F59E0B') + nd(644, 'pack', f ? 1 : 4, f ? R : '#F59E0B') + nd(924, 'human', f ? 0 : 4, f ? R : '#F59E0B'); }).join('')}</svg>
<div data-s="5" class="card" style="left:1136px;top:228px;width:392px;height:260px;padding:26px 34px;border-top:8px solid ${G}"><b style="font-size:26px">기록이 있으면</b><div style="font-size:128px;font-weight:900;letter-spacing:-5px;line-height:1.15;color:var(--good)">2<small style="font-size:46px;letter-spacing:0"> 대</small></div></div>
<div data-s="5" class="card" style="left:1136px;top:516px;width:392px;height:260px;padding:26px 34px;border-top:8px solid ${R}"><b style="font-size:26px">없으면</b><div style="font-size:128px;font-weight:900;letter-spacing:-5px;line-height:1.15;color:var(--ng)">8<small style="font-size:46px;letter-spacing:0"> 대</small></div></div>
<div class="src">설명용 예</div>`, { steps: 5 });

// ───────── 02 시스템
const ZN = [['투입', [52, 120], 'hand', '하우징 올리기'], ['R1', [95, 290], 'robot', '셀 QR 읽고 4칸에'], ['비전 1', [300, 378], 'cam', '셀 유무 · 극성'], ['R2', [398, 590], 'robot', '뚜껑 찾아 덮기'], ['비전 2', [568, 634], 'cam', '뚜껑 유무 · 들뜸'], ['전압', [660, 734], 'volt', '14.4 ~ 16.8 V'], ['R3', [738, 985], 'robot', '판정대로 분류']];
const K = 1456 / 1024, SH = 480, OFF = -14;
add('공정', 40, `저희가 만든 라인입니다. 팩 하나가 일곱 자리를 지나갑니다.
(클릭) 하우징을 올리면, (클릭) R1이 셀마다 QR을 읽고 네 칸에 넣습니다. (클릭) 비전 1이 셀이 다 있는지, 뒤집히지 않았는지 봅니다.
(클릭) R2가 뚜껑을 찾아 덮고, (클릭) 비전 2가 뚜껑이 들뜨지 않았는지 봅니다. (클릭) 전압을 재고, (클릭) R3가 판정대로 박스에 나눠 담습니다.
로봇이 세 번 움직이고, 검사가 세 번 들어갑니다.`,
`${head(2, '공정', '로봇 3번 · 검사 3번')}
${scene(72, 176, 1456, SH, { mode: 'zone', off: OFF, over: `<div class="dim dl" style="left:0;width:0"></div><div class="dim dr" style="right:0;width:0"></div><div class="bx" style="left:0;width:1456px;opacity:0"></div>` })}
<div class="st7" style="top:676px">${ZN.map(([a, , i, d], k) => `<div data-k="${k + 1}"><b><i>${k + 1}</i>${a}</b><span>${d}</span></div>`).join('')}</div>
<style>${ZN.map(([, [a, b]], i) => `.slide[data-n="${i + 1}"] .dl{width:${a * K}px!important}.slide[data-n="${i + 1}"] .dr{width:${1456 - b * K}px!important}.slide[data-n="${i + 1}"] .bx{left:${a * K}px!important;width:${(b - a) * K}px!important;opacity:1!important}.slide[data-n="${i + 1}"] .st7>[data-k="${i + 1}"]{border-color:var(--ac);box-shadow:0 8px 22px rgba(2,132,199,.28);transform:translateY(-6px)}`).join('')}.slide:not([data-n="0"])>.st7>div{opacity:.45}${ZN.map((z, i) => `.slide[data-n="${i + 1}"]>.st7>[data-k="${i + 1}"]`).join(',')}{opacity:1}</style>`, { steps: 7 });

const who = a => TEAM.filter(m => m.name && (m.area || []).includes(a)).map(m => m.name).join(', ');
const A = [['plc', 'PLC · HMI', '#0284C7', [[70, 905, 272, 62, -5.4]]], ['robot', '로봇', '#15803D', [[96, 206, 66, 232], [452, 152, 50, 225], [810, 138, 18, 225]]], ['vision', '비전', '#7C3AED', [[303, 72, 190, 120], [562, 72, 166, 120]]], ['volt', '전압 모듈', '#D97706', [[654, 80, 196, 100]]], ['data', '데이터 · 모델링', '#DB2777', []]];
const zbox = ([x, w, y, h, a]) => (a ? `transform:rotate(${a}deg);` : '') + `left:${x * K}px;top:${y * K + OFF}px;width:${w * K}px;height:${h * K}px`;
add('Team', 25, `저희는 10명이 구역을 나눠서 만들었습니다.
(클릭) PLC와 HMI는 ${who('plc')}. (클릭) 로봇은 ${who('robot')}.
(클릭) 비전은 ${who('vision')}. (클릭) 전압 모듈은 ${who('volt')}.
(클릭) 허브와 DB는 ${who('hub')}, 팩 설계와 3D 모델링은 ${who('model')}입니다.`,
`${head(2, 'Team', '구역별 담당')}
${scene(72, 176, 1456, SH, { mode: 'run', off: OFF, over: A.map(([id, t, c, zs], i) => zs.map((z, j) => `<div class="zone" data-pack="${i + 1}-${i + 2}" style="--c:${c};${zbox(z)}">${j === 0 ? `<b>${t}</b>` : ''}</div>`).join('')).join('') + `<div class="zone" data-pack="5-6" style="--c:#DB2777;left:1000px;top:24px;width:420px;height:74px;display:flex;align-items:center;justify-content:center;font-size:25px;font-weight:700;color:#fff;background:#0B1F3A">허브 · 공용 DB · 팩 설계 (3D)</div>` })}
<div class="tm" style="top:676px">${TEAM.map(m => `<div data-a="${(m.area || []).join(' ')}"><b>${m.name || todo('이름')}${m.lead ? '<i>팀장</i>' : ''}</b><span>${m.role || todo('담당 확인')}</span></div>`).join('')}</div>
<style>${A.map(([id, , c], i) => `.slide[data-n="${i + 1}"]>.tm>[data-a~="${id}"]{border-color:${c};background:color-mix(in srgb,${c} 13%,#fff);opacity:1!important}`).join('')}.slide:not([data-n="0"])>.tm>div{opacity:.4}</style>`, { steps: 5, todo: TEAM.some(m => !m.name || !m.role) });

const D0 = Date.UTC(2026, 10, 17) - 324e5, gx = ms => 150 + (ms - D0) / 864e5 * 34.6, day = (m, d) => Date.UTC(2026, m - 1, d) - 324e5;
const GT = [['디지털 트윈', [11, 17], [12, 9], '#8F7BFF'], ['설계 · 하우징', [11, 20], [12, 10], '#FF9D3C'], ['PLC · HMI', [12, 2], [12, 20], '#E5B800'], ['로봇', [12, 3], [12, 20], '#2BBF9E'], ['비전 · 전압', [12, 3], [12, 20], '#3FA9FF'], ['통합', [12, 7], [12, 22], '#FF5FA8']];
const cf = commits(gx, 150, 1430, 356);
add('일정', 25, `디지털 트윈부터 실물 라인까지 다섯 주 정도입니다.
선 하나가 한 파트이고, 점 하나가 커밋 하나입니다. 각자 만들면서 날마다 가운데로 모았습니다.
통합은 마지막에 한 번 한 게 아니라, 12월 7일쯤부터 파트마다 계속 맞춰 왔습니다.
(움직임은 7초입니다. 다시 보려면 앞 장으로 갔다 옵니다.)`,
`${head(2, '일정', '11. 17 → 12. 23')}
<div style="left:72px;top:170px;width:1456px;height:396px;border-radius:14px;background:#070F1F"></div>
${svg(72, 170, 1456, 396, `<g transform="translate(0 18)">${cf.html}</g>${parts.LANE.map(([, t, c, k]) => txt(20, 18 + 178 + k * 356 / 7.6 + 6, t, 18, { a: 'start', c })).join('')}`)}
<div style="right:100px;top:184px;color:#fff;font-size:20px;text-align:right"><b id="cfn" class="num" style="font-size:44px;color:#5AE6C3">${cf.n}</b> 커밋</div>
<div class="card" style="left:72px;top:580px;width:1456px;height:270px"></div>
${svg(72, 580, 1456, 270, `${[[11, 17], [11, 24], [12, 1], [12, 8], [12, 15], [12, 22]].map(([m, d]) => { const x = gx(day(m, d)); return `<path d="M${x} 34V262" stroke="#E2E8F0" stroke-width="1.5"/>${txt(x, 24, `${m}/${d}`, 17, { w: 600, c: '#5B6B80' })}`; }).join('')}${GT.map(([t, a, b, c], i) => `${txt(20, 62 + i * 36, t, 19, { a: 'start' })}<rect x="${gx(day(...a))}" y="${42 + i * 36}" width="${gx(day(...b)) - gx(day(...a)) + 35}" height="27" rx="6" fill="${c}"/>`).join('')}<path d="M${gx(day(12, 23)) + 17} 34V262" stroke="${R}" stroke-width="3"/>${txt(gx(day(12, 23)) + 17, 24, '발표', 18, { c: R, w: 800 })}`)}`);

// ───────── 아키텍처 (전체 구성 + 데이터 파이프)
const box = (x, y, w, h, i, t, s, o = {}) => `<g><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="12" fill="${o.f || '#fff'}" stroke="${o.st || '#C3CEDC'}" stroke-width="2"/>${o.b ? `<rect x="${x}" y="${y}" width="8" height="${h}" rx="4" fill="${o.b}"/>` : ''}${ig(i, x + 22, y + h / 2 - 25, 50, o.ic || o.b || N)}${txt(x + 88, y + h / 2 + (s ? -4 : 9), t, o.fs || 25, { a: 'start', w: 800, c: o.c })}${s ? txt(x + 88, y + h / 2 + 24, s, 18, { a: 'start', w: 400, c: o.c2 || '#5B6B80' }) : ''}</g>`;
const tag = (x, y, t, w = 130) => `<rect x="${x - w / 2}" y="${y - 17}" width="${w}" height="32" rx="16" fill="#E0F2FE" stroke="#7DD3FC"/>${txt(x, y + 6, t, 16, { c: '#0369A1' })}`;
add('아키텍처', 40, `전체 구성입니다. 왼쪽이 현장입니다. 로봇 세 대, 비전 네 개, 전압 모듈이 각자 PC나 보드에서 돌아갑니다.
가운데 PLC 다섯 대가 라인을 움직입니다. 출발과 정지는 여기서만 정합니다.
(클릭) 허브가 PLC 신호를 읽고, 셀 QR처럼 PLC가 모르는 값은 현장 프로그램이 직접 보내 줍니다. 허브는 읽기만 하고 PLC에 쓰지 않습니다.
(클릭) 허브가 이걸 클라우드의 공용 DB에 쌓고, 앞뒤 공정인 디지털 트윈도 같은 DB를 봅니다. 화면 네 개는 허브가 바로 보여 줍니다.
(팩 이력이 실제 공용 DB까지 올라가는지, 뒤 공정이 DB를 쓰는지는 12/21에 확인한 뒤 말합니다.)`,
`${head(2, '아키텍처', '현장 → PLC → 허브 → 공용 DB')}
${svg(72, 176, 1456, 670, `
<rect width="400" height="420" rx="16" fill="#DFE7F0"/>${txt(24, 36, '현장', 21, { a: 'start', c: '#0369A1' })}
${box(20, 54, 360, 100, 'robot', '로봇 3대', 'Indy7 · 파이썬', { b: '#15803D' })}${box(20, 172, 360, 100, 'cam', '비전 4개', 'AI 2곳 · 라인 옆 PC', { b: '#7C3AED' })}${box(20, 290, 360, 100, 'volt', '전압 모듈', 'ESP32 · 직접 제작', { b: '#D97706' })}
<rect x="540" y="0" width="360" height="420" rx="16" fill="#0B1F3A"/>${ig('plc', 566, 24, 52, '#38BDF8')}${txt(634, 60, 'PLC 5대', 30, { a: 'start', w: 800, c: '#fff' })}
${['셀 투입', '비전 1', '뚜껑 · 비전 2', '전압', '분류'].map((t, i) => `<rect x="566" y="${96 + i * 44}" width="308" height="36" rx="7" fill="#13325A"/>${txt(586, 121 + i * 44, String(i + 1), 17, { a: 'start', c: '#38BDF8' })}${txt(614, 121 + i * 44, t, 19, { a: 'start', c: '#fff' })}`).join('')}
${box(566, 330, 308, 70, 'hand', 'HMI', '', { f: '#1E4976', st: '#38BDF8', ic: '#fff', c: '#fff' })}
${[104, 222, 340].map((y, i) => wire(`M382 ${y - 12}H538`, G, i, '#9FB0C3') + wire(`M538 ${y + 14}H382`, '#0284C7', i + 2, '#9FB0C3')).join('')}${tag(460, 60, '시작 · 완료', 118)}
<g data-s="1"><rect x="1046" y="0" width="410" height="420" rx="16" fill="#0F5E3C"/>${ig('hub', 1072, 24, 52, '#86EFAC')}${txt(1140, 60, '허브', 30, { a: 'start', w: 800, c: '#fff' })}${[['신호 읽기', '0.1초마다'], ['셀 ID 연결', '팩 번호에'], ['알람 · 버튼 기록', '언제 · 어디서'], ['끊기면 보관', '다시 보냄']].map(([a, b], i) => `<rect x="1072" y="${98 + i * 76}" width="358" height="62" rx="9" fill="#17774E"/>${txt(1092, 137 + i * 76, a, 22, { a: 'start', c: '#fff' })}${txt(1412, 137 + i * 76, b, 18, { a: 'end', w: 400, c: '#BBF7D0' })}`).join('')}
${[140, 210, 280].map((y, i) => wire(`M902 ${y}H1044`, G, i, '#9FB0C3')).join('')}${tag(973, 104, '읽기만', 92)}
${wire('M200 422V452H1120V422', Y, 1, '#9FB0C3')}${tag(700, 452, '셀 QR · AI 결과 · 사진', 210)}</g>
<g data-s="2"><rect y="500" width="1090" height="166" rx="16" fill="#DFF3F0"/>${txt(24, 534, '클라우드', 21, { a: 'start', c: '#0F766E' })}
${box(24, 552, 270, 92, 'measure', '셀 검사', '디지털 트윈', { b: '#94A3B8' })}${box(384, 552, 330, 92, 'db', '공용 DB', 'PostgreSQL · 셀 · 팩 이력', { b: '#0F766E' })}${box(804, 552, 270, 92, 'store', '보관 · 출하', '디지털 트윈', { b: '#94A3B8' })}${box(1120, 552, 336, 92, 'screen', '화면 4개', '라인 · 데이터 · 전압 · MES', { b: '#0284C7' })}
${wire('M296 598H382', Y, 0, '#9FB0C3')}<path d="M716 598H802" stroke="#9FB0C3" stroke-width="4" stroke-dasharray="7 8"/>${wire('M1180 422V478H550V550', G, 2, '#9FB0C3')}${wire('M1350 422V550', G, 1, '#9FB0C3')}</g>`)}`, { steps: 2, todo: 1 });

add('데이터 흐름', 45, `방금 구성에서 팩 하나가 지나가면 신호가 이렇게 움직입니다.
팩이 멈추면 PLC가 흰 신호로 시작을 주고, 로봇이나 비전이 일을 하고, 초록 신호로 끝났다고 알립니다. 노란 불이 켜지는 두 곳이 AI입니다.
(클릭) 허브가 그걸 읽고, (클릭) 팩 이력에 한 칸씩 쌓이고 화면에 바로 뜹니다.
(클릭) 이번에는 불량 팩입니다. 비전 1에서 걸리면 빨간 표시가 PLC에서 PLC로 팩을 따라가고, 뚜껑도 덮지 않고 NG 박스로 갑니다.
(한 바퀴가 약 20초입니다. 말이 끝날 때까지 되풀이됩니다.)`,
`${head(2, '데이터 흐름', '')}<div class="lg"><span><i style="background:#fff"></i>시작</span><span><i style="background:#3DDC97"></i>완료 · 기록</span><span><i style="background:#F4C542"></i>AI · 셀 값</span><span data-s="3"><i style="background:#E23B4E"></i>NG</span></div>
${map.svg({ ok: [P.pack, '셀 4개', ...P.steps.slice(0, 3), P.voltage, P.result], bad: ['PK13', '셀 4개', 'NG 극성', '–', '–', '–', 'NG'] })}<div class="src" style="bottom:10px">팩 번호 · 뚜껑 이후 값은 예시</div>`, { dark: 1 });

// ───────── 설계 이유: 걱정 → 장치. 그림은 CSS만으로 돈다
const Q = [['작업이 덜 끝났는데<br>팩이 떠나면?', '완료 신호가 와야 출발', `${ig('plc', 10, 30, 70, N)}${ig('robot', 300, 26, 78, '#15803D')}${wire('M96 48H290', '#0284C7', 0)}${wire('M290 84H96', G, 2)}${txt(193, 36, '시작', 18, { c: '#0369A1' })}${txt(193, 112, '완료', 18, { c: '#15803D' })}<rect x="14" y="150" width="372" height="10" rx="5" fill="#9FB0C3"/><rect x="60" y="112" width="52" height="36" rx="6" fill="#fff" stroke="${N}" stroke-width="3"/><rect class="stp" x="128" y="108" width="12" height="46" rx="4" fill="${R}"/>`],
  ['작업 중에 로봇이<br>멈춰 버리면?', '팩을 잡은 채 알람', `${ig('robot', 40, 22, 96, R)}<path d="M56 30l64 80M120 30l-64 80" stroke="${R}" stroke-width="6" opacity=".35"/><g class="blk"><path d="M262 24 330 138H194Z" fill="#FEF2F2" stroke="${R}" stroke-width="6" stroke-linejoin="round"/><path d="M262 62V98M262 114V117" stroke="${R}" stroke-width="9" stroke-linecap="round"/></g>`],
  ['인터넷이나 허브가<br>끊기면?', '판단은 라인 옆 PC, 라인은 계속', `${ig('cloud', 20, 20, 80, '#94A3B8')}<path d="M112 62H172" stroke="${R}" stroke-width="5" stroke-dasharray="8 9"/>${txt(142, 46, '끊김', 18, { c: R })}${ig('cam', 190, 24, 74, '#7C3AED')}${wire('M272 62H304', G, 0)}${ig('plc', 312, 26, 70, N)}<rect x="14" y="150" width="372" height="10" rx="5" fill="#9FB0C3"/><rect class="mvp" x="20" y="112" width="52" height="36" rx="6" fill="#fff" stroke="${N}" stroke-width="3"/>`],
  ['왜 멈췄는지<br>모르면?', '이유와 할 일을 화면에, 조작도 기록', `${ig('screen', 6, 14, 112, N)}${[['뚜껑 매거진 비었음', '#FFFBEB', '#B45309'], ['채우고 확인 누르기', '#E0F2FE', '#0369A1'], ['누른 시각 기록', '#ECFDF3', '#15803D']].map(([t, f, c], i) => `<rect x="140" y="${10 + i * 52}" width="250" height="42" rx="8" fill="${f}" stroke="${c}" stroke-width="1.5"/>${txt(265, 38 + i * 52, t, 19, { c })}`).join('')}`]];
add('설계 이유', 45, `이렇게 설계한 이유는 네 가지 걱정 때문이었습니다.
하나, 로봇이 아직 셀을 잡고 있는데 팩이 떠나면 안 됩니다. 그래서 준비, 시작, 작업 중, 완료를 주고받는 약속, 핸드셰이크를 만들었습니다. 완료가 와야 출발합니다.
(클릭) 둘, 작업 중에 로봇이 멈추면 팩을 잡은 채 알람을 띄웁니다.
(클릭) 셋, 인터넷이나 허브가 끊겨도 라인은 계속 돕니다. 판단을 라인 옆 PC에서 하기 때문입니다. 이게 엣지입니다.
(클릭) 넷, 멈췄을 때 작업자가 이유와 할 일을 바로 알아야 합니다.
(12/21에 실물로 확인한 뒤 말합니다: 작업 중 대답 끊김, 허브 끄고 팩 하나. R2는 기본 설정이면 뚜껑을 못 덮은 팩을 알람 없이 비전 2로 보냅니다. 오류 정책을 정지로 바꿔야 둘째 말이 맞습니다. R3 준비 신호가 처음부터 없으면 지금 래더는 5초 뒤 팩을 그냥 보냅니다. "절대 안 지나간다"고는 말하지 않습니다.)`,
`${head(2, '설계 이유', '멈추지 않게 · 잘못 지나가지 않게')}
${Q.map(([q, a, g], i) => `<div class="card"${i ? ` data-s="${i}"` : ''} style="left:${72 + (i % 2) * 740}px;top:${180 + (i > 1) * 336}px;width:716px;height:316px"><div class="abs" style="left:34px;top:34px;font-size:31px;font-weight:800;line-height:1.4">${q}</div><div class="abs" style="left:34px;bottom:30px;right:34px;background:#ECFDF3;border-left:7px solid ${G};border-radius:8px;padding:12px 20px;font-size:25px;font-weight:700;color:#14532D">${a}</div><svg class="abs" viewBox="0 0 400 170" style="left:${318}px;top:30px;width:380px;height:162px" fill="none">${g}</svg></div>`).join('')}
<style>.stp{animation:stp 3.6s infinite;transform-box:fill-box;transform-origin:bottom}@keyframes stp{0%,60%{transform:scaleY(1)}70%,92%{transform:scaleY(.12)}}.blk{animation:blk 1.1s steps(2) infinite}@keyframes blk{50%{opacity:.35}}.mvp{animation:mvp 4s linear infinite}@keyframes mvp{from{transform:translateX(0)}to{transform:translateX(310px)}}</style>`, { todo: 1 });

// ───────── 03 판단
add('셀 검사 AI', 30, `이제 그 안의 판단입니다. 첫 번째는 비전 1입니다. 위에서 찍어 칸마다 플러스, 마이너스, 빈칸을 찾습니다.
왼쪽은 12월 20일 실제 판정 화면입니다. (클릭) 셀이 빠진 팩, (클릭) 셀이 뒤집힌 팩은 이렇게 생겼습니다. 정해진 순서만 따르는 라인이라면 그대로 뚜껑을 덮었을 팩입니다.
사진은 라인에서 직접 찍어 라벨을 붙였습니다. 163장으로 학습하고, 따로 둔 49장에서 플러스와 마이너스를 헷갈린 적은 없었습니다. 판정은 라인 옆 PC에서 0.2초에서 0.6초 걸립니다.
(질문 대비: YOLOv8n, 정밀도 0.995, 재현율 1.0. 같은 날 같은 자리 사진이라 조명이 바뀌면 다시 확인해야 합니다.)`,
`${head(3, '셀 검사 AI', '비전 1 · 칸마다 + / − / 빈칸')}
${[['v1_live', [], '정상', 'g', 'OK', 0], ['v1_empty', [1], '셀 빠짐', 'r', 'NG', 1], ['v1_flip', [1], '극성 반대', 'r', 'NG', 2]].map(([f, b, t, c, r, s], i) => `<div class="card" data-s="${s}" style="left:${72 + i * 494}px;top:180px;width:468px;padding:14px 14px 20px">${v1(f, b)}<div style="display:flex;align-items:center;gap:16px;font-size:31px;font-weight:800;margin:16px 8px 0"><span class="pill ${c}">${r}</span>${t}</div></div>`).join('')}
<div style="left:72px;top:756px;width:1456px;display:grid;grid-template-columns:repeat(4,1fr);gap:20px">${[['163장', '직접 찍어 학습'], ['0건', '+ / − 혼동 (검증 49장)'], ['0.2 ~ 0.6초', '한 번 판정'], ['라인 옆 PC', '판단하는 곳']].map(([a, b]) => `<div class="card" style="height:84px;display:flex;align-items:center;justify-content:center;gap:16px"><b style="font-size:31px;color:${N}">${a}</b><span class="mut" style="font-size:20px">${b}</span></div>`).join('')}</div>
<div class="src">왼쪽: 12/20 판정 화면 · 가운데, 오른쪽: 12/11 학습 사진과 사람이 붙인 라벨 · 시간: 12/20 판정 7건</div>`);

add('뚜껑 찾기 AI', 30, `두 번째는 로봇의 눈입니다. 뚜껑은 놓을 때마다 위치와 각도가 달라집니다.
카메라로 뚜껑의 위치를 찾고, (클릭) 얼마나 돌아갔는지 맞춰서, (클릭) 로봇이 집고 덮습니다.
정해진 좌표로만 가는 로봇에서, 보고 움직이는 로봇이 된 부분입니다.
(검증 사진은 8장뿐입니다. 12/21에 실물로 몇 번 중 몇 번 성공했는지 세어 그 숫자로 말합니다.)`,
`${head(3, '뚜껑 찾기 AI', 'R2 · 위치와 각도를 보고 집기')}${ft('p_r2', 72, 180, 860, 660, '', 'R2가 돌아간 뚜껑을 찾아 집는 장면 · 10초')}
${[['찾기', '뚜껑이 어디에', `<g class="lid2"><rect x="70" y="36" width="110" height="78" rx="12" fill="#fff" stroke="${N}" stroke-width="4"/>${[[88, 54], [162, 54], [88, 96], [162, 96]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="5" fill="${N}"/>`).join('')}</g><rect x="50" y="14" width="150" height="122" rx="8" stroke="${G}" stroke-width="4" stroke-dasharray="14 8"/>`], ['맞추기', '얼마나 돌아갔나', `<g transform="rotate(24 125 75)"><rect x="70" y="36" width="110" height="78" rx="12" fill="#fff" stroke="${N}" stroke-width="4"/></g><g class="rot"><rect x="70" y="36" width="110" height="78" rx="12" stroke="${G}" stroke-width="5"/></g>`], ['덮기', '보정한 자세로', `<rect x="70" y="84" width="110" height="46" rx="8" fill="#fff" stroke="${N}" stroke-width="4"/><g class="dwn"><rect x="66" y="22" width="118" height="20" rx="6" fill="${G}"/></g>`]].map(([a, b, g], i) => `<div class="card" data-s="${i}" style="left:964px;top:${180 + i * 178}px;width:564px;height:160px"><svg class="abs" viewBox="0 0 250 150" style="left:14px;top:6px;width:246px;height:148px" fill="none">${g}</svg><div class="abs" style="left:286px;top:36px"><b style="font-size:36px">${a}</b><div class="mut" style="font-size:24px;margin-top:4px">${b}</div></div></div>`).join('')}
<div class="card" style="left:964px;top:714px;width:564px;height:126px;display:flex;align-items:center;gap:24px;padding:0 34px;border-left:8px solid ${G};font-size:28px"><b>실물 성공</b>${todo('몇 번 중 몇 번')}</div>
<style>.rot{animation:rot 2.8s infinite;transform-origin:125px 75px}@keyframes rot{0%,15%{transform:rotate(0)}55%,90%{transform:rotate(24deg)}}.dwn{animation:dwn 2.8s infinite}@keyframes dwn{0%,15%{transform:none}55%,90%{transform:translateY(40px)}}</style>
<div class="src">YOLO11n-pose + 방향 모델 · 학습 47장 · 12/18 ~ 12/20</div>`, { todo: 1 });

add('화면', 35, `판단이 사람에게 닿는 곳이 화면입니다. 두 사람을 생각하고 만들었습니다.
한 명은 라인 앞의 작업자입니다. 알고 싶은 건 세 가지입니다. 어디서 멈췄나, 왜 멈췄나, 뭘 하면 되나. 그래서 멈춘 로봇에 색이 들어오고, 이유가 위에 뜨고, 푸는 방법을 바로 열 수 있습니다.
(클릭) 다른 한 명은 라인을 관리하는 사람입니다. 지금 몇 개 만들었나, 어디가 제일 느린가, 이 팩에 뭐가 들었나를 봅니다.
(두 화면 모두 시뮬레이션 값입니다. 12/21에 실물 화면으로 바꿉니다.)`,
`${head(3, '화면', '작업자 · 관리자')}
${[['작업자 · HMI', 'hmi_lid', 72, ['어디서', '왜', '무엇을'], 'hand', '#0284C7', 0], ['관리자 · 허브', 'data', 812, ['몇 개', '어디가 느린가', '이 팩의 이력'], 'screen', '#15803D', 1]].map(([t, f, x, q, i, c, s]) => `<div class="card" data-s="${s}" style="left:${x}px;top:180px;width:716px;height:660px"><div class="abs" style="left:26px;top:16px;display:flex;align-items:center;gap:14px;font-size:30px;font-weight:800;color:${c}">${ic(i, 42)}${t}</div>${ft(f, 22, 76, 672, 504, '', '').replace('class="ft"', 'class="ft abs"')}<div class="abs" style="left:22px;right:22px;bottom:16px;display:grid;grid-template-columns:repeat(3,1fr);gap:12px">${q.map(a => `<div style="height:48px;border-radius:10px;background:${c};color:#fff;font-size:25px;font-weight:800;display:flex;align-items:center;justify-content:center">${a}</div>`).join('')}</div></div>`).join('')}`, { todo: 1 });

// ───────── 04 시연
add('실물 시연', 120, `이제 실물로 보여드리겠습니다. 왼쪽이 실제 라인, 오른쪽이 같은 순간의 3D 화면입니다.
정상 팩: 셀이 다 들어간 하우징이 비전 1로 갑니다. 화면에서도 같은 팩이 움직입니다. 뚜껑, 비전 2, 전압, GOOD 박스까지.
불량 팩: 셀 하나를 뒤집은 팩입니다. 비전 1에서 걸리고, 화면에서 빨간색으로 바뀐 채 NG 박스로 갑니다.
마지막으로 방금 만든 팩의 이력을 엽니다.
(간격: 앞 팩이 R2 센서에 닿은 뒤에 다음 하우징을 올립니다. 불량 팩은 정상 팩이 박스에 들어간 뒤에 보냅니다. 붙여 보내면 앞 팩의 판정이 붙을 수 있습니다.)
(12/20 화면에서 R1은 하우징 하나에 316.8초였습니다. 발표를 시작할 때 미리 올려 둡니다.)
(멈추면 30초 기다리고, 안 풀리면 백업 영상으로 넘어갑니다. 담당: 투입 __ / HMI __ / 화면 __ / 설명 __)
(오른쪽은 지금은 예시 움직임입니다. 12/21에 같은 순간을 같이 녹화한 허브 화면으로 바꿉니다: live3d.mp4)`,
`${head(4, '실물 시연', '정상 팩 → 불량 팩')}
${ft('line', 72, 180, 716, 500, '실물', '실물 라인 영상<br>정면 고정, 가로 · line.mp4')}
${ft('live3d', 812, 180, 716, 500, '3D 화면', '') || scene(812, 180, 716, 500, { mode: 'ng', over: `<b class="zt" style="left:0;bottom:0;border-radius:0 10px 0 0;font-size:20px">3D 화면</b><span class="pill" style="position:absolute;right:12px;bottom:12px;font-size:15px;padding:4px 12px;border-radius:6px;background:#F4C542;color:#1B2A41">예시 움직임</span>` })}
<div style="left:72px;top:704px;width:1456px;display:grid;grid-template-columns:repeat(5,1fr);gap:14px">${[['정상 팩', '비전 1 · 뚜껑', G], ['정상 팩', '전압 · GOOD 박스', G], ['불량 팩', '셀 하나 뒤집기', R], ['불량 팩', '비전 1 · NG 박스', R], ['이력', '방금 그 팩 조회', '#38BDF8']].map(([a, b, c]) => `<div style="background:#13325A;border-top:6px solid ${c};border-radius:10px;height:128px;padding:20px 22px"><span style="font-size:21px;color:#C7D6E6">${a}</span><div style="font-size:26px;font-weight:700;margin-top:6px">${b}</div></div>`).join('')}</div>`, { dark: 1, todo: 1 });

// ───────── 팩 이력 + 역추적 한 장: 방금 그 팩 → 셀 → 측정 → 트레이 → 다시 팩
const ck = ['A', 'B', 'C', 'D'], BAD = 'A', TR = C[BAD].box, SAMETR = ck.filter(k => C[k].box === TR), OUT = P.boxmates || [], TWO = SAMETR.find(k => k !== BAD), ti = ck.indexOf(TWO);
const cy = i => 84 + i * 136;
add('역추적', 45, `방금 만든 팩입니다. 팩을 열지 않고도 안이 보입니다.
(클릭) 셀 네 개의 ID, (클릭) 자리마다 나온 판정과 값이 이 팩 번호에 묶여 있습니다.
(클릭) 이제 셀 하나에 문제가 있었다고 해 보겠습니다. (클릭) 그 셀을 앞 공정에서 잰 전압과 저항, (클릭) 같이 담겨 온 박스까지 올라갑니다.
(클릭) 그리고 같은 박스의 다른 셀로 내려옵니다. 박스 하나에 네 개, 그중 두 개가 이 팩에 있습니다. 나머지 두 개가 들어간 팩까지, 셀 네 개만 확인하면 됩니다.
(나머지 두 셀이 어느 팩에 갔는지는 아직 모릅니다. 12/21 이력에서 찾아 채웁니다.)
(셀 ID와 비전 1 값은 12/20 실물 하우징입니다. 전압과 저항은 디지털 트윈의 시뮬레이션 값입니다. 팩 번호, 뚜껑, 비전 2, 팩 전압, 분류는 예시라서 끝까지 간 팩의 값으로 바꿉니다.)`,
`${head(4, '역추적', '방금 그 팩')}
<div class="card" style="left:72px;top:180px;width:1456px;height:664px"></div>
<svg id="trc" viewBox="0 0 1456 664" style="left:72px;top:180px;width:1456px;height:664px" fill="none">
<g><rect x="1066" y="150" width="350" height="344" rx="26" fill="#0B1F3A"/>${ig('pack', 1180, 176, 120, '#38BDF8', 1.3)}${txt(1241, 352, P.pack, 58, { c: '#fff', w: 900 })}${txt(1241, 396, P.voltage, 27, { c: '#C7D6E6' })}<rect x="1156" y="424" width="170" height="46" rx="23" fill="#15803D"/>${txt(1241, 456, P.result, 25, { c: '#fff' })}</g>
<g data-s="1">${ck.map((k, i) => `<path d="M1064 ${250 + i * 44}C980 ${250 + i * 44} 1000 ${cy(i) + 10} 940 ${cy(i) + 10}" stroke="#C3CEDC" stroke-width="4"/><g class="cl ${k === BAD ? 'b' : SAMETR.includes(k) ? 's' : 'o'}"><rect x="640" y="${cy(i) - 44}" width="300" height="108" rx="14" fill="#fff" stroke="#9FB0C3" stroke-width="2.5"/>${ig('cell', 654, cy(i) - 20, 60, C[k].pole === '+' ? '#D99A00' : B)}${txt(728, cy(i) + 2, `${k} 칸 (${C[k].pole})`, 19, { a: 'start', w: 600, c: '#5B6B80' })}${txt(728, cy(i) + 34, C[k].id, 26, { a: 'start', w: 800 })}</g>`).join('')}</g>
<g data-s="2"><rect x="640" y="590" width="776" height="54" rx="12" fill="#ECFDF3" stroke="${G}" stroke-width="1.5"/>${[['비전 1', P.steps[0]], ['뚜껑', P.steps[1]], ['비전 2', P.steps[2]], ['전압', P.voltage], ['분류', P.result]].map(([a, b], i) => `${txt([660, 836, 966, 1086, 1262][i], 624, a, 18, { a: 'start', w: 500, c: '#5B6B80' })}${txt([722, 880, 1028, 1130, 1306][i], 624, b, 18, { a: 'start', w: 800, c: '#14532D' })}`).join('')}</g>
<g data-s="3"><rect x="634" y="${cy(0) - 50}" width="312" height="120" rx="18" stroke="${R}" stroke-width="7"/><path d="M1064 250C980 250 1000 ${cy(0) + 10} 946 ${cy(0) + 10}" stroke="${R}" stroke-width="7"/><rect x="820" y="${cy(0) - 70}" width="116" height="38" rx="19" fill="${R}"/>${txt(878, cy(0) - 44, '문제 셀', 20, { c: '#fff' })}</g>
<g data-s="4">${wire(`M634 ${cy(0) + 10}H572`, '#fff', 0, R, 7, 3)}<rect x="330" y="${cy(0) - 54}" width="240" height="128" rx="14" fill="#FEF2F2" stroke="${R}" stroke-width="3"/>${ig('measure', 346, cy(0) - 20, 56, R)}${txt(416, cy(0) - 18, '셀 검사', 19, { a: 'start', w: 600, c: '#5B6B80' })}${txt(416, cy(0) + 14, `${C[BAD].ocv.toLocaleString()} mV`, 25, { a: 'start', w: 800 })}${txt(416, cy(0) + 46, `${C[BAD].ir} mΩ`, 25, { a: 'start', w: 800 })}</g>
<g data-s="5">${wire(`M330 ${cy(0) + 10}H150V${cy(1) + 34}`, '#fff', 1, R, 7, 3)}<rect x="36" y="${cy(1) + 34}" width="250" height="128" rx="14" fill="#FEF2F2" stroke="${R}" stroke-width="3"/>${ig('lot', 50, cy(1) + 68, 56, R)}${txt(120, cy(1) + 84, '같은 박스', 19, { a: 'start', w: 600, c: '#5B6B80' })}${txt(120, cy(1) + 120, TR.replace('R0016-', ''), 30, { a: 'start', w: 800 })}</g>
<g data-s="6">${TWO ? wire(`M286 ${cy(2) - 2}C460 ${cy(2) - 2} 460 ${cy(ti) + 10} 632 ${cy(ti) + 10}`, '#fff', 2, '#F59E0B', 7, 3) + `<path d="M946 ${cy(ti) + 10}C1000 ${cy(ti) + 10} 990 ${250 + ti * 44} 1064 ${250 + ti * 44}" stroke="#F59E0B" stroke-width="7"/><rect x="634" y="${cy(ti) - 50}" width="312" height="120" rx="18" stroke="#F59E0B" stroke-width="7"/>` : ''}
${OUT.map((id, i) => `<path d="M161 382V${472 + i * 52}H190" stroke="#F59E0B" stroke-width="5"/><rect x="190" y="${450 + i * 52}" width="380" height="44" rx="10" fill="#FFFBEB" stroke="#F59E0B" stroke-width="2.5"/>${txt(208, 480 + i * 52, id, 21, { a: 'start', w: 800 })}${txt(552, 480 + i * 52, '들어간 팩 조회', 18, { a: 'end', c: '#8A5A00' })}`).join('')}
<rect x="36" y="562" width="534" height="80" rx="14" fill="#0B1F3A"/>${txt(60, 613, '확인할 셀', 27, { a: 'start', c: '#C7D6E6' })}${txt(546, 621, `${SAMETR.length + OUT.length}개`, 54, { a: 'end', w: 900, c: '#86EFAC' })}</g></svg>
<style>.slide[data-n="3"]>#trc .o,.slide[data-n="4"]>#trc .o,.slide[data-n="5"]>#trc .o,.slide[data-n="6"]>#trc .o,.slide[data-n="3"]>#trc .s,.slide[data-n="4"]>#trc .s,.slide[data-n="5"]>#trc .s{opacity:.35}.cl{transition:opacity .4s}</style>
<div class="src">셀 ID · 비전 1: 12/20 실물 · 전압 · 저항: 디지털 트윈${P.sample ? ' · 팩 번호 · 뚜껑 · 비전 2 · 팩 전압 · 분류는 예시' : ''}</div>`, { steps: 6, todo: P.sample });

// ───────── 05 결과 · 과제
const im = (i, n, sub, ps, notes, o = {}) => add('개선 ' + i, 25, notes, `${head(5, n, sub)}${ps.map(([e, c, g, t], k) => `<div class="card im"${k ? ` data-s="${k}"` : ''} style="--c:${c};left:${72 + k * 502}px"><em>${e}</em>${g}<p>${t}</p></div>${k ? `<div class="arw" data-s="${k}" style="left:${72 + k * 502 - 50}px">→</div>` : ''}`).join('')}`, o);
const qr = (x, y, s, c = '#0F172A') => `<g transform="translate(${x} ${y}) scale(${s / 7})"><rect x="-.5" y="-.5" width="8" height="8" fill="#fff"/>${[[0, 0], [4.6, 0], [0, 4.6]].map(([a, b]) => `<rect x="${a + .25}" y="${b + .25}" width="1.9" height="1.9" stroke="${c}" stroke-width=".5"/><rect x="${a + .9}" y="${b + .9}" width=".6" height=".6" fill="${c}"/>`).join('')}${[[3, 0], [3, 1.6], [3.8, 3], [5, 3.4], [6.2, 3], [3, 4.6], [4.4, 5], [5.8, 5], [5, 6.2], [3.2, 6.2], [.4, 3.2], [1.8, 3.4]].map(([a, b]) => `<rect x="${a}" y="${b}" width=".75" height=".75" fill="${c}"/>`).join('')}</g>`;
const CELL = (x, y, w, h, s = '') => `<rect x="${x + w * .36}" y="${y - 16}" width="${w * .28}" height="18" rx="4" fill="#B8C5D1"/><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="14" fill="${Y}"/><rect x="${x}" y="${y}" width="${w}" height="34" rx="14" fill="#E8EEF4"/>${s}`;
im(1, 'QR 판독', '라벨 한 장 → 앞뒤 두 장', [
  ['문제', '#DC2626', `<svg viewBox="0 0 450 380" fill="none">${CELL(60, 70, 110, 250, qr(88, 160, 54))}${CELL(280, 70, 110, 250)}<circle cx="115" cy="350" r="22" fill="${G}"/><path d="M104 350l8 8 15-17" stroke="#fff" stroke-width="5"/><circle cx="335" cy="350" r="22" fill="${R}"/><path d="M326 341l18 18M344 341l-18 18" stroke="#fff" stroke-width="5"/></svg>`, '같은 셀인데 어떤 때는<br>QR이 안 읽힘'],
  ['원인', '#B45309', `<svg viewBox="0 0 450 380" fill="none"><g class="spn" style="transform-origin:225px 150px"><circle cx="225" cy="150" r="92" fill="${Y}" stroke="#B88300" stroke-width="3"/><circle cx="225" cy="150" r="34" fill="#E8EEF4"/><path d="M196 239A92 92 0 0 0 254 239" stroke="#0F172A" stroke-width="16"/></g><path d="M225 296 158 246M225 296l67-50" stroke="#38BDF8" stroke-width="4" stroke-dasharray="9 8"/>${ig('cam', 191, 296, 68, N)}</svg>`, '집을 때마다 셀이 돌아가<br>QR이 카메라 반대쪽으로'],
  ['해결', '#15803D', `<svg viewBox="0 0 450 380" fill="none"><g class="spn" style="transform-origin:225px 150px"><circle cx="225" cy="150" r="92" fill="${Y}" stroke="#B88300" stroke-width="3"/><circle cx="225" cy="150" r="34" fill="#E8EEF4"/><path d="M178 229A92 92 0 0 0 272 229M178 71A92 92 0 0 1 272 71" stroke="${G}" stroke-width="18"/></g><path d="M225 296 158 246M225 296l67-50" stroke="#38BDF8" stroke-width="4" stroke-dasharray="9 8"/>${ig('cam', 191, 296, 68, N)}${qr(372, 40, 52)}${qr(372, 112, 52)}</svg>`, '앞뒤로 두 장, 크기 1.5 cm<br>안 읽히면 셀을 돌려 다시'],
], `만들면서 고친 것 세 가지입니다. 첫째, QR입니다.
같은 셀인데 읽혔다 안 읽혔다 했습니다. (클릭) 셀이 둥글어서, 집을 때마다 돌아간 각도가 달랐습니다.
(클릭) 라벨을 1.5센티로 키우고 앞뒤로 두 장 붙였습니다. 그래도 안 읽히면 로봇이 셀을 돌려서 다시 읽습니다.
(실제 카메라 사진이 있으면 그림 대신 넣습니다.)`);
const pic = (f, flt, tag = '') => `<div class="pic" style="padding:0 35px"><div class="v1" style="height:380px;width:380px"><img alt="" src="${img(f)}" style="${flt}"></div>${tag ? `<span class="pill" style="position:absolute;left:50px;bottom:14px;font-size:17px;background:#F4C542">${tag}</span>` : ''}</div>`;
im(2, '카메라 색', '켜자마자 찍은 사진으로 판정 → 색이 잡힌 뒤 판정', [
  ['문제', '#DC2626', pic('v1_live', 'filter:sepia(1) saturate(5) hue-rotate(165deg) brightness(.8)', '재현 이미지'), '사진이 파랗게 찍혀<br>AI가 잘못 판정'],
  ['원인', '#B45309', `<svg viewBox="0 0 450 380" fill="none"><defs><linearGradient id="wb"><stop stop-color="#2E6BD6"/><stop offset=".55" stop-color="#9DB9E0"/><stop offset=".8" stop-color="#F3EBDD"/><stop offset="1" stop-color="#F7EFE2"/></linearGradient></defs><rect x="40" y="150" width="370" height="64" rx="12" fill="url(#wb)"/><path d="M96 118V150M96 118l-12-16M96 118l12-16" stroke="${R}" stroke-width="5"/>${txt(96, 88, '전에 찍던 때', 21, { c: R })}${txt(40, 250, '켬', 22, { a: 'start' })}${txt(410, 250, '6 ~ 7초', 22, { a: 'end' })}<rect class="swp" x="40" y="142" width="6" height="80" rx="3" fill="#0B1F3A"/>${ig('cam', 190, 280, 72, N)}</svg>`, '카메라를 켠 직후에는<br>색이 덜 잡힘'],
  ['해결', '#15803D', pic('v1_live', ''), '색이 잡힐 때까지<br>기다린 뒤 촬영'],
], `둘째, 카메라 색입니다.
가끔 사진이 파랗게 찍혀서 AI가 잘못 판정했습니다. (클릭) 카메라를 켠 직후에는 색이 아직 덜 잡혀 있었습니다.
(클릭) 6초에서 7초, 색이 잡힐 때까지 기다렸다가 찍게 했습니다.
(왼쪽은 그때 사진이 없어서 정상 사진에 색을 입힌 재현 이미지입니다. 실제 파란 사진이 있으면 바꿉니다.)`);
const tl = (bx, c, after) => `<svg viewBox="0 0 450 380" fill="none"><path d="M36 190H414" stroke="#9FB0C3" stroke-width="6"/>${[[60, '움직임', N], [215, '에러', R], [330, '에러 해제', '#0284C7']].map(([x, t, k], i) => `<circle cx="${x + 20}" cy="190" r="13" fill="${k}"/>${txt(x + 20, 236, t, 20, { c: k })}`).join('')}${ig('hand', bx - 24, 92, 60, '#B45309')}${txt(bx + 4, 78, '재개 누름', 19, { c: '#B45309' })}${after}</svg>`;
im(3, '늦은 재개', 'R1 · R3 · 시뮬레이션으로 확인', [
  ['문제', '#DC2626', tl(140, R, `${wire('M140 172C180 110 340 60 382 120', R, 0)}<g class="blk">${ig('robot', 352, 112, 70, R)}</g>`), '에러를 푸는 순간<br>로봇이 혼자 움직일 수 있음'],
  ['원인', '#B45309', tl(140, R, `<rect x="94" y="262" width="262" height="70" rx="12" fill="#FFFBEB" stroke="#D97706" stroke-width="3"/>${txt(225, 305, '"재개"가 남아 있음', 24, { c: '#B45309' })}<path d="M140 244V260M350 244V260" stroke="#D97706" stroke-width="3" stroke-dasharray="7 6"/>`), '움직이는 동안 눌린 버튼이<br>나중에 처리됨'],
  ['해결', '#15803D', tl(140, G, `<path d="M104 88l72 72M176 88l-72 72" stroke="${R}" stroke-width="7"/>${ig('hand', 366, 92, 60, '#15803D')}${txt(388, 78, '다시', 19, { c: '#15803D' })}${wire('M396 246V290', G, 0)}${ig('robot', 364, 296, 64, '#15803D')}`), '움직일 때 누른 버튼은 버림<br>멈춘 뒤 다시 눌러야 재개'],
], `셋째, 안전입니다.
에러를 푸는 순간 로봇이 혼자 다시 움직일 수 있었습니다. (클릭) 움직이는 동안 누른 재개 버튼이 남아 있다가 나중에 처리됐기 때문입니다.
(클릭) 움직일 때 누른 버튼은 버리고, 멈춘 뒤에 다시 눌러야 재개하게 바꿨습니다. R1과 R3에 넣었고, 시뮬레이션으로 확인했습니다.
(12/21에 실물로 확인하면 그렇게 바꿉니다. R2는 충돌 뒤 스스로 복구해 움직이니 "모든 로봇"이라고 말하지 않습니다.)`);

const RS = [['pack', '끝까지 간 팩', '몇 개', '연속 운전'], ['cam', '잡은 불량', '몇 개 중 몇 개', '일부러 넣은 불량'], ['hub', '셀 ID 기록', '몇 %', '팩에 든 셀 전부']];
add('결과', 35, `결과입니다. 처음에 잡은 두 가지, 생산성과 추적성으로 보겠습니다.
(12/21 운전 값으로 채웁니다. 시험한 팩 수를 꼭 같이 말합니다.)
(클릭) 그리고 쌓은 데이터로 어디가 느린지 봤습니다. R1 셀 투입이 하우징 하나에 316.8초였고, 속도를 올린 뒤에는 __초입니다.
("R1이 가장 느렸다"는 12/21에 나머지 공정도 잰 뒤에 말합니다. 316.8초는 12/20 R1 화면 값이고 속도 30%였습니다. 기다린 시간이 들었는지 확인하고, 12/21에 속도를 올린 뒤 다시 잽니다. 그 숫자가 "무엇을 개선했나"의 답이 됩니다.)`,
`${head(5, '결과', '추적성 · 생산성')}
${RS.map(([i, t, v, s], k) => `<div class="card" style="left:${72 + k * 494}px;top:180px;width:468px;height:290px;padding:30px 34px;border-top:8px solid ${G}"><div style="display:flex;align-items:center;gap:16px;color:${N}">${ic(i, 52)}<b style="font-size:30px">${t}</b></div><div style="font-size:56px;margin-top:34px">${todo(v)}</div><div class="mut" style="font-size:22px;margin-top:24px">${s}</div></div>`).join('')}
<div class="card" data-s="1" style="left:72px;top:496px;width:1456px;height:348px;padding:26px 36px"><b style="font-size:28px">공정별 시간</b>
<div class="abs" style="left:36px;top:86px;width:760px">${[['R1 셀 투입', 100, '316.8초', R], ['R2 뚜껑', 0, todo('재기'), ''], ['전압', 0, todo('재기'), ''], ['R3 분류', 0, todo('재기'), '']].map(([a, w, v, c]) => `<div style="display:grid;grid-template-columns:140px 440px 150px;align-items:center;gap:16px;height:58px;font-size:23px"><b>${a}</b><i style="display:block;height:30px;border-radius:7px;${w ? `background:${c};width:${w}%` : 'border:2px dashed #B9C6D4'}"></i><b class="num">${v}</b></div>`).join('')}</div>
<div class="abs" style="left:850px;top:74px;width:570px;height:236px;background:#ECFDF3;border-radius:14px;display:flex;align-items:center;justify-content:center;gap:30px;text-align:center"><div><span class="mut" style="font-size:22px">속도 30%</span><div style="font-size:54px;font-weight:900" class="num">316.8<small style="font-size:26px">초</small></div></div>${svg(0, 0, 90, 60, wire('M4 30H76', G, 0, '#9FD8BC', 6)).replace('style="left:0px;top:0px;', 'style="')}<div><span class="mut" style="font-size:22px">올린 뒤</span><div style="font-size:44px;margin-top:6px">${todo('다시 재기')}</div></div></div></div>
<div class="src" data-s="1">R1: 12/20 R1 화면</div>`, { todo: 1 });

add('남은 과제', 25, `(시간이 남을 때만. 부족하면 바로 다음 장으로 넘어갑니다.)
저희는 지능화의 첫 칸, 보고 판단하는 데까지 왔습니다.
남은 과제는 세 가지입니다. 주문에서 작업 지시까지 잇는 것, 쌓인 측정값으로 조립하기 전에 나쁜 조합을 거르는 것, 그리고 로봇이 실패한 기록으로 스스로 다시 해 보는 것입니다.`,
`${head(5, '남은 과제', '판단하는 라인 → 배우는 라인')}
${[['screen', '주문 → 생산', 'MES로 작업 지시까지'], ['measure', '조립 전 예측', '셀 값으로 팩 전압 미리'], ['robot', '스스로 재시도', '실패 기록으로 학습']].map(([i, a, b], k) => `<div class="card" style="left:${72 + k * 502}px;top:220px;width:452px;height:540px;text-align:center;padding-top:84px;border-top:8px solid ${['#0284C7', '#0F766E', '#7C3AED'][k]}"><span style="color:${['#0284C7', '#0F766E', '#7C3AED'][k]}">${ic(i, 150, 'margin:0 auto')}</span><b style="display:block;font-size:42px;margin-top:40px">${a}</b><div class="mut" style="font-size:27px;margin-top:12px">${b}</div></div>`).join('')}`);

add('감사합니다', 10, `지금까지 팀 CellPacktory였습니다.
들어주셔서 감사합니다.`,
`${ft('end', 0, 0, 1600, 900, '', '') || scene(0, 0, 1600, 900, { mode: 'run', off: 300 })}<div style="inset:0;background:linear-gradient(90deg,rgba(11,31,58,.96) 30%,rgba(11,31,58,.45))"></div>
<div style="left:90px;top:250px;font-size:120px;font-weight:900;letter-spacing:-5px">감사합니다</div><div style="left:96px;top:426px;font-size:40px;color:#C7D6E6">Q &amp; A</div><img src="${LOGO}" alt="CellPacktory" style="left:90px;top:740px;width:360px">`, { dark: 1, todo: 1 });

// ───────── 부록 (질문용)
add('부록 · PLC 신호', 0, `"PLC끼리는 어떻게 통하나요?" 질문용. 다섯 대가 모두 R3 PLC(.110)를 거칩니다. 그래서 .110을 맨 먼저 켭니다.`,
`${head('부록', 'PLC 신호', '다섯 대 모두 R3 PLC(.110)를 거쳐 전달')}
<table style="top:190px"><tr><th style="width:340px">구간</th><th>보냄</th><th>받을 수 있음</th><th>NG 표시</th></tr>
${[['R1 → 비전 1', 'B203 → B240 → B140', '–', '–'], ['비전 1 → R2', 'B202 → B230 → B130', 'B209 → B241 → B141', 'B212 → B232 → B132'], ['R2 → 전압', 'B201 → B220 → B120', 'B208 → B231 → B131', 'B211 → B222 → B122'], ['전압 → R3', 'B200 → B300', 'B223 → B123', 'B20D → B30D']].map(r => `<tr>${r.map((c, i) => `<td${i ? ' class="num"' : ' class="k"'}>${c}</td>`).join('')}</tr>`).join('')}</table><div class="src">래더 12/18 ~ 12/19</div>`, { app: 'A1' });
add('부록 · AI 학습', 0, `"AI를 어떻게 학습했나요?" 질문용. 비전 2는 AI를 쓰지 않고 뚜껑 윗선 높이를 재서 판정합니다.`,
`${head('부록', 'AI 학습', '직접 찍은 사진 · 라인 옆 PC에서 실행')}
<table style="top:190px"><tr><th style="width:300px"></th><th style="width:560px">비전 1 · 셀 검사</th><th>R2 · 뚜껑 찾기</th></tr>
${[['모델', 'YOLOv8n', 'YOLO11n-pose + 방향 모델'], ['찾는 것', '+ · − · 빈칸', '뚜껑 위치 · 방향'], ['사진', '학습 163 · 검증 49', '학습 47 · 검증 8'], ['검증 결과', '정밀도 0.995 · 재현율 1.0 · 혼동 0', '각도 오차 중앙값 1.7° · 최대 15.3°'], ['학습한 날', '12/11', '12/18 · 방향 12/20']].map(r => `<tr>${r.map((c, i) => `<td${i ? '' : ' class="k"'}>${c}</td>`).join('')}</tr>`).join('')}</table><div class="src">실물 운전 성공률은 따로 잰다</div>`, { app: 'A2' });
add('부록 · NEXT', 0, `"앞으로 구체적으로 무엇을?" 질문용. 인원과 기간은 지금 팀 속도로 어림한 값입니다.`,
`${head('부록', 'NEXT', '약 3개월')}
<table style="top:190px"><tr><th style="width:220px">단계</th><th>지금 문제</th><th>추가 개발</th><th>풀리는 기준</th><th>인원 · 기간</th></tr>
${[['팩 여권', '이력을 사람이 화면에서 찾음', '팩 QR을 찍으면 이력이 열림', '휴대폰으로 조회', '1명 · 2주'], ['주문 생산', '주문과 라인이 따로', '주문 → 작업 지시 → 4셀 · 6셀', '주문마다 실적', '2명 · 3주'], ['미리 거르기', '전압은 다 조립한 뒤에 앎', '셀 검사값으로 팩 전압 예측', '조립 전에 NG 조합 표시', '2명 · 4~6주'], ['스스로 재시도', '위치가 어긋나면 사람이 고침', '사진 · 실패 · 조작 기록으로 학습', '사람 없이 다시 집기', '2명 · 이후']].map(r => `<tr>${r.map((c, i) => `<td${i ? '' : ' class="k"'}>${c}</td>`).join('')}</tr>`).join('')}</table>`, { app: 'A3' });
add('부록 · 출처', 0, '', `${head('부록', '출처', '배경에 쓴 숫자')}
<table style="top:180px;font-size:21px"><tr><th style="width:620px">내용</th><th>자료</th></tr>
${[['한국 1,066대, 세계 1위 (2025, 제조업 직원 1만 명당)', 'IFR, 2026. 11. 12'], ['중소 제조기업 AI 전환율 1% 수준 → 2030년 10%<br>디지털 전환율 30% → 50%, 5조 원 이상', '중소벤처기업부 발표 · 서울경제 2026. 10. 29<br><span class="mut">m.sedaily.com/article/20107620</span>'], ['휴머노이드 누적 2.3만 대 (2025) → 5,330만 대 (2040)', 'SNE리서치 · ZDNet Korea, 뉴스핌 2026. 02. 04<br><span class="mut">zdnet.co.kr/view/?no=20260204094928</span>'], ['로봇용 배터리: 원통형 · 파우치 · 전고체', '뉴스토마토 · 뉴시스 2026. 01. 29'], ['배터리 여권 2027. 02. 18<br>전기차 · 이동수단(LMT) · 산업용 2 kWh 초과', 'EU 배터리 규정 2023/1542, 제77조']].map(([a, b]) => `<tr><td>${a}</td><td>${b}</td></tr>`).join('')}</table>`, { app: 'A4' });
return slides;
};
