// 장표 내용과 대본. 순서: 배경 → 키워드 → 사례 → 역량 → 라인에서 증명 → 현장에 가져갈 것
module.exports = ({ TEAM, ic, logo, inst, has, src, ONE }) => {
const slides = [], add = (title, sec, cls, notes, html, o = {}) => slides.push({ title, sec, cls, notes, html, ...o });
const vd = (f, x, y, w, h, o = {}) => `<div class="vd ${o.cls || ''}" ${o.at || ''} style="left:${x}px;top:${y}px;width:${w}px;height:${h}px;--op:${o.op || '50% 50%'}">${has(f) ? (f.endsWith('mp4') ? `<video src="${src(f)}" muted loop playsinline preload="auto"${o.id ? ` id="${o.id}"` : ''}></video>` : `<img alt="" src="${src(f)}">`) : `<span class="tg">${f} 자리</span>`}${o.t ? `<span class="tg">${o.t}</span>` : ''}${o.sp ? `<span class="sp">${o.sp}</span>` : ''}</div>`;
const hd = (k, t, s = '') => `<div class="hd"><em>${k}</em><h1>${t}</h1>${s ? `<p>${s}</p>` : ''}</div>`;
const todo = t => `<span class="ph">${t}</span>`, KW = [['판단', 'J', 'cam'], ['연결', 'C', 'plc'], ['기록', 'R', 'trace']];

add('표지', 20, '', `안녕하십니까. 2조 CellPacktory 팀장 ${(TEAM.find(m => m.lead) || {}).name || '(이름)'}입니다.
지금 보시는 화면이 저희가 만든 배터리 팩 라인입니다. 어제 실제로 돌린 영상입니다.
로봇 3대, PLC 5대, 카메라 4대, 그리고 직접 만든 전압 모듈이 한 라인으로 움직입니다.`,
`${vd('cover.mp4', 0, 0, 1600, 900)}<div class="shL"></div><img src="${logo}" alt="CellPacktory" style="left:66px;top:250px;width:600px"><div style="left:72px;top:410px;font-size:50px;font-weight:800;letter-spacing:-1.5px">보고, 잇고, 남기는<br>배터리 팩 라인</div>
<div style="left:72px;top:640px;font-size:23px;line-height:1.7;color:#C6D0DC;width:760px">[인텔] AI 융합 DX 마스터 클래스 7기 · 로봇 프로젝트<br>${TEAM.map(m => (m.name || todo('이름')) + (m.lead ? ' (팀장)' : '')).join(' · ')}<br>2026. 12. 23</div><div style="left:72px;top:48px;background:#fff;padding:8px 14px"><img src="${inst}" alt="교육 기관" style="height:40px;display:block"></div>`);

add('배경', 45, '', `먼저 이 과정의 배경입니다.
한국은 로봇 밀도 세계 1위입니다. 직원 만 명당 1,066대. 자동화는 이미 했습니다.
(클릭) 그런데 AI를 쓰는 중소 제조기업은 백 곳 중 한 곳입니다. 정부는 2030년까지 10%로 올리겠다고 했습니다.
(클릭) 로봇은 있는데 로봇에 판단을 넣을 사람이 부족한 겁니다. 저희는 이 과정을 그 간격을 메우는 과정으로 이해했습니다. 로봇, PLC, 비전 AI, 데이터를 한 사람이 아니라 한 팀이 끝까지 붙여 보는 것입니다.
(질문 대비: 1,066대는 제조업 전체, 1%는 중소 제조기업이라 대상이 다릅니다. 나눠서 비교하지 않습니다.)`,
`${hd('배경', '로봇 1위, AI 1%', '자동화는 끝났고, 지능화는 이제 시작')}
<div style="left:72px;top:270px"><div class="big num" style="font-size:210px;letter-spacing:-11px">1,066<small style="font-size:60px;letter-spacing:-1px"> 대</small></div><div style="font-size:30px;margin-top:44px">직원 1만 명당 산업용 로봇 · 세계 1위</div></div>
<div data-s="1" style="left:900px;top:270px"><div class="big num" style="font-size:210px;color:var(--j)">1<small style="font-size:110px">%</small></div><div style="font-size:30px;margin-top:44px">AI를 쓰는 중소 제조기업<span class="mut"> · 2030년 목표 10%</span></div></div>
<div data-s="2" style="left:72px;right:72px;top:640px;border-top:2px solid #55657A;padding-top:28px"><div class="mut" style="font-size:22px">그 사이를 메우는 과정</div><div style="font-size:40px;font-weight:800;margin-top:6px">AI 융합 DX 마스터 클래스<span style="float:right;font-weight:700;color:#C6D0DC;font-size:32px;margin-top:8px">로봇 + PLC + 비전 AI + 데이터</span></div></div>
<div class="src">IFR 2025년 값 (제조업) · 중소벤처기업부 발표, 서울경제 2026. 10. 29</div>`);

const who = a => TEAM.filter(m => m.name && (m.area || []).includes(a)).map(m => m.name).join(' · ') || todo('이름');
add('역할', 25, '', `그래서 저희 열 명은 이렇게 나눴습니다. 라인을 움직이는 제어, 로봇, 눈이 되는 비전, 전압 계측, 그리고 전부를 남기는 데이터입니다.
따로 만든 것을 다섯 주 동안 한 라인으로 붙였습니다.
(여러 분야를 맡은 사람은 겹쳐서 나옵니다. 담당은 v11 팀 표 그대로입니다. 바뀐 것이 있으면 team.json에서 고칩니다.)`,
`${vd('r1.mp4', 900, 0, 700, 900, { op: '38% 50%' })}<div style="left:900px;top:0;width:220px;height:900px;background:linear-gradient(90deg,var(--bg),transparent)"></div>${hd('팀', '열 명의 역할')}
<ul class="ls" style="left:72px;top:170px;width:860px">${[['제어', 'PLC 5대 · HMI', 'plc'], ['로봇', 'Indy7 3대 · 집기 · 덮기 · 분류', 'robot'], ['비전 AI', '카메라 4대 · 셀 · 뚜껑 · QR', 'vision'], ['계측', 'ESP32 전압 모듈', 'volt'], ['데이터 · 설계', '허브 · DB · 팩 하우징 3D', 'data'], ['기획', '초기 기획', '']].map(([a, b, k]) => `<li style="display:grid;grid-template-columns:210px 1fr;padding:12px 0"><b>${a}</b><div>${b}<br><span style="font-size:21px">${k ? who(k) : TEAM.filter(m => m.name && !(m.area || []).length).map(m => m.name).join(' · ')}</span></div></li>`).join('')}</ul>`);

add('키워드', 45, '', `그러면 지능화된 공장은 뭐가 다를까요. 자료를 찾아보니 세 단어로 모였습니다.
(클릭) 판단. 정해진 순서가 아니라 보고 정하는 로봇입니다.
(클릭) 연결. 한 공정이 안 것을 다음 공정이 아는 라인입니다. 제품이 바뀌어도 돌아야 합니다.
(클릭) 기록. 제품에 이력이 따라다닙니다. EU에서는 2027년 2월부터 전기차 배터리에 의무입니다.
판단, 연결, 기록. 오늘은 이 세 단어만 기억해 주시면 됩니다.`,
`${hd('트렌드', '자동화에서 지능화로', '2026년 로봇 · 제조 자료에서 되풀이된 세 단어')}
${KW.map(([a, c, i], k) => `<div class="${c}" data-s="${k + 1}" style="left:72px;top:${238 + k * 200}px;width:1456px;height:186px;border-top:1px solid var(--ln)"><b class="abs k" style="left:0;top:20px;font-size:120px;font-weight:900;letter-spacing:-6px;line-height:1.1">${a}</b><div class="abs" style="left:400px;top:38px;font-size:38px;font-weight:700">${['정해진 순서 → 보고 정하는 로봇', '따로 도는 설비 → 앞 공정을 아는 라인', '만들고 끝 → 이력이 따라다니는 제품'][k]}</div><div class="abs mut" style="left:400px;top:98px;font-size:25px">${['IFR 2026 로봇 트렌드 ① AI와 자율성', 'IFR 2026 로봇 트렌드 ② IT · OT 융합', 'EU 배터리 여권 · 2027. 02. 18 시행'][k]}</div></div>`).join('')}
<div class="src">IFR Top 5 Global Robotics Trends 2026 · EU 배터리 규정 2023/1542 제77조</div>`);

add('사례', 55, '', `이 세 가지를 실제로 넣은 공장은 어떻게 됐을까요.
판단. 국내 기업 해농은 AI 비전검사를 넣고 불량률이 77.5% 줄었고, 검사 시간은 86% 줄었습니다.
(클릭) 연결. 아산성우하이텍은 전기차 배터리 무인 자율제조 시스템으로 품질 검사 시간을 90% 줄였습니다.
(클릭) 기록. CATL 리양 배터리 공장은 데이터와 비전, 딥러닝을 묶어서 품질 결함을 99%, 제조 비용을 33% 줄였습니다. 세계경제포럼이 등대공장으로 뽑은 곳입니다.
(클릭) 유명한 몇 곳만의 이야기는 아닙니다. 산업부가 점검한 AI 사업장 42곳 평균도 생산성 30% 상승, 불량률 15% 감소입니다.
(질문 대비: 모두 정부 · 기관 발표에 실린 개선율이고, 기준값과 기간은 공개되지 않았습니다. 저희 라인의 성과가 아닙니다. 42곳은 지원 사업장 가운데 성과가 나온 곳입니다. 해농이 무엇을 만드는 회사인지는 기사에서 확인하지 못했습니다.)`,
`${hd('사례', '먼저 바꾼 공장들', '자동화 라인에 판단 · 연결 · 기록을 더한 뒤')}
${[['해농', 'AI 비전검사', '−77.5%', '제품 불량률', '−86%', '검사 시간'], ['아산성우하이텍', '전기차 배터리 무인 자율제조', '−90%', '품질 검사 시간', '', ''], ['CATL 리양', '배터리 · 데이터 + 비전 + 딥러닝', '−99%', '품질 결함', '−33%', '제조 비용']].map(([n, w, a, al, b, bl], k) => `<div class="${KW[k][1]}"${k ? ` data-s="${k}"` : ''} style="left:72px;top:${222 + k * 166}px;width:1456px;height:166px;border-top:1px solid var(--ln)"><b class="abs k" style="left:0;top:54px;font-size:34px">${KW[k][0]}</b><div class="abs" style="left:150px;top:36px"><b style="font-size:38px">${n}</b><div class="mut" style="font-size:23px;margin-top:4px">${w}</div></div><div class="abs" style="left:700px;top:18px"><span class="big num k" style="font-size:104px">${a}</span><div style="font-size:22px;margin-top:4px">${al}</div></div>${b ? `<div class="abs" style="left:1200px;top:42px"><span class="big num" style="font-size:76px;letter-spacing:-3px">${b}</span><div style="font-size:22px;margin-top:8px">${bl}</div></div>` : ''}</div>`).join('')}
<div data-s="3" style="left:72px;right:72px;top:738px;border-top:2px solid #55657A;padding-top:20px;font-size:30px;font-weight:700"><span class="mut" style="font-weight:500">AI 도입 사업장 42곳 평균</span><span style="margin-left:80px">생산성 <b class="ok" style="font-size:44px">+30.1%</b></span><span style="margin-left:60px">불량률 <b class="ok" style="font-size:44px">−15.5%</b></span></div>
<div class="src">각 기관이 발표한 개선율 · 중소벤처기업부 2026. 11. 19 · 산업통상부 2026. 08. 04 · 세계경제포럼 2023. 12. 14</div>`);

add('역량', 35, '', `그런 공장에 필요한 역량을 저희는 라인 하나에서 직접 해 봤습니다.
판단. 사진을 직접 찍어 학습시킨 AI를 라인에 올렸습니다.
연결. 제조사도 역할도 다른 장비를 한 라인으로 묶었습니다.
기록. 셀 하나의 번호가 팩의 판정까지 이어집니다.
지금부터 하나씩 실물로 보여드리겠습니다.`,
`${KW.map(([a, c], k) => `<div class="${c}" style="left:${k * 534}px;top:0;width:532px;height:900px">${vd(['v1tile.mp4', 'ngskip.mp4', 'qr.mp4'][k], 0, 0, 532, 900, { op: ['42% 50%', '30% 50%', '62% 50%'][k], cls: 'abs' })}<div class="abs shB" style="background:linear-gradient(0deg,rgba(8,12,19,.98) 26%,rgba(8,12,19,.2) 62%,rgba(8,12,19,.7))"></div><div class="abs" style="left:44px;right:30px;bottom:74px"><b class="k" style="font-size:104px;font-weight:900;letter-spacing:-5px;line-height:1.1">${a}</b><div style="font-size:33px;font-weight:800;line-height:1.35;margin-top:12px">${['AI를 학습시켜<br>라인에 올리는 역량', '다른 장비를<br>한 라인으로 묶는 역량', '셀에서 팩까지<br>데이터를 잇는 역량'][k]}</div><div style="font-size:22px;color:#C6D0DC;margin-top:14px">${['촬영 · 라벨 · 학습 · 현장 PC 판정', '로봇 3 · PLC 5 · 카메라 4 · 전압 모듈', 'QR · 허브 · 공용 DB · 역추적'][k]}</div></div></div>`).join('')}<div class="hd"><h1 style="font-size:46px;text-shadow:0 2px 14px #000">저희가 증명할 역량</h1></div>`);

const ST = [['투입', '빈 하우징'], ['R1', '셀 QR · 4칸'], ['비전 1', '셀 · 극성'], ['R2', '뚜껑 덮기'], ['비전 2', '뚜껑 들뜸'], ['전압', '14.4 ~ 16.8 V'], ['R3', '판정대로 분류']];
add('라인', 50, '', `먼저 팩 하나를 처음부터 끝까지 따라가 보겠습니다. 어제 찍은 한 팩입니다.
빈 하우징이 들어가고, R1이 셀마다 QR을 읽고 네 칸에 넣습니다. 비전 1이 셀을 보고, R2가 뚜껑을 덮고, 비전 2가 옆에서 들뜸을 봅니다.
전압을 재고, 15.18볼트. R3가 GOOD 상자에 담습니다.
(영상은 약 40초이고 배속은 오른쪽 위에 나옵니다. 되풀이됩니다. 이 팩이 뒤에 나오는 역추적의 2번 팩입니다.)`,
`${vd('journey.mp4', 0, 0, 1600, 900, { id: 'jr', sp: '<span id="jsp">×4</span>' })}<div class="shB"></div>${hd('라인', '팩 하나의 여정')}<div class="st" id="jst">${ST.map(([a, b]) => `<div>${a}<small>${b}</small></div>`).join('')}</div>`);

const three = [['v1_ok.png', '정상', 'OK', 'ok'], ['v1_flip12.png', '셀 두 개가 뒤집힘', 'NG', 'ng'], ['v1_miss.png', '셀 하나가 빠짐', 'NG', 'ng']];
add('셀 검사', 45, 'J', `판단부터 보겠습니다. 비전 1입니다. 뚜껑을 덮으면 안이 안 보이니까, 덮기 전에 위에서 봅니다.
정상 팩입니다. (클릭) 셀 두 개를 뒤집은 팩. 노란 셀은 가운데가 볼록해야 하는데 평평합니다. 그걸 찾았습니다. (클릭) 셀을 하나 뺀 팩도 빈칸을 찾았습니다.
전부 어제 라인에서 나온 판정 사진입니다. 사진 163장을 직접 찍어 라벨을 붙이고 학습시켰고, 라인 옆 PC에서 바로 판정합니다.
(질문 대비: YOLOv8n. 따로 둔 49장에서 +와 −를 헷갈린 적 없음. 같은 자리 사진이라 조명이 바뀌면 다시 확인해야 합니다. 0.2초는 어제 허브에 기록된 판정 시간입니다.)`,
`${vd('v1pass.mp4', 0, 0, 940, 900, { op: '52% 50%', sp: '×2' })}<div style="left:640px;top:0;width:300px;height:900px;background:linear-gradient(90deg,transparent,var(--bg))"></div><div class="shB" style="width:940px;background:linear-gradient(180deg,rgba(8,12,19,.85),transparent 32%,transparent 70%,rgba(8,12,19,.9))"></div>${hd('판단', '셀 검사 AI', '덮기 전에, 칸마다')}
${three.map(([f, t, r, c], i) => `<div data-s="${i}" style="left:980px;top:${56 + i * 262}px;width:548px;height:246px">${vd(f, 0, 0, 380, 246, { op: '42% 0', cls: 'abs' })}<div class="abs" style="left:404px;top:58px;width:150px"><b class="${c}" style="font-size:54px;line-height:1">${r}</b><div style="font-size:23px;font-weight:700;margin-top:10px;line-height:1.35">${t}</div></div></div>`).join('')}
<div style="left:72px;bottom:46px;font-size:27px"><b style="font-size:46px">163장</b> 직접 촬영 · 학습<b style="font-size:46px;margin-left:54px">0.2초</b> 한 번 판정</div><div class="src" style="left:980px;bottom:20px">12/22 실물 판정 사진 · 판정 시간: 허브 기록</div>`);

add('뚜껑 찾기', 40, 'J', `두 번째 판단은 로봇입니다. 뚜껑이 삐뚤게 놓여 있습니다. 세 번 다 위치와 각도가 다릅니다.
보통 자동화 라인이라면 정해진 자리로만 가니까 놓칩니다. 이 로봇은 카메라로 보고 각도를 돌려서 집습니다.
(클릭) 덮기 직전에도 팩 중심을 다시 보고 조금씩 맞춘 다음 내려놓습니다.
(성공 횟수는 세지 않았습니다. 물으시면 "어제 촬영한 팩에서 확인했다"까지만 답합니다.)`,
`${['lidA', 'lidB', 'lidC'].map((f, i) => vd(f + '.mp4', i * 534, 0, 532, 900, { op: '52% 50%', t: '' })).join('')}<div class="shB" style="background:linear-gradient(180deg,rgba(8,12,19,.92),transparent 30%,transparent 72%,rgba(8,12,19,.92))"></div>${hd('판단', '뚜껑 찾는 로봇', '놓인 자리와 각도가 매번 다른 뚜껑')}<div style="left:72px;bottom:52px;font-size:34px;font-weight:800">찾고 → 돌려서 → 집기</div>
<div data-s="1" style="left:800px;top:0;width:800px;height:900px;background:var(--bg)">${vd('lidfit.mp4', 0, 0, 800, 450, { cls: 'abs', t: '내려놓기 직전 위치 보정', sp: '×1.5' })}${vd('r2cam.png', 0, 454, 800, 446, { cls: 'abs', t: 'R2 카메라가 보는 화면', op: '50% 0' })}</div>`);

add('뚜껑 검사', 25, 'J', `덮은 뚜껑이 제대로 앉았는지는 옆에서 봅니다. 위에서는 덮여 있어도 떠 있는지 알 수 없기 때문입니다.
왼쪽이 정상, 오른쪽은 일부러 어긋나게 덮은 팩입니다. 기준선보다 10픽셀까지만 허용하는데 19픽셀이 떠서 걸렸습니다.
여기는 AI를 쓰지 않았습니다. 높이만 재면 되는 문제라서, 더 단순하고 설명하기 쉬운 방법을 골랐습니다.`,
`${vd('v2c_ok.png', 0, 170, 798, 730)}${vd('v2c_ng.png', 802, 170, 798, 730)}<div class="shB" style="background:linear-gradient(180deg,transparent 0,transparent 60%,rgba(8,12,19,.96) 90%)"></div>${hd('판단', '뚜껑 검사', '옆에서 재는 높이')}
<div style="left:72px;bottom:56px"><b class="ok" style="font-size:66px">OK</b><span style="font-size:30px;margin-left:22px">기준선 아래</span></div><div style="left:874px;bottom:56px"><b class="ng" style="font-size:66px">NG</b><span style="font-size:30px;margin-left:22px">기준선보다 19픽셀 높음 · 허용 10픽셀</span></div>`);

const brd = (x, y, z, w, h, c, b, t, s, chips) => `<div class="brd" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px;background:${c};border-color:${b};--z:${z}px">${chips}<b>${t}<small>${s}</small></b></div>`, chip = (x, y, w, h, c = '#11161D') => `<i style="left:${x}px;top:${y}px;width:${w}px;height:${h}px;background:${c}"></i>`;
add('전압 모듈', 40, 'J', `마지막 판단은 전압입니다. 파는 계측기를 쓰지 않고 직접 만들었습니다.
실린더가 내려와 단자에 닿고, INA226이 전압을 재고, ESP32가 읽어서 랜선으로 PLC에 바로 씁니다. 중간에 PC가 없습니다.
4셀 팩은 14.4에서 16.8볼트, 6셀 팩은 21.6에서 25.2볼트가 정상입니다.
(오른쪽 3D는 부품 구성을 그린 그림입니다. 실물 기판 사진이나 3D 모델을 받으면 local/media/pcb.png로 넣습니다. 자동으로 바뀝니다. 왼쪽 표시기의 15.1볼트는 12/21 영상이고, 모듈 값과는 따로 달린 표시기입니다.)`,
`${vd('voltz.mp4', 0, 0, 760, 900, { op: '50% 40%', sp: '×1.5' })}<div class="shB" style="width:760px;background:linear-gradient(180deg,rgba(8,12,19,.88),transparent 30%,transparent 80%,rgba(8,12,19,.8))"></div>${hd('판단', '전압 모듈', '직접 만든 계측기')}
${has('pcb.png') ? vd('pcb.png', 800, 40, 728, 420, { t: '전압 모듈 실물' }) : `<div style="left:800px;top:20px;width:728px;height:440px;perspective:1500px"><div class="mod">${brd(20, 90, 20, 170, 190, '#8E2430', '#C9535F', 'INA226', '전압 측정', chip(18, 14, 60, 26, '#2F8F57') + chip(92, 14, 60, 26, '#2E62B8') + chip(66, 70, 34, 34))}${brd(230, 40, 60, 210, 290, '#141B25', '#4B5B70', 'ESP32', '읽기 · 판정', chip(50, 14, 110, 96, '#A9B4C0') + chip(70, 140, 28, 28) + chip(118, 140, 28, 28) + chip(82, 262, 46, 24, '#A9B4C0'))}${brd(480, 90, 20, 180, 190, '#B98A1E', '#E8C261', 'WIZ550io', '유선 LAN', chip(48, 10, 84, 66, '#A9B4C0') + chip(70, 92, 38, 38))}</div><span class="mut abs" style="right:0;bottom:0;font-size:17px">구성 그림</span></div>`}
<div style="left:800px;top:476px;width:728px;height:190px;display:grid;grid-template-columns:1fr 1fr;gap:8px">${vd('volt_rig.jpg', 0, 0, 360, 190, { op: '50% 62%', cls: 'rel', t: '측정 프로브' })}${vd('volt_box.jpg', 0, 0, 360, 190, { cls: 'rel', t: '모듈 케이스' })}</div>
<div style="left:800px;top:690px;width:728px;border-top:1px solid var(--ln);padding-top:18px;font-size:28px;font-weight:700;line-height:1.75">4셀 <span class="num ok" style="margin-left:16px">14.4 ~ 16.8 V</span><br>6셀 <span class="num ok" style="margin-left:16px">21.6 ~ 25.2 V</span><div class="mut" style="font-size:22px;font-weight:500">PC 없이 랜선 하나로 PLC에 직접 기록</div></div>
<style>.rel{position:relative!important;left:0!important;top:0!important}.mod{position:absolute;left:20px;top:20px;width:680px;height:380px;transform-style:preserve-3d;animation:mod 9s ease-in-out infinite alternate}@keyframes mod{from{transform:rotateX(26deg) rotateY(-9deg)}to{transform:rotateX(16deg) rotateY(9deg)}}.brd{position:absolute;border:2px solid;border-radius:6px;transform:translateZ(var(--z));box-shadow:0 2px 0 #05080c,0 5px 0 #0a0f16,0 34px 40px rgba(0,0,0,.6)}.brd i{position:absolute;border-radius:3px;box-shadow:0 4px 0 rgba(0,0,0,.5)}.brd b{position:absolute;left:0;right:0;bottom:12px;text-align:center;font-size:25px;text-shadow:0 2px 4px #000}.brd small{display:block;font-size:17px;font-weight:500}.brd:nth-child(2) b{bottom:42px}</style>`);

add('불량 전파', 40, 'C', `이제 연결입니다. 방금 비전 1이 뒤집힌 셀을 찾은 그 팩입니다.
R2 앞을 지나가는데, 뚜껑을 덮지 않습니다. 불량이라는 신호가 PLC를 타고 팩보다 먼저 가 있기 때문입니다. 전압도 재지 않습니다.
(클릭) 그리고 R3가 불량 상자에 따로 담습니다.
한 공정이 안 것을 뒤 공정이 다 압니다. 그래서 불량에 뚜껑과 시간을 더 쓰지 않습니다. R2 작업만 한 번에 약 26초입니다.
(26초는 어제 허브에 기록된 R2 작업 시간의 중앙값 25.8초입니다.)`,
`${vd('ngskip.mp4', 0, 0, 1600, 900, { sp: '×4' })}<div class="shB"></div>${hd('연결', '불량이면 덮지 않는다', '비전 1의 판정이 R2 · 전압 · R3까지')}
<div data-s="1" style="left:900px;top:190px;width:640px;height:430px;border:2px solid var(--ng)">${vd('ngbox.mp4', 0, 0, 636, 426, { cls: 'abs', t: 'R3 → 불량 상자', sp: '×2' })}</div>
<div class="st" style="grid-template-columns:repeat(5,1fr)">${[['비전 1', '셀 뒤집힘', 'var(--ng)'], ['R2', '덮지 않음'], ['비전 2', '통과'], ['전압', '재지 않음'], ['R3', '불량 상자', 'var(--ng)']].map(([a, b, c]) => `<div style="${c ? `border-color:${c};color:#fff` : ''}">${a}<small>${b}</small></div>`).join('')}</div>`);

add('다시 넣기', 45, 'C', `셀이 하나 빠진 팩은 버리지 않습니다. 고칠 수 있는 불량이니까요.
R3가 재작업 상자에서 팩을 꺼내 벨트에 올립니다. (클릭) 벨트가 거꾸로 돌아 첫 번째 로봇까지 돌아갑니다. (클릭) R1은 비전 1이 남긴 기록을 보고 빈칸 하나만 채웁니다.
그리고 검사를 처음부터 다시 받습니다. 어제 촬영한 이 팩은 전압이 13.09볼트라 결국 불량으로 갔습니다. 다시 넣은 팩이라고 봐주지 않습니다.
(어제 오후 4시 33분에는 다시 넣은 팩이 GOOD까지 갔습니다. R3 기록 103 → 201 → 101, 약 4분. 그 장면은 영상에 없습니다.)`,
`${[['re1', '① 꺼내기', 'R3가 재작업 상자에서', '×2'], ['re2', '② 되돌리기', '벨트 역방향으로 R1까지', '×6'], ['re3', '③ 채우기', '기록을 보고 빈칸 하나만', '×1.5']].map(([f, a, b, s], i) => `<div data-s="${i}" style="left:${i * 534}px;top:0;width:532px;height:900px">${vd(f + '.mp4', 0, 0, 532, 900, { cls: 'abs', op: ['46% 50%', '50% 50%', '60% 50%'][i], sp: s })}<div class="abs shB" style="background:linear-gradient(0deg,rgba(8,12,19,.96) 14%,transparent 42%)"></div><div class="abs" style="left:40px;bottom:${108}px"><b style="font-size:42px">${a}</b><div style="font-size:25px;color:#C6D0DC;margin-top:6px">${b}</div></div></div>`).join('')}<div style="left:0;top:0;width:1600px;height:250px;background:linear-gradient(180deg,rgba(8,12,19,.94),transparent)"></div>${hd('연결', '고칠 불량은 다시', '셀이 하나 빠진 팩')}
<div data-s="2" style="left:40px;bottom:44px;font-size:24px;color:#C6D0DC">다시 받은 전압 검사 <b class="ng">13.09 V · 불량</b> <span class="mut">재작업 팩도 같은 기준</span></div>`);

add('4셀 ↔ 6셀', 40, 'C', `연결의 마지막은 제품이 바뀔 때입니다. 화면에서 6셀을 고릅니다. 로봇도 벨트도 바꾸지 않았습니다.
(클릭) R2는 6셀 뚜껑을 골라 덮고, 전압 기준도 6셀 값으로 바뀝니다. 22.59볼트. (클릭) 6셀 자리에 담깁니다.
화면에서 한 번 고르면, 뒤에 있는 로봇과 검사가 같이 바뀝니다.
(6셀은 정상 팩으로만 촬영했습니다. 6셀은 칸마다 채워진 것까지 확인하고, 셀 번호는 아직 허브로 보내지 않습니다.)`,
`${vd('hmi6.mp4', 0, 206, 798, 570, { sp: '×1.3' })}${hd('연결', '4셀에서 6셀로', '화면 선택 한 번')}<div style="left:72px;bottom:52px;font-size:28px;font-weight:700">바뀌는 것<span class="k" style="margin-left:20px">셀 수 · 뚜껑 · 전압 기준 · 담는 자리</span></div>
<div data-s="1" style="left:802px;top:0;width:798px;height:448px">${vd('lid6.mp4', 0, 0, 798, 448, { cls: 'abs', t: '6셀 뚜껑을 골라 덮기', sp: '×2' })}</div><div data-s="2" style="left:802px;top:452px;width:798px;height:448px">${vd('box6.mp4', 0, 0, 798, 448, { cls: 'abs', t: '22.59 V · 6셀 GOOD 자리', sp: '×2' })}</div>`);

add('아키텍처', 35, 'C', `이걸 묶은 구조입니다. 아래가 현장입니다. 로봇, 카메라, 전압 모듈이 각자 일하고,
가운데 PLC 다섯 대가 출발과 정지를 정합니다.
(클릭) 허브는 PLC를 읽기만 합니다. 쓰지 않습니다. 그래서 허브나 인터넷이 꺼져도 라인은 멈추지 않게 설계했습니다. 잃는 것은 기록뿐입니다.
이미 돌고 있는 공장에 붙일 때도 같은 방식이면 기존 라인을 건드리지 않습니다.
(허브를 끈 채 팩을 끝까지 보내는 시험을 했는지 확인하고, 안 했으면 "설계했습니다"까지만 말합니다.)`,
`${hd('연결', '아키텍처', 'PLC가 움직이고, 허브는 읽기만')}
${[['현장', 620, [['r1.mp4', '로봇 3대', 'Indy7 · 파이썬', '30% 50%'], ['v1_6p.png', '카메라 4대', '라인 옆 PC에서 판정', '50% 0'], ['volt_rig.jpg', '전압 모듈', 'ESP32 · 직접 제작', '50% 62%']]]].map(([t, y, it]) => it.map(([f, a, b, op], i) => `<div style="left:${72 + i * 494}px;top:${y}px;width:468px;height:200px">${vd(f, 0, 0, 230, 200, { cls: 'abs', op })}<div class="abs" style="left:254px;top:52px"><b style="font-size:33px">${a}</b><div class="mut" style="font-size:21px;margin-top:6px">${b}</div></div></div>`).join('')).join('')}
<div style="left:72px;top:432px;width:1456px;height:112px;background:#12302D;border-top:3px solid var(--c);display:flex;align-items:center;padding:0 36px"><b style="font-size:38px;width:260px">PLC 5대</b><span style="font-size:27px;color:#BFE3DC;word-spacing:6px">셀 투입 → 비전 1 → 뚜껑 · 비전 2 → 전압 → 분류</span><b style="margin-left:auto;font-size:27px">+ HMI</b></div>
<svg style="left:72px;top:544px" width="1456" height="76" fill="none">${[234, 728, 1222].map(x => `<path d="M${x - 16} 4v66M${x + 16} 70V4" stroke="#58BFAE" stroke-width="4" class="fl"/>`).join('')}<text x="1260" y="46" fill="#93A1B3" font-size="21">시작 ↔ 완료</text></svg>
<div data-s="1" style="left:72px;top:226px;width:1456px;height:206px"><div class="abs" style="left:0;top:0;width:900px;height:110px;background:#2C2313;border-top:3px solid var(--r);display:flex;align-items:center;padding:0 36px"><b style="font-size:38px;width:200px">허브</b><span style="font-size:25px;color:#EBD6B0">신호 읽기 · 셀 번호와 팩 연결 · 끊기면 보관</span></div><div class="abs" style="left:996px;top:0;width:460px;height:110px;background:#2C2313;border-top:3px solid var(--r);display:flex;align-items:center;padding:0 32px"><b style="font-size:38px">공용 DB</b><span style="font-size:23px;color:#EBD6B0;margin-left:20px">셀 · 팩 이력</span></div><svg class="abs" style="left:0;top:0" width="1456" height="206" fill="none"><path d="M904 55H990" stroke="#E0AC57" stroke-width="4" class="fl"/><path d="M450 202V114" stroke="#E0AC57" stroke-width="4" class="fl"/><text x="474" y="166" fill="#E0AC57" font-size="23" font-weight="700">읽기만 · 꺼져도 라인은 계속</text></svg></div>
<style>.fl{stroke-dasharray:10 9;animation:fl 1s linear infinite}@keyframes fl{to{stroke-dashoffset:-19}}</style>`);

add('셀 번호', 35, 'R', `세 번째, 기록입니다. 시작은 셀 번호입니다. 셀마다 QR이 붙어 있고, 로봇이 카메라 앞에 들어 읽습니다.
처음에는 같은 셀이 읽혔다 안 읽혔다 했습니다. (클릭) 셀이 둥글어서 집을 때마다 돌아가 있고, QR이 카메라 반대쪽에 가 있었습니다.
(클릭) 그래서 라벨을 1.5센티로 키워 앞뒤로 두 장 붙이고, 그래도 안 보이면 로봇이 셀을 천천히 돌립니다. 뒤에 보이는 장면이 그 동작입니다.`,
`${vd('qr.mp4', 0, 0, 1000, 900, { op: '60% 50%', sp: '×2' })}<div style="left:700px;top:0;width:300px;height:900px;background:linear-gradient(90deg,transparent,var(--bg))"></div><div class="shB" style="width:1000px;background:linear-gradient(180deg,rgba(8,12,19,.92),transparent 34%)"></div>${hd('기록', '셀 번호 읽기', '이력의 시작')}
${vd('qrread.png', 1030, 56, 498, 270, { op: '40% 20%', t: 'R0016-001294 · 읽음' })}
<ul class="ls" style="left:1030px;top:350px;width:498px"><li><span>문제</span><b>같은 셀인데 읽혔다 안 읽혔다</b></li><li data-s="1"><span>원인</span><b>집을 때마다 돌아가는 둥근 셀</b></li><li data-s="2"><span class="k">해결</span><b>앞뒤 두 장, 1.5 cm<br>안 보이면 로봇이 돌려서 다시</b></li></ul>`);

add('팩 이력', 35, 'R', `그 번호가 이렇게 쌓입니다. 어제 허브 화면입니다. 15배속입니다.
2번 팩에 셀 네 개의 번호가 차례로 들어오고, 비전 1, 뚜껑, 비전 2, 전압 15.18볼트, GOOD까지 한 줄로 이어집니다.
위쪽 숫자를 보시면 이벤트 214개가 생겼고 214개가 DB에 저장됐습니다. 빠진 게 없습니다.
(이 화면은 18:40부터 18:44까지입니다. 택트 1,319초는 촬영하느라 쉰 시간이 들어 있어 말하지 않습니다.)`,
`${vd('data.mp4', 72, 210, 1456, 659)}${hd('기록', '팩 하나, 한 줄', '셀 4개 → 검사 → 전압 → 판정 · ×15')}<div style="right:72px;top:66px;text-align:right"><b class="big num k" style="font-size:84px">214 / 214</b><div class="mut" style="font-size:22px;margin-top:6px">생긴 이벤트 / DB 저장</div></div>`);

const X = [90, 560, 1050];
add('역추적', 50, 'R', `그럼 이 기록으로 뭘 할 수 있을까요. 방금 그 2번 팩, 정상 판정입니다. 이 안의 A칸 셀에 나중에 문제가 생겼다고 해 보겠습니다.
(클릭) 셀 번호로 앞 공정 기록을 찾으면, 같은 박스 PA-28에 담겨 온 셀이 네 개입니다.
(클릭) 그중 하나, 001297은 1번 팩에 들어 있습니다. 그 팩은 어제 전압 14.29볼트로 불량 처리된 팩입니다.
(클릭) 그러면 확인할 것은 팩 전체가 아니라 셀 네 개입니다.
이건 지어낸 예가 아니라 어제 저희 DB에 남은 기록입니다. 문제가 생겼다는 가정만 가정입니다.
(12/22 18:44 화면 기준입니다. 뒤에 촬영한 팩에서 셀을 다시 썼습니다. 셀 박스와 3,690 mV는 2A 디지털 트윈 값입니다. 001290과 001301이 다른 팩에 들어갔는지는 DB에서 아직 조회하지 않았습니다. 발표 전에 확인합니다.)`,
`${hd('기록', '셀 하나에서 거꾸로', '정상 출하한 팩의 셀에 문제가 생겼다면')}
<svg style="left:0;top:0" width="1600" height="900" fill="none"><g data-s="1"><path d="M1050 368C960 368 960 497 880 497" stroke="#F0616D" stroke-width="5"/></g><g data-s="2"><path d="M560 555C495 555 495 368 430 368" stroke="#E0AC57" stroke-width="5"/></g></svg>
<div style="left:1050px;top:240px;width:478px;border-top:3px solid var(--ok);padding-top:18px"><div style="display:flex;align-items:baseline"><b style="font-size:50px">2번 팩</b><b class="ok" style="margin-left:auto;font-size:34px">GOOD · 15.18 V</b></div>${[['A', '001294'], ['B', '001201'], ['C', '000597'], ['D', '001274']].map(([k, n], i) => `<div style="display:flex;padding:15px 12px;font-size:30px;border-bottom:1px solid var(--ln);${i ? 'color:#93A1B3' : 'background:rgba(240,97,109,.16);font-weight:800'}"><span style="width:70px">${k}</span><span class="num">R0016-${n}</span>${i ? '' : '<span class="ng" style="margin-left:auto;font-size:23px">문제 셀 (가정)</span>'}</div>`).join('')}</div>
<div data-s="1" style="left:560px;top:290px;width:320px;border-top:3px solid var(--r);padding-top:16px"><div class="mut" style="font-size:22px">같은 박스</div><b style="font-size:46px">PA-28</b>${['001290', '001294', '001297', '001301'].map(n => `<div class="num" style="font-size:28px;padding:9px 0;border-bottom:1px solid var(--ln);${n === '001294' ? 'color:var(--ng);font-weight:800' : ''}">R0016-${n}</div>`).join('')}</div>
<div data-s="2" style="left:72px;top:290px;width:358px;border-top:3px solid var(--ng);padding-top:16px"><div class="mut" style="font-size:22px">001297이 든 팩</div><b style="font-size:46px">1번 팩</b><div class="ng" style="font-size:30px;font-weight:800;margin-top:8px">14.29 V · 불량</div><div class="mut" style="font-size:23px;margin-top:8px">이미 불량 상자에</div></div>
<div data-s="3" style="left:72px;right:72px;top:680px;border-top:2px solid #55657A;padding-top:22px;display:flex;align-items:baseline;gap:40px"><span style="font-size:32px;color:#C6D0DC">확인할 것</span><b class="big k" style="font-size:112px">셀 4개</b><span style="font-size:30px;color:#C6D0DC">전체 팩 회수가 아니라 같은 박스만</span></div>
<div class="src">셀 · 팩 · 전압: 12/22 18:44 허브 기록 · 박스: 2A 디지털 트윈 · 문제 발생은 가정</div>`, { todo: 1 });

add('실물 시연', 120, '', `이제 실물로 보여드리겠습니다. 정상 팩 하나, 셀을 뒤집은 팩 하나를 차례로 보냅니다.
정상 팩은 GOOD 상자까지, 불량 팩은 뚜껑을 덮지 않고 불량 상자로 갑니다. 끝나면 방금 만든 팩의 이력을 엽니다.
(앞 팩이 상자에 들어간 뒤에 다음 팩을 올립니다. R1은 4셀에 136 ~ 191초가 걸리니 발표 시작 때 미리 올려 둡니다.)
(멈추면 30초 기다리고, 안 풀리면 "시연 영상"을 누릅니다. 담당: 투입 __ / HMI __ / 화면 __ / 설명 __)`,
`${vd('box6.mp4', 0, 0, 1600, 900)}<div class="shL"></div>${hd('시연', '실물 시연')}<button class="bk" data-go="부록 · 시연 영상">시연 영상</button><ol class="ls" style="left:72px;top:290px;width:760px">${[['정상 팩', '투입 → GOOD 상자', 'ok'], ['셀을 뒤집은 팩', '비전 1 → 뚜껑 없이 불량 상자', 'ng'], ['방금 만든 팩', '셀 번호 · 검사 · 전압 이력', 'k']].map(([a, b, c], i) => `<li class="R" style="padding:30px 0;display:flex;align-items:center;gap:30px"><b class="${c} big" style="font-size:72px;width:60px">${i + 1}</b><div><b style="font-size:42px">${a}</b><span style="font-size:26px;color:#C6D0DC">${b}</span></div></li>`).join('')}</ol>`, { todo: 1 });

const rows = [['셀 두 개 뒤집힘', '비전 1', '불량 상자'], ['뚜껑 들뜸', '비전 2', '불량 상자'], ['셀 하나 빠짐', '비전 1', '재작업 상자'], ['전압 낮음 · 13.09 V', '전압 모듈', '불량 상자']];
add('결과', 40, '', `결과입니다. 어제 촬영한 다섯 가지 경우 기준입니다.
4셀 팩과 6셀 팩이 모두 끝까지 가서 GOOD 판정을 받았습니다.
일부러 만든 불량 세 가지는 모두 해당 검사에서 걸렸습니다. 전압이 낮은 팩은 일부러 만든 게 아니라 실제로 걸린 것입니다.
한 번씩 확인한 것이라 비율로 말하지는 않겠습니다. 다음에 할 일이 바로 이 횟수를 늘리는 것입니다.
(시간은 허브 기록입니다: R2 25.8초, R3 26.9초, 비전 1 0.2초, 비전 2 0.4초. R1은 셀 4개에 136 ~ 191초로 가장 느립니다.)`,
`${hd('결과', '12월 22일 실물 운전')}
<div style="left:72px;top:190px;width:600px"><div class="mut" style="font-size:23px">끝까지 간 정상 팩</div>${[['4셀', '15.18 V'], ['6셀', '22.59 V']].map(([a, v]) => `<div style="border-top:1px solid var(--ln);display:flex;align-items:baseline;padding:14px 0"><b style="font-size:44px">${a}</b><b class="big num ok" style="font-size:92px;margin-left:auto;letter-spacing:-4px">${v}</b></div>`).join('')}</div>
<div style="left:760px;top:190px;width:768px"><div class="mut" style="font-size:23px">걸러낸 불량</div>${rows.map(([a, b, c], i) => `<div style="border-top:1px solid var(--ln);display:grid;grid-template-columns:330px 190px 1fr;padding:11px 0;font-size:26px"><b>${a}</b><span class="J k">${b}</span><span class="${c[0] === '재' ? 'R k' : 'ng'}" style="font-weight:700">${c}</span></div>`).join('')}<div class="mut" style="font-size:19px;border-top:1px solid var(--ln);padding-top:10px">경우마다 한 번씩 확인</div></div>
<div style="left:72px;top:560px;width:1456px"><div class="mut" style="font-size:23px;border-top:2px solid #55657A;padding-top:20px">공정별 작업 시간</div>${[['R1 셀 4개', 163, '136 ~ 191초', 'var(--ng)'], ['R3 분류', 26.9, '26.9초', '#8FA3BA'], ['R2 뚜껑', 25.8, '25.8초', '#8FA3BA'], ['비전 1 · 2', 1.2, '0.2초 · 0.4초', '#8FA3BA']].map(([a, v, t, c]) => `<div style="display:grid;grid-template-columns:200px 1fr;align-items:center;height:50px;font-size:25px"><b>${a}</b><div style="display:flex;align-items:center;gap:18px"><i style="height:24px;width:${v / 163 * 980}px;background:${c}"></i><span class="num">${t}</span></div></div>`).join('')}</div>
<div class="src">허브 기록 · R1은 12/21 하우징별 기록, 막대는 가운데 값</div>`);

add('적용', 60, '', `그래서, 이게 현장에 가면 무엇이 되느냐입니다. 저희가 해 본 것을 그대로 가져갈 수 있는 형태로 정리했습니다.
하나, 사람이 눈으로 보는 검사 자리에 카메라와 PC 한 대를 붙입니다. 저희는 사진 163장으로 셀 검사 AI를 만들었습니다. 해농이 불량률을 77.5% 줄인 것이 이 단계입니다.
(클릭) 둘, 지금 있는 PLC를 그대로 두고 읽기만 해서 제품 이력을 만듭니다. 라인을 세우지 않고 시작할 수 있습니다.
(클릭) 셋, 판정을 다음 설비에 넘깁니다. 불량에 작업을 더 하지 않고, 고칠 것은 돌려보내고, 제품이 바뀌면 같이 바뀝니다.
(클릭) 자동화 라인이 지능화 라인이 되는 순서도 이 순서라고 생각합니다. 보고, 남기고, 잇는 것입니다.
(오른쪽 숫자는 앞에 나온 다른 공장의 발표 값입니다. 저희가 그만큼 개선했다거나 보장한다는 말은 하지 않습니다. "이런 공장들이 이만큼 얻은 자리"라고 말합니다.)`,
`${hd('적용', '현장에 가져갈 것', '지금 있는 자동화 라인에 붙이는 순서')}
<div class="mut" style="left:560px;top:216px;font-size:21px">저희가 해 본 것</div><div class="mut" style="left:1130px;top:216px;font-size:21px">먼저 한 공장이 얻은 것</div>
${[['J', '검사 자리에 눈을', '카메라 + 라인 옆 PC', '사진 163장으로 셀 검사 AI<br>4셀 · 6셀을 같은 카메라로', '−77.5%', '불량률 · 해농'], ['R', 'PLC에서 이력을', '읽기만, 라인은 그대로', '이벤트 214개 중 214개 저장<br>셀 하나에서 다른 팩까지 추적', '−33%', '제조 비용 · CATL 리양'], ['C', '판정을 다음 설비로', '불량은 건너뛰고, 고칠 것은 되돌리고', '불량이면 R2 26초를 쓰지 않음<br>화면 선택으로 4셀 ↔ 6셀', '−90%', '검사 시간 · 아산성우하이텍']].map(([c, a, b, d, n, l], i) => `<div class="${c}"${i ? ` data-s="${i}"` : ''} style="left:72px;top:${256 + i * 168}px;width:1456px;height:168px;border-top:1px solid var(--ln)"><b class="abs big k" style="left:0;top:36px;font-size:66px">${i + 1}</b><div class="abs" style="left:74px;top:34px"><b style="font-size:38px;letter-spacing:-1px">${a}</b><div class="mut" style="font-size:22px;margin-top:6px">${b}</div></div><div class="abs" style="left:488px;top:40px;font-size:26px;line-height:1.6">${d}</div><div class="abs" style="left:1058px;top:28px"><span class="big num k" style="font-size:84px">${n}</span><div style="font-size:21px;margin-top:8px">${l}</div></div></div>`).join('')}
<div data-s="3" style="left:72px;right:72px;top:762px;border-top:2px solid #55657A;padding-top:20px;font-size:36px;font-weight:800;display:flex;align-items:center;gap:26px"><span class="mut">자동화</span><span class="mut">→</span><span class="J k">보고</span><span class="mut">→</span><span class="R k">남기고</span><span class="mut">→</span><span class="C k">잇고</span><span class="mut">→</span><span>지능화</span></div>
<div class="src">오른쪽 값은 각 기관이 발표한 해당 공장의 개선율</div>`);

add('NEXT', 30, '', `다음에 할 일입니다. 첫째, 횟수입니다. 불량마다 한 번이 아니라 수십 번 돌려서 검출률을 숫자로 만들겠습니다.
둘째, 제일 느린 R1입니다. 셀 네 개에 2분에서 3분이 걸립니다. 이걸 줄여야 라인이 빨라집니다.
셋째, 쌓인 데이터로 미리 거르기입니다. 셀 값을 조립 전에 보면 전압이 낮을 팩을 만들기 전에 알 수 있습니다.
(인원 · 기간은 v11과 같은 어림값입니다.)`,
`${hd('다음', 'NEXT')}
${[['횟수를 숫자로', '불량마다 한 번 확인', '종류별 반복 시험 → 검출률', ''], ['가장 느린 R1', '셀 4개에 136 ~ 191초', '동작 · QR 판독 시간 줄이기', ''], ['만들기 전에 거르기', '전압은 조립한 뒤에 앎', '셀 값으로 팩 전압 예측', '2명 · 4 ~ 6주'], ['주문 생산', '화면에서 사람이 4셀 · 6셀 선택', '주문 → 작업 지시 → 자동 전환', '2명 · 3주']].map(([a, b, c, d], i) => `<div style="left:72px;top:${190 + i * 160}px;width:1456px;height:160px;border-top:1px solid var(--ln)"><b class="abs" style="left:0;top:48px;font-size:42px;letter-spacing:-1px">${a}</b><div class="abs mut" style="left:460px;top:56px;font-size:27px">${b}</div><div class="abs" style="left:880px;top:54px;font-size:30px;font-weight:700">${c}</div><div class="abs mut" style="right:0;top:58px;font-size:23px">${d}</div></div>`).join('')}<div class="src">인원 · 기간은 지금 팀 속도로 어림한 값</div>`);

add('정리', 25, '', `정리하겠습니다. 제조가 가는 방향은 판단, 연결, 기록이었습니다.
저희는 셀과 뚜껑을 보는 AI로, 한 라인으로 묶은 로봇과 PLC로, 셀까지 거슬러 가는 이력으로 그 세 가지를 직접 해 봤습니다.
교육장의 작은 라인이지만, 처음부터 끝까지 붙여 본 사람들이 저희 2조입니다.`,
`${hd('정리', '세 단어, 한 라인')}
${KW.map(([a, c], k) => `<div class="${c}" style="left:72px;top:${190 + k * 218}px;width:1456px;height:204px;border-top:1px solid var(--ln)"><b class="abs k" style="left:0;top:34px;font-size:112px;font-weight:900;letter-spacing:-6px;line-height:1.1">${a}</b><div class="abs" style="left:330px;top:44px;font-size:33px;font-weight:700;line-height:1.6">${['뒤집힌 셀, 빠진 셀, 들뜬 뚜껑을 찾는 눈<br>삐뚤게 놓인 뚜껑을 집는 로봇', '불량이면 덮지 않고, 빠졌으면 되돌리는 라인<br>화면 한 번에 4셀에서 6셀로', '셀 번호부터 판정까지 한 줄<br>셀 하나에서 같은 박스, 다른 팩까지'][k]}</div>${vd(['lidB.mp4', 'ngskip.mp4', 'data.mp4'][k], 1136, 10, 320, 184, { cls: 'abs', op: k === 2 ? '0 60%' : '50% 50%' })}</div>`).join('')}`);

add('감사합니다', 10, '', `지금까지 2조 CellPacktory였습니다. 들어주셔서 감사합니다.`,
`${vd('cover.mp4', 0, 0, 1600, 900)}<div class="shL"></div><div class="big" style="left:72px;top:330px;font-size:130px">감사합니다</div><div style="left:78px;top:490px;font-size:42px;color:#C6D0DC">Q &amp; A</div><img src="${logo}" alt="CellPacktory" style="left:70px;top:760px;width:320px">`);

add('부록 · 시연 영상', 0, '', `시연이 멈췄을 때만 엽니다. 전체 7분 27초라, 필요한 장면만 아래 버튼으로 바로 갑니다. 끝나면 오른쪽 위 "결과로"를 누릅니다.`,
`<button class="bk" style="top:18px;z-index:3" data-go="결과">결과로</button><div style="left:72px;top:18px;z-index:3;display:flex;gap:10px">${[['정상 팩', 30], ['뒤집힌 셀', 206], ['들뜬 뚜껑', 249], ['빠진 셀 · 재투입', 289], ['6셀', 380]].map(([t, s]) => `<button class="sk" data-t="${s}">${t}</button>`).join('')}</div>${!ONE && has('demo.mp4') ? `<video id="demo" src="${src('demo.mp4')}" muted playsinline controls style="left:84px;top:84px;width:1432px;height:806px;background:#000"></video>` : `<div class="mut" style="left:72px;top:400px;font-size:30px">시연 영상은 폴더판(cellpacktory-v12.html)에서만 재생</div>`}<style>.sk{border:1.5px solid #55657A;padding:10px 18px;font-size:19px}.sk:hover{background:#1B2635}</style>`, { app: 'A0' });

add('부록 · 출처', 0, '', '', `${hd('부록', '출처')}<table style="top:180px"><tr><th style="width:760px">내용</th><th>자료</th></tr>${[['한국 로봇 밀도 1,066대, 세계 1위 (제조업 1만 명당, 2025)', 'IFR 2026. 11. 12'], ['중소 제조기업 AI 전환율 1% 수준 → 2030년 10%', '중소벤처기업부 · 서울경제 2026. 10. 29'], ['로봇 트렌드 ① AI와 자율성 ② IT · OT 융합', 'IFR Top 5 Global Robotics Trends 2026'], ['배터리 여권 2027. 02. 18 (전기차 · LMT · 산업용 2 kWh 초과)', 'EU 배터리 규정 2023/1542 제77조'], ['해농 AI 비전검사: 불량률 −77.5%, 검사 시간 −86%, 생산효율 +47.6%', '중소벤처기업부 성과공유회 · 뉴스1, 인공지능신문 2026. 11. 19'], ['아산성우하이텍 전기차 배터리 무인 자율제조: 품질검사시간 −90%', '산업통상부 · ZDNet Korea 2026. 08. 04'], ['CATL 리양: 품질 결함 −99%, 제조 비용 −33%, 생산 +320%', '세계경제포럼 등대공장 · PR Newswire 2023. 12. 14'], ['AI 도입 사업장 42곳: 생산성 +30.1%, 불량률 −15.5%', '산업통상부 · ZDNet Korea 2026. 08. 04'], ['라인 영상 · 판정 사진 · 허브 화면', '12/22 촬영 (전압 표시기 영상만 12/21)']].map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</table>`, { app: 'A1' });

// 브라우저에서 도는 코드: 여정 장의 진행 막대, 시연 영상 바로 가기
const client = cues => {
  document.querySelectorAll('.vd video,.vd img').forEach(e => e.addEventListener('error', () => { const t = document.createElement('span'); t.textContent = '영상 자리: ' + e.getAttribute('src').split('/').pop(); t.style.cssText = 'position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);font-size:20px;color:#93A1B3'; e.replaceWith(t); }));
  const v = document.getElementById('jr'), st = document.querySelectorAll('#jst>div'), sp = document.getElementById('jsp');
  if (v) v.addEventListener('timeupdate', () => { const c = cues.filter(c => v.currentTime >= c[0] - .05).pop() || cues[0]; if (!c) return; st.forEach((e, i) => { e.classList.toggle('dn', i < c[1]); e.classList.toggle('nw', i === c[1]); }); sp.textContent = '×' + c[2]; });
  const d = document.getElementById('demo'); if (d) d.addEventListener('click', e => e.stopPropagation());
  document.querySelectorAll('.sk').forEach(b => b.onclick = e => { e.stopPropagation(); if (d) { d.currentTime = +b.dataset.t; d.play(); } });
};
return { slides, client };
};
