// 장표 내용. 순서 = 발표 순서. build.js가 부른다. 발표 노트는 초안 (발표자 말로 바꾼다)
module.exports = ({ v1, img, map, P, C, EX, TEAM, LOGO, INST, ft, todo, line, packSvg, rows }) => {
const slides = [], add = (title, sec, notes, html, o = {}) => slides.push({ title, sec, notes, html, ...o });
const SEC = { 1: '01 개요', 2: '02 시스템', 3: '03 AI · 엣지', 4: '04 시연 · 이력', 5: '05 결과 · 다음' };
const head = (s, t, sub) => `<div class="kick">${SEC[s] || s}</div><h1>${t}</h1><div class="sub">${sub}</div>`;
const EMPTY = 1, FLIP = 1; // boxes.json에서 빠진 칸 · 뒤집힌 칸의 순서
// 빛이 달리는 선 (CSS만): 바탕선 + 움직이는 빛
const wire = (d, c, k = 0) => `<path d="${d}" stroke="#C9D4DE" stroke-width="5"/><path class="flow d${k}" pathLength="100" d="${d}" stroke="${c}" stroke-width="8"/>`;

// ───────── 표지 · 목차
add('표지', 15, `(완성 팩을 들고) 안녕하세요. 2C CellPacktory 팀입니다.
이 팩은 로봇이 조립하고, AI가 검사했습니다. 그리고 이 안에 어떤 셀이 들었는지 저희는 압니다.
(발표를 시작할 때 다음 하우징을 R1에 올려 둡니다. 12/20 화면에서 R1이 하우징 하나에 316.8초였습니다.)`,
`<div class="kick" style="font-size:22px">[인텔] AI 융합 DX 마스터 클래스 7기 · 로봇 프로젝트</div>
<div style="right:90px;top:44px;background:#fff;border-radius:8px;padding:8px 14px"><img src="${INST}" alt="교육 기관" style="height:42px;display:block"></div>
<img src="${LOGO}" alt="CellPacktory" style="left:86px;top:170px;width:640px">
<div style="left:92px;top:340px;font-size:38px;font-weight:700;line-height:1.5">로봇 · PLC · 비전 AI · 엣지로 만든<br>배터리 팩 스마트팩토리</div>
${ft('cover', 830, 140, 680, 440, '', '완성 팩 근접 사진')}
<dl class="cv"><dt>프로젝트명</dt><dd>배터리 팩 조립 · 검사 라인 (2C)</dd><dt>구성</dt><dd>Indy7 로봇 3대 · PLC 5대 · 비전 2대 · 전압 측정 · 허브 · 공용 DB</dd><dt>팀원</dt><dd>${TEAM.map(m => m.name ? m.name + (m.lead ? ' (팀장)' : '') : todo('이름')).join(' · ')}</dd><dt>발표</dt><dd>2026. 12. 23 · 최종 발표</dd></dl>`, { dark: 1, todo: 1 });

add('목차', 10, `먼저 왜 이 라인을 만들었는지, 다음으로 어떻게 움직이는지, AI가 어디서 판단하는지 말씀드리고, 실물로 보여 드리겠습니다.
(항목을 누르면 그 장으로 갑니다.)`,
`<div class="kick">AGENDA</div><div class="flow3"><div><b>2A 셀 검사</b><span>디지털 트윈</span></div><div class="me"><b>2C 팩 조립 · 검사</b><span>실물 라인 · 오늘 발표</span></div><div><b>2B 팩 보관 · 출하</b><span>디지털 트윈</span></div><div class="db"><b>공용 DB</b><span>셀 · 팩 · 검사 이력</span></div></div>
<ul class="ag">${[['개요', '한국의 지금 · 목적', '한국의 지금'], ['시스템', '공정 · 신호 흐름', '전체 구성'], ['AI · 엣지', '현장에서 판단', '셀 검사 AI'], ['시연 · 이력', '실물 · 역추적', '실물 시연'], ['결과 · 다음', '검증 · NEXT', '개선']].map(([a, b, c], i) => `<li data-go="${c}"><b>0${i + 1}</b>${a}<span>${b}</span></li>`).join('')}</ul>`);

// ───────── 01 개요: 한국 → 자동화와 지능화 → 목적 → 왜 추적 → Team → 일정
add('한국의 지금', 40, `우리나라는 세계에서 로봇을 가장 촘촘하게 쓰는 나라입니다. 직원 1만 명당 1,066대입니다.
(클릭) 그런데 AI를 쓰는 중소·중견 제조기업은 1.5%입니다. 스마트공장을 도입한 곳도 다섯 곳 중 하나입니다.
로봇은 많은데, 스스로 판단하는 공장은 아직 드뭅니다. 자동화는 됐고 지능화는 이제 시작입니다.
(질문 대비: 왼쪽은 제조업 전체의 로봇 밀도, 오른쪽은 공장을 가진 중소·중견기업 조사입니다. 대상이 달라서 직접 비교하는 숫자는 아닙니다.)`,
`${head(1, '한국의 지금', '로봇은 1위, 지능화는 이제 시작')}
<div style="left:90px;top:270px;width:640px"><span class="pill">자동화</span><div class="num" style="font-size:190px;font-weight:800;letter-spacing:-8px;line-height:1.15;margin-top:18px">1,066<small style="font-size:54px;letter-spacing:0;margin-left:14px">대</small></div><div style="font-size:28px">직원 1만 명당 산업용 로봇</div><div style="font-size:23px;margin-top:6px" class="mut">제조업 전체</div><div style="margin-top:22px"><span class="pill g">세계 1위</span></div></div>
<div data-s="1" style="left:820px;top:270px;width:690px"><span class="pill">지능화</span><div style="height:30px"></div>
${[['AI 활용', 1.5], ['스마트공장 도입', 19.8]].map(([a, v]) => `<div class="hb"><span>${a}<b class="num">${v}%</b></span><div class="t"><i style="width:${v}%${v < 5 ? ';background:#22B573' : ''}"></i></div></div>`).join('')}<div style="font-size:23px" class="mut">공장을 가진 중소 · 중견 제조기업</div></div>
<div class="src">IFR, Robot Density (2025년 값) · 중소벤처기업부, 2025년 스마트제조혁신 실태조사 (2024년 기준)</div>`);

add('자동화와 지능화', 35, `둘의 차이를 저희 라인 사진으로 보겠습니다. 빨간 칸의 셀 하나가 뒤집혀 있습니다.
(클릭) 자동화만 된 라인은 정해진 순서대로 뚜껑을 덮고 넘어갑니다. 뚜껑을 덮으면 밖에서는 안 보입니다.
(클릭) 지능화된 라인은 보고, 판단하고, 기록합니다. 이 팩은 NG로 빠지고 이유가 남습니다.`,
`${head(1, '자동화와 지능화', '셀 하나가 뒤집혔을 때')}
<div style="left:90px;top:262px;width:540px">${v1('v1_flip', [FLIP])}</div>
<div data-s="1" style="left:700px;top:262px;width:810px;border-top:5px solid #53677E;padding-top:22px"><b style="font-size:40px">자동화</b><div style="font-size:30px;line-height:1.6;margin-top:10px;color:#C7D3DE">정해진 순서대로 → 뚜껑 → 다음 공정</div><div style="font-size:26px;color:#AFC0D1;margin-top:8px">뒤집힌 줄 모름</div></div>
<div data-s="2" style="left:700px;top:536px;width:810px;border-top:5px solid #22B573;padding-top:22px"><b style="font-size:40px;color:#5BD39D">지능화</b><div style="display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:22px">${[['보고', '비전 AI'], ['판단하고', 'NG · 극성 반대'], ['기록', '이유 · 사진']].map(([a, b]) => `<div style="background:#22344F;border-radius:12px;padding:20px 22px"><b style="font-size:30px">${a}</b><div style="font-size:22px;color:#AFC0D1;margin-top:6px">${b}</div></div>`).join('')}</div></div>
<div class="src">비전 1 카메라 사진 (12/11 학습용 촬영) · 표시는 사람이 확인한 라벨</div>`, { dark: 1 });

add('목적', 35, `그래서 저희 목적은 이 과정에서 배운 것을 한 라인에 모아, 보고 판단하고 기록하는 공장을 실물로 만드는 것이었습니다.
로봇이 조립하고, PLC가 순서를 지키고, 비전 AI가 현장 PC에서 판단하고, 허브와 DB가 기록합니다.
(클릭) 하나씩은 이미 있는 기술입니다. 어려운 건 이걸 한 줄로 잇는 일이었습니다.`,
`${head(1, '목적', '보고 · 판단하고 · 기록하는 실물 라인')}
<div class="four">${[['스마트팩토리', '로봇', 'Indy7 3대<br>셀 투입 · 뚜껑 · 분류'], ['제어', 'PLC', '5대 한 줄<br>이송 · 정지 · 시작 신호'], ['AI · 엣지', '비전 AI', '라인 옆 PC에서 판단<br>셀 극성 · 뚜껑 자세'], ['DX', '데이터', '허브 · 공용 DB<br>팩마다 이력']].map(([a, b, c]) => `<div><em>${a}</em><b>${b}</b><span>${c}</span></div>`).join('')}</div>
<svg data-s="1" viewBox="0 0 1420 150" style="left:90px;top:552px;width:1420px;height:150px" fill="none" stroke-linejoin="round">${[[169, 590], [530, 670], [890, 750], [1251, 830]].map(([a, b], i) => wire(`M${a} 0V${i % 3 ? 44 : 76}L${a + (b > a ? 12 : -12)} ${i % 3 ? 56 : 88}H${b + (b > a ? -12 : 12)}L${b} ${i % 3 ? 68 : 100}V150`, ['#22B573', '#1B2A41', '#F4B92D', '#3E84D6'][i], i)).join('')}</svg>
<div class="join" data-s="1" style="top:702px">팩 한 개가 지나가는 한 라인</div>`);

const pk = `<div class="pk">${[1, 2, 3, 4, 5, 6, 7, 8].map(n => `<div class="${n === 3 ? 'bad' : 'ok'}">${n}</div>`).join('')}</div>`;
add('왜 추적인가', 45, `그 기록으로 무엇을 할지, 저희는 추적을 골랐습니다.
(클릭) 출하한 팩 여덟 개 중 하나에 문제 셀이 들어갔다고 하겠습니다.
(클릭) 기록이 없으면 어느 팩인지 모르니 여덟 개를 다 열어야 합니다.
(클릭) 셀 ID가 남아 있으면 하나만 열면 됩니다. 많이 만드는 공장에서는 이 차이가 리콜 범위입니다.
EU도 같은 방향입니다. 2027년 2월부터 전기차 배터리 등에 배터리 여권, 그러니까 배터리마다 전자 이력을 요구합니다.
(질문 대비: 대상은 전기차, 전동 킥보드 같은 이동수단, 2 kWh 넘는 산업용 배터리입니다. 저희 팩은 대상이 아니고, 같은 방식을 작게 해 본 것입니다.)`,
`${head(1, '왜 추적인가', '문제 셀 하나, 열어야 할 팩은 몇 개')}
<div class="why no" style="left:90px"><h2>기록 없음</h2>${pk}<div class="big" data-s="2">8개 <small>어느 팩인지 모름</small></div></div>
<div class="why yes" style="left:830px"><h2>셀 ID 기록</h2>${pk}<div class="big" data-s="3" style="color:#178A56">1개 <small>그 셀이 든 팩</small></div></div>
<div data-s="3" style="left:90px;top:766px;font-size:25px"><span class="pill n">2027. 02. 18</span>&nbsp; EU 배터리 여권 · 전기차 · 이동수단 · 산업용(2 kWh 초과)</div>
<div class="src">팩 8개는 설명용 예 · EU 2023/1542 제77조</div>`, { steps: 3 });

const zn = [['PLC · 이송', 0, 1420, 0, '#1B2A41'], ['로봇 R1', 210, 160, 42, '#178A56'], ['로봇 R2', 630, 160, 42, '#178A56'], ['로봇 R3', 1260, 160, 42, '#178A56'], ['비전 1', 420, 160, 42, '#3E84D6'], ['비전 2 · 전압', 840, 370, 42, '#3E84D6'], ['HMI · 허브 · DB · 화면', 0, 1420, 84, '#566474']];
add('Team', 20, `저희는 10명입니다. 디지털 트윈을 한 2A와 2B 팀이 모여서 실물 라인을 만들었습니다.
(담당이 비어 있는 사람은 팀에서 확인해서 채웁니다.)`,
`${head(1, 'Team', '라인 위 담당 구역 · 10명')}${line(240)}
<div class="zone">${zn.map(([t, x, w, y, c]) => `<span style="left:${x}px;top:${y}px;width:${w}px;background:${c}">${t}</span>`).join('')}</div>
<div class="mem">${TEAM.map(m => `<div${m.lead ? ' class="lead"' : ''}><b>${m.name || todo('이름')}${m.lead ? '<i>팀장</i>' : ''}</b><span${m.role ? '' : ' class="ph"'}>${m.role || '담당 확인'}</span></div>`).join('')}</div>`, { todo: 1 });

const g0 = Date.UTC(2026, 10, 16), gx = (m, d) => (Date.UTC(2026, m - 1, d) - g0) / 864e5 * 28;
const G = [['공정 설계', [11, 20], [12, 9], '#8A9BAC'], ['3D 하우징', [12, 2], [12, 10], '#8A9BAC'], ['PLC 래더', [12, 3], [12, 20], '#1B2A41'], ['HMI', [12, 2], [12, 20], '#1B2A41'], ['로봇 R1 – R3', [12, 3], [12, 20], '#178A56'], ['비전 AI · 전압 · 셀 QR', [12, 3], [12, 20], '#3E84D6'], ['허브 · DB · 화면', [12, 2], [12, 20], '#566474'], ['통합 운전 · 촬영', [12, 21], [12, 22], '#F4B92D']];
add('일정', 15, `11월 20일에 공정 설계로 시작했고, 실제로 만든 기간은 3주 정도입니다. 여러 갈래를 동시에 진행하고 마지막에 이었습니다.
(통합 운전 날짜는 운전 뒤에 실제 날짜로 고칩니다.)`,
`${head(1, '일정', '11/20 착수 → 12/23 발표')}
<div style="left:90px;top:250px;width:1420px;height:580px">${[[11, 16], [11, 23], [11, 30], [12, 7], [12, 14], [12, 21]].map(([m, d]) => `<div style="position:absolute;left:${300 + gx(m, d)}px;top:0;bottom:0;border-left:1px solid var(--line);padding-left:10px;font-size:20px" class="mut num">${m}/${d}</div>`).join('')}
${G.map(([n, a, b, c], i) => `<b style="position:absolute;left:0;top:${54 + i * 64}px;font-size:25px">${n}</b><i style="position:absolute;left:${300 + gx(...a)}px;top:${52 + i * 64}px;width:${gx(...b) - gx(...a) + 28}px;height:40px;border-radius:7px;background:${c}"></i>`).join('')}
<b style="position:absolute;left:${300 + gx(12, 23) + 6}px;top:504px;font-size:24px;white-space:nowrap;color:var(--red)">◆ 발표</b></div>
<div class="src">막대: 저장소 커밋 기록</div>`, { todo: 1 });

// ───────── 02 시스템
add('전체 구성', 25, `(2A 영상이 자동으로 돕니다.)
2A 디지털 트윈이 셀을 측정하고 등급대로 묶습니다. 저희는 그 셀로 팩을 조립하고, 2B가 팩을 보관하고 출하합니다.
앞뒤는 디지털 트윈이고 가운데 저희가 실물입니다. 그래서 셀의 전압과 저항은 2A 시뮬레이션 값이고, 저희 실물 셀에는 그 셀의 ID를 QR로 붙였습니다.
(2B가 실제로 DB에 쓰는지 2B 팀에 확인한 뒤 세 번째 칸을 정합니다.)`,
`${head(2, '전체 구성', '디지털 트윈 → 실물 라인 → 디지털 트윈')}
${ft('twin2a', 90, 250, 440, 330, '2A 셀 검사', '')}${ft('p_v1', 580, 250, 440, 330, '2C 팩 조립 · 실물', '')}${ft('twin2b', 1070, 250, 440, 330, '2B 팩 출하', '2B 화면 5초')}
${[['셀 ID · 전압 · 저항 · 등급', '시뮬레이션 값', 90], ['셀 4개 + 팩 번호 + 판정', '실물 값', 580], ['팩 보관 · 출하', todo('DB 연결 확인'), 1070]].map(([t, u, x]) => `<div style="left:${x}px;top:594px;width:440px;text-align:center;font-size:24px">${t}<br><span class="mut" style="font-size:20px">${u}</span></div>`).join('')}
<svg viewBox="0 0 1420 620" style="left:90px;top:250px;width:1420px;height:620px;pointer-events:none" fill="none">${wire('M440 165H490', '#22B573')}${wire('M930 165H980', '#22B573', 2)}${wire('M40 410V466', '#3E84D6', 1)}${wire('M530 410V466', '#22B573', 3)}</svg>
<div style="left:90px;top:716px;width:1420px;height:100px;border-radius:14px;background:#E4F6ED;display:flex;align-items:center;justify-content:center;gap:24px;font-size:34px;font-weight:800">공용 DB<span style="font-weight:400;font-size:25px">PostgreSQL · 클라우드 서버</span></div>`, { todo: 1 });

const F = [['p_in', '투입', '하우징 올리기', '투입 사진'], ['p_r1', 'R1', '셀 QR 읽고<br>4칸에 넣기', ''], ['p_v1', '비전 1', '셀 유무 · 극성', ''], ['p_r2', 'R2', '뚜껑 찾아 덮기', '뚜껑 사진'], ['p_v2', '비전 2', '뚜껑 유무 · 들뜸', ''], ['p_volt', '전압', '14.4 ~ 16.8 V', ''], ['p_r3', 'R3', '판정대로 분류', '']];
add('공정', 35, `팩 하나가 일곱 자리를 지나갑니다. 로봇 세 대가 만들고, 검사 세 번이 사이에 있습니다.
(클릭) 검사에서 걸린 팩도 같은 라인을 타고 끝까지 갑니다. NG 표시가 팩과 함께 이동하고, R3가 그걸 보고 NG 박스에 넣습니다.
(질문 대비: 셀만 빠진 팩은 다시 쓸 수 있어서 따로 모으는 RETRY 박스를 준비하고 있습니다.)`,
`${head(2, '공정', '로봇 3번 · 검사 3번 · 판정대로 분류')}
<div class="fl">${F.map(([f, a, b, need]) => `<div>${ft(f, 0, 0, 180, 170, '', need, f === 'p_r1' ? '50% 72%' : '').replace(' style="left:0px;top:0px;width:180px;height:170px"', '')}<b>${a}</b><span>${b}</span></div>`).join('')}</div>
<svg viewBox="0 0 1420 250" style="left:90px;top:562px;width:1420px;height:250px" fill="none"><g data-s="1">${wire('M503 14V138L515 150H1300', '#E23B4E')}${wire('M915 14V138L927 150', '#E23B4E', 1)}${wire('M1121 14V138L1133 150', '#E23B4E', 2)}<g font-size="22" font-weight="700" fill="#C62839"><text x="518" y="76">극성 · 빈칸</text><text x="930" y="76">뚜껑</text><text x="1136" y="76">전압</text></g><rect x="1300" y="120" width="120" height="60" rx="10" fill="#C62839"/><text x="1360" y="160" text-anchor="middle" font-size="28" font-weight="800" fill="#fff">NG</text><text x="518" y="196" font-size="24" fill="#566474">NG 표시가 팩과 함께 이동</text></g><rect x="1300" y="40" width="120" height="60" rx="10" fill="#178A56"/><text x="1360" y="80" text-anchor="middle" font-size="28" font-weight="800" fill="#fff">GOOD</text></svg>`, { todo: 1 });

add('아키텍처', 60, `이 장은 움직입니다. 팩 하나가 지나가는 동안 신호가 어디로 가는지 보겠습니다.
현장입니다. 팩이 멈추면 PLC가 흰 신호로 시작을 주고, 로봇이나 비전이 일을 하고, 초록 신호로 끝났다고 알립니다. 노란 불이 켜지는 두 곳이 AI입니다.
(클릭) 허브가 그 신호를 0.1초마다 읽습니다. 셀 QR처럼 PLC가 모르는 값은 로봇과 비전 프로그램이 직접 알려 줍니다. PLC에는 쓰지 않습니다.
(클릭) 그게 DB에 한 칸씩 쌓이고 화면에 바로 뜹니다. 2A의 셀 검사값도 같은 DB에 있습니다.
(클릭) 이번에는 불량 팩입니다. 비전 1에서 걸리면 빨간 표시가 PLC에서 PLC로 팩을 따라가고, 뚜껑도 덮지 않고 NG 박스로 갑니다.
(한 바퀴가 약 20초입니다. 말이 끝날 때까지 되풀이됩니다.)`,
`${head(2, '아키텍처', '팩 하나가 지나갈 때의 신호')}<div class="lg"><span><i style="background:#fff"></i>시작</span><span><i style="background:#3DDC97"></i>완료 · 기록</span><span><i style="background:#F4C542"></i>AI · 셀 값</span><span data-s="3"><i style="background:#E23B4E"></i>NG</span></div>
${map.svg({ ok: [P.pack, '셀 4개', 'OK 95.1%', '뚜껑', 'OK', P.voltage, 'GOOD'], bad: ['PK13', '셀 4개', 'NG 극성', '–', '–', '–', 'NG'] })}<div class="src" style="bottom:8px">팩 번호 · 전압은 예시</div>`, { dark: 1 });

const sq = (y, l, t, c, s) => `<g data-s="${s}">${wire(l ? `M190 ${y}H656` : `M660 ${y}H194`, c)}<path d="${l ? `M644 ${y - 12}l18 12-18 12` : `M206 ${y - 12}l-18 12 18 12`}" stroke="${c}" stroke-width="5"/><text x="425" y="${y - 18}" text-anchor="middle" font-size="27" font-weight="700" fill="#1B2A41">${t}</text></g>`;
add('신호 흐름', 35, `방금 본 신호 하나를 크게 보겠습니다. 로봇마다, 비전마다 프로그램을 만든 사람이 다릅니다. 그래서 약속을 하나로 맞췄습니다.
로봇이 준비됐다고 알리면, (클릭) 팩이 멈췄을 때 PLC가 시작을 줍니다. (클릭) 로봇은 작업 중이라고 알리고, (클릭) 끝나면 완료를 보냅니다. 그때만 스토퍼가 내려갑니다.
로봇이 작업하다 실패하거나 대답이 끊기면 스토퍼는 팩을 잡고 있고 알람이 뜹니다.
(12/21에 대답 없음 · 에러를 실물로 한 번씩 확인한 뒤 말합니다. 시작할 때부터 R3 준비 신호가 없으면 지금 래더는 5초 뒤 팩을 그냥 보냅니다. 그래서 "절대 안 지나간다"고는 말하지 않습니다. R2는 오류 정책을 "정지"로 바꿔야 이 말이 맞습니다.)`,
`${head(2, '신호 흐름', 'PLC와 로봇, 하나의 약속')}
<svg class="seq" viewBox="0 0 860 580" fill="none" stroke-linecap="round"><rect x="90" y="0" width="200" height="64" rx="10" fill="#1B2A41"/><text x="190" y="42" text-anchor="middle" font-size="30" font-weight="800" fill="#fff">PLC</text><rect x="560" y="0" width="200" height="64" rx="10" fill="#178A56"/><text x="660" y="42" text-anchor="middle" font-size="30" font-weight="800" fill="#fff">로봇</text><path d="M190 64V560M660 64V560" stroke="#C9D4DE" stroke-width="4"/>
${sq(145, 0, '준비됨', '#8A9BAC', 0)}${sq(245, 1, '시작 · 팩이 멈췄을 때', '#1B2A41', 1)}${sq(345, 0, '작업 중', '#22B573', 2)}${sq(445, 0, '완료', '#22B573', 3)}<g data-s="3"><rect x="60" y="490" width="260" height="60" rx="10" fill="#E4F6ED"/><text x="190" y="529" text-anchor="middle" font-size="26" font-weight="700" fill="#178A56">스토퍼 내림</text></g></svg>
<div class="side"><div><b>라인은 PLC가</b><p>출발과 정지는 한곳에서만</p></div><div><b>작업 중 대답이 끊기면</b><p>팩을 잡은 채 알람</p></div><div><b>같은 약속</b><p>로봇 3대가 같은 순서<br>만든 사람이 달라도 연결</p></div></div>`, { todo: 1 });

// ───────── 03 AI · 엣지
add('셀 검사 AI', 40, `첫 번째 AI는 비전 1입니다. 위에서 찍어 칸마다 플러스, 마이너스, 빈칸을 찾고, 네 칸의 배치로 판정합니다.
왼쪽은 12월 20일 실제 판정 화면입니다. (클릭) 셀이 빠진 팩, (클릭) 셀이 뒤집힌 팩은 이렇게 생겼습니다.
사진은 저희가 라인에서 직접 찍어 라벨을 붙였습니다. 163장으로 학습하고, 따로 둔 49장에서 플러스와 마이너스를 헷갈린 적은 없었습니다.
(질문 대비: YOLOv8n, 정밀도 0.995, 재현율 1.0. 같은 날 같은 자리에서 찍은 사진이라 조명이 바뀌면 다시 확인해야 합니다.)`,
`${head(3, '셀 검사 AI', '비전 1 · 칸마다 + / − / 빈칸')}
<div class="three" style="top:232px">${[['v1_live', [], '정상 · 12/20 판정 화면', 'g', 'OK', 0], ['v1_empty', [EMPTY], '셀 빠짐', 'r', 'NG', 1], ['v1_flip', [FLIP], '극성 반대', 'r', 'NG', 2]].map(([f, b, t, c, r, s]) => `<div data-s="${s}">${v1(f, b)}<h3><span class="pill ${c}">${r}</span>${t}</h3></div>`).join('')}</div>
<div style="left:90px;top:776px;display:flex;gap:16px">${['직접 찍은 사진 163장으로 학습', '검증 49장 · + / − 혼동 0', 'YOLOv8n'].map(t => `<span class="pill">${t}</span>`).join('')}</div>
<div class="src">12/11 학습 결과 · 가운데, 오른쪽은 학습용 사진과 사람이 확인한 라벨</div>`);

add('뚜껑 찾기 AI', 30, `두 번째 AI는 로봇의 눈입니다. 뚜껑은 놓을 때마다 위치와 각도가 달라집니다.
카메라로 뚜껑의 위치와 방향을 찾아서, 로봇이 거기에 맞춰 집고 덮습니다.
정해진 좌표로만 가는 로봇에서, 보고 움직이는 로봇이 된 부분입니다.
(검증 사진은 8장뿐입니다. 12/21에 실물로 몇 번 중 몇 번 성공했는지 세어 그 숫자로 말합니다.)`,
`${head(3, '뚜껑 찾기 AI', 'R2 · 위치와 각도를 보고 집기')}${ft('p_r2', 90, 250, 900, 560, '', 'R2가 돌아간 뚜껑을 찾아 집는 장면 · 10초')}
<div class="side" style="left:1050px;top:250px;width:460px"><div><b>찾기</b><p>뚜껑 위치 · YOLO11n-pose</p></div><div><b>맞추기</b><p>방향 계산 후 로봇 각도 보정</p></div><div><b>실물 성공</b><p>${todo('몇 번 중 몇 번')}</p></div></div>
<div class="src">학습 47장 · 12/18 ~ 12/20</div>`, { todo: 1 });

add('엣지', 35, `이 판단은 모두 라인 옆 PC에서 합니다. 사진을 클라우드로 보내고 답을 기다리지 않습니다. 이게 엣지입니다.
12월 20일 실제 화면입니다. 한 번 판단하는 데 0.2초에서 0.6초 걸렸습니다.
그래서 위쪽이 끊겨도 라인은 멈추지 않게 설계했습니다.
인터넷이 끊기면 허브가 기록을 갖고 있다가 다시 보냅니다. (클릭) 허브가 꺼져도 라인은 돌고, 빈 기록만 남습니다. (클릭) 거꾸로 판단하는 PC가 꺼지면, 그때는 라인이 팩을 잡고 멈춥니다.
(12/21에 확인: 허브를 끄고 팩 하나, 비전 1 PC를 끄고 팩 하나. 비전 1 쪽은 .140에 12/20 래더를 쓴 뒤에만 맞는 말입니다. 확인 못 하면 마지막 줄은 지웁니다.)`,
`${head(3, '엣지', '판단은 라인 옆 PC에서 0.2 ~ 0.6초, 클라우드는 기록만')}
<div class="ft" style="left:90px;top:244px;width:1420px;height:299px;background:#EDF1F5"><img alt="비전 1 판정 기록과 화면" src="${img('v1_screen')}"><span class="cap" style="left:auto;right:0;border-radius:10px 0 0 0">비전 1 실제 화면 · 12/20</span></div>
<table style="top:576px"><tr><th style="width:470px">끊기면</th><th style="width:380px">라인</th><th>기록</th></tr>${[['인터넷', '계속', '허브가 보관했다가 다시 보냄'], ['허브', '계속', 'PLC 기록은 빠짐 · 로봇과 비전 보고는 나중에 보냄'], ['현장 판단 PC', '팩을 잡고 알람 ' + todo('실물 확인'), '–']].map(([a, b, c], i) => `<tr data-s="${i}"><td class="k" style="padding:14px 0">${a}</td><td style="padding:14px 0"><b>${b}</b></td><td style="padding:14px 0" class="mut">${c}</td></tr>`).join('')}</table>
<div class="src">판단 시간: 12/20 화면에 보이는 판정 7건 (234 ~ 562 ms)</div>`, { todo: 1 });

// ───────── 04 시연 · 이력
const D5 = [['정상 팩', '비전 1 · 뚜껑'], ['정상 팩', '전압 · GOOD 박스'], ['불량 팩', '셀 하나 뒤집기'], ['불량 팩', '비전 1 · NG 박스'], ['이력', '방금 그 팩 조회']];
add('실물 시연', 150, `(R1은 발표를 시작할 때부터 셀을 넣고 있습니다. 12/20 화면에서 하우징 하나에 316.8초였습니다. 12/21에 다시 잽니다.)
정상 팩: 셀이 다 들어간 하우징이 비전 1로 갑니다. 화면에 셀 ID 네 개가 채워진 것을 짚습니다. 뚜껑, 비전 2, 전압, GOOD 박스까지.
불량 팩: 셀 하나를 뒤집은 팩을 미리 준비해 둡니다. 비전 1에서 걸리고 NG 박스로 갑니다.
(간격: 앞 팩이 R2 센서에 닿은 뒤에 다음 하우징을 올립니다. 불량 팩은 정상 팩이 박스에 들어간 뒤에 보냅니다. 붙여 보내면 앞 팩의 판정이 붙을 수 있습니다.)
마지막으로 방금 만든 팩의 이력을 엽니다.
(둘이 2분 30초를 넘으면 불량 팩은 영상으로 보여 줍니다.)
라인이 멈추면 30초 기다리고, 안 풀리면 백업 영상(backup.mp4)으로 넘어갑니다.
담당: 투입 __ / HMI __ / 화면 __ / 설명 __`,
`${ft('backup', 0, 0, 1600, 900, '', '')}<div class="kick">${SEC[4]}</div>
<div style="left:86px;top:250px;font-size:150px;font-weight:800;letter-spacing:-5px">실물 시연</div><div class="sub" style="top:470px;font-size:34px">정상 팩 하나, 불량 팩 하나</div>
<div style="left:90px;top:660px;width:1420px;display:grid;grid-template-columns:repeat(5,1fr);gap:24px">${D5.map(([t, a]) => `<div style="border-top:4px solid ${t === '불량 팩' ? '#E23B4E' : '#22B573'};padding-top:14px"><span style="color:#AFC0D1;font-size:22px">${t}</span><div style="font-size:27px;font-weight:700;margin-top:4px">${a}</div></div>`).join('')}</div>`, { dark: 1, todo: 1 });

add('팩 이력', 40, `방금 보신 팩이 데이터로는 이렇게 남았습니다.
(클릭하며) 팩 번호가 생기고, 셀 네 개의 ID가 묶이고, 검사마다 판정과 값이 붙고, 어느 박스 몇 번 칸인지까지 남습니다.
(지금 셀 ID와 비전 1 값은 12/20 실물입니다. 끝까지 간 팩의 값으로 pack.json을 바꿉니다.)`,
`<div class="kick">${SEC[4]}</div><h1 style="top:80px;font-size:56px">팩 이력</h1><div class="sub" style="left:316px;top:106px">방금 그 팩, 자리마다 한 줄씩</div>
${line(180)}${packSvg()}
<div class="led"><div class="row hd" style="font-size:18px"><span>자리</span><span>이벤트</span><span>남는 값${EX}</span></div>
${rows.map(([n, a, b, c]) => `<div class="row off" data-n="${n}"><b>${a}</b><code>${b}</code><span>${c}</span></div>`).join('')}</div>`, { steps: 7, todo: P.sample });

const bad = 'A', rest = Object.keys(C).filter(k => k !== bad);
add('역추적', 35, `처음 질문으로 돌아갑니다. 문제 셀 하나가 나왔을 때, 어느 팩을 열어야 할까요?
셀 번호로 찾으면 팩 하나가 나옵니다. 여덟 개가 아니라 하나입니다.
(클릭) 반대로도 갑니다. 팩에서 나머지 셀 세 개와, 셀마다 2A에서 잰 값까지 나옵니다.
(질문 대비: 2A 값은 시뮬레이션입니다. 셀 → 팩 조회는 DB 스키마 15에 있습니다. 운영 DB에 적용한 뒤 실제 화면으로 바꿉니다.)`,
`${head(4, '역추적', '문제 셀 → 팩 하나')}
<div class="tr" style="top:260px"><svg viewBox="0 0 1420 560" fill="none">${wire('M400 280H560', '#E23B4E')}<g data-s="1">${rest.map((k, i) => wire(`M900 280H${i === 1 ? 1000 : `938L950 ${i ? 292 : 268}V${75 + i * 205 + (i ? -12 : 12)}L962 ${75 + i * 205}H1000`}`, '#22B573', i)).join('')}</g></svg>
<div class="node sel" style="left:0;top:200px;width:400px;height:160px"><span>문제 셀</span><b class="num" style="font-size:38px;margin-top:6px">${C[bad].id}</b></div>
<div class="node" style="left:560px;top:170px;width:340px;height:220px;background:#1B2A41;color:#fff;border:0"><span style="color:#AFC0D1">열어야 할 팩</span><b style="font-size:72px;line-height:1.2">${P.pack}</b><span style="color:#AFC0D1">${bad} 칸 · ${P.bin}</span></div>
${rest.map((k, i) => `<div class="node" data-s="1" style="left:1000px;top:${i * 205}px;width:420px;height:150px"><span>같은 팩의 셀 ${k} (${C[k].pole})</span><b class="num">${C[k].id}</b><span class="num">${C[k].ocv.toLocaleString()} mV · ${C[k].ir} mΩ</span></div>`).join('')}</div>
<div class="src">셀 ID: 12/20 실물 하우징 · 검사값: 2A 디지털 트윈 run 16 (시뮬레이션 값)${P.sample ? ' · 팩 번호, 칸은 예시' : ''}</div>`, { todo: P.sample });

// ───────── 05 결과 · 다음
const IM = [['같은 셀 라벨이<br>어떤 때는 안 읽힘', '셀이 둥글고, 집을 때마다<br>돌아간 각도가 다름', '라벨 1.5 cm<br>앞뒤 두 장'], ['파란 사진이 찍혀<br>AI가 잘못 판정', '카메라를 켠 직후<br>색이 덜 잡힘', '색이 잡힐 때까지<br>6 ~ 7초 기다린 뒤 촬영'], ['에러 뒤에 로봇이<br>혼자 다시 움직일 수 있음', '에러 전에 눌러 둔 재개가<br>나중에 처리됨', '움직이는 중에 누른 버튼은<br>버리고 다시 누르게']];
add('개선', 35, `만들면서 고친 것 세 가지입니다.
QR: 같은 라벨도 읽혔다 안 읽혔다 했습니다. 라벨을 키우고 앞뒤로 두 장 붙였습니다.
AI: 카메라를 켜자마자 찍으면 사진이 파래서 잘못 판정했습니다. 색이 잡힌 뒤에 찍게 했습니다.
버튼: 에러 전에 눌러 둔 재개가 나중에 처리될 수 있었습니다. 움직이는 동안 누른 버튼은 버립니다. 이건 시뮬레이션으로 확인했습니다.
(가장 힘들었던 일을 팀원 이야기로 바꾸면 더 좋습니다. 고치기 전과 후의 숫자가 있으면 넣습니다.)`,
`${head(5, '개선', '증상 → 원인 → 조치')}
<div style="left:90px;top:250px;width:1420px;display:grid;grid-template-columns:1fr 50px 1fr 50px 1fr;gap:20px 14px;align-items:center;font-size:27px;line-height:1.45">${['증상', '', '원인', '', '조치'].map(t => `<b style="font-size:21px;color:var(--mut)">${t}</b>`).join('')}${IM.map((r, i) => r.map((t, k) => `<div data-s="${i}" style="height:144px;display:flex;align-items:center;padding:0 28px;border-radius:12px;${k === 2 ? 'background:#E4F6ED;font-weight:700' : 'background:var(--pale)'}"><span>${t}</span></div>`).join(`<span data-s="${i}" style="font-size:34px;color:#22B573;text-align:center">→</span>`)).join('')}</div>`);

const V = [['불량 검출', '일부러 넣은 불량을 잡음', '전부', 'AI가 판단하는 라인인가'], ['AI 판정', '검증 사진에서 + / − 혼동', '0건', '뒤집힌 셀이 지나가면 안 됨'], ['라인 독립', '허브를 끈 채 팩 생산', '계속 운전', '판단이 현장에서 끝나는가'], ['셀 추적', '팩에 든 셀 ID가 모두 기록', '100%', '문제 셀로 팩을 찾으려면'], ['기록 누락', '있어야 할 이벤트가 빠짐', '0건', '빠진 줄이 있으면 이력을 못 믿음'], ['사이클', '투입부터 분류까지 시간', '', '가장 느린 자리를 찾으려고']];
add('검증 기준', 15, `여섯 가지로 봤습니다. 위의 세 가지는 판단, 그다음 두 가지는 기록, 마지막은 속도입니다.
(목표는 제안입니다. 팀에서 정하고 계획서와 맞춥니다.)`,
`${head(5, '검증 기준', '무엇을, 왜 재는가')}
<table style="top:240px"><tr><th style="width:230px">항목</th><th style="width:430px">재는 것</th><th style="width:230px">목표 (제안)</th><th>왜</th></tr>${V.map(([a, b, c, d]) => `<tr><td class="k" style="font-size:28px">${a}</td><td>${b}</td><td>${c ? `<b>${c}</b>` : todo('목표 정하기')}</td><td class="mut">${d}</td></tr>`).join('')}</table>`, { todo: 1 });

const DONE = { 'AI 판정': ['0건', '달성', 'g', '검증 사진 49장 · 12/11'] };
add('검증 결과', 35, `(12/21~22 운전 값으로 채웁니다. 시험한 팩 수를 꼭 같이 말합니다.)
달성, 조정, 미달 세 가지로 나눕니다. 계획과 달라졌지만 이유가 있는 것은 조정, 정말 못 한 것만 미달입니다.`,
`${head(5, '검증 결과', `실물 운전 · 팩 ${todo('몇 개')}`)}
<div style="right:90px;top:170px;display:flex;gap:12px"><span class="pill g">달성</span><span class="pill y">조정</span><span class="pill r">미달</span></div>
<div class="res" style="top:270px">${V.map(([a, b, c]) => { const d = DONE[a]; return `<div><div class="v${d ? '' : ' tbd'}">${d ? d[0] : '–'}</div><b>${a}</b>&nbsp; <span class="pill ${d ? d[2] : ''}" style="font-size:17px;padding:3px 14px">${d ? d[1] : '측정 전'}</span><p>${d ? d[3] : b + (c ? ` · 목표 ${c}` : '')}</p></div>`; }).join('')}</div>`, { todo: 1 });

const N = [['팩 여권', '이력을 사람이 화면에서 찾음', '팩 QR을 찍으면 이력이 열림', '휴대폰으로 조회', '1명 · 2주'], ['주문 생산', '주문과 라인이 따로', '주문 → 작업 지시 → 4셀 · 6셀', '주문마다 실적', '2명 · 3주'], ['미리 거르기', '전압은 다 조립한 뒤에 앎', '셀 검사값으로 팩 전압 예측', '조립 전에 NG 조합 표시', '2명 · 4~6주'], ['로봇이 배우기', '위치가 어긋나면 사람이 고침', '사진 · 실패 · 조작 기록으로 학습', '사람 없이 다시 집기', '2명 · 이후']];
add('NEXT', 40, `저희는 지능화의 첫 칸에 들어왔습니다. 보고 판단하는 데까지입니다. 다음은 쌓인 기록으로 배우는 것입니다.
하나, 팩에 QR을 붙여 찍으면 이력이 바로 열리게 합니다. 배터리 여권의 작은 모양입니다.
둘, 주문부터 작업 지시까지 잇습니다.
셋, 셀 검사값과 팩 전압이 쌓이면 조립하기 전에 위험한 조합을 거를 수 있습니다.
넷, 사진과 실패 이유, 사람이 고친 방법이 로봇의 학습 자료가 됩니다.
(인원과 기간은 저희 팀 속도로 어림한 값입니다.)`,
`${head(5, 'NEXT', '판단하는 라인 → 배우는 라인 · 약 3개월')}
<table style="top:240px"><tr><th style="width:60px"></th><th style="width:230px">단계</th><th style="width:350px">지금 문제</th><th style="width:390px">추가 개발</th><th style="width:250px">풀리는 기준</th><th>인원 · 기간</th></tr>
${N.map(([a, b, c, d, e], i) => `<tr data-s="${i}"${i > 1 ? ' style="background:#EAF8F1"' : ''}><td class="k" style="padding-left:14px;color:#178A56">${i + 1}</td><td class="k" style="font-size:28px">${a}</td><td class="mut">${b}</td><td>${c}</td><td>${d}</td><td class="num" style="white-space:nowrap">${e}</td></tr>`).join('')}</table>
<div style="left:90px;top:740px;display:flex;gap:16px"><span class="pill n">1 · 2 연결</span><span class="pill g">3 · 4 학습</span></div>
<div class="src">인원 · 기간은 지금 팀 속도로 어림한 값</div>`);

add('정리', 20, `(팩을 다시 들고) 처음에 보여 드린 이 팩입니다.
로봇이 조립했고, AI가 검사했고, 안에 어떤 셀이 들었는지 압니다.
로봇이 많은 나라에서, 판단하는 라인을 작게 만들어 봤습니다. 감사합니다.
(12/22 운전 뒤에 된 것과 미달을 실제 결과로 채웁니다. 마지막 문장은 발표자 말로.)`,
`${head(5, '정리', '조립하고 · 판단하고 · 기억하는 라인')}
<div class="ans">${[['조립하고', '로봇 3대 · PLC 5대가 한 라인으로'], ['판단하고', 'AI 2곳, 모두 라인 옆 PC에서'], ['기억한다', '셀 ID에서 팩까지, 팩에서 셀까지']].map(([a, b]) => `<div><b>${a}</b><span>${b}</span></div>`).join('')}</div>
<div class="tri" style="top:600px;grid-template-columns:1fr 1fr"><div style="border-color:#22B573"><b>된 것</b><br>${todo('운전 뒤 확정')}</div><div style="border-color:#F4C542"><b>조정 · 미달</b><br>${todo('운전 뒤 확정')}</div></div>`, { todo: 1 });

add('감사합니다', 0, `질문 받겠습니다. (팩을 손에 들고 있으면 질문받기 좋습니다.)`,
`${ft('end', 800, 0, 800, 900, '', '라인 앞 단체 사진')}
<div style="left:90px;top:320px;font-size:110px;font-weight:800;letter-spacing:-4px">감사합니다</div><div class="sub" style="top:480px;font-size:40px">Q &amp; A</div><img src="${LOGO}" alt="CellPacktory" style="left:90px;top:740px;width:340px">`, { dark: 1, todo: 1 });

// ───────── 부록
add('부록 · 조작 기록', 0, `트레이가 비면 R1이 멈추고, 이유가 HMI와 허브에 같이 뜹니다. 작업자가 교체 확인을 누르면 그것도 기록됩니다.
(12/21에 실물 HMI로 확인하면 본문 "신호 흐름" 다음으로 옮깁니다.)`,
`${head('부록', '조작 기록', '멈춤 → 알람 → 작업자 조작 → 재개')}
${ft('hmi', 90, 250, 690, 516, 'HMI', '')}${ft('data', 820, 250, 690, 388, '허브', '')}
<div style="left:820px;top:690px;width:690px;display:flex;justify-content:space-between;align-items:center;font-size:24px;font-weight:700">${['트레이 빔', '알람', '교체 확인', '재개'].map(t => `<span class="pill">${t}</span>`).join('<i style="font-style:normal;color:#22B573">→</i>')}</div>`, { app: 'A1', todo: 1 });

add('부록 · PLC 신호', 0, `"PLC끼리는 어떻게 통하나요?" 질문용. 다섯 대가 모두 R3 PLC(.110)를 거칩니다. 그래서 .110을 맨 먼저 켭니다.`,
`${head('부록', 'PLC 신호', '다섯 대 모두 R3 PLC(.110)를 거쳐 전달')}
<table style="top:250px"><tr><th style="width:380px">구간</th><th>보냄</th><th>받을 수 있음</th><th>NG 표시</th></tr>
${[['R1 → 비전 1', 'B203 → B240 → B140', '–', '–'], ['비전 1 → R2', 'B202 → B230 → B130', 'B209 → B241 → B141', 'B212 → B232 → B132'], ['R2 → 전압', 'B201 → B220 → B120', 'B208 → B231 → B131', 'B211 → B222 → B122'], ['전압 → R3', 'B200 → B300', 'B223 → B123', 'B20D → B30D']].map(r => `<tr>${r.map((c, i) => `<td${i ? ' class="num"' : ' class="k"'}>${c}</td>`).join('')}</tr>`).join('')}</table>
<div class="src">래더 12/18 ~ 12/19</div>`, { app: 'A2' });

add('부록 · AI 학습', 0, `"AI를 어떻게 학습했나요?" 질문용. 비전 2는 AI를 쓰지 않고 뚜껑 윗선 높이를 재서 판정합니다.`,
`${head('부록', 'AI 학습', '직접 찍은 사진 · 현장 PC에서 실행')}
<table style="top:250px"><tr><th style="width:300px"></th><th style="width:560px">비전 1 · 셀 검사</th><th>R2 · 뚜껑 찾기</th></tr>
${[['모델', 'YOLOv8n', 'YOLO11n-pose + 방향 모델'], ['찾는 것', '+ · − · 빈칸', '뚜껑 위치 · 방향'], ['사진', '학습 163 · 검증 49', '학습 47 · 검증 8'], ['검증 결과', '정밀도 0.995 · 재현율 1.0 · 혼동 0', '각도 오차 중앙값 1.7° · 최대 15.3°'], ['학습한 날', '12/11', '12/18 · 방향 12/20']].map(r => `<tr>${r.map((c, i) => `<td${i ? '' : ' class="k"'}>${c}</td>`).join('')}</tr>`).join('')}</table>
<div class="src">실물 운전 성공률은 따로 잰다</div>`, { app: 'A3' });

add('부록 · 출처', 0, '', `${head('부록', '출처', '개요에 쓴 숫자')}
<table style="top:240px;font-size:22px"><tr><th style="width:560px">내용</th><th>자료</th></tr>
<tr><td>한국 1,066대, 세계 1위 (2025)</td><td>IFR, 2026-11-12<br><span class="mut">ifr.org/ifr-press-releases/news/robot-density-highest-in-south-korea-singapore-and-germany</span></td></tr>
<tr><td>AI 활용 1.5% · 스마트공장 19.8%</td><td>중소벤처기업부, 2025년 스마트제조혁신 실태조사 (2024년 기준), 2026-11-06</td></tr>
<tr><td>배터리 여권 2027-02-18<br>전기차 · 이동수단(LMT) · 산업용 2 kWh 초과</td><td>EU 배터리 규정 2023/1542, 제77조</td></tr></table>`, { app: 'A4' });
return slides;
};
