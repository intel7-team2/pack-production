// 장표 내용. 순서 = 발표 순서. build.js가 부른다
module.exports = ({ P, C, EX, TEAM, LOGO, INST, LOCAL, ft, todo, line, packSvg, rows }) => {
const slides = [], add = (title, sec, notes, html, o = {}) => slides.push({ title, sec, notes, html, ...o });
const SEC = { 1: '01 개요', 2: '02 시스템', 3: '03 데이터', 4: '04 운전 결과', 5: '05 다음' };
const head = (s, t, sub) => `<div class="kick">${SEC[s] || s}</div><h1>${t}</h1><div class="sub">${sub}</div>`;

// ───────── 표지 · 목차
add('표지', 15, `안녕하세요. 2C CellPacktory 팀입니다.
(완성 팩을 들고) 이 팩이 어떻게 만들어졌는지, 그리고 이 팩에 대해 무엇을 알고 있는지 말씀드리겠습니다.`,
`<div class="kick" style="font-size:22px">[인텔] AI 융합 DX 마스터 클래스 7기 · 로봇 프로젝트</div>
<div style="right:90px;top:44px;background:#fff;border-radius:8px;padding:8px 14px"><img src="${INST}" alt="교육 기관" style="height:42px;display:block"></div>
<img src="${LOGO}" alt="CellPacktory" style="left:86px;top:170px;width:640px">
<div style="left:92px;top:340px;font-size:38px;font-weight:700;line-height:1.5">셀 4개를 조립하고 검사하고<br>팩마다 이력을 남기는 실물 라인</div>
${ft('cover', 830, 140, 680, 440, '', '완성 팩 근접 사진')}
<dl class="cv"><dt>프로젝트명</dt><dd>배터리 팩 조립 · 검사 라인 (2C)</dd><dt>구성</dt><dd>PLC 5대 · Indy7 로봇 3대 · 비전 2대 · 전압 측정 · 허브 · 공용 DB</dd><dt>팀원</dt><dd>${TEAM.map(m => m.name ? m.name + (m.lead ? ' (팀장)' : '') : todo('이름')).join(' · ')}</dd><dt>발표</dt><dd>2026. 12. 23 · 최종 발표</dd></dl>`, { dark: 1, todo: 1 });

add('목차', 10, `저희 과정은 세 팀이 한 흐름으로 이어집니다. 2A가 셀을 검사하고, 저희 2C가 팩을 조립하고, 2B가 팩을 출하합니다.
앞뒤는 디지털 트윈이고, 가운데 저희만 실물입니다. 세 라인이 DB 하나를 같이 씁니다.
(항목을 누르면 그 장으로 갑니다.)`,
`<div class="kick">AGENDA</div><div class="flow3"><div><b>2A 셀 검사</b><span>디지털 트윈</span></div><div class="me"><b>2C 팩 조립 · 검사</b><span>실물 라인 · 오늘 발표</span></div><div><b>2B 팩 보관 · 출하</b><span>디지털 트윈</span></div><div class="db"><b>공용 DB</b><span>셀 · 팩 · 검사 이력</span></div></div>
<ul class="ag">${[['개요', '왜, 무엇을, 누가', '변화'], ['시스템', '구성 · 공정', '전체 구성'], ['데이터', '팩 이력 · 역추적', '팩 이력'], ['운전 결과', '시연 · 검증', '실물 시연'], ['다음', 'NEXT · 정리', 'NEXT']].map(([a, b, c], i) => `<li data-go="${c}"><b>0${i + 1}</b>${a}<span>${b}</span></li>`).join('')}</ul>`);

// ───────── 01 개요: 변화 → 지금 → Why → 목적 → Team → 일정
const ic = {
  man: '<circle cx="150" cy="78" r="26"/><path d="M104 180v-22a46 46 0 0 1 92 0v22"/>',
  arm: '<path d="M92 186h74M129 186v-40l-26-54 62-30 46 34v26M199 122h24M199 122v16M223 122v16"/><circle cx="129" cy="146" r="9"/><circle cx="103" cy="92" r="9"/><circle cx="165" cy="62" r="9"/>',
  net: '<circle cx="150" cy="112" r="24"/><circle cx="82" cy="62" r="14"/><circle cx="218" cy="62" r="14"/><circle cx="82" cy="168" r="14"/><circle cx="218" cy="168" r="14"/><path d="M130 98 94 70M170 98l36-28M130 126l-36 34M170 126l36 34"/>',
  ai: '<rect x="104" y="66" width="92" height="92" rx="14"/><path d="M128 134l22-44 22 44M136 120h28M122 66V46M150 66V46M178 66V46M122 178v-20M150 178v-20M178 178v-20M104 84H84M104 112H84M104 140H84M216 84h-20M216 112h-20M216 140h-20"/>' };
const svg = k => `<svg viewBox="0 0 300 230" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" stroke-linejoin="round">${ic[k]}</svg>`;
add('변화', 45, `공장이 어떻게 바뀌어 왔는지를 "누가 판단하나"로 보면 단순합니다.
처음에는 사람이 만들고 사람이 판단했습니다.
(클릭) 자동화가 되면 기계가 정해진 순서를 반복합니다. 전 세계 공장에서 도는 산업용 로봇이 500만 대입니다.
(클릭) 설비가 연결되면 기록이 쌓이고, 사람이 그 기록을 보고 판단합니다.
(클릭) 마지막이 요즘 말하는 피지컬 AI입니다. AI가 기록으로 배워서 로봇을 움직입니다.
마지막 칸으로 가려면 그 앞 칸에서 기록이 쌓여 있어야 합니다. 저희가 기록에 힘을 준 이유입니다.`,
`${head(1, '공장의 변화', '사람 → 자동화 → 연결 → 지능화')}
<div class="evo">${[['man', '사람', '작업자'], ['arm', '자동화', '정해진 순서'], ['net', '연결', '사람, 기록을 보고'], ['ai', '지능화', 'AI, 기록으로 배워서']].map(([i, a, b], k) => `<div data-s="${k}"${k === 2 ? ' class="hl"' : ''}>${svg(i)}<b>${a}</b><div class="q">누가 판단하나</div><div class="w">${b}</div></div>`).join('')}</div>
<div data-s="1" style="left:454px;top:700px;font-size:22px;color:#AFC0D1;width:328px;text-align:center">산업용 로봇 500만 대 · 2025</div>
<div data-s="3" style="left:818px;top:694px;width:692px;border-top:4px solid #22B573;padding-top:14px;text-align:center;font-size:28px;font-weight:700;color:#5BD39D">기록이 쌓여야 다음 칸으로</div>
<div class="src">IFR, World Robotics 2026</div>`, { dark: 1 });

add('지금', 35, `그럼 우리나라는 어디쯤일까요. 로봇은 세계에서 가장 촘촘하게 씁니다. 직원 1만 명당 1,066대입니다.
(클릭) 그런데 공장을 가진 중소·중견기업 중 스마트공장을 도입한 곳은 다섯 곳 중 하나, AI를 쓰는 곳은 1.5%입니다. 스마트공장을 도입한 곳도 73.8%가 기초 단계입니다.
자동화는 됐는데, 연결과 기록이 비어 있는 셈입니다.
(질문 대비: 앞은 제조업 전체 로봇 밀도, 뒤는 중소·중견기업 설문이라 조사 대상이 다릅니다.)`,
`${head(1, '지금 한국은', '로봇은 1위, 연결과 AI는 이제 시작')}
<div style="left:90px;top:270px;width:640px"><span class="pill">자동화</span><div class="num" style="font-size:190px;font-weight:800;letter-spacing:-8px;line-height:1.15;margin-top:18px">1,066<small style="font-size:54px;letter-spacing:0;margin-left:14px">대</small></div><div style="font-size:28px">직원 1만 명당 산업용 로봇</div><div style="margin-top:26px"><span class="pill g">세계 1위</span></div></div>
<div data-s="1" style="left:820px;top:270px;width:690px"><span class="pill">연결 · 지능화</span><div style="height:30px"></div>
${[['스마트공장 도입', 19.8], ['AI 활용', 1.5]].map(([a, v]) => `<div class="hb"><span>${a}<b class="num">${v}%</b></span><div class="t"><i style="width:${v}%${v < 5 ? ';background:#22B573' : ''}"></i></div></div>`).join('')}<div style="font-size:25px;line-height:1.6" class="mut">도입한 곳의 73.8%는 기초 단계<br>공장을 가진 중소 · 중견 제조기업</div></div>
<div class="src">IFR, Robot Density (2025년 값) · 중소벤처기업부, 2025년 스마트제조혁신 실태조사 (2024년 기준)</div>`);

const pk = kit => `<div class="pk">${[1, 2, 3, 4, 5, 6, 7, 8].map(n => `<div class="${n === 3 ? 'bad' : kit && n === 4 ? 'kit' : 'ok'}">${n}</div>`).join('')}</div>`;
add('Why', 55, `기록이 왜 필요한지 저희 라인 숫자로 보여 드리겠습니다. 셀 트레이 한 벌로 팩을 여덟 개 만듭니다.
(클릭) 3번 팩에서 불량 셀이 나왔습니다.
(클릭) 기록이 없으면 어디까지 문제인지 모릅니다. 여덟 개를 다 열어 봐야 합니다.
(클릭) 셀 ID가 남아 있으면, 같은 키트에서 나온 셀 네 개가 어느 팩에 들어갔는지 압니다. 3번과 4번, 두 개만 보면 됩니다.
많이 만드는 공장일수록 이 차이가 커지고, 리콜 범위가 됩니다.
그래서 EU는 2027년 2월부터 전기차 배터리 등에 배터리 여권을 의무화합니다.
(질문 대비: 같은 키트의 셀 네 개를 순서대로 집는 경우입니다. 이 조회를 자동으로 해 주는 기능은 NEXT 1번입니다.)`,
`${head(1, 'Why', '불량 셀 하나가 나왔을 때 열어 볼 팩')}
<div class="why no" style="left:90px"><h2>기록 없음</h2>${pk(0)}<div class="big" data-s="2">8개 <small>어디까지 문제인지 모름</small></div></div>
<div class="why yes" style="left:830px"><h2>셀 ID 기록</h2>${pk(1)}<div class="big" data-s="3" style="color:#178A56">2개 <small>같은 키트의 셀이 든 팩만</small></div></div>
<div data-s="3" style="left:90px;top:766px;font-size:25px"><span class="pill n">2027. 02. 18</span>&nbsp; EU 배터리 여권 의무화 · 전기차 · 산업용 배터리</div>
<div class="src">트레이 한 벌 = 팩 8개, 키트 4셀을 순서대로 집을 때 · European Commission, Digital Product Passport: Batteries</div>`, { steps: 3 });

add('목적', 35, `그래서 저희 목적은 조립만 하는 라인이 아니라, 조립하면서 이력까지 남기는 라인입니다.
팩 하나를 놓고 세 가지를 물었을 때 답할 수 있어야 합니다. 어떤 셀이 들어갔나, 어떤 검사를 거쳤나, 중간에 무슨 일이 있었나.
이번 프로젝트는 자동화와 연결까지입니다. 지능화는 마지막 NEXT에서 말씀드립니다.`,
`${head(1, '목적', '조립하면서 이력까지 남기는 라인')}
<div class="ask">${[['어떤 셀이 들어갔나', 'R1이 셀 QR을 읽고 칸마다 기록', '셀 ID 4개'], ['어떤 검사를 거쳤나', '비전 2번, 전압 1번', '판정 · 값 · 사진'], ['중간에 무슨 일이 있었나', '알람과 작업자 조작 기록', '시각 · 이유']].map(([a, b, c], i) => `<div data-s="${i}"><b>${a}</b><i class="ar" style="font-style:normal">→</i><span>${b}</span><em class="pill">${c}</em></div>`).join('')}</div>
<div class="stage" data-s="3"><div>자동화 · 연결<small>이번 프로젝트</small></div><div>지능화<small>NEXT</small></div></div>`);

const zn = [['PLC · 이송', 0, 1420, 0, '#1B2A41'], ['로봇 R1', 210, 160, 42, '#178A56'], ['로봇 R2', 630, 160, 42, '#178A56'], ['로봇 R3', 1260, 160, 42, '#178A56'], ['비전 1', 420, 160, 42, '#3E84D6'], ['비전 2 · 전압', 840, 370, 42, '#3E84D6'], ['HMI · 허브 · DB · 화면', 0, 1420, 84, '#566474']];
add('Team', 25, `저희는 10명입니다. 디지털 트윈을 한 2A와 2B 팀이 모여서 실물 라인을 만들었습니다.
구역은 PLC와 이송, 로봇, 비전과 전압, 그리고 HMI와 데이터로 나눴습니다.
(담당이 비어 있는 사람은 팀에서 확인해서 채웁니다.)`,
`${head(1, 'Team', '라인 위 담당 구역 · 10명')}${line(240)}
<div class="zone">${zn.map(([t, x, w, y, c]) => `<span style="left:${x}px;top:${y}px;width:${w}px;background:${c}">${t}</span>`).join('')}</div>
<div class="mem">${TEAM.map(m => `<div${m.lead ? ' class="lead"' : ''}><b>${m.name || todo('이름')}${m.lead ? '<i>팀장</i>' : ''}</b><span${m.role ? '' : ' class="ph"'}>${m.role || '담당 확인'}</span></div>`).join('')}</div>`, { todo: 1 });

const g0 = Date.UTC(2026, 10, 16), gx = (m, d) => (Date.UTC(2026, m - 1, d) - g0) / 864e5 * 28;
const G = [['공정 설계', [11, 20], [12, 9], '#8A9BAC'], ['3D 하우징', [12, 2], [12, 10], '#8A9BAC'], ['PLC 래더', [12, 3], [12, 19], '#1B2A41'], ['HMI', [12, 2], [12, 19], '#1B2A41'], ['로봇 R1 – R3', [12, 3], [12, 18], '#178A56'], ['비전 · 전압 · 셀 QR', [12, 3], [12, 17], '#3E84D6'], ['허브 · DB · 화면', [12, 2], [12, 19], '#566474'], ['통합 운전 · 촬영', [12, 21], [12, 22], '#F4B92D']];
add('일정', 20, `11월 20일에 공정 설계로 시작했고, 12월 초부터 여러 갈래를 동시에 진행했습니다. 실제로 만든 기간은 3주 정도입니다.
12월 21일과 22일에 통합 운전을 했습니다. (운전 뒤에 실제 날짜로 고칩니다.)`,
`${head(1, '일정', '11/20 착수 → 12/23 발표')}
<div style="left:90px;top:250px;width:1420px;height:580px">${[[11, 16], [11, 23], [11, 30], [12, 7], [12, 14], [12, 21]].map(([m, d]) => `<div style="position:absolute;left:${300 + gx(m, d)}px;top:0;bottom:0;border-left:1px solid var(--line);padding-left:10px;font-size:20px" class="mut num">${m}/${d}</div>`).join('')}
${G.map(([n, a, b, c], i) => `<b style="position:absolute;left:0;top:${54 + i * 64}px;font-size:25px">${n}</b><i style="position:absolute;left:${300 + gx(...a)}px;top:${52 + i * 64}px;width:${gx(...b) - gx(...a) + 28}px;height:40px;border-radius:7px;background:${c}"></i>`).join('')}
<b style="position:absolute;left:${300 + gx(12, 23) + 6}px;top:504px;font-size:24px;white-space:nowrap;color:var(--red)">◆ 발표</b></div>
<div class="src">막대: pack-production · battery-db 커밋 기록</div>`, { todo: 1 });

// ───────── 02 시스템
add('전체 구성', 30, `(2A 영상이 자동으로 돕니다.)
2A 디지털 트윈이 셀을 측정하고 등급대로 네 개씩 묶습니다. 저희 실물 셀에 붙은 QR이 그 셀의 ID입니다.
저희는 그 셀로 팩을 조립하고, 2B가 팩을 보관하고 출하합니다.
세 라인이 같은 DB를 쓰기 때문에 팩에서 셀 검사까지 거슬러 갈 수 있습니다.`,
`${head(2, '전체 구성', '디지털 트윈 → 실물 라인 → 디지털 트윈 · 공용 DB 하나')}
${ft('twin2a', 90, 250, 440, 330, '2A 셀 검사', '')}${ft('p_v1', 580, 250, 440, 330, '2C 팩 조립', '')}${ft('twin2b', 1070, 250, 440, 330, '2B 팩 출하', '2B 화면 5초')}
<div style="left:531px;top:388px;width:48px;text-align:center;font-size:34px;color:#22B573;font-weight:800">→</div><div style="left:1021px;top:388px;width:48px;text-align:center;font-size:34px;color:#22B573;font-weight:800">→</div>
${[['셀 ID · 전압 · 저항 · 등급', 90], ['셀 4개 + 팩 번호 + 판정', 580], ['팩 보관 · 출하', 1070]].map(([t, x]) => `<div style="left:${x}px;top:600px;width:440px;text-align:center;font-size:24px">${t}<br><span style="color:#22B573;font-size:30px">↓</span></div>`).join('')}
<div style="left:90px;top:700px;width:1420px;height:100px;border-radius:14px;background:#E4F6ED;display:flex;align-items:center;justify-content:center;gap:24px;font-size:34px;font-weight:800">공용 DB<span style="font-weight:400;font-size:25px">PostgreSQL · 클라우드 서버</span></div>`, { todo: 1 });

add('아키텍처', 45, `아래에서 위로 보겠습니다.
현장입니다. PLC 5대가 컨베이어와 스토퍼를 맡고, 로봇과 비전에 시작 신호를 주고 완료를 받습니다. 라인은 이 층만으로 돕니다.
(클릭) 허브입니다. PLC 신호를 0.1초마다 읽어서 이벤트로 바꾸고 팩 번호를 매깁니다. 셀 QR처럼 PLC가 모르는 값은 로봇과 비전 프로그램이 알려 줍니다. PLC에는 쓰지 않습니다.
(클릭) DB와 화면입니다.
허브나 DB가 꺼져도 라인은 계속 돌도록 설계했습니다. 잃는 건 기록뿐입니다. 기존 설비에 읽기만 하는 허브를 붙이는 방식이라, 이미 돌고 있는 공장에도 맞는 구조라고 봅니다.`,
`${head(2, '아키텍처', '제어는 현장에서, 기록은 위로')}
<div class="lay" style="top:236px" data-s="2"><b>화면</b><div class="it"><span>라인<i>실시간 상태</i></span><span>데이터<i>팩 이력</i></span><span>전압<i>측정 추이</i></span><span>MES<i>계획 · 실적</i></span></div></div>
<div class="lay" style="top:382px" data-s="2"><b>DB</b><div class="it"><span style="background:#E4F6ED">공용 DB<i>PostgreSQL · API로 저장, 끊기면 허브가 보관했다가 다시 보냄</i></span></div></div>
<div class="lay" style="top:528px" data-s="1"><b>허브</b><div class="it"><span class="hub">신호 → 이벤트<i>0.1초마다 읽기만 · 팩 번호 부여 · Python</i></span></div></div>
<div class="lay" style="top:674px;border-bottom:2px solid var(--line)"><b>현장</b><div class="it"><span>HMI<i>조작 · 알람</i></span><span style="flex:1.7;background:#1B2A41;color:#fff">PLC 5대<i style="color:#C7D3DE">컨베이어 · 스토퍼 · 시작과 완료 신호</i></span><span>로봇 3대<i>Indy7</i></span><span>비전 2대<i>셀 · 뚜껑</i></span><span>전압<i>ESP32</i></span></div></div>`);

const PS = [
  ['p_in', '하우징 감지, 출발', '앞 자리가 비었는지', '팩 번호', '입구에 하우징을 올리는 장면 · 4초'],
  ['p_r1', '셀 4개를 집어 QR을 읽고 칸에 넣기', 'QR 판독 · 잡았는지', '셀 ID 4개와 칸', ''],
  ['p_v1', '위에서 촬영', '셀 유무 · 극성', 'OK / NG · 이유 · 사진', ''],
  ['p_r2', '자석 뚜껑을 집어 덮기', '뚜껑을 잡았는지', '체결 · 시각', 'R2가 뚜껑을 덮는 장면 · 6초'],
  ['p_v2', '옆에서 촬영', '뚜껑 유무 · 들뜸', 'OK / NG · 이유 · 사진', ''],
  ['p_volt', '실린더로 핀을 내려 측정', '14.4 ~ 16.8 V', '전압', ''],
  ['p_r3', '판정대로 박스에 나눠 담기', 'GOOD · NG', '박스와 칸', '']];
add('공정', 65, `팩 하나를 따라갑니다. 클릭마다 다음 자리로 갑니다.
1 투입: 하우징을 올리면 센서가 감지하고 출발합니다.
2 R1: 노랑과 파랑 트레이에서 셀을 집어 QR을 읽고, 극성에 맞는 칸에 넣습니다.
3 비전 1: 위에서 찍어 셀이 다 있는지, 극성이 맞는지 봅니다.
4 R2: 자석 뚜껑을 덮습니다.
5 비전 2: 옆에서 찍어 뚜껑이 떠 있는지 봅니다.
6 전압: 핀을 내려 4셀 직렬 전압을 잽니다.
7 R3: 판정대로 박스에 나눠 담습니다.`,
`<div class="kick">${SEC[2]}</div><h1 style="top:80px;font-size:56px">공정</h1><div class="sub" style="left:226px;top:106px">투입 → 조립 → 검사 → 분류 · 7자리</div>${line(206)}
${PS.map(([f, a, b, c, need]) => `<div class="ps">${ft(f, 0, 0, 780, 440, '', need, f === 'p_r1' && LOCAL ? '50% 72%' : '')}<dl><dt>하는 일</dt><dd>${a}</dd><dt>확인</dt><dd>${b}</dd><dt>남는 기록</dt><dd>${c}</dd></dl></div>`).join('')}`, { steps: 7, todo: 1 });

// ───────── 03 데이터
add('팩 이력', 65, `이 발표에서 가장 보여 드리고 싶은 장입니다. 방금 본 일곱 자리를 이번에는 기록 쪽에서 보겠습니다.
투입: 팩 번호가 생깁니다.
R1: 셀 네 개의 ID가 칸마다 묶입니다.
비전 1, 뚜껑, 비전 2, 전압: 판정과 값이 같은 팩 번호에 붙습니다.
R3: 어느 박스 몇 번 칸에 있는지까지 남습니다.
사람이 손으로 적은 것은 없습니다.
(실물 팩을 돌린 뒤 pack.json을 그 팩 값으로 바꿉니다.)`,
`<div class="kick">${SEC[3]}</div><h1 style="top:80px;font-size:56px">팩 이력</h1><div class="sub" style="left:316px;top:106px">자리마다 한 줄씩, 같은 팩 번호로</div>
${line(180)}${packSvg()}
<div class="led"><div class="row hd" style="font-size:18px"><span>자리</span><span>이벤트</span><span>남는 값${EX}</span></div>
${rows.map(([n, a, b, c]) => `<div class="row off" data-n="${n}"><b>${a}</b><code>${b}</code><span>${c}</span></div>`).join('')}</div>`, { steps: 7, todo: P.sample });

const cy = { A: 20, B: 160, C: 300, D: 440 };
add('역추적', 45, `Why에서 드린 질문으로 돌아갑니다. 이 팩에 문제가 있으면 어느 셀부터 볼까요?
팩 번호에서 셀 네 개가 나오고, 셀마다 2A 검사값이 나옵니다.
(C를 누릅니다.) C는 3,540 mV, 28 mΩ입니다. 네 셀 중 전압이 가장 낮고 저항이 가장 높습니다. 저라면 C부터 봅니다.
(질문 대비: 2A는 디지털 트윈이라 검사값은 시뮬레이션 값입니다.)`,
`${head(3, '역추적', '팩 번호 → 셀 → 2A 검사값')}
<div class="tr"><svg viewBox="0 0 1420 560">${Object.entries(cy).map(([k, y]) => `<path data-c="${k}" d="M290 280C370 280 350 ${y + 55} 430 ${y + 55}"/><path data-c="${k}" d="M850 ${y + 55}C930 ${y + 55} 910 280 990 280"/>`).join('')}</svg>
<div class="node" style="left:0;top:200px;width:290px;height:160px;background:#1B2A41;color:#fff;border:0"><span style="color:#AFC0D1">팩</span><b style="font-size:46px">${P.pack}</b><span style="color:#AFC0D1">${P.voltage} · ${P.bin}</span></div>
${Object.entries(cy).map(([k, y]) => `<button class="node" data-cell="${k}" style="left:430px;top:${y}px;width:420px;height:112px"><b>${k} (${C[k].pole}) ${C[k].id}</b><span>셀 QR</span></button>`).join('')}
${Object.keys(cy).map(k => `<div class="node" data-of="${k}" hidden style="left:990px;top:140px;width:430px;height:280px;border-color:#1B2A41"><span>2A 셀 검사 · run 16</span><b class="num" style="font-size:52px;margin-top:6px">${C[k].ocv.toLocaleString()} mV</b><b class="num" style="font-size:52px">${C[k].ir} mΩ</b><span style="margin-top:12px">키트 ${C[k].box}</span></div>`).join('')}</div>
<div class="src">셀 ID · 검사값: 2A 디지털 트윈 run 16 기록 (시뮬레이션 값)${P.sample ? ' · 팩 번호, 셀 조합, 전압, 칸은 예시' : ''}</div>`, { todo: P.sample });

add('조작 기록', 25, `라인은 멈출 때가 있습니다. 그때 왜 멈췄고 사람이 무엇을 했는지도 같은 이력에 남깁니다.
트레이가 비면 R1이 멈추고, 이유가 HMI와 허브에 같이 뜹니다. 작업자가 트레이를 채우고 교체 확인을 누르면 그것도 기록됩니다.
(12/21에 실물 HMI로 확인한 뒤 씁니다. 안 되면 이 장은 건너뜁니다.)`,
`${head(3, '조작 기록', '멈춤 → 알람 → 작업자 조작 → 재개')}
${ft('hmi', 90, 250, 690, 516, 'HMI', '')}${ft('data', 820, 250, 690, 388, '허브', '')}
<div style="left:820px;top:690px;width:690px;display:flex;justify-content:space-between;align-items:center;font-size:24px;font-weight:700">${['트레이 빔', '알람', '교체 확인', '재개'].map(t => `<span class="pill">${t}</span>`).join('<i style="font-style:normal;color:#22B573">→</i>')}</div>`, { todo: 1 });

// ───────── 04 운전 결과
const D5 = [['0:00', '하우징 투입'], ['0:20', 'R1 셀 투입'], ['1:00', '비전 · 뚜껑'], ['1:40', '전압 · 분류'], ['2:10', '이력 조회']];
add('실물 시연', 150, `0:00 하우징을 올립니다. 화면은 라인 데이터.
0:20 R1이 셀 네 개를 넣는 동안 셀 ID가 채워지는 것을 짚습니다.
1:00 비전 1 → 뚜껑 → 비전 2.
1:40 전압, R3 분류.
2:10 방금 만든 팩의 이력을 읽습니다.
라인이 멈추면 30초 기다리고, 안 풀리면 백업 영상(backup.mp4)으로 넘어갑니다.
담당: 투입 __ / HMI __ / 화면 __ / 설명 __`,
`${ft('backup', 0, 0, 1600, 900, '', '')}<div class="kick">${SEC[4]}</div>
<div style="left:86px;top:250px;font-size:150px;font-weight:800;letter-spacing:-5px">실물 시연</div><div class="sub" style="top:470px;font-size:34px">팩 하나, 투입부터 이력 조회까지</div>
<div style="left:90px;top:660px;width:1420px;display:grid;grid-template-columns:repeat(5,1fr);gap:24px">${D5.map(([t, a]) => `<div style="border-top:4px solid #22B573;padding-top:14px"><span class="num" style="color:#AFC0D1;font-size:22px">${t}</span><div style="font-size:28px;font-weight:700;margin-top:4px">${a}</div></div>`).join('')}</div>`, { dark: 1, todo: 1 });

const IM = [['같은 셀 라벨이<br>어떤 때는 안 읽힘', '셀이 둥글고, 집을 때마다<br>돌아간 각도가 다름', '라벨 1.5 cm<br>앞뒤 두 장'], ['기록하다가<br>라인이 설 수 있음', '제어와 기록이<br>같은 길을 쓰면 같이 막힘', 'PLC가 제어<br>허브는 읽기만'], ['에러 뒤에 로봇이<br>혼자 다시 움직일 수 있음', '에러 전에 눌러 둔 재개가<br>나중에 처리됨', '움직이는 중에 누른 버튼은<br>버리고 다시 누르게']];
add('개선', 35, `만들면서 고친 것 세 가지입니다.
QR: 같은 라벨도 읽혔다 안 읽혔다 했습니다. 라벨을 키우고 앞뒤로 두 장 붙였습니다.
기록: 기록하다가 라인이 서면 안 되기 때문에 제어와 기록을 나눴습니다.
버튼: 에러가 나기 전에 눌러 둔 재개가 에러 뒤에 처리되면 로봇이 혼자 움직일 수 있습니다. 그래서 움직이는 동안 누른 버튼은 버립니다. 이건 시뮬레이션으로 확인했습니다.
(팀원 이야기로 바꿔도 좋습니다.)`,
`${head(4, '개선', '증상 → 원인 → 조치')}
<div style="left:90px;top:250px;width:1420px;display:grid;grid-template-columns:1fr 50px 1fr 50px 1fr;gap:20px 14px;align-items:center;font-size:27px;line-height:1.45">${['증상', '', '원인', '', '조치'].map(t => `<b style="font-size:21px;color:var(--mut)">${t}</b>`).join('')}${IM.map((r, i) => r.map((t, k) => `<div data-s="${i}" style="height:144px;display:flex;align-items:center;padding:0 28px;border-radius:12px;${k === 2 ? 'background:#E4F6ED;font-weight:700' : 'background:var(--pale)'}"><span>${t}</span></div>`).join(`<span data-s="${i}" style="font-size:34px;color:#22B573;text-align:center">→</span>`)).join('')}</div>`);

const V = [['셀 추적', '팩에 든 셀 ID가 모두 기록', '100%', '문제 셀이 든 팩을 찾으려면'], ['불량 검출', '일부러 넣은 불량을 잡음', '전부', '불량이 GOOD 박스에 가면 안 됨'], ['기록 누락', '있어야 할 이벤트가 빠짐', '0건', '빠진 줄이 있으면 이력을 못 믿음'], ['라인 독립', '허브를 끈 채 팩 생산', '계속 운전', '기록 때문에 라인이 서면 안 됨'], ['QR 판독', '한 번에 읽은 셀', '', '다시 읽으면 그만큼 느려짐'], ['사이클', '투입부터 분류까지 시간', '', '가장 느린 자리를 찾으려고']];
add('검증 기준', 20, `여섯 가지로 봤습니다. 앞의 네 가지는 Why와 바로 이어지는 기준이고, 뒤의 두 가지는 속도입니다.
(목표는 제안입니다. 팀에서 정하고 계획서와 맞춥니다.)`,
`${head(4, '검증 기준', '무엇을, 왜 재는가')}
<table style="top:240px"><tr><th style="width:230px">항목</th><th style="width:430px">재는 것</th><th style="width:230px">목표 (제안)</th><th>왜</th></tr>${V.map(([a, b, c, d]) => `<tr><td class="k" style="font-size:28px">${a}</td><td>${b}</td><td>${c ? `<b>${c}</b>` : todo('목표 정하기')}</td><td class="mut">${d}</td></tr>`).join('')}</table>`, { todo: 1 });

add('검증 결과', 40, `(12/21~22 운전 값으로 채웁니다. 시험한 팩 수를 꼭 같이 말합니다.)
달성, 조정, 미달 세 가지로 나눕니다. 계획과 달라졌지만 이유가 있는 것은 조정, 정말 못 한 것만 미달입니다.`,
`${head(4, '검증 결과', `실물 운전 · 팩 ${todo('몇 개')}`)}
<div style="right:90px;top:170px;display:flex;gap:12px"><span class="pill g">달성</span><span class="pill y">조정</span><span class="pill r">미달</span></div>
<div class="res" style="top:270px">${V.map(([a, b, c]) => `<div><div class="v tbd">–</div><b>${a}</b>&nbsp; <span class="pill" style="font-size:17px;padding:3px 14px">측정 전</span><p>${b}${c ? ` · 목표 ${c}` : ''}</p></div>`).join('')}</div>`, { todo: 1 });

// ───────── 05 다음
const N = [['영향 팩 찾기', '문제 셀이 든 팩을 사람이 찾음', '셀 → 키트 → 팩 자동 조회', '셀 하나로 팩 목록', '1명 · 2주'], ['주문 생산', '주문과 라인이 따로', '주문 → 작업 지시 → 4셀 · 6셀', '주문마다 실적', '2명 · 3주'], ['미리 거르기', '전압은 다 조립한 뒤에 앎', '셀 검사값으로 팩 전압 예측', '조립 전에 NG 조합 표시', '2명 · 4~6주'], ['로봇이 배우기', '위치가 어긋나면 사람이 고침', '사진 · 실패 · 조작 기록으로 학습', '사람 없이 다시 집기', '2명 · 이후']];
add('NEXT', 45, `다음 단계는 네 가지이고, 모두 지금 쌓는 기록에서 출발합니다.
하나, 문제 셀을 넣으면 영향받은 팩 목록이 바로 나오게 합니다. Why에서 본 8개 → 2개를 자동으로 하는 것입니다.
둘, 주문부터 작업 지시까지 잇습니다.
셋, 셀 검사값과 팩 전압이 짝으로 쌓이면 조립하기 전에 위험한 조합을 거를 수 있습니다.
넷, 사진과 실패 이유, 사람이 고친 방법이 로봇의 학습 자료가 됩니다. 처음에 본 마지막 칸, 지능화입니다.
인원과 기간은 저희 팀 속도로 어림한 값입니다.`,
`${head(5, 'NEXT', '연결 → 지능화 · 약 3개월')}
<table style="top:240px"><tr><th style="width:60px"></th><th style="width:230px">단계</th><th style="width:350px">지금 문제</th><th style="width:390px">추가 개발</th><th style="width:250px">풀리는 기준</th><th>인원 · 기간</th></tr>
${N.map(([a, b, c, d, e], i) => `<tr data-s="${i}"${i > 1 ? ' style="background:#EAF8F1"' : ''}><td class="k" style="padding-left:14px;color:#178A56">${i + 1}</td><td class="k" style="font-size:28px">${a}</td><td class="mut">${b}</td><td>${c}</td><td>${d}</td><td class="num" style="white-space:nowrap">${e}</td></tr>`).join('')}</table>
<div style="left:90px;top:740px;display:flex;gap:16px"><span class="pill n">1 · 2 연결</span><span class="pill g">3 · 4 지능화</span></div>
<div class="src">인원 · 기간은 지금 팀 속도로 어림한 값</div>`);

add('정리', 20, `(12/22 운전 뒤에 된 것과 미달을 실제 결과로 채웁니다.)
팩 하나가 나올 때마다 이력이 하나 남는 라인입니다. 이 기록이 다음 단계의 출발점입니다.`,
`${head(5, '정리', '팩 하나에 이력 하나')}
<div class="stat"><div><b class="num">5</b><span>PLC · 한 줄로 연결</span></div><div><b class="num">3</b><span>로봇 · 투입, 뚜껑, 분류</span></div><div><b class="num">7</b><span>자리 · 자리마다 기록</span></div><div><b class="num" style="color:#B9C4CE">–</b><span>셀 추적 · 운전 뒤</span></div></div>
<div class="tri"><div><b>된 것</b><br>${todo('운전 뒤 확정')}</div><div style="border-color:#F4C542"><b>조정 · 미달</b><br>${todo('운전 뒤 확정')}</div><div style="border-color:#22B573"><b>다음</b><br>영향 팩 찾기<br>주문 생산<br>미리 거르기<br>로봇이 배우기</div></div>`, { todo: 1 });

add('감사합니다', 0, `질문 받겠습니다. (팩을 손에 들고 있으면 질문받기 좋습니다.)`,
`${ft('end', 800, 0, 800, 900, '', '라인 앞 단체 사진')}
<div style="left:90px;top:320px;font-size:110px;font-weight:800;letter-spacing:-4px">감사합니다</div><div class="sub" style="top:480px;font-size:40px">Q &amp; A</div><img src="${LOGO}" alt="CellPacktory" style="left:90px;top:740px;width:340px">`, { dark: 1, todo: 1 });

// ───────── 부록
add('부록 · PLC 신호', 0, `"PLC끼리는 어떻게 통하나요?" 질문용. 다섯 대가 모두 R3 PLC(.110)를 거칩니다. 그래서 .110을 맨 먼저 켭니다.`,
`${head('부록', 'PLC 신호', '다섯 대 모두 R3 PLC(.110)를 거쳐 전달')}
<table style="top:250px"><tr><th style="width:380px">구간</th><th>보냄</th><th>받을 수 있음</th><th>NG 표시</th></tr>
${[['R1 → 비전 1', 'B203 → B240 → B140', '–', '–'], ['비전 1 → R2', 'B202 → B230 → B130', 'B209 → B241 → B141', 'B212 → B232 → B132'], ['R2 → 전압', 'B201 → B220 → B120', 'B208 → B231 → B131', 'B211 → B222 → B122'], ['전압 → R3', 'B200 → B300', 'B223 → B123', 'B20D → B30D']].map(r => `<tr>${r.map((c, i) => `<td${i ? ' class="num"' : ' class="k"'}>${c}</td>`).join('')}</tr>`).join('')}</table>
<div class="src">래더 12/18 ~ 12/19</div>`, { app: 'A1' });

add('부록 · 비전 보정', 0, `R2 팀이 실물로 확인하면 공정 다음으로 옮깁니다.`,
`${head('부록', '비전 보정', '뚜껑이 돌아가 있어도 카메라로 맞춰 집기')}${ft('pick', 90, 250, 900, 560, '', '보정 전과 후 · 같은 각도 10초')}
<div style="left:1040px;top:260px;width:470px;font-size:28px;line-height:1.7">${todo('R2 팀 확인 필요')}<br>보정 범위: 몇 mm, 몇 도<br>성공: 몇 번 중 몇 번</div>`, { app: 'A2', todo: 1 });

add('부록 · 출처', 0, '', `${head('부록', '출처', '개요에 쓴 숫자')}
<table style="top:240px;font-size:22px"><tr><th style="width:560px">내용</th><th>자료</th></tr>
<tr><td>산업용 로봇 500만 대 (2025)</td><td>IFR, World Robotics 2026, 2026-09-24<br><span class="mut">ifr.org/ifr-press-releases/news/five-million-robots-now-operate-in-factories-globally</span></td></tr>
<tr><td>한국 1,066대, 세계 1위 (2025)</td><td>IFR, 2026-11-12<br><span class="mut">ifr.org/ifr-press-releases/news/robot-density-highest-in-south-korea-singapore-and-germany</span></td></tr>
<tr><td>AI 활용 1.5% · 스마트공장 19.8% · 기초 73.8%</td><td>중소벤처기업부, 2025년 스마트제조혁신 실태조사 (2024년 기준), 2026-11-06</td></tr>
<tr><td>배터리 여권 2027-02-18</td><td>European Commission, Digital Product Passport: Batteries</td></tr></table>`, { app: 'A3' });
return slides;
};
