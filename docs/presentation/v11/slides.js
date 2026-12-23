// 장표 내용. 순서 = 발표 순서. 노트 = 발표 대본 (발표자가 쓴 말 바탕, 괄호 안은 말하지 않는 메모)
module.exports = ({ P, C, TEAM, LOGO, LOGOD, INST, ft, todo, v1, img, mpic, map, parts }) => {
const { ic, ig, bot, scene, commits, line: L } = parts;
// 로고 · 실물 사진은 local/media에만 있다 (공개판에서는 빈 값 → 아이콘이나 빈 자리)
const IFR = mpic('ifr_logo.png'), MSS = mpic('mss_logo.svg'), INDY = mpic('indy7.png'), NMK = mpic('neuromeka_logo.png'), QRI = mpic('qr_ids.jpg'), R2P = mpic('p_r2.jpg'), VBOX = mpic('pcb.png') || mpic('volt_box.jpg'), PCB3 = mpic('pcb.png'), VREAL = mpic('pcb_real.jpg') || mpic('volt_box.jpg'), VRIG = mpic('volt_rig.jpg'), TRAY = mpic('r1_tray.jpg');
const slides = [], add = (title, sec, notes, html, o = {}) => slides.push({ title, sec, notes, html, ...o });
const SEC = { 1: '01 배경', 2: '02 시스템', 3: '03 구현', 4: '04 시연', 5: '05 결과 · 과제' };
const ABL = { '아키텍처': '연결', '데이터 흐름': '연결', '설계 이유': '연결', '비전 구성': '판단', '셀 검사 AI': '판단', '뚜껑 찾기 AI': '판단', '화면': '기록', '실물 시연': '판단 · 연결 · 기록', '역추적': '기록', 'QR 판독': '기록', '뚜껑 각도': '판단', '카메라 색': '판단', '늦은 재개': '연결' };
const head = (s, t, sub = '') => `<div class="hdr${s === '부록' ? '' : ' one'}"><em>${SEC[s] || s}${ABL[t] ? `<i>역량 · ${ABL[t]}</i>` : ''}</em><h1>${t}</h1>${s === '부록' ? `<p>${sub}</p>` : ''}</div>`;   // 본문 장은 제목만. sub는 말로 할 문장이라 화면에 안 쓴다
const G = '#22B573', N = '#13325A', R = '#E23B4E', Y = '#F4B92D', B = '#3E84D6';
const wire = (d, c, k = 0, base = '#C3CEDC', w = 4, f = w + 3) => `<path d="${d}" stroke="${base}" stroke-width="${w}"/><path class="flow d${k % 4}" pathLength="100" d="${d}" stroke="${c}" stroke-width="${f}"/>`;
const both = (d, c, k = 0, base = '#C3CEDC', w = 5) => `<path d="${d}" stroke="${base}" stroke-width="${w}"/><path class="bf d${k % 3}" pathLength="100" d="${d}" stroke="${c}" stroke-width="${w + 4}"/>`;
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
${ft('cover', 800, 140, 728, 420, '', '') || scene(800, 140, 728, 420, { k: .82, pan: 1 })}
<div style="left:72px;top:640px;width:1456px;display:grid;grid-template-columns:130px 1fr;row-gap:13px;font-size:24px">${[['프로젝트명', 'CellPacktory'], ['구성', 'Indy7 로봇 3대 · PLC 5대 · 비전 4개 · 전압 측정 · 허브 · 공용 DB'], ['팀원', TEAM.map(m => m.name ? m.name + (m.lead ? ' (팀장)' : '') : todo('이름')).join(' · ')], ['발표', '2026. 12. 23']].map(([a, b]) => `<b style="color:#7DD3FC">${a}</b><span>${b}</span>`).join('')}</div>`, { dark: 1, todo: 1 });

// ───────── 목차 (2A 덱의 틀)
const step3 = (y, h, t, s, i, c = '#94A3B8') => `<g transform="translate(0 ${y})"><rect width="500" height="${h}" rx="12" fill="#fff" stroke="#C3CEDC" stroke-width="1.5"/><rect width="8" height="${h}" rx="4" fill="${c}"/>${txt(32, h / 2 - 8, t, 30, { a: 'start', w: 800 })}${txt(32, h / 2 + 28, s, 20, { a: 'start', w: 400, c: '#5B6B80' })}${ig(i, 410, h / 2 - 32, 64, '#64748B')}</g>`;
add('목차', 25, `이번 프로젝트는 2조가 두 팀으로 나눠 만든 디지털 트윈과 이어지는 실물 공정입니다. (한 문장만. 길게 하지 않습니다.)
(클릭) 우선 지금 제조가 어디로 가고 있고 거기에 어떤 역량이 필요한지 배경을 설명드리고,
이후 그 역량을 담으려고 어떤 시스템을 구축했는지, 어떻게 구현했는지 말씀드리겠습니다.
그리고 전체를 묶어서 시연으로 보여드린 뒤, 결과와 앞으로 남아 있는 과제들을 말씀드리려고 합니다.
그럼 시작하겠습니다.`,
`${head('AGENDA', '목차', '2조가 만든 배터리 공정 가운데, 실물로 만든 팩 라인을 발표합니다.')}
<div class="card" style="left:72px;top:178px;width:720px;height:664px"><img src="${LOGOD}" alt="CellPacktory" style="position:absolute;left:28px;top:20px;height:58px">
<svg viewBox="0 0 660 540" width="660" height="540" style="position:absolute;left:30px;top:100px" fill="none">${step3(0, 136, '셀 검사 · 분류', '디지털 트윈', 'test')}<rect x="322" y="8" width="170" height="120" rx="8" fill="#fff"/><clipPath id="ag1"><rect x="322" y="8" width="170" height="120" rx="8"/></clipPath><image href="${img('twin2a')}" x="322" y="8" width="170" height="127.5" preserveAspectRatio="xMidYMid slice" clip-path="url(#ag1)"/>${step3(366, 136, '팩 보관 · 출하', '디지털 트윈', 'store')}
<rect y="183" width="500" height="136" rx="12" fill="#0B1F3A"/><rect y="183" width="8" height="136" rx="4" fill="#38BDF8"/>${txt(32, 243, '팩 조립 · 검사', 32, { a: 'start', w: 800, c: '#fff' })}${txt(32, 279, '실물 라인', 20, { a: 'start', w: 400, c: '#C7D6E6' })}${TRAY ? `<clipPath id="ag2"><rect x="322" y="191" width="170" height="120" rx="8"/></clipPath><image href="${TRAY}" x="322" y="191" width="170" height="127.5" preserveAspectRatio="xMidYMid slice" clip-path="url(#ag2)"/>` : ig('robot', 404, 216, 72, '#38BDF8')}
${wire('M407 130V189', G, 0, '#13325A', 5)}<rect x="290" y="145" width="104" height="29" rx="14.5" fill="#E9F9F1"/>${txt(342, 166, '검사한 셀', 18, { c: '#15803D' })}${wire('M250 321V364', '#38BDF8', 1, '#13325A', 3)}
<rect x="552" width="108" height="502" rx="12" fill="#F0FDFA" stroke="#5EEAD4" stroke-width="1.5"/>${ig('db', 578, 196, 56, '#0F766E')}${txt(606, 286, '공용 DB', 21, { c: '#0F766E' })}${[68, 251, 434].map((y, i) => both(`M503 ${y}H549`, '#0F766E', i, '#99D5CC', 5)).join('')}</svg></div>
<ul class="ag" data-s="1">${[['배경', '배경', '#0B1F3A'], ['시스템', '공정', '#0284C7'], ['구현', '비전 구성', '#0F766E'], ['시연', '실물 시연', '#15803D'], ['결과 · 과제', '결과', '#D97706']].map(([a, go, c], i) => `<li data-go="${go}" style="--c:${c}"><b>0${i + 1}</b>${a}</li>`).join('')}</ul>`);

// ───────── 01 배경
add('배경', 45, `배경입니다.
저희가 지금 듣는 교육이 어째서 지원을 받고 있을까, 생각해 봤습니다.
(클릭) 한국은 로봇 밀도 세계 1위의 제조 국가입니다. 정해진 동작을 되풀이하는 자동화는 이미 충분히 했습니다.
(클릭) 하지만 AI와 로봇 기술이 도약하는 지금, 제조는 자동화를 넘어 지능화로 가고 있습니다. 보고 판단해서 움직이는 로봇입니다. 그런데 중소 제조기업 백 곳 중 AI를 쓰는 곳은 한 곳뿐입니다.
(클릭) 정부는 2030년까지 10%로 올리겠다고 했고, 5조 원 이상을 씁니다. 중소기업 현장에도 지능화를 넣겠다는 흐름입니다.
그러면 그 현장에 필요한 역량은 무엇일까, 찾아봤습니다.
(질문 대비: 1,066대는 제조업 전체, 1%는 중소 제조기업입니다. 대상이 달라서 두 숫자를 나눠서 비교하지는 않습니다.)`,
`${head(1, '배경', '로봇은 이미 가장 많습니다. 다음 과제는 로봇에 판단을 넣는 일입니다.')}
<div data-pack="0-1" style="left:72px;top:200px;width:1456px;height:600px;text-align:center"><div class="rw" style="--i:0"><div class="card" style="display:inline-block;padding:44px 70px;margin-top:30px"><img src="${INST}" alt="교육 기관" style="height:110px;display:block"></div></div><div class="rw" style="--i:1;font-size:52px;font-weight:800;margin-top:46px;letter-spacing:-1px">AI 융합 DX 마스터 클래스</div><div style="display:flex;justify-content:center;gap:26px;margin-top:44px">${[['robot', '로봇'], ['plc', 'PLC'], ['cam', '비전 AI'], ['cloud', '엣지 · DX']].map(([i, t], k) => `<div class="card rw" style="--i:${2 + k * .5};width:200px;padding:22px 0 18px;color:${N}">${ic(i, 60, 'margin:0 auto 8px')}<b style="font-size:25px">${t}</b></div>`).join('')}</div></div>
<div data-s="1" class="card" style="left:72px;top:180px;width:600px;height:656px"><b class="abs" style="left:40px;top:22px;font-size:84px;font-weight:900;letter-spacing:-4px;line-height:1.2;color:${N}">자동화</b>
<svg class="abs" viewBox="0 0 520 200" style="left:40px;top:158px;width:520px;height:200px" fill="none"><rect y="172" width="520" height="12" rx="6" fill="#9FB0C3"/>${[40, 200, 360].map(x => `<rect x="${x}" y="128" width="62" height="44" rx="7" fill="#fff" stroke="#64748B" stroke-width="3"/>`).join('')}${[0, 160, 320].map(x => ig('robot', 26 + x, 10, 92, '#64748B')).join('')}${[0, 160].map(x => `<path d="M${124 + x} 60H${174 + x}M${162 + x} 48l12 12-12 12" stroke="#9FB0C3" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>`).join('')}</svg>
<div class="abs num" style="left:40px;top:396px;font-size:116px;font-weight:900;letter-spacing:-5px;line-height:1.15"><span data-count="1066" data-at="1"></span><small style="font-size:40px;letter-spacing:0;margin-left:10px">대</small></div><div class="abs" style="left:44px;top:536px;font-size:26px">직원 1만 명당 산업용 로봇</div><b class="abs" style="left:44px;top:578px;font-size:40px;color:${N}">세계 1위</b>${IFR ? `<span class="abs lgc" style="right:30px;bottom:24px"><img alt="IFR" src="${IFR}" style="height:58px"></span>` : ''}</div>
${svg(676, 440, 148, 120, `<g data-s="2"><path d="M8 38H86V8l56 52-56 52V82H8Z" fill="${G}"/></g>`)}
<div data-s="2" class="card" style="left:828px;top:180px;width:700px;height:656px;border:4px solid ${G}"><b class="abs" style="left:40px;top:18px;font-size:84px;font-weight:900;letter-spacing:-4px;line-height:1.2;color:#15803D">지능화</b>
<svg class="abs" viewBox="0 0 620 200" style="left:36px;top:154px;width:620px;height:200px" fill="none"><rect y="172" width="620" height="12" rx="6" fill="#9FB0C3"/>${ig('cam', 40, 0, 76, '#15803D')}<path d="M78 66 18 170H138Z" fill="${G}" opacity=".2"/><rect x="47" y="128" width="62" height="44" rx="7" fill="#fff" stroke="${R}" stroke-width="4"/><path d="M66 138l24 24M90 138l-24 24" stroke="${R}" stroke-width="5"/>${wire('M150 92H232', G, 0, '#9FD8BC', 5)}<rect x="240" y="56" width="132" height="72" rx="14" fill="#15803D"/>${txt(306, 102, '판단', 32, { c: '#fff', w: 900 })}${wire('M380 78C420 60 430 50 470 48', G, 1, '#9FD8BC', 5)}${wire('M380 106C420 124 430 134 456 146', R, 2, '#F0B4B4', 5)}${ig('robot', 486, 0, 92, '#15803D')}<rect x="470" y="128" width="62" height="44" rx="7" fill="#FEF2F2" stroke="${R}" stroke-width="3"/>${txt(548, 160, '따로', 22, { a: 'start', c: '#B91C1C' })}</svg>
<div class="abs num" style="left:40px;top:388px;font-size:116px;font-weight:900;letter-spacing:-5px;line-height:1.15;color:${G}">1<small style="font-size:64px">%</small></div><div class="abs" style="left:214px;top:404px;font-size:24px">AI를 쓰는 중소 제조기업</div><div class="wf abs" style="left:214px;top:444px">${Array.from({ length: 100 }, (_, i) => `<i style="--d:${(i % 20 + Math.floor(i / 20)) * 24}ms;--j:${i - 80}"${i === 80 ? ' class="one"' : i > 80 && i < 90 ? ' class="tg"' : ''}></i>`).join('')}</div>
<div data-s="3" class="abs" style="left:44px;right:44px;top:560px;border-top:1px solid #E2E8F0;padding-top:12px;display:flex;align-items:baseline;gap:12px;font-size:22px"><b style="font-size:46px;color:${G}" class="num">10%</b><span class="mut">2030년 정부 목표</span><b style="font-size:46px;margin-left:34px" class="num">5조 원</b><span class="mut">이상 투자</span></div>${MSS ? `<img class="abs" alt="중소벤처기업부" src="${MSS}" style="right:30px;top:34px;height:36px">` : ''}</div>
<style>.lgc{background:var(--nv);border-radius:10px;padding:4px 10px}
.wf{display:grid;grid-template-columns:repeat(20,17px);gap:4px}.wf i{width:17px;height:17px;border-radius:4px;background:#E2E8F0;opacity:0;transform:scale(.3);transition:opacity .3s,transform .3s,background .5s,outline-color .5s;outline:2px dashed transparent;outline-offset:-2px}
.slide.k2 .wf i{opacity:1;transform:none;transition-delay:var(--d)}.slide.k2 .wf i.one{background:${G};animation:one 1.3s 1.2s both}.slide.k3 .wf i.tg{background:#C9F0DC;outline-color:${G};transition-delay:calc(var(--j) * 90ms)}body.all .wf i{opacity:1;transform:none}
@keyframes one{0%{background:#E2E8F0}35%{background:${G};transform:scale(1.7);box-shadow:0 0 0 0 rgba(34,181,115,.7)}100%{background:${G};transform:none;box-shadow:0 0 0 18px rgba(34,181,115,0)}}</style>
<div class="src" data-s="1">로봇: IFR, 2025년 값 (제조업) · AI: 중소벤처기업부 발표, 서울경제 2026. 10. 29</div>`, { steps: 3 });

// 발표 전체를 잇는 세 쌍: 트렌드 → 역량. 설계 방향, 결과, 정리 장이 같은 순서와 색을 쓴다
// 색은 채도를 낮춘 세 가지만 (통통 튀지 않게). 결과 · 정리 장도 같은 색을 쓴다
const TR3 = [['판단', 'cam', '#1D5F99', '보고 판단하는 로봇'], ['연결', 'plc', '#1E6F66', '종류가 바뀌어도 도는 라인'], ['기록', 'trace', '#8F5B1A', '이력이 따라다니는 제품']];
const TV = [['생산성 +30%', 'AI 성과 사업장 42곳', 'IFR 2026 트렌드 ① AI와 자율성'], ['193억 원', '울산 다차종 생산 라인', 'IFR 2026 트렌드 ② IT · OT 연결'], ['2027. 02. 18', 'EU 배터리 여권', 'EU 배터리 규정 제77조']];
const EU = (h = 40) => `<svg viewBox="0 0 30 20" height="${h}" style="display:block;border-radius:3px"><rect width="30" height="20" fill="#003399"/>${Array.from({ length: 12 }, (_, i) => `<circle cx="${(15 + 6 * Math.sin(i * Math.PI / 6)).toFixed(2)}" cy="${(10 - 6 * Math.cos(i * Math.PI / 6)).toFixed(2)}" r=".9" fill="#FFCC00"/>`).join('')}</svg>`;
// 트렌드 카드 위 그림: 저희 라인이 아니라 흐름을 설명하는 그림
const qr = (x, y, s, c = '#0F172A') => `<g transform="translate(${x} ${y}) scale(${s / 7})"><rect x="-.5" y="-.5" width="8" height="8" fill="#fff"/>${[[0, 0], [4.6, 0], [0, 4.6]].map(([a, b]) => `<rect x="${a + .25}" y="${b + .25}" width="1.9" height="1.9" stroke="${c}" stroke-width=".5"/><rect x="${a + .9}" y="${b + .9}" width=".6" height=".6" fill="${c}"/>`).join('')}${[[3, 0], [3, 1.6], [3.8, 3], [5, 3.4], [6.2, 3], [3, 4.6], [4.4, 5], [5.8, 5], [5, 6.2], [3.2, 6.2], [.4, 3.2], [1.8, 3.4]].map(([a, b]) => `<rect x="${a}" y="${b}" width=".75" height=".75" fill="${c}"/>`).join('')}</g>`;
const tsv = s => `<svg viewBox="0 0 452 176" width="452" height="176" style="display:block" fill="none">${s}</svg>`;
const TIMG = [
  tsv(`<rect y="142" width="452" height="10" fill="#3B5578"/>${ig('cam', 60, 8, 58, '#7DD3FC')}<path d="M89 58 34 140H144Z" fill="#38BDF8" opacity=".22"/>${[[64, '#fff', 0], [176, '#fff', 0], [288, '#FCA5A5', 1]].map(([x, c, b]) => `<rect x="${x}" y="98" width="50" height="44" rx="7" fill="${b ? '#4C1D24' : '#1E3A5F'}" stroke="${c}" stroke-width="3"/>${b ? `<path d="M${x + 16} 111l18 18M${x + 34} 111l-18 18" stroke="${c}" stroke-width="4"/>` : `<path d="M${x + 14} 121l8 8 15-17" stroke="#86EFAC" stroke-width="4"/>`}`).join('')}${ig('robot', 266, 4, 92, '#E2E8F0')}<path d="M130 36H252" stroke="#7DD3FC" stroke-width="3" stroke-dasharray="7 7"/>`),
  tsv(`<rect y="142" width="452" height="10" fill="#9FB0C3"/>${[['car', 24], ['pack', 128], ['cell', 232]].map(([i, x]) => ig(i, x, 72, 70, '#E2E8F0')).join('')}${ig('robot', 330, 52, 90, '#fff')}<path d="M59 40H375M59 40V66M163 40V66M267 40V66M375 40V56" stroke="#7DD3FC" stroke-width="3"/>${[59, 163, 267, 375].map(x => `<circle cx="${x}" cy="40" r="7" fill="#7DD3FC"/>`).join('')}`),
  tsv(`${ig('car', 22, 38, 104, '#8F5B1A')}${qr(150, 60, 62)}<path d="M240 30V146" stroke="#D6B98F" stroke-width="4"/>${['원료 · 제조', '사용 · 수리', '재사용 · 재활용'].map((t, i) => `<circle cx="240" cy="${38 + i * 50}" r="9" fill="#8F5B1A"/>${txt(262, 45 + i * 50, t, 20, { a: 'start', c: '#5C3A10' })}`).join('')}`)];
add('제조 트렌드', 40, `찾아보니 세 가지 흐름이 보였습니다.
하나, 로봇이 보고 판단합니다. 산업부가 AI 도입 성과가 나온 사업장 42곳을 점검했더니, 생산성은 평균 30% 오르고 불량률은 15% 낮아졌습니다.
(클릭) 둘, 한 종류만 많이 만들던 라인이 여러 종류를 만드는 라인으로 바뀝니다. 울산에서는 자동차 공장을 이렇게 바꾸는 기술 개발에 193억 원이 들어갑니다. 그러려면 로봇과 설비, 데이터가 이어져 있어야 합니다.
(클릭) 셋, 제품에 이력이 따라다닙니다. 전기차 배터리 같은 제품은 2027년 2월부터 EU에서 의무입니다.
(클릭) 그래서 필요한 역량은 판단, 연결, 기록입니다. 오늘 발표는 저희가 이 세 가지를 라인 하나에서 직접 해 본 이야기입니다.
(질문 대비: 30.1%와 15.5%는 지원 사업장 170여 곳 중 성과가 나온 42곳의 평균입니다. 193억 원은 국비 83억, 시비 25억, 민간 85억을 합친 총사업비이고 2029년까지입니다. 다품종 소량은 기사와 정부 과제에서 확인한 흐름이고, 배터리 팩만 따로 조사한 통계는 찾지 못했습니다. 저희 라인은 지금 4셀 팩 한 종류만 만듭니다.)`,
`${head(1, '제조 트렌드', '제조가 바뀌는 방향을 찾아보니, 필요한 역량이 세 가지로 모였습니다.')}
${TR3.map(([a, i, c, t], k) => `<div class="card"${k ? ` data-s="${k}"` : ''} style="left:${72 + k * 502}px;top:180px;width:452px;height:430px;overflow:hidden"><div class="abs" style="left:0;top:0;width:452px;height:176px;overflow:hidden;background:${['#1C242E', '#4A5B72', '#F8FAFC'][k]}">${TIMG[k]}</div>${k === 2 ? `<span class="abs" style="right:18px;bottom:16px">${EU(34)}</span>` : IFR ? `<span class="abs lgc" style="right:14px;bottom:12px;padding:2px 6px"><img alt="IFR" src="${IFR}" style="height:38px;display:block"></span>` : ''}
<div class="abs" style="left:32px;right:28px;top:194px"><b style="font-size:33px;letter-spacing:-.5px">${t}</b><div class="num" style="font-size:44px;font-weight:800;letter-spacing:-1.5px;margin-top:10px;color:${c}">${TV[k][0]}</div><div style="font-size:24px;line-height:1.45;margin-top:4px">${TV[k][1]}</div></div></div>`).join('')}
<div data-s="3" style="left:72px;top:610px;width:1456px;height:236px">${svg(0, 0, 1456, 60, TR3.map(([, , c], k) => wire(`M${226 + k * 502} 4V52`, c, k, '#C3CEDC', 6)).join(''))}${TR3.map(([a, i, c], k) => `<div style="position:absolute;left:${k * 502}px;top:56px;width:452px;height:170px;border-radius:14px;background:var(--nv);border-left:12px solid ${c};color:#fff;display:flex;align-items:center;justify-content:center;gap:28px"><span style="color:#9CC3E6">${ic(i, 76)}</span><b style="font-size:58px">${a}</b></div>`).join('')}</div>
<div class="src">산업통상부, ZDNet Korea 2026. 08. 04 · 울산시 2026. 01. 19 발표 · IFR 2026. 01. 08 · EU 2023/1542</div>`, { steps: 3 });

// 목표 두 가지: Why Battery에서 잡고, 결과 장에서 같은 이름과 색으로 답한다
const GOAL = [['생산성', '불량을 일찍 걸러 덜 멈추는 라인', G, 'measure'], ['추적성', '셀 하나까지 찾아가는 기록', '#38BDF8', 'trace']];
// 배터리 팩의 성질 → 라인이 겪는 문제 → 보여줄 역량. 순서와 색은 TR3 그대로
const WB = [['셀 하나가 틀리면 팩 전체가 불량', '셀 여러 개, 플러스와 마이너스를 번갈아', '뒤집힌 셀을 찾아야 한다'], ['공정마다 설비가 다르다', '셀 넣기 · 뚜껑 · 검사 · 전압 · 분류<br>팩 종류도 여러 가지', '로봇 · PLC · 카메라를 묶어야 한다'], ['출하한 뒤에 문제가 드러난다', 'EU 배터리 여권 2027. 02. 18부터<br>배터리마다 전자 이력', '어느 셀이 들었는지 남겨야 한다']];
const pk4 = (x, y, s, n = 4, bad = -1) => `<g transform="translate(${x} ${y}) scale(${s})"><rect width="${n === 6 ? 142 : 98}" height="98" rx="12" fill="#fff" stroke="#64748B" stroke-width="3"/>${Array.from({ length: n }, (_, i) => { const c = n / 2, cx = 27 + (i % c) * 44, cy = 27 + Math.floor(i / c) * 44, p = (i % c + Math.floor(i / c)) % 2 === 0; return `<circle cx="${cx}" cy="${cy}" r="18" fill="${i === bad ? R : p ? Y : B}"/>${txt(cx, cy + 8, i === bad ? '!' : p ? '+' : '−', 24, { c: '#fff', w: 900 })}`; }).join('')}</g>`;
const WIMG = [`${pk4(177, 8, 1.3, 4, 3)}`, `${['cell', 'robot', 'cam', 'volt', 'store'].map((i, k) => ig(i, 22 + k * 86, 42, 62, '#1E6F66')).join('')}${[0, 1, 2, 3].map(k => wire(`M${86 + k * 86} 116H${106 + k * 86}`, '#1E6F66', k, '#9CCFC8', 4)).join('')}<path d="M52 116H396" stroke="#9CCFC8" stroke-width="4"/>`, `${pk4(40, 26, 1)}${wire('M150 75H216', '#8F5B1A', 0, '#D6B98F', 5)}${qr(230, 38, 74)}${wire('M316 75H352', '#8F5B1A', 1, '#D6B98F', 5)}${ig('pass', 362, 36, 76, '#8F5B1A')}`];
add('배터리', 45, `그러면 이 세 가지를 왜 배터리 팩으로 보여 드릴까요. 휴머노이드만 2040년에 누적 5,330만 대로 전망되고, 로봇이 늘면 배터리 팩도 늘어납니다. 그런데 이 팩을 만드는 일이 판단, 연결, 기록을 한꺼번에 요구합니다.
(클릭) 하나, 팩은 셀 여러 개를 플러스와 마이너스를 번갈아 넣습니다. 하나만 뒤집혀도 팩 전체가 불량입니다. 그래서 판단이 필요합니다.
(클릭) 둘, 셀을 넣고 뚜껑을 덮고 검사하고 전압을 재는 일이 다 다른 설비입니다. 팩 종류도 여러 가지입니다. 그래서 연결이 필요합니다.
(클릭) 셋, 배터리는 출하한 뒤에 문제가 드러납니다. EU는 2027년부터 배터리마다 이력을 요구합니다. 그래서 기록이 필요합니다.
(클릭) 그래서 목표를 두 가지로 잡았습니다. 생산성과 추적성입니다. 추적성이 왜 목표가 되는지는 실제 사례로 보겠습니다.
(질문 대비: 여권 대상은 전기차, 전동 킥보드 같은 이동수단, 2 kWh 넘는 산업용 배터리입니다. 저희 팩은 대상이 아니고 같은 방식을 작게 해 본 것입니다. 휴머노이드 숫자는 SNE리서치 전망입니다.)`,
`${head(1, 'Why Battery?', '배터리 팩을 만들려면 판단 · 연결 · 기록이 모두 필요합니다.')}
<div style="left:72px;top:170px;width:1456px;height:66px;border-radius:14px;background:#E9EEF4;display:flex;align-items:center;justify-content:center;gap:18px;font-size:25px"><svg viewBox="0 0 24 24" width="44" height="44">${bot(0, 0, 24, N, '#E9EEF4')}</svg><span>휴머노이드 누적 <b class="num">2.3만 → 5,330만 대</b> <span class="mut">2040 전망</span></span></div>
${WB.map(([a, b, c], k) => { const [t, i, col] = TR3[k], x = 72 + k * 502; return `<div data-s="${k + 1}" style="left:${x}px;top:252px;width:452px;height:410px"><div class="card abs" style="left:0;top:0;width:452px;height:286px"><svg class="abs" viewBox="0 0 452 150" style="left:0;top:4px;width:452px;height:190px" fill="none">${WIMG[k]}</svg><b class="abs" style="left:14px;right:14px;top:212px;text-align:center;font-size:29px;letter-spacing:-.5px">${a}</b></div>
<div class="abs" style="left:0;top:300px;width:452px;height:110px;border-radius:14px;background:${col};color:#fff;display:flex;align-items:center;justify-content:center;gap:22px">${ic(i, 60)}<b style="font-size:46px">${t}</b></div></div>`; }).join('')}
<div data-s="4" style="left:72px;top:682px;width:1456px;display:grid;grid-template-columns:1fr 1fr;gap:28px">${GOAL.map(([a, b, c, i]) => `<div style="background:var(--nv);color:#fff;border-radius:14px;height:152px;display:flex;align-items:center;gap:30px;padding:0 44px;border-left:10px solid ${c}"><span style="color:${c}">${ic(i, 76)}</span><div><span style="font-size:20px;color:#9CC3E6">목표</span><b style="display:block;font-size:50px;line-height:1.15">${a}</b></div></div>`).join('')}</div>
<div class="src">SNE리서치 전망, ZDNet Korea 2026. 02. 04 · EU 2023/1542 제77조</div>`, { steps: 4 });

// 공급망: 로트 3 → 셀 → 팩 8 → 차량 8. 로트 2의 셀은 팩 3과 6에
const LT = [100, 310, 520], PX = k => 660 + (k % 4) * 0, PY = k => 44 + k * 76, LOT = [0, 0, 1, 0, 2, 1, 2, 2], CX = 400;
const cellOf = k => [CX, 44 + k * 76];
const edge = (a, b, c, d) => `M${a} ${b}C${(a + c) / 2} ${b} ${(a + c) / 2} ${d} ${c} ${d}`;
const bad2 = [2, 5];
const gl = (n, x, y, c, b) => ig(n, x + 22, y - 22, 44, c);
add('불량 셀 하나', 40, `추적성이 왜 목표인지, 실제 사례로 보겠습니다.
2021년 GM은 쉐보레 볼트 전기차를 전 차종, 14만 대 넘게 불러들였습니다. 배터리 셀의 제조 결함이었고, 비용은 약 20억 달러, 나눠 보면 차 한 대에 1만 4천 달러쯤입니다. 결함이 여러 공장의 셀에서 나와서 전부 불러야 했습니다.
그러면 결함이 한 로트에서만 나왔다면 어떨까요. 전기차 여덟 대가 나갔는데, 한 대에서 셀 결함이 나왔다고 해 보겠습니다.
(클릭) 셀까지 기록이 이어져 있으면 팩, 셀, 그 셀이 만들어진 로트까지 바로 거슬러 올라갑니다.
(클릭) 같은 로트의 셀이 들어간 차가 한 대 더 있습니다.
(클릭) 셀까지 기록이 있으면 그 셀이 든 차만 찾을 수 있습니다. 올해 현대차가 미국에서 실제로 그렇게 했습니다. 추적 기록으로 문제 셀이 든 아이오닉 5를 찾아, 여섯 대만 리콜했습니다.
(여덟 대와 로트는 설명용 예입니다. 질문 대비: "GM도 추적만 됐으면 덜 불렀을 것"이라고는 말하지 않습니다. GM은 2020년에 제조 기록으로 오창 공장의 한 설계 셀이 든 차만 먼저 불렀는데, 그 밖의 차에서 불이 났고 다른 셀에서도 결함이 나와 전 차종으로 늘렸습니다. 결함이 있을 것으로 본 비율은 1%입니다. 추적은 결함의 범위를 정확히 알 때 힘이 됩니다. 현대 6대는 미국 판매분만이고, SK온 셀의 전극 어긋남이라 GM과는 다른 결함입니다. 1만 4천 달러는 20억 달러를 14만 대로 나눈 저희 계산입니다. 14만 대는 2017 ~ 2022년식 전체, 비용은 GM이 밝힌 약 20억 달러이고 그중 19억 달러를 LG가 부담하기로 했습니다.)`,
`${head(1, '불량 셀 하나', '셀 결함 하나에, 몇 대를 불러들여야 할까요?')}
${['생산 로트', '셀', '팩', '전기차'].map((t, i) => `<b style="left:${[72, 380, 660, 940][i]}px;top:172px;width:200px;text-align:center;font-size:24px;color:var(--mut)">${t}</b>`).join('')}
<svg id="chain" viewBox="0 0 1456 640" style="left:72px;top:204px;width:1456px;height:640px;overflow:visible" fill="none">
${LOT.map((l, k) => { const b = bad2.includes(k), f = k === 2; const ds = [edge(140, LT[l], 364, PY(k)), `M452 ${PY(k)}H644`, `M732 ${PY(k)}H924`]; return ds.map((d, i) => `<path d="${d}" stroke="#C3CEDC" stroke-width="3"/>${b ? `<path class="tc" data-s="${f ? 1 : 2}" d="${d}" stroke="${f ? R : '#F59E0B'}" stroke-width="7"/><path class="flow d${i}${f ? ' up' : ''}" data-s="${f ? 1 : 2}" pathLength="100" d="${d}" stroke="#fff" stroke-width="4"/>` : ''}`).join(''); }).join('')}
${LT.map((y, l) => `<g>${`<rect x="60" y="${y - 44}" width="88" height="88" rx="14" fill="#fff" stroke="#9FB0C3" stroke-width="2.5"/>${ig('lot', 78, y - 26, 52, '#5B6B80')}`}${l === 1 ? `<g data-s="1"><rect x="56" y="${y - 48}" width="96" height="96" rx="16" fill="${R}"/>${ig('lot', 78, y - 26, 52, '#fff')}</g>` : ''}</g>`).join('')}
${LOT.map((l, k) => { const y = PY(k), f = k === 2, b = bad2.includes(k), nd = (x, n, s, c) => `<rect x="${x}" y="${y - 31}" width="88" height="62" rx="12" fill="#fff" stroke="#9FB0C3" stroke-width="2.5"/>${gl(n, x, y, '#5B6B80')}${b ? `<g data-s="${s}"><rect x="${x - 3}" y="${y - 34}" width="94" height="68" rx="14" fill="${c}"/>${gl(n, x, y, '#fff', c)}</g>` : `<g data-s="3"><rect x="${x - 2}" y="${y - 33}" width="92" height="66" rx="13" fill="#E9F9F1" stroke="${G}" stroke-width="2.5"/>${gl(n, x, y, '#15803D', '#E9F9F1')}</g>`}`; return nd(364, 'cell', f ? 1 : 2, f ? R : '#F59E0B') + nd(644, 'pack', f ? 1 : 2, f ? R : '#F59E0B') + nd(924, 'car', f ? 0 : 2, f ? R : '#F59E0B'); }).join('')}</svg>
<div class="card" style="left:1136px;top:196px;width:392px;height:330px;padding:28px 30px;border-top:8px solid ${R}"><span class="mut" style="font-size:22px">2021년 GM 볼트 리콜</span><div style="font-size:86px;font-weight:900;letter-spacing:-4px;line-height:1.3;color:var(--ng)">14만 대</div><div style="font-size:46px;font-weight:800;letter-spacing:-1px;margin-top:16px">약 20억 달러</div></div>
<div data-s="3" class="card" style="left:1136px;top:550px;width:392px;height:270px;padding:28px 30px;border-top:8px solid ${G}"><span class="mut" style="font-size:22px">2026년 아이오닉 5 리콜 (미국)</span><div style="font-size:110px;font-weight:900;letter-spacing:-5px;line-height:1.35;color:var(--good)">6대</div></div>
<div class="src">왼쪽 그림은 설명용 예 · GM: CNBC, Bloomberg 2021. 10. 12, NHTSA 21V-650 · 현대: NHTSA 26V-432</div>`, { steps: 3 });

const flag = (x, y, c) => `<path d="M${x} ${y + 44}V${y}h34l-9 12 9 12H${x}" stroke="${c}" stroke-width="4" fill="${c}" fill-opacity=".18" stroke-linejoin="round"/>`;
const DIR = [['판단', '비전 AI가 뒤집힌 셀을 찾는다', () => `<div class="abs" style="left:80px;top:104px;width:270px">${v1('v1_flip', [1])}</div>`],
  ['연결', '불량 표시가 분류 로봇까지 따라간다', () => `<svg class="abs" viewBox="0 0 400 236" style="left:14px;top:134px;width:400px;height:236px" fill="none">${[['cam', '비전 1'], ['robot', 'R2'], ['robot', 'R3']].map(([i, t], k) => `${ig(i, 22 + k * 142, 66, 74, N)}${txt(59 + k * 142, 172, t, 20)}`).join('')}${flag(52, 12, R)}${flag(194, 12, R)}${flag(336, 12, R)}${wire('M100 108H158', '#fff', 0, '#9FB0C3', 6, 2)}${wire('M242 108H300', '#fff', 1, '#9FB0C3', 6, 2)}${txt(201, 206, '뚜껑 안 덮음', 20, { c: '#5B6B80', w: 600 })}${txt(343, 206, 'NG 박스로', 20, { c: '#5B6B80', w: 600 })}</svg>`],
  ['기록', '무엇이 왜 걸렸는지 남는다', () => `<div class="abs" style="left:34px;right:34px;top:112px;font-size:25px">${[['팩', '든 셀 4개의 ID와 칸'], ['판정', 'NG · 극성 반대'], ['시각', '언제 걸렸나'], ['사진', '그때 찍은 화면']].map(([a, b]) => `<div style="display:flex;gap:20px;padding:12px 4px;border-bottom:1px solid #E2E8F0"><span class="mut" style="width:62px">${a}</span><b>${b}</b></div>`).join('')}</div>`]];
add('설계 방향', 35, `셀 하나를 제때 거르고, 나중에도 찾아갈 수 있는 라인. 그걸 어떻게 설계했는지 보겠습니다.
셀 하나가 뒤집혀 들어왔다고 해 보겠습니다. 자동화 라인은 정해진 순서대로만 움직입니다. 그대로 뚜껑을 덮고 다음 공정으로 보내서, 다 만든 뒤에야 불량을 압니다. 왜 불량인지도 모릅니다.
지능화 라인은 앞에서 본 트렌드 세 가지를 그대로 설계에 옮긴 것입니다. (클릭) 보고 판단하는 로봇, 그래서 카메라가 뒤집힌 셀을 찾습니다. (클릭) 설비와 데이터의 연결, 그래서 그 판정이 PLC를 타고 다음 로봇까지 따라가고, 뚜껑을 덮지 않고 NG 박스로 갑니다.
(클릭) 이력이 따라다니는 제품, 그래서 어떤 셀이 든 팩이 왜 걸렸는지 남습니다.
(위쪽 줄은 비교를 위한 예입니다. 특정 공장 이야기가 아닙니다.)`,
`${head(1, '설계 방향', '셀 하나를 거르고 찾아가려면, 라인에 세 가지가 필요합니다.')}
<div style="left:72px;top:176px;width:1456px;height:150px;border-radius:14px;background:#E9EEF4"></div>
<span class="pill n" style="left:104px;top:226px;font-size:28px">자동화</span>
${['그대로 뚜껑을 덮고', '다음 공정으로 보내고', '다 만든 뒤에야 불량을 안다'].map((t, i) => `<div class="rw" style="--i:${i + 1};left:${[330, 690, 1080][i]}px;top:214px;width:${[320, 350, 424][i]}px;height:76px;border-radius:10px;background:#fff;display:flex;align-items:center;justify-content:center;font-size:26px;font-weight:700;color:${i > 1 ? '#B4232F' : '#475569'}">${t}</div>`).join('')}
${svg(72, 326, 1456, 40, `<path d="M728 4V34" stroke="#9FB0C3" stroke-width="4"/><path d="M716 24l12 12 12-12" stroke="#9FB0C3" stroke-width="4"/>`)}
<span class="pill s" style="left:72px;top:372px">지능화 · 저희 라인</span>
${DIR.map(([a, b, g], k) => `<div class="card" data-s="${k + 1}" style="left:${72 + k * 513}px;top:424px;width:430px;height:420px"><b class="abs" style="left:28px;top:22px;font-size:44px;color:${N}">${a}</b>${g()}</div>${k < 2 ? svg(504 + k * 513, 610, 78, 60, `<g data-s="${k + 2}">${wire('M4 30H60', '#9FB0C3', k, '#C3CEDC', 5)}<path d="M54 16l16 14-16 14" stroke="#9FB0C3" stroke-width="5"/></g>`) : ''}`).join('')}`, { steps: 3 });

// ───────── 02 시스템
// 번호 자리: 3D 그림에서 구한 위치 (line.json). 로봇은 그 무리의 맨 위, 카메라 · 측정기는 그 기구 위
const top = (g, dx = 0, dy = -12) => [L.box[g][0] + L.box[g][2] / 2 + dx, L.box[g][1] + dy], up = (p, dy) => [p[0], p[1] + dy];
const ZN = [['투입', 'in', '하우징', up(L.pos.in, -66)], ['R1', 'r1', '셀 넣기', top('r1')], ['비전 1', 'v1', '셀 검사', up(L.at.c4, -30)], ['R2', 'r2', '뚜껑 덮기', top('r2')], ['비전 2', 'v2', '뚜껑 검사', up(L.at.v2, -40)], ['전압', 'ms', '4P · 6P 전압', up(L.at.ms, -40)], ['R3', 'r3', '분류', top('r3', 40)]];
const SH = 480, OY = (SH - L.box.base[3]) / 2 - L.box.base[1], tagAt = ([x, y], t, dx, dy, c = '#0B1F3A') => `<b class="zt" style="left:${x + dx}px;top:${y + OY + dy}px;background:${c}">${t}</b>`;
const DIM = `.slide:not([data-n="0"])>.scn:is([data-mode="zone"],[data-mode="team"]) .bs{filter:brightness(.36) saturate(.5)}`, LIT = (m, n, gs) => gs.map(g => `.slide[data-n="${n}"]>.scn[data-mode="${m}"] .hl[data-h="${g}"]`).join(',') + '{opacity:1}';
// 비전 2가 보는 화면 (작은 창). 실물 캡처 local/media/v2_live.jpg가 있으면 그것, 없으면 그린 예시: 검은 가림막 앞의 팩 옆모습
const V2S = mpic('v2_live.jpg'), v2Pic = (w, h, f = 'slice') => V2S ? `<img alt="" src="${V2S}" style="width:${w}px;height:${h}px;object-fit:cover;display:block">` : `<svg viewBox="0 0 240 170" width="${w}" height="${h}" preserveAspectRatio="xMidYMid ${f}" style="display:block"><rect width="240" height="170" fill="#050607"/><rect x="0" y="150" width="240" height="20" fill="#1B2026"/><rect x="58" y="140" width="124" height="11" rx="2" fill="#CFCBC0"/><rect x="76" y="82" width="88" height="58" fill="#DAD6CB"/><rect x="76" y="54" width="88" height="27" rx="2" fill="#F4F1E8"/><path d="M76 81.5H164" stroke="#6B675D" stroke-width="1.5"/>
<rect x="68" y="42" width="104" height="44" fill="none" stroke="#60A5FA" stroke-width="1.8"/><path d="M60 54H180" stroke="#3DDC97" stroke-width="2.4"/><path d="M60 47H180" stroke="#F87171" stroke-width="1.6" stroke-dasharray="5 4"/><text x="184" y="50" font-size="12" font-weight="700" fill="#F87171">한계</text><text x="184" y="64" font-size="12" font-weight="700" fill="#3DDC97">윗선</text><rect x="8" y="8" width="66" height="25" rx="6" fill="#15803D"/><text x="41" y="26" text-anchor="middle" font-size="16" font-weight="800" fill="#fff">PASS</text><text x="232" y="24" text-anchor="end" font-size="13" font-weight="700" fill="#F4C542">예시</text></svg>`, v2Eye = `<div style="position:absolute;left:760px;top:14px;width:244px;height:174px;z-index:6;border-radius:10px;overflow:hidden;background:#000;border:2px solid #7DD3FC;box-shadow:0 10px 26px rgba(0,0,0,.5)">${V2S ? `<img alt="" src="${V2S}" style="width:100%;height:100%;object-fit:cover;display:block">` : v2Pic(240, 170)}</div>`;
// 전압 모듈: 3D 설계 + 실물. 기판 실물 사진은 local/media/pcb_real.jpg로 넣으면 케이스 사진 대신 나온다
const vcard = (x, t, src) => src ? `<div style="position:absolute;left:${x}px;top:16px;width:410px;height:312px;border-radius:12px;overflow:hidden;border:3px solid #F4C542;background:#0B1F3A;z-index:5"><img alt="" src="${src}" style="width:404px;height:306px;object-fit:cover;display:block"><b style="position:absolute;left:12px;top:12px;padding:3px 14px;border-radius:8px;background:rgba(11,31,58,.88);color:#fff;font-size:21px">${t}</b></div>` : '';
const VMOD = vcard(28, '3D 설계', PCB3) + vcard(458, '실물', VREAL) + `<svg viewBox="0 0 1456 480" style="position:absolute;inset:0;width:1456px;height:480px;z-index:4" fill="none">${wire(`M${VREAL ? 868 : 438} 60H${L.at.mod[0]}V${L.at.mod[1] + OY - 34}`, '#fff', 0, '#F4C542', 5, 5)}</svg><b style="position:absolute;left:900px;top:40px;z-index:5;padding:5px 18px;border-radius:9px;background:#F4C542;color:#0B1F3A;font-size:23px">ESP32 · C++</b>`;
add('공정', 40, `저희가 만든 라인입니다. 팩 하나가 일곱 자리를 지나갑니다.
(클릭) 하우징을 올리면, (클릭) R1이 셀마다 QR을 읽고 네 칸에 넣습니다. (클릭) 비전 1이 셀이 다 있는지, 뒤집히지 않았는지 봅니다.
(클릭) R2가 뚜껑을 찾아 덮습니다. R2의 카메라는 비전 1 기둥 위에 있어서, 팩 중심과 뚜껑 자리를 같이 봅니다. (클릭) 비전 2는 작업대에 낮게 놓여 옆에서 뚜껑이 들뜨지 않았는지 봅니다.
(클릭) 컨베이어를 가로지르는 측정기에서 프로브가 내려오고, 선으로 이어진 전압 모듈이 값을 잽니다. 이 모듈은 저희가 직접 설계해서 만들었습니다. ESP32에 C++ 코드를 따로 올려서, PC 없이 혼자 재고 판정해서 PLC에 바로 씁니다. (클릭) R3가 판정대로 박스에 나눠 담습니다.
로봇이 세 번 움직이고, 검사가 세 번 들어갑니다. 맨 끝은 팔레트를 돌려보내는 3층 엘리베이터이고, HMI는 라인을 따라 네 대입니다.
(로봇이 가는 자리는 가르친 좌표이고, 상자 · 카메라 · 측정기는 12/22 실물 사진에서 잰 자리입니다. 스테이션 사이 간격과 엘리베이터 자리는 어림이고, 비전 2 가림막은 안이 보이게 비쳐 그렸습니다. HMI 4 자리도 어림입니다. 질문 대비, 전압 기준: 4P는 14.4 ~ 16.8 V면 합격입니다. 6P는 12/22 펌웨어 기준 21.6 ~ 25.2 V입니다. 모듈 안: ESP32, 유선 랜(WIZ550io), 전압 센서(INA226).)`,
`${head(2, '공정', '로봇 세 대가 만들고, 검사 세 번으로 거릅니다.')}
${scene(72, 176, 1456, SH, { mode: 'zone', over: ZN.map(([, , , [x, y]], k) => `<b class="nb" data-k="${k + 1}" style="left:${x - 17}px;top:${y + OY - 17}px">${k + 1}</b>`).join('') + `<div data-pack="2-3">${tagAt(L.at.qr, 'QR 카메라', -10, -62, '#15803D')}</div><div data-pack="4-5">${tagAt(L.at.lid, '뚜껑', -112, 34)}${tagAt(L.at.c4, 'R2 카메라 · 뚜껑 · 팩 중심', -286, -14, '#1D5F99')}</div><div data-pack="5-6">${v2Eye}</div><div data-pack="6-7">${tagAt(L.at.ms, '전압 측정기', -160, -4, '#8F5B1A')}${tagAt(L.at.mod, '전압 모듈', 34, -30, '#8F5B1A')}${VMOD}</div><div data-pack="7-8">${tagAt(L.at.good6, 'GOOD 6팩', 0, 72, '#15803D')}${tagAt(L.at.good, 'GOOD', -140, 6, '#15803D')}${tagAt(L.at.fng, 'NG', -98, -46, '#B91C1C')}${tagAt(L.at.rng, 'RETRY', -58, 42, '#B45309')}</div>` })}
<div class="st7" style="top:676px">${ZN.map(([a, , d], k) => `<div data-k="${k + 1}"><b><i>${k + 1}</i>${a}</b><span>${d}</span></div>`).join('')}</div>
<style>.scn[data-mode="zone"] .hl[data-h="v2"]{z-index:2}.nb{position:absolute;z-index:4;width:34px;height:34px;border-radius:50%;background:#fff;color:#0B1F3A;font-size:20px;display:flex;align-items:center;justify-content:center;transition:.3s}.slide:not([data-n="0"]) .nb{opacity:.35}${DIM}${ZN.map(([, g], i) => `${LIT('zone', i + 1, g === 'r2' ? ['r2', 'c4'] : [g])}.slide[data-n="${i + 1}"] .nb[data-k="${i + 1}"]{opacity:1;background:#7DD3FC;transform:scale(1.25)}.slide[data-n="${i + 1}"] .st7>[data-k="${i + 1}"]{border-color:var(--ac);box-shadow:0 8px 22px rgba(2,132,199,.28);transform:translateY(-6px)}`).join('')}.slide:not([data-n="0"])>.st7>div{opacity:.45}${ZN.map((z, i) => `.slide[data-n="${i + 1}"]>.st7>[data-k="${i + 1}"]`).join(',')}{opacity:1}</style>`, { steps: 7 });

const ck0 = ['A', 'B', 'C', 'D'];
const who = a => TEAM.filter(m => m.name && (m.area || []).includes(a)).map(m => m.name).join(', ');
// HMI 네 대가 보여 주는 화면 (웹 HMI v4.2 01 ~ 04쪽)
const HMIS = `<svg viewBox="0 0 1456 480" style="position:absolute;inset:0;width:1456px;height:480px;z-index:4" fill="none">${L.at.hmi.map(([x, y], i) => wire(`M${[177, 540, 912, 1312][i]} 178V${y + OY - 12}H${x + 4}`, '#fff', i, '#38BDF8', 5, 5)).join('')}</svg>` + ['전체', '셀 투입', '뚜껑 결합', '측정 · 분류'].map((t, i) => `<div style="position:absolute;left:${[12, 375, 738, 1101][i]}px;top:10px;width:343px;height:170px;border-radius:10px;overflow:hidden;border:3px solid #7DD3FC;background:#0B1F3A;z-index:5"><b style="display:flex;align-items:center;gap:10px;height:32px;padding:0 12px;font-size:19px;color:#fff">${ic('hmi', 23)}HMI · ${t}</b><img alt="" src="${img('hmi_p0' + (i + 1))}" style="position:absolute;left:0;top:32px;width:337px;display:block"></div>`).join('');
const A = [['plc', '#0284C7', ['plc', 'belt'], tagAt(L.at.plc[0], 'PLC', -150, -20, '#0284C7') + HMIS], ['robot', '#15803D', ['r1', 'r2', 'r3'], [['r1', 'R1'], ['r2', 'R2'], ['r3', 'R3']].map(([k, t]) => tagAt(L.at[k], t, -22, 36, '#15803D')).join('')], ['vision', '#7C3AED', ['v1', 'v2', 'c4'], tagAt(L.at.v1, '비전 1', 34, -30, '#7C3AED') + tagAt(L.at.c4, 'R2 카메라', 34, -30, '#7C3AED') + tagAt(L.at.v2, '비전 2', -40, -66, '#7C3AED') + tagAt(L.at.qr, 'QR', -20, -58, '#7C3AED')], ['volt', '#D97706', ['ms'], tagAt(L.at.ms, '전압 측정기', -60, -66, '#B45309') + tagAt(L.at.mod, '전압 모듈', 20, 6, '#B45309')], ['data', '#DB2777', ['plc'], '']];
const dbShot = `<div style="position:absolute;inset:34px 0 0;background:#fff;color:#0F172A;font-size:17px;padding:12px 16px">${[['팩', '셀', '칸', '판정'], ...ck0.map(k => [P.pack, C[k].id.replace('R0016-', ''), k, 'OK'])].map((r, i) => `<div style="display:grid;grid-template-columns:70px 130px 60px 60px;padding:6px 0;border-bottom:1px solid #E2E8F0;${i ? '' : 'color:#5B6B80;font-weight:700'}">${r.map(c => `<span>${c}</span>`).join('')}</div>`).join('')}</div>`;
const shot = (x, t, i, body) => `<div style="position:absolute;left:${x}px;top:14px;width:376px;height:246px;border-radius:10px;overflow:hidden;border:3px solid #F9A8D4;background:#0B1F3A;z-index:5"><b style="display:flex;align-items:center;gap:10px;height:34px;padding:0 14px;font-size:20px;color:#fff">${ic(i, 24)}${t}<small style="margin-left:auto;font-size:14px;font-weight:600;color:#F4C542">${i === 'screen' ? '시뮬레이션' : '예시'}</small></b>${body}</div>`, simg = f => `<img alt="" src="${img(f)}" style="position:absolute;left:0;top:34px;width:376px;display:block">`;
add('Team', 25, `저희는 10명이 구역을 나눠서 만들었습니다.
(클릭) PLC와 HMI는 ${who('plc')}. (클릭) 로봇은 ${who('robot')}.
(클릭) 비전은 ${who('vision')}. (클릭) 전압 모듈은 ${who('volt')}.
(클릭) PLC에서 나온 신호를 모으는 허브와 DB는 ${who('hub')}, 팩 설계와 3D 모델링은 ${who('model')}입니다.
(HMI, MES와 SCADA 화면은 시뮬레이션 값이고, 공용 DB 표는 예시입니다.)`,
`${head(2, 'Team', '열 명이 구역을 나눠 맡았습니다.')}
${scene(72, 176, 1456, SH, { mode: 'team', over: A.map(([, , , t], i) => t ? `<div data-pack="${i + 1}-${i + 2}">${t}</div>` : '').join('') + `<div data-pack="5-6">${shot(60, '공용 DB', 'cloud', dbShot)}${shot(540, 'MES', 'screen', simg('mes'))}${shot(1020, 'SCADA', 'screen', simg('scada'))}<svg viewBox="0 0 1456 480" style="position:absolute;inset:0;width:1456px;height:480px;z-index:4" fill="none">${[248, 728, 1208].map((x, i) => wire(`M${x} 298V262`, '#fff', i, '#F472B6', 5, 5)).join('')}<path d="M219 298H1312" stroke="#F472B6" stroke-width="5"/>${[[219, 398], [491, 374], [743, 352], [1054, 326], [1312, 304]].map(([x, y], i) => wire(`M${x} ${y}V298`, '#fff', i, '#F472B6', 5, 5)).join('')}<rect x="808" y="276" width="104" height="44" rx="10" fill="#BE185D"/>${txt(860, 306, '허브', 23, { c: '#fff' })}</svg></div>` })}
<div class="tm" style="top:676px">${TEAM.map(m => `<div data-a="${(m.area || []).join(' ')}"><b>${m.name || todo('이름')}${m.lead ? '<i>팀장</i>' : ''}</b><span>${m.role || todo('담당 확인')}</span></div>`).join('')}</div>
<style>${A.map(([id, c, gs], i) => `${LIT('team', i + 1, gs)}.slide[data-n="${i + 1}"]>.tm>[data-a~="${id}"]{border-color:${c};background:color-mix(in srgb,${c} 13%,#fff);opacity:1!important}`).join('')}.slide:not([data-n="0"])>.tm>div{opacity:.4}</style>`, { steps: 5, todo: TEAM.some(m => !m.name || !m.role) });

const D0 = Date.UTC(2026, 10, 17) - 324e5, gx = ms => 150 + (ms - D0) / 864e5 * 34.6, day = (m, d) => Date.UTC(2026, m - 1, d) - 324e5;
const GT = [['디지털 트윈', [11, 17], [12, 9], '#6F78B8'], ['설계 · 하우징', [11, 20], [12, 10], '#B97A48'], ['PLC · HMI', [12, 2], [12, 20], '#B08A2E'], ['로봇', [12, 3], [12, 20], '#2F8F7B'], ['비전 · 전압', [12, 3], [12, 20], '#4C86B8'], ['통합', [12, 7], [12, 22], '#13325A']];
const cf = commits(gx, 150, 1430, 356);
add('일정', 25, `디지털 트윈부터 실물 라인까지 다섯 주 정도입니다.
선 하나가 한 파트이고, 점 하나가 커밋 하나입니다. 각자 만들면서 날마다 가운데로 모았습니다.
통합은 마지막에 한 번 한 게 아니라, 12월 7일쯤부터 파트마다 계속 맞춰 왔습니다.
(움직임은 2초 남짓입니다. 다시 보려면 앞 장으로 갔다 옵니다.)`,
`${head(2, '일정', '다섯 주 동안 각자 만들면서, 날마다 한 라인으로 합쳤습니다.')}
<div class="card" style="left:72px;top:170px;width:1456px;height:396px"></div>
${svg(72, 170, 1456, 396, `<g transform="translate(0 18)">${cf.html}</g>${parts.LANE.map(([, t, c, k]) => txt(20, 18 + 178 + k * 356 / 7.6 + 6, t, 18, { a: 'start', c })).join('')}`)}
<div class="card" style="left:72px;top:580px;width:1456px;height:270px"></div>
${svg(72, 580, 1456, 270, `${[[11, 17], [11, 24], [12, 1], [12, 8], [12, 15], [12, 22]].map(([m, d]) => { const x = gx(day(m, d)); return `<path d="M${x} 34V262" stroke="#E2E8F0" stroke-width="1.5"/>${txt(x, 24, `${m}/${d}`, 17, { w: 600, c: '#5B6B80' })}`; }).join('')}${GT.map(([t, a, b, c], i) => `${txt(20, 62 + i * 36, t, 19, { a: 'start' })}<rect x="${gx(day(...a))}" y="${42 + i * 36}" width="${gx(day(...b)) - gx(day(...a)) + 35}" height="27" rx="6" fill="${c}"/>`).join('')}<path d="M${gx(day(12, 23)) + 17} 34V262" stroke="${R}" stroke-width="3"/>${txt(gx(day(12, 23)) + 17, 24, '발표', 18, { c: R, w: 800 })}`)}`);

// ───────── 아키텍처 (전체 구성 + 데이터 파이프)
const box = (x, y, w, h, i, t, s, o = {}) => `<g><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="12" fill="${o.f || '#fff'}" stroke="${o.st || '#C3CEDC'}" stroke-width="2"/>${o.b ? `<rect x="${x}" y="${y}" width="8" height="${h}" rx="4" fill="${o.b}"/>` : ''}${ig(i, x + 22, y + h / 2 - 25, 50, o.ic || o.b || N)}${txt(x + 88, y + h / 2 + (s ? -4 : 9), t, o.fs || 25, { a: 'start', w: 800, c: o.c })}${s ? txt(x + 88, y + h / 2 + 24, s, 18, { a: 'start', w: 400, c: o.c2 || '#5B6B80' }) : ''}</g>`;
const tag = (x, y, t, w = 130) => `<rect x="${x - w / 2}" y="${y - 17}" width="${w}" height="32" rx="16" fill="#EEF2F8" stroke="#9FB0C3"/>${txt(x, y + 6, t, 16, { c: N })}`;
// 현장 한 줄: 실물 사진(없으면 아이콘) + 이름. bg = 사진 바탕 (흰 로봇은 검은 바탕)
const fld = (y, k, src, i, t, s, fit = 'slice', bg = '#F1F5F9') => `<g><rect x="20" y="${y}" width="340" height="100" rx="12" fill="#fff" stroke="#C3CEDC" stroke-width="2"/><clipPath id="fc${k}"><rect x="30" y="${y + 10}" width="124" height="80" rx="8"/></clipPath><rect x="30" y="${y + 10}" width="124" height="80" rx="8" fill="${bg}"/>${src ? `<image href="${src}" x="30" y="${y + 10}" width="124" height="80" preserveAspectRatio="xMidYMid ${fit}" clip-path="url(#fc${k})"/>` : ig(i, 67, y + 25, 50, bg === '#F1F5F9' ? N : '#fff')}${txt(168, y + (s ? 46 : 59), t, 25, { a: 'start', w: 800 })}${txt(168, y + 74, s, 18, { a: 'start', w: 400, c: '#5B6B80' })}</g>`;
const chip = (x, y, w, t, c = '#fff') => `<rect x="${x}" y="${y}" width="${w}" height="40" rx="8" fill="${c}" stroke="#C3CEDC" stroke-width="1.5"/>${txt(x + w / 2, y + 27, t, 18)}`;
add('아키텍처', 45, `연결부터 보겠습니다. 전체 구성입니다. 왼쪽이 현장입니다. 뉴로메카 Indy7 로봇 세 대, 카메라 네 개, 직접 만든 전압 모듈이 각자 PC나 보드에서 돌아갑니다.
가운데 PLC 다섯 대가 라인을 움직입니다. 출발과 정지는 여기서만 정합니다.
(클릭) 위쪽이 HMI입니다. 서버 PC의 프로그램이 PLC 다섯 대를 읽고, 라인에 있는 패널 네 대는 그 화면을 웹으로 봅니다. 버튼을 누른 값만 PLC에 씁니다. 아래쪽 허브는 읽기만 합니다. 셀 QR처럼 PLC가 모르는 값은 현장 프로그램이 직접 보내 줍니다.
(클릭) 허브는 로그를 클라우드의 공용 DB에 쌓습니다. 쌓인 로그는 팩 번호와 셀 ID로 묶입니다. 그래서 팩 하나, 셀 하나로 찾을 수 있고, 앞뒤 공정도 같은 DB를 봅니다.
(HMI 프로그램이나 허브가 꺼져도 라인은 돕니다. 팩 이력이 실제 공용 DB까지 올라가는지, 뒤 공정이 DB를 쓰는지는 확인한 뒤 말합니다. 전압 모듈 그림은 3D 설계입니다.)`,
`${head(2, '아키텍처', 'PLC가 라인을 움직이고, HMI와 허브가 그 값을 사람과 DB로')}
${svg(72, 170, 1456, 676, `
<rect width="380" height="384" rx="16" fill="#E9EEF4"/>${txt(24, 32, '현장', 21, { a: 'start', c: N })}
${fld(46, 0, INDY, 'robot', '로봇 3대', '뉴로메카 Indy7', 'meet', '#05070B')}${fld(158, 1, img('p_v1'), 'cam', '비전 4개', '')}${fld(270, 2, VBOX, 'volt', '전압 모듈', 'ESP32')}
<rect x="500" width="300" height="384" rx="16" fill="#0B1F3A"/>${ig('plc', 524, 18, 50, '#9CC3E6')}${txt(588, 54, 'PLC 5대', 30, { a: 'start', w: 800, c: '#fff' })}
${['셀 투입', '비전 1', '뚜껑 · 비전 2', '전압', '분류'].map((t, i) => `<rect x="524" y="${84 + i * 57}" width="252" height="47" rx="8" fill="#13325A"/>${txt(544, 115 + i * 57, String(i + 1), 19, { a: 'start', c: '#9CC3E6' })}${txt(576, 115 + i * 57, t, 21, { a: 'start', c: '#fff' })}`).join('')}
${[96, 208, 320].map((y, i) => wire(`M382 ${y - 12}H498`, G, i, '#9FB0C3') + wire(`M498 ${y + 14}H382`, '#0284C7', i + 2, '#9FB0C3')).join('')}${tag(440, 40, '시작 · 완료', 110)}
<g data-s="1"><rect x="930" width="526" height="184" rx="16" fill="#1E4976"/>${ig('hmi', 952, 16, 46, '#fff')}${txt(1010, 49, '웹 HMI', 29, { a: 'start', w: 800, c: '#fff' })}${txt(954, 122, '패널 4대', 30, { a: 'start', c: '#7DD3FC' })}<clipPath id="hc"><rect x="1218" y="12" width="222" height="160" rx="8"/></clipPath><image href="${img('hmi_p01')}" x="1218" y="12" width="222" height="166.5" clip-path="url(#hc)"/>
${wire('M802 74H928', G, 0, '#9FB0C3')}${wire('M928 118H802', '#0284C7', 1, '#9FB0C3')}${tag(865, 44, '읽기', 70)}${tag(865, 148, '버튼만 쓰기', 116)}
<rect x="930" y="200" width="526" height="184" rx="16" fill="#1E3A5F"/>${ig('hub', 952, 214, 46, '#9CC3E6')}${txt(1010, 247, '허브', 29, { a: 'start', w: 800, c: '#fff' })}${[['신호 읽기', '0.1초마다'], ['셀 ID 연결', '팩 번호에'], ['알람 · 버튼', '기록'], ['끊기면 보관', '다시 보냄']].map(([a, b], i) => { const x = 950 + (i % 2) * 246, y = 272 + (i > 1) * 54; return `<rect x="${x}" y="${y}" width="238" height="46" rx="8" fill="#2A4E78"/>${txt(x + 119, y + 31, a, 21, { c: '#fff' })}`; }).join('')}
${wire('M802 292H928', G, 2, '#9FB0C3')}${tag(865, 262, '읽기만', 84)}
${wire('M190 386V412H1080V386', Y, 1, '#9FB0C3')}${tag(620, 412, '셀 QR · AI 결과 · 사진', 210)}</g>
<g data-s="2"><rect y="446" width="1456" height="230" rx="16" fill="#E9EEF4"/>${txt(24, 478, '클라우드', 21, { a: 'start', c: N })}
${box(24, 520, 230, 90, 'test', '셀 검사', '디지털 트윈', { b: '#94A3B8', fs: 23 })}${box(1202, 460, 234, 92, 'screen', 'MES · SCADA', '', { b: N, fs: 20 })}${box(1202, 568, 234, 92, 'store', '보관 · 출하', '디지털 트윈', { b: '#94A3B8', fs: 23 })}
<rect x="330" y="460" width="796" height="202" rx="14" fill="#fff" stroke="${N}" stroke-width="3"/>${ig('db', 352, 488, 62, N)}${txt(383, 584, '공용 DB', 25, { w: 800 })}${txt(383, 612, 'PostgreSQL', 16, { w: 400, c: '#5B6B80' })}
<path d="M452 562H470V512H486M470 562V612H486" stroke="#9FB0C3" stroke-width="4"/>
${[['팩 번호로', 478, ['든 셀 ID', '검사 판정', '전압', '알람 · 버튼'], '#13325A'], ['셀 ID로', 578, ['앞 공정 측정', '박스 · 로트', '들어간 팩', '셀 QR'], '#1E6F66']].map(([t, y, cs, c]) => `<rect x="488" y="${y}" width="620" height="68" rx="10" fill="#F1F5F9"/><rect x="488" y="${y}" width="118" height="68" rx="10" fill="${c}"/>${txt(547, y + 42, t, 21, { c: '#fff', w: 800 })}${cs.map((q, i) => chip(616 + i * 122, y + 14, 116, q)).join('')}`).join('')}
${wire('M256 565H328', Y, 0, '#9FB0C3')}${wire('M1128 506H1200', G, 1, '#9FB0C3')}<path d="M1128 614H1200" stroke="#9FB0C3" stroke-width="4" stroke-dasharray="7 8"/>${wire('M1160 386V424H728V458', G, 2, '#9FB0C3')}${tag(940, 424, '로그', 70)}</g>`)}`, { steps: 2, todo: 1 });

add('데이터 흐름', 40, `팩이 멈추면 PLC가 흰 신호로 시작을 주고, 로봇이나 비전이 일을 하고, 초록 신호로 끝났다고 알립니다. 노란 불이 켜지는 두 곳이 AI입니다.
(클릭) 허브가 그걸 읽고, (클릭) 팩 이력에 한 칸씩 쌓이고 화면에 바로 뜹니다.
(클릭) 이번에는 셀 하나가 빠진 팩입니다. 비전 1에서 걸리면 빨간 표시가 PLC에서 PLC로 팩을 따라가고, 뚜껑도 덮지 않고 RETRY 박스로 갑니다.
(한 바퀴가 정상 팩은 약 11초, 불량 팩은 약 8초입니다. 말이 끝날 때까지 되풀이됩니다.)`,
`${head(2, '데이터 흐름', '팩 하나가 지나가는 동안 신호가 오가는 순서입니다.')}<div class="lg"><span><i style="background:#fff"></i>시작</span><span><i style="background:#3DDC97"></i>완료 · 기록</span><span><i style="background:#F4C542"></i>AI · 셀 값</span><span data-s="3"><i style="background:#E23B4E"></i>NG</span></div>
${map.svg({ ok: [P.pack, '셀 4개', ...P.steps.slice(0, 3), P.voltage, P.result], bad: ['PK13', '셀 3개', 'NG 빈칸', '–', '–', '–', 'RETRY'] })}<div class="src" style="bottom:10px">팩 번호 · 뚜껑 이후 값은 예시</div>`, { dark: 1 });

// ───────── 설계 이유: 걱정 → 장치. 그림은 CSS만으로 돈다
const WHY = ['인터록', '안전 정지', '운전 보장', '원인 · 조치'];   // 카드마다 핵심 이유 한 단어, 질문은 그 아래 작게
const Q = [['작업이 덜 끝났는데<br>팩이 떠나면?', '완료 신호 핸드셰이크', `${ig('plc', 10, 30, 70, N)}${ig('robot', 300, 26, 78, '#15803D')}${wire('M96 48H290', '#0284C7', 0)}${wire('M290 84H96', G, 2)}${txt(193, 36, '시작', 18, { c: '#0369A1' })}${txt(193, 112, '완료', 18, { c: '#15803D' })}<rect x="14" y="150" width="372" height="10" rx="5" fill="#9FB0C3"/><rect x="60" y="112" width="52" height="36" rx="6" fill="#fff" stroke="${N}" stroke-width="3"/><rect class="stp" x="128" y="108" width="12" height="46" rx="4" fill="${R}"/>`],
  ['작업 중에 로봇이<br>멈춰 버리면?', '그 자리에서 정지 + 알람', `${ig('robot', 40, 22, 96, R)}<path d="M56 30l64 80M120 30l-64 80" stroke="${R}" stroke-width="6" opacity=".35"/><g class="blk"><path d="M262 24 330 138H194Z" fill="#FEF2F2" stroke="${R}" stroke-width="6" stroke-linejoin="round"/><path d="M262 62V98M262 114V117" stroke="${R}" stroke-width="9" stroke-linecap="round"/></g>`],
  ['인터넷이나 허브가<br>끊기면?', '라인 옆 PC에서 판단', `${ig('cloud', 20, 20, 80, '#94A3B8')}<path d="M112 62H172" stroke="${R}" stroke-width="5" stroke-dasharray="8 9"/>${txt(142, 46, '끊김', 18, { c: R })}${ig('cam', 190, 24, 74, '#7C3AED')}${wire('M272 62H304', G, 0)}${ig('plc', 312, 26, 70, N)}<rect x="14" y="150" width="372" height="10" rx="5" fill="#9FB0C3"/><rect class="mvp" x="20" y="112" width="52" height="36" rx="6" fill="#fff" stroke="${N}" stroke-width="3"/>`],
  ['왜 멈췄는지<br>모르면?', '화면에서 바로 조치', `${ig('screen', 6, 14, 112, N)}${[['뚜껑 매거진 비었음', '#FFFBEB', '#B45309'], ['채우고 확인 누르기', '#E0F2FE', '#0369A1'], ['누른 시각 기록', '#ECFDF3', '#15803D']].map(([t, f, c], i) => `<rect x="140" y="${10 + i * 52}" width="250" height="42" rx="8" fill="${f}" stroke="${c}" stroke-width="1.5"/>${txt(265, 38 + i * 52, t, 19, { c })}`).join('')}`]];
add('설계 이유', 45, `이렇게 설계한 이유는 네 가지 걱정 때문이었습니다.
하나, 인터록입니다. 조건이 맞지 않으면 다음 동작을 막는 장치입니다. 로봇이 아직 셀을 잡고 있는데 팩이 떠나면 안 됩니다. 그래서 준비, 시작, 작업 중, 완료를 주고받는 약속, 핸드셰이크를 만들었습니다. 완료가 와야 출발합니다.
(클릭) 둘, 안전 정지입니다. 작업 중에 로봇이 멈추면, 덜 끝난 팩을 다음 공정으로 보내지 않고 그 자리에 세워 둔 채 알람을 띄웁니다.
(클릭) 셋, 운전 보장입니다. 인터넷이나 허브가 끊겨도 라인은 계속 돕니다. 판단을 라인 옆 PC에서 하기 때문입니다. 이게 엣지입니다.
(클릭) 넷, 원인과 조치입니다. 멈췄을 때 작업자가 왜 멈췄는지 이해하고, 화면에서 눌러 풀 수 있어야 합니다. 누른 기록도 남습니다.
(12/21에 실물로 확인한 뒤 말합니다: 작업 중 대답 끊김, 허브 끄고 팩 하나. R2는 기본 설정이면 뚜껑을 못 덮은 팩을 알람 없이 비전 2로 보냅니다. 오류 정책을 정지로 바꿔야 둘째 말이 맞습니다. R3 준비 신호가 처음부터 없으면 지금 래더는 5초 뒤 팩을 그냥 보냅니다. "절대 안 지나간다"고는 말하지 않습니다.)`,
`${head(2, '설계 이유', '걱정되는 네 가지마다 장치를 하나씩 두었습니다.')}
${Q.map(([q, a, g], i) => `<div class="card"${i ? ` data-s="${i}"` : ''} style="left:${72 + (i % 2) * 740}px;top:${180 + (i > 1) * 336}px;width:716px;height:316px"><div class="abs" style="left:34px;top:26px;font-size:48px;letter-spacing:-1.5px;font-weight:900;line-height:1.3;color:#0B1F3A">${WHY[i]}</div><div class="abs" style="left:36px;top:104px;font-size:23px;font-weight:600;line-height:1.45;color:#5B6B80">${q}</div><div class="abs" style="left:34px;bottom:30px;right:34px;background:#ECFDF3;border-left:7px solid ${G};border-radius:8px;padding:12px 20px;font-size:25px;font-weight:700;color:#14532D">${a}</div><svg class="abs" viewBox="0 0 400 170" style="left:${318}px;top:30px;width:380px;height:162px" fill="none">${g}</svg></div>`).join('')}
<style>.stp{animation:stp 3.6s infinite;transform-box:fill-box;transform-origin:bottom}@keyframes stp{0%,60%{transform:scaleY(1)}70%,92%{transform:scaleY(.12)}}.blk{animation:blk 1.1s steps(2) infinite}@keyframes blk{50%{opacity:.35}}.mvp{animation:mvp 4s linear infinite}@keyframes mvp{from{transform:translateX(0)}to{transform:translateX(310px)}}</style>`, { todo: 1 });

// ───────── 03 판단
// 2.5개: 판정하는 비전 둘 + 로봇의 눈 (판정이 아니라 위치를 알려 준다). QR은 읽기만
const VS = [['비전 1', '위에서', img('v1_live'), 'AI', 'YOLOv8n', '셀 유무 · 극성', '뚜껑을 덮을지 말지', '#1D5F99'], ['비전 2', '옆에서', '', '규칙', 'OpenCV · 뚜껑 윗선 높이', '뚜껑 유무 · 들뜸', '어느 상자로 보낼지', '#1E6F66'], ['R2의 눈', '비스듬히', img('r2_cam'), 'AI', 'YOLO11n-pose + 방향 모델', '뚜껑 위치 · 각도', '로봇이 어디로 갈지', '#8F5B1A']];
add('비전 구성', 30, `구현으로 들어가겠습니다. 먼저 카메라입니다. 저희는 비전이 두 개 반이라고 부릅니다.
비전 1은 위에서 셀을 봅니다. AI가 셀이 있는지, 극성이 맞는지 판정합니다.
(클릭) 비전 2는 옆에서 뚜껑을 봅니다. 여기는 AI를 쓰지 않았습니다. 뚜껑 윗선 높이만 재면 되기 때문입니다.
(클릭) 나머지 반은 R2의 눈입니다. 합격과 불합격을 정하는 게 아니라, 뚜껑이 어디에 어떻게 놓였는지 로봇에게 알려 줍니다.
그리고 R1 옆 카메라는 셀 QR을 읽어서 기록을 시작합니다.
이 중 AI가 들어간 두 곳은 시연에서 1초도 안 걸리고 지나갑니다. 그래서 무엇을 보면 되는지 먼저 보여드리겠습니다.`,
`${head(3, '비전 구성', '판정하는 비전 둘, 그리고 로봇의 눈 하나')}
${VS.map(([t, w, src, m, md, see, use, c], k) => `<div class="card" data-s="${k}" style="left:${72 + k * 502}px;top:176px;width:452px;height:548px;overflow:hidden"><div class="abs" style="left:0;top:0;width:452px;height:290px;overflow:hidden;background:#050607">${src ? `<img alt="" src="${src}" style="width:100%;height:100%;object-fit:${k ? 'cover' : 'contain'};display:block">` : v2Pic(452, 290, 'meet')}<span class="pill" style="position:absolute;left:14px;bottom:12px;background:rgba(11,31,58,.9);color:#fff;font-size:19px">${w}</span></div>
<div class="abs" style="left:28px;top:310px;display:flex;align-items:center;gap:16px"><b style="font-size:40px">${t}</b><span class="pill" style="background:${m === 'AI' ? '#F4C542' : '#E2E8F0'};color:#1B2A41;font-size:20px;padding:4px 16px">${m}</span></div>
<div class="abs" style="left:28px;right:20px;top:384px;font-size:24px">${[['방식', md], ['보는 것', see]].map(([a, b]) => `<div style="display:grid;grid-template-columns:104px 1fr;padding:15px 0;border-top:1px solid #E2E8F0;align-items:center"><span class="mut" style="font-size:20px">${a}</span><b style="color:${a === '정하는 것' ? c : 'inherit'};white-space:nowrap;letter-spacing:-.5px">${b}</b></div>`).join('')}</div></div>`).join('')}
<div class="card" data-s="2" style="left:72px;top:744px;width:1456px;height:92px;display:flex;align-items:center;gap:24px;padding:0 32px;font-size:25px"><svg viewBox="0 0 60 60" width="56" height="56" fill="none">${qr(4, 4, 52)}</svg><b style="font-size:29px">QR 카메라</b><span style="color:${G};font-weight:900;font-size:30px">→</span><b style="font-size:29px">셀 ID</b></div>`, { steps: 2 });

add('셀 검사 AI', 25, `시연에서 볼 곳, 첫 번째는 비전 1입니다. 위에서 찍어 칸마다 플러스, 마이너스, 빈칸을 찾습니다.
왼쪽은 12월 20일 실제 판정 화면입니다. (클릭) 셀이 빠진 팩, (클릭) 셀이 뒤집힌 팩은 이렇게 생겼습니다. 정해진 순서만 따르는 라인이라면 그대로 뚜껑을 덮었을 팩입니다.
사진은 라인에서 직접 찍어 라벨을 붙였습니다. 163장으로 학습하고, 따로 둔 49장에서 플러스와 마이너스를 헷갈린 적은 없었습니다. 판정은 라인 옆 PC에서 0.2초에서 0.6초 걸립니다.
(질문 대비: YOLOv8n, 정밀도 0.995, 재현율 1.0. 같은 날 같은 자리 사진이라 조명이 바뀌면 다시 확인해야 합니다.)`,
`${head(3, '셀 검사 AI', '시연에서 볼 곳 ① 비전 1이 뚜껑을 덮기 전에 칸마다 극성과 빈자리를 봅니다.')}
${[['v1_live', [], '정상', 'g', 'OK', 0], ['v1_empty', [1], '셀 빠짐', 'r', 'NG', 1], ['v1_flip', [1], '극성 반대', 'r', 'NG', 2]].map(([f, b, t, c, r, s], i) => `<div class="card" data-s="${s}" style="left:${72 + i * 494}px;top:180px;width:468px;padding:14px 14px 20px">${v1(f, b)}<div style="display:flex;align-items:center;gap:16px;font-size:31px;font-weight:800;margin:16px 8px 0"><span class="pill ${c}">${r}</span>${t}</div></div>`).join('')}
<div style="left:72px;top:756px;width:1456px;display:grid;grid-template-columns:repeat(3,1fr);gap:26px">${[['163장', '직접 찍어 학습'], ['0건', '+ / − 혼동 (검증 49장)'], ['0.2 ~ 0.6초', '한 번 판정']].map(([a, b]) => `<div class="card" style="height:84px;display:flex;align-items:center;justify-content:center;gap:16px"><b style="font-size:31px;color:${N}">${a}</b><span class="mut" style="font-size:20px">${b}</span></div>`).join('')}</div>
<div class="src">왼쪽: 12/20 판정 화면 · 가운데, 오른쪽: 12/11 학습 사진과 사람이 붙인 라벨 · 시간: 12/20 판정 7건</div>`);

add('뚜껑 찾기 AI', 25, `시연에서 볼 곳, 두 번째는 로봇의 눈입니다. 뚜껑은 놓을 때마다 위치와 각도가 달라집니다.
카메라로 뚜껑의 위치를 찾고, (클릭) 얼마나 돌아갔는지 맞춰서, (클릭) 로봇이 집고 덮습니다.
놓인 자리가 달라도 맞춰 가는 것, 여러 종류를 만드는 라인으로 가는 첫걸음이라고 생각합니다.
(검증 사진은 8장뿐입니다. 12/21에 실물로 몇 번 중 몇 번 성공했는지 세어 그 숫자로 말합니다.)`,
`${head(3, '뚜껑 찾기 AI', '시연에서 볼 곳 ② R2가 뚜껑이 놓인 위치와 각도를 보고 집습니다.')}${ft('p_r2', 72, 180, 860, 660, '', 'R2가 돌아간 뚜껑을 찾아 집는 장면 · 10초')}
${[['찾기', '뚜껑이 어디에', `<g class="lid2"><rect x="70" y="36" width="110" height="78" rx="12" fill="#fff" stroke="${N}" stroke-width="4"/>${[[88, 54], [162, 54], [88, 96], [162, 96]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="5" fill="${N}"/>`).join('')}</g><rect x="50" y="14" width="150" height="122" rx="8" stroke="${G}" stroke-width="4" stroke-dasharray="14 8"/>`], ['맞추기', '얼마나 돌아갔나', `<g transform="rotate(24 125 75)"><rect x="70" y="36" width="110" height="78" rx="12" fill="#fff" stroke="${N}" stroke-width="4"/></g><g class="rot"><rect x="70" y="36" width="110" height="78" rx="12" stroke="${G}" stroke-width="5"/></g>`], ['덮기', '보정한 자세로', `<rect x="70" y="84" width="110" height="46" rx="8" fill="#fff" stroke="${N}" stroke-width="4"/><g class="dwn"><rect x="66" y="22" width="118" height="20" rx="6" fill="${G}"/></g>`]].map(([a, b, g], i) => `<div class="card" data-s="${i}" style="left:964px;top:${180 + i * 178}px;width:564px;height:160px"><svg class="abs" viewBox="0 0 250 150" style="left:14px;top:6px;width:246px;height:148px" fill="none">${g}</svg><div class="abs" style="left:296px;top:46px"><b style="font-size:46px">${a}</b></div></div>`).join('')}
<div class="card" style="left:964px;top:714px;width:564px;height:126px;display:flex;align-items:center;gap:24px;padding:0 34px;border-left:8px solid ${G};font-size:28px"><b>실물 성공</b>${todo('몇 번 중 몇 번')}</div>
<style>.rot{animation:rot 2.8s infinite;transform-origin:125px 75px}@keyframes rot{0%,15%{transform:rotate(0)}55%,90%{transform:rotate(24deg)}}.dwn{animation:dwn 2.8s infinite}@keyframes dwn{0%,15%{transform:none}55%,90%{transform:translateY(40px)}}</style>
<div class="src">YOLO11n-pose + 방향 모델 · 학습 47장 · 12/18 ~ 12/20</div>`, { todo: 1 });

add('화면', 30, `기록이 사람에게 닿는 곳이 화면입니다. 먼저 라인 앞의 작업자입니다. 어디서 멈췄나, 왜 멈췄나, 뭘 하면 되나. 라인 그림에서 일하는 설비에 색이 들어오고, 누르면 그 자리의 카메라 사진과 판정이 뜹니다.
패널이 오래된 Windows라 기존 툴로는 카메라 화면을 못 띄워서, 웹으로 직접 만들었습니다. HMI 네 대가 같은 화면을 봅니다.
(클릭) 다른 한 명은 라인을 관리하는 사람입니다. 지금 몇 개 만들었나, 어디가 제일 느린가, 이 팩에 뭐가 들었나를 봅니다.
(두 화면의 숫자는 시험용 값입니다. 물어보면 그렇게 답합니다. 실물 화면을 local/media에 hmi_p01.jpg, data.jpg로 넣으면 바뀝니다.)`,
`${head(3, '화면', '작업자에게는 멈춘 이유를, 관리자에게는 생산 현황을 보여 줍니다.')}
${[['작업자 · 웹 HMI', 'hmi_p01', 72, '어디서 멈췄고, 왜 멈췄고, 뭘 하면 되나', 'hmi', '#0284C7', 0], ['관리자 · 허브', 'data', 812, '몇 개 만들었고, 어디가 느리고, 이 팩에 뭐가 들었나', 'screen', '#15803D', 1]].map(([t, f, x, q, i, c, s]) => `<div class="card" data-s="${s}" style="left:${x}px;top:180px;width:716px;height:640px"><div class="abs" style="left:26px;top:24px;display:flex;align-items:center;gap:14px;font-size:36px;font-weight:800;color:${c}">${ic(i, 42)}${t}</div>${ft(f, 22, 104, 672, 504, '', '').replace('class="ft"', 'class="ft abs"')}</div>`).join('')}`);

// ───────── 04 시연
const NODE = ['투입', '① 비전 1', '② 뚜껑', '비전 2', '전압', '분류'], nx = i => 90 + i * 238;
const track = (y, t, c, bad) => `${txt(0, y - 62, t, 32, { a: 'start', c: '#fff', w: 800 })}<path d="M${nx(0)} ${y + 30}H${nx(5)}" stroke="#3B5578" stroke-width="8"/>${NODE.map((n, i) => { const skip = bad && i > 1 && i < 5, hot = bad && i === 1; return `<circle cx="${nx(i)}" cy="${y + 30}" r="${skip ? 12 : 25}" fill="${hot ? R : skip ? '#3B5578' : '#fff'}"/>${skip ? '' : ig(hot ? 'cam' : ['pack', 'cam', 'robot', 'cam', 'volt', 'store'][i], nx(i) - 17, y + 13, 34, hot ? '#fff' : N)}${txt(nx(i), y + 92, i === 5 ? (bad ? 'RETRY 박스' : 'GOOD 박스') : n, 23, { c: skip ? '#6E88A8' : hot ? '#FDA4AF' : i === 5 ? (bad ? '#FDA4AF' : '#86EFAC') : '#fff' })}`; }).join('')}<circle r="15" fill="${c}" stroke="#fff" stroke-width="5"><animateMotion dur="${bad ? 7 : 8}s" repeatCount="indefinite" path="M${nx(0)} ${y + 30}H${nx(5)}" calcMode="linear" ${bad ? 'keyPoints="0;.2;.2;1;1" keyTimes="0;.22;.5;.88;1"' : 'keyPoints="0;.2;.2;.4;.4;.6;.6;.8;.8;1;1" keyTimes="0;.12;.2;.3;.38;.48;.56;.66;.74;.86;1"'}/></circle>`;
add('실물 시연', 120, `판단, 연결, 기록을 이제 실물로 보여드리겠습니다. 두 개를 보냅니다.
정상 팩: 셀이 다 들어간 하우징이 비전 1로 갑니다. 뚜껑을 덮고, 비전 2, 전압을 지나 GOOD 박스까지 갑니다.
불량 팩: 셀 하나가 빠진 팩입니다. 비전 1에서 걸리고, 뚜껑을 덮지 않은 채 RETRY 박스로 갑니다. 셀만 다시 채우면 되는 팩이라 버리지 않고 따로 모읍니다.
(리허설에서 RETRY 박스로 가는지 먼저 확인합니다. NG 박스로 가면 "불량 박스로 갑니다"로 말합니다.)
마지막으로 방금 만든 팩의 이력을 엽니다.
(간격: 앞 팩이 R2 센서에 닿은 뒤에 다음 하우징을 올립니다. 불량 팩은 정상 팩이 박스에 들어간 뒤에 보냅니다. 붙여 보내면 앞 팩의 판정이 붙을 수 있습니다.)
(12/20 화면에서 R1은 하우징 하나에 316.8초였습니다. 발표를 시작할 때 미리 올려 둡니다.)
(멈추면 30초 기다리고, 안 풀리면 오른쪽 위 "백업 영상"을 누릅니다. 담당: 투입 __ / HMI __ / 화면 __ / 설명 __)`,
`${head(4, '실물 시연', '정상 팩 하나, 불량 팩 하나를 보냅니다. ①과 ②가 방금 본 AI입니다.')}<button data-go="부록 · 백업 영상" class="bk">백업 영상</button>
${svg(150, 200, 1300, 640, `${track(80, '정상 팩', G, 0)}${track(330, '셀 하나가 빠진 팩', R, 1)}<path d="M0 478H1300" stroke="#2A4468" stroke-width="2"/>${txt(0, 552, '방금 만든 팩의 이력 열기', 32, { a: 'start', c: '#fff', w: 800 })}`)}`, { dark: 1, todo: 1 });

// ───────── 팩 이력 + 역추적 한 장: 방금 그 팩 → 셀 → 측정 → 트레이 → 다시 팩
const ck = ['A', 'B', 'C', 'D'], BAD = 'A', TR = C[BAD].box, SAMETR = ck.filter(k => C[k].box === TR), OUT = P.boxmates || [], TWO = SAMETR.find(k => k !== BAD), ti = ck.indexOf(TWO);
const cy = i => 84 + i * 136;
add('역추적', 45, `생산성은 방금 라인으로 보셨고, 두 번째 목표인 추적성입니다. 방금 만든 팩의 기록입니다. 팩을 열지 않고도 안이 보입니다.
(클릭) 셀 네 개의 ID, (클릭) 자리마다 나온 판정과 값이 이 팩 번호에 묶여 있습니다.
이 팩은 GOOD, 정상입니다. (클릭) 그런데 출하하고 한참 뒤에 이 셀에서 문제가 나왔다고 가정해 보겠습니다. (클릭) 그 셀을 앞 공정에서 잰 전압과 저항, (클릭) 같이 담겨 온 박스까지 올라갑니다.
(클릭) 그리고 같은 박스의 다른 셀로 내려옵니다. 박스 하나에 네 개, 그중 두 개가 이 팩에 있습니다. 나머지 두 개가 들어간 팩까지, 셀 네 개만 확인하면 됩니다.
(나머지 두 셀이 어느 팩에 갔는지는 아직 모릅니다. 12/21 이력에서 찾아 채웁니다.)
(셀 ID와 비전 1 값은 12/20 실물 하우징입니다. 전압과 저항은 디지털 트윈의 시뮬레이션 값입니다. 팩 번호, 뚜껑, 비전 2, 팩 전압, 분류는 예시라서 끝까지 간 팩의 값으로 바꿉니다.)`,
`${head(4, '역추적', '목표 · 추적성: 출하한 팩의 셀 하나에 문제가 나오면, 어디까지 찾아갈 수 있을까요?')}
<div class="card" style="left:72px;top:180px;width:1456px;height:664px"></div>
<svg id="trc" viewBox="0 0 1456 664" style="left:72px;top:180px;width:1456px;height:664px" fill="none">
<g><rect x="1066" y="150" width="350" height="344" rx="26" fill="#0B1F3A"/>${ig('pack', 1180, 176, 120, '#38BDF8', 1.3)}${txt(1241, 352, P.pack, 58, { c: '#fff', w: 900 })}${txt(1241, 396, P.voltage, 27, { c: '#C7D6E6' })}<rect x="1156" y="424" width="170" height="46" rx="23" fill="#15803D"/>${txt(1241, 456, P.result, 25, { c: '#fff' })}</g>
<g data-s="1">${ck.map((k, i) => `<path d="M1064 ${250 + i * 44}C980 ${250 + i * 44} 1000 ${cy(i) + 10} 940 ${cy(i) + 10}" stroke="#C3CEDC" stroke-width="4"/><g class="cl ${k === BAD ? 'b' : SAMETR.includes(k) ? 's' : 'o'}"><rect x="640" y="${cy(i) - 44}" width="300" height="108" rx="14" fill="#fff" stroke="#9FB0C3" stroke-width="2.5"/>${ig('cell', 654, cy(i) - 20, 60, C[k].pole === '+' ? '#D99A00' : B)}${txt(728, cy(i) + 2, `${k} 칸 (${C[k].pole})`, 19, { a: 'start', w: 600, c: '#5B6B80' })}${txt(728, cy(i) + 34, C[k].id, 26, { a: 'start', w: 800 })}</g>`).join('')}</g>
<g data-s="2"><rect x="640" y="590" width="776" height="54" rx="12" fill="#ECFDF3" stroke="${G}" stroke-width="1.5"/>${[['비전 1', P.steps[0]], ['뚜껑', P.steps[1]], ['비전 2', P.steps[2]], ['전압', P.voltage], ['분류', P.result]].map(([a, b], i) => `${txt([660, 836, 966, 1086, 1262][i], 624, a, 18, { a: 'start', w: 500, c: '#5B6B80' })}${txt([722, 880, 1028, 1130, 1306][i], 624, b, 18, { a: 'start', w: 800, c: '#14532D' })}`).join('')}</g>
<g data-s="3"><rect x="634" y="${cy(0) - 50}" width="312" height="120" rx="18" stroke="${R}" stroke-width="7"/><path d="M1064 250C980 250 1000 ${cy(0) + 10} 946 ${cy(0) + 10}" stroke="${R}" stroke-width="7"/><rect x="1066" y="62" width="350" height="72" rx="14" fill="#FEF2F2" stroke="${R}" stroke-width="3"/>${txt(1241, 92, '가정', 18, { c: '#5B6B80' })}${txt(1241, 121, '출하 뒤 A 칸 셀에 문제', 24, { c: '#B91C1C', w: 800 })}</g>
<g data-s="4">${wire(`M634 ${cy(0) + 10}H572`, '#fff', 0, R, 7, 3)}<rect x="330" y="${cy(0) - 54}" width="240" height="128" rx="14" fill="#FEF2F2" stroke="${R}" stroke-width="3"/>${ig('measure', 346, cy(0) - 20, 56, R)}${txt(416, cy(0) - 18, '셀 검사', 19, { a: 'start', w: 600, c: '#5B6B80' })}${txt(416, cy(0) + 14, `${C[BAD].ocv.toLocaleString()} mV`, 25, { a: 'start', w: 800 })}${txt(416, cy(0) + 46, `${C[BAD].ir} mΩ`, 25, { a: 'start', w: 800 })}</g>
<g data-s="5">${wire(`M330 ${cy(0) + 10}H150V${cy(1) + 34}`, '#fff', 1, R, 7, 3)}<rect x="36" y="${cy(1) + 34}" width="250" height="128" rx="14" fill="#FEF2F2" stroke="${R}" stroke-width="3"/>${ig('lot', 50, cy(1) + 68, 56, R)}${txt(120, cy(1) + 84, '같은 박스', 19, { a: 'start', w: 600, c: '#5B6B80' })}${txt(120, cy(1) + 120, TR.replace('R0016-', ''), 30, { a: 'start', w: 800 })}</g>
<g data-s="6">${TWO ? wire(`M286 ${cy(2) - 2}C460 ${cy(2) - 2} 460 ${cy(ti) + 10} 632 ${cy(ti) + 10}`, '#fff', 2, '#F59E0B', 7, 3) + `<path d="M946 ${cy(ti) + 10}C1000 ${cy(ti) + 10} 990 ${250 + ti * 44} 1064 ${250 + ti * 44}" stroke="#F59E0B" stroke-width="7"/><rect x="634" y="${cy(ti) - 50}" width="312" height="120" rx="18" stroke="#F59E0B" stroke-width="7"/>` : ''}
${OUT.map((id, i) => `<path d="M161 382V${472 + i * 52}H190" stroke="#F59E0B" stroke-width="5"/><rect x="190" y="${450 + i * 52}" width="380" height="44" rx="10" fill="#FFFBEB" stroke="#F59E0B" stroke-width="2.5"/>${txt(208, 480 + i * 52, id, 21, { a: 'start', w: 800 })}${txt(552, 480 + i * 52, '들어간 팩 조회', 18, { a: 'end', c: '#8A5A00' })}`).join('')}
<rect x="36" y="562" width="534" height="80" rx="14" fill="#0B1F3A"/>${txt(60, 613, '확인할 셀', 27, { a: 'start', c: '#C7D6E6' })}${txt(546, 621, `${SAMETR.length + OUT.length}개`, 54, { a: 'end', w: 900, c: '#86EFAC' })}</g></svg>
<style>.slide[data-n="3"]>#trc .o,.slide[data-n="4"]>#trc .o,.slide[data-n="5"]>#trc .o,.slide[data-n="6"]>#trc .o,.slide[data-n="3"]>#trc .s,.slide[data-n="4"]>#trc .s,.slide[data-n="5"]>#trc .s{opacity:.35}.cl{transition:opacity .4s}</style>
<div class="src">셀 ID · 비전 1: 12/20 실물 · 전압 · 저항: 디지털 트윈${P.sample ? ' · 팩 번호 · 뚜껑 · 비전 2 · 팩 전압 · 분류는 예시' : ''}</div>`, { steps: 6, todo: P.sample });

// ───────── 05 결과 · 과제
// 목표(생산성 · 추적성) → 만든 것 → 숫자. 숫자는 라인 조정이 끝난 뒤 공용 DB에서 뽑는다
const RS = [['불량을 일찍 걸러 덜 멈추는 라인', '뚜껑을 덮기 전에 비전 1이 거름', [['끝까지 간 팩', todo('몇 개')], ['잡은 불량', todo('몇 개 중 몇 개')], ['R1 셀 투입 시간', `316.8초 → ${todo('다시 재기')}`]]], ['셀 하나까지 찾아가는 기록', '팩 번호 하나로 셀 · 판정 · 전압까지', [['셀 ID 기록', todo('몇 %')], ['DB에 남은 팩 이력', todo('몇 팩')], ['문제 셀 하나에서', '셀 4개로']]]];
add('결과', 40, `처음에 목표를 두 가지로 잡았습니다. 생산성과 추적성입니다. 방금 시연과 이력에서 보신 것을 이 목표에 맞춰 정리하겠습니다.
생산성은, 뚜껑을 덮기 전에 비전 1이 불량을 걸렀습니다. 끝까지 간 팩은 __개, 일부러 넣은 불량 __개 중 __개를 잡았습니다. 가장 오래 걸린 R1은 316.8초에서 __초로 줄였습니다.
(클릭) 추적성은, 팩 번호 하나로 든 셀과 판정, 전압이 나옵니다. 셀 ID는 __%가 기록됐고, 문제 셀 하나에서 확인할 셀 네 개로 좁혔습니다.
(노란 칸은 지금 하는 라인 조정이 끝난 뒤 공용 DB에서 찾아 채웁니다. 시험한 팩 수를 꼭 같이 말합니다. "셀 4개"는 앞 장 예시의 값입니다.)
(316.8초는 12/20 R1 화면 값이고 속도 30%였습니다. 기다린 시간이 들었는지 확인합니다.)`,
`${head(5, '결과', '처음에 잡은 목표 두 가지로 정리하겠습니다.')}
${RS.map(([g, d, ns], k) => { const [t, , c, i] = GOAL[k]; return `<div class="card" data-s="${k}" style="left:${72 + k * 742}px;top:180px;width:714px;height:656px;overflow:hidden"><div class="abs" style="left:0;top:0;width:714px;height:150px;background:var(--nv);color:#fff;border-left:10px solid ${c};display:flex;align-items:center;gap:26px;padding:0 34px"><span style="color:${c}">${ic(i, 72)}</span><div><span style="font-size:20px;color:#9CC3E6">목표</span><b style="display:block;font-size:52px;line-height:1.15">${t}</b></div></div>
<div class="abs" style="left:40px;right:40px;top:158px">${ns.map(([a, b]) => `<div style="height:160px;border-bottom:1px solid #E2E8F0;display:flex;align-items:center;justify-content:space-between"><span style="font-size:29px">${a}</span><b class="num" style="font-size:42px">${b}</b></div>`).join('')}</div></div>`; }).join('')}
<div class="src">R1 316.8초: 12/20 R1 화면</div>`, { steps: 1, todo: 1 });

const PB = [['trace', '셀 QR', 'QR이 안 읽힘', '라벨 두 장', 1], ['cam', '로봇의 눈', '각도 59.9° 오차', '2.75°', 1], ['pack', '하우징', '뚜껑이 안 잠김', '자석 겹치기'], ['plc', 'PLC · 장비', '붙이면 멈춤', '배선 · 장비까지 확인'], ['hmi', 'HMI', '카메라 화면이 안 뜸', '웹 HMI 제작'], ['hub', '데이터', '순간 신호를 놓침', '유지되는 값 읽기']];
add('부딪힌 문제', 35, `여기까지 오면서 부딪힌 문제들입니다. 맡은 곳마다 하나씩 골랐습니다.
셀 QR은 같은 셀인데 읽혔다 안 읽혔다 했고, 로봇의 눈은 뚜껑 각도를 크게 틀렸습니다.
하우징은 높이만 계속 고쳤는데, 알고 보니 스프링이 자석보다 센 힘 문제였습니다. PLC는 따로 돌릴 때는 됐는데 로봇과 전압 측정이 붙으면서 멈췄고, 래더만 보지 않고 배선과 장비를 눈으로 따라가며 찾았습니다.
HMI 패널은 Windows 7이라 카메라 화면이 안 떠서 웹 HMI를 직접 만들었고, 데이터는 순간 신호를 놓쳐서 유지되는 값을 읽게 바꿨습니다.
(클릭) 이 중 두 가지만 자세히 보겠습니다.
(59.9°는 뚜껑 AI를 맡은 조원의 기록, 2.75°는 학습 기록의 검증 평균입니다.)`,
`${head(5, '부딪힌 문제', '맡은 곳마다 막힌 이유가 달랐습니다.')}
${PB.map(([i, a, p, s, hot], k) => `<div class="card" style="left:${72 + (k % 3) * 494}px;top:${180 + (k > 2) * 336}px;width:468px;height:316px"><div class="abs" style="left:28px;top:22px;display:flex;align-items:center;gap:14px;color:${N}">${ic(i, 48)}<b style="font-size:30px">${a}</b></div><div class="abs" style="left:28px;right:22px;top:104px;font-size:36px;font-weight:800;letter-spacing:-1px;line-height:1.4">${p}</div><div class="abs" style="left:28px;right:28px;bottom:26px;height:92px;background:#ECFDF3;border-left:7px solid ${G};border-radius:8px;padding:0 18px;display:flex;align-items:center;font-size:32px;font-weight:800;color:#14532D">${s}</div></div>${hot ? `<div data-s="1" style="left:${72 + (k % 3) * 494 - 4}px;top:176px;width:476px;height:324px;border:6px solid ${Y};border-radius:18px"><span class="pill" style="position:absolute;right:16px;top:16px;background:${Y};color:#1B2A41;font-size:20px">자세히</span></div>` : ''}`).join('')}`, { steps: 1 });

const im = (i, n, sub, ps, notes, o = {}) => add(o.app ? '부록 · ' + n : '개선 ' + i, 25, notes, `${head(o.app ? '부록' : 5, n, sub)}${ps.map(([e, c, g, t], k) => `<div class="card im"${k ? ` data-s="${k}"` : ''} style="--c:${c};left:${72 + k * 502}px"><em>${e}</em>${g}<p${t.includes('<br>') ? '' : ' style="top:492px;font-size:44px;font-weight:800;text-align:center"'}>${t}</p></div>${k ? `<div class="arw" data-s="${k}" style="left:${72 + k * 502 - 50}px">→</div>` : ''}`).join('')}`, o);
const CELL = (x, y, w, h, s = '') => `<rect x="${x + w * .36}" y="${y - 16}" width="${w * .28}" height="18" rx="4" fill="#B8C5D1"/><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="14" fill="${Y}"/><rect x="${x}" y="${y}" width="${w}" height="34" rx="14" fill="#E8EEF4"/>${s}`;
im(1, 'QR 판독', '라벨을 키우고 앞뒤로 두 장 붙였습니다.', [
  ['문제', '#DC2626', `<svg viewBox="0 0 450 380" fill="none">${CELL(60, 70, 110, 250, qr(88, 160, 54))}${CELL(280, 70, 110, 250)}<circle cx="115" cy="350" r="22" fill="${G}"/><path d="M104 350l8 8 15-17" stroke="#fff" stroke-width="5"/><circle cx="335" cy="350" r="22" fill="${R}"/><path d="M326 341l18 18M344 341l-18 18" stroke="#fff" stroke-width="5"/></svg>`, 'QR이 안 읽힘'],
  ['원인', '#B45309', `<svg viewBox="0 0 450 380" fill="none"><g class="spn" style="transform-origin:225px 150px"><circle cx="225" cy="150" r="92" fill="${Y}" stroke="#B88300" stroke-width="3"/><circle cx="225" cy="150" r="34" fill="#E8EEF4"/><path d="M196 239A92 92 0 0 0 254 239" stroke="#0F172A" stroke-width="16"/></g><path d="M225 296 158 246M225 296l67-50" stroke="#38BDF8" stroke-width="4" stroke-dasharray="9 8"/>${ig('cam', 191, 296, 68, N)}</svg>`, '셀이 돌아감'],
  ['해결', '#15803D', `<svg viewBox="0 0 450 380" fill="none"><g class="spn" style="transform-origin:225px 150px"><circle cx="225" cy="150" r="92" fill="${Y}" stroke="#B88300" stroke-width="3"/><circle cx="225" cy="150" r="34" fill="#E8EEF4"/><path d="M178 229A92 92 0 0 0 272 229M178 71A92 92 0 0 1 272 71" stroke="${G}" stroke-width="18"/></g><path d="M225 296 158 246M225 296l67-50" stroke="#38BDF8" stroke-width="4" stroke-dasharray="9 8"/>${ig('cam', 191, 296, 68, N)}${qr(372, 40, 52)}${qr(372, 112, 52)}</svg>`, '앞뒤로 두 장'],
], `첫 번째, 기록의 시작인 QR입니다.
같은 셀인데 읽혔다 안 읽혔다 했습니다. (클릭) 셀이 둥글어서, 집을 때마다 돌아간 각도가 달랐습니다.
(클릭) 라벨을 1.5센티로 키우고 앞뒤로 두 장 붙였습니다. 그래도 안 읽히면 로봇이 셀을 돌려서 다시 읽습니다.
(실제 카메라 사진이 있으면 그림 대신 넣습니다.)`);
const lid = (x, y, a, c = N, o = '') => `<g transform="translate(${x} ${y}) rotate(${a})" ${o}><rect x="-74" y="-52" width="148" height="104" rx="14" fill="#fff" stroke="${c}" stroke-width="5"/>${[[-54, -34], [54, -34], [-54, 34], [54, 34]].map(([p, q]) => `<circle cx="${p}" cy="${q}" r="6" fill="${c}"/>`).join('')}<circle cx="-16" r="10" stroke="${c}" stroke-width="4"/><circle cx="16" r="10" stroke="${c}" stroke-width="4"/></g>`;
const dirA = (x, y, a, c, r = 124) => `<g transform="translate(${x} ${y}) rotate(${a})"><path d="M0 0H${r}M${r - 20} -14 ${r} 0l-20 14" stroke="${c}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/></g>`;
im(2, '뚜껑 각도', '위치와 방향을 모델 두 개로 나눴습니다.', [
  ['문제', '#DC2626', `<svg viewBox="0 0 450 380" fill="none">${lid(225, 200, 20)}${dirA(225, 200, 20, G, 150)}${dirA(225, 200, -40, R, 150)}<path d="M320 235A101 101 0 0 0 302 135" stroke="${R}" stroke-width="4" stroke-dasharray="7 6"/>${txt(372, 92, 'AI가 본 방향', 20, { c: R })}${txt(392, 300, '실제 방향', 20, { c: '#15803D' })}</svg>`, '평균 59.9° 오차'],
  ['원인', '#B45309', `<svg viewBox="0 0 450 380" fill="none">${lid(120, 110, 20)}${txt(120, 206, '원래 사진', 20)}${wire('M222 110H262', '#B45309', 0, '#D6B98F', 5)}<g transform="translate(340 110) rotate(20)"><rect x="-40" y="-28" width="80" height="56" rx="8" fill="#E2E8F0" stroke="#94A3B8" stroke-width="4"/><rect x="-18" y="-9" width="36" height="18" rx="9" fill="#94A3B8"/></g>${txt(340, 206, '줄이면 구멍이 뭉개짐', 20, { c: '#B45309' })}<g transform="translate(120 300) scale(.62)">${lid(0, 0, 20)}</g><path d="M225 250V350" stroke="#94A3B8" stroke-width="3" stroke-dasharray="8 7"/><g transform="translate(330 300) scale(-.62 .62)">${lid(0, 0, 20)}</g>${txt(225, 376, '좌우로 뒤집은 학습 사진', 20, { c: '#B45309' })}</svg>`, '방향을 헷갈림'],
  ['해결', '#15803D', `<svg viewBox="0 0 450 380" fill="none"><rect x="20" y="24" width="410" height="150" rx="12" fill="#F1F5F9"/>${txt(44, 62, '① 위치', 24, { a: 'start', w: 800 })}<rect x="210" y="44" width="180" height="112" rx="6" stroke="${G}" stroke-width="4" stroke-dasharray="12 8"/><g transform="translate(300 100) scale(.62)">${lid(0, 0, 20)}</g><rect x="20" y="194" width="410" height="170" rx="12" fill="#F1F5F9"/>${txt(44, 232, '② 방향', 24, { a: 'start', w: 800 })}<circle cx="300" cy="279" r="76" fill="#fff" stroke="${G}" stroke-width="4"/><g transform="translate(300 279) scale(.7)">${lid(0, 0, 20)}${dirA(0, 0, 20, G, 104)}</g></svg>`, '평균 2.75°'],
], `두 번째, 로봇의 눈입니다. 뚜껑 각도가 평균 60도 가까이 틀려서, 로봇에게 엉뚱한 방향을 알려 주고 있었습니다.
(클릭) AI 하나에 위치와 방향을 같이 맡긴 게 문제였습니다. 사진을 줄이면서 방향을 알려 주는 구멍이 뭉개졌고, 학습할 때 좌우로 뒤집은 사진까지 섞여 방향을 헷갈렸습니다.
(클릭) 그래서 AI는 위치만 찾고, 방향은 위에서 본 모양으로 펴서 따로 배운 모델이 맡게 했습니다. 평균 2.75도까지 줄었습니다.
(59.9도, 최대 138도는 조원의 기록입니다. 2.75도는 검증 사진 평균이고 중앙값은 1.68도입니다. 질문 대비: 라인에서는 받침대 높이차 약 6.5 mm를 로그 13건으로 찾아 자리마다 집는 높이를 따로 줬습니다.)`);

// NEXT: 지금 라인 그림 둘레에, 더 하면 붙는 것. 주문 → 라인 → 팩 여권 → 데이터가 다시 앞으로 도는 고리 (인원 · 기간은 부록 NEXT와 같은 어림값)
const NX = (k, x, y, w, h, i, f, c, t, d, m, art = '', aw = 0) => `<div class="card" data-s="${k}" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px;border-top:8px solid ${c};overflow:hidden">${art ? `<svg class="abs" viewBox="0 0 ${aw} 130" style="${w > 300 ? `right:14px;top:26px` : `left:${(w - aw) / 2}px;top:110px`};width:${aw}px;height:130px" fill="none">${art}</svg>` : ''}<div class="abs" style="left:22px;top:${h < 120 ? 6 : 16}px;display:flex;align-items:center;gap:8px;font-size:22px;font-weight:700;color:${c}">${ic(i, 26)}${f}</div><b class="abs" style="left:22px;top:${h < 120 ? 36 : 54}px;font-size:36px;letter-spacing:-1px;white-space:nowrap">${t}</b></div>`;
const nk = 860 / L.box.base[2], nxy = ([x, y]) => [370 - 72 + (x - L.box.base[0]) * nk, 392 - 170 + (y - L.box.base[1]) * nk], [r2x, r2y] = nxy(top('r2')), [v1x, v1y] = nxy(up(L.at.c4, 0));
add('NEXT', 45, `마지막으로 다음 단계입니다. 가운데가 지금 저희 라인입니다. 여기에 분야마다 하나씩 붙이면 이런 그림이 됩니다.
(클릭) PLC는 주문을 받습니다. 4셀 두 개, 6셀 하나, 이렇게 섞인 주문이 작업 지시가 되어 라인으로 들어갑니다.
(클릭) 로봇은 실패한 기록으로 배워서, 사람이 고쳐 주지 않아도 다시 집습니다.
(클릭) 비전은 빠진 셀과 뒤집힌 셀을 넘어, 찍힘이나 오염 같은 새 불량까지 봅니다.
(클릭) 데이터는 팩에 QR을 붙여 이력을 바로 열고, 쌓인 값으로 팩 전압을 미리 예측해서 나쁜 셀 조합을 조립 전에 거릅니다. 끝난 데이터가 다시 맨 앞으로 돌아오는 고리입니다.
(클릭) 그리고 이 경험은 각자에게 남습니다. 설비 통합, 비전 로봇, 현장 AI, 추적 데이터입니다.
(그림은 앞으로의 계획입니다. 인원 · 기간은 화면에서 뺐고, 물어보면 부록 NEXT 표를 엽니다. 지금 팀 속도로 어림한 값입니다.)`,
`${head(5, 'NEXT', '지금 라인에 분야마다 하나씩 더하면')}
${svg(72, 170, 1456, 676, `<rect x="288" y="206" width="880" height="262" rx="18" fill="#4A5B72"/>
<g data-s="1">${wire('M272 337H296', '#1E6F66', 0, '#9CCFC8', 8)}</g>
<g data-s="2">${wire(`M${r2x + 90} 190V212C${r2x + 90} 226 ${r2x + 30} 214 ${r2x + 8} ${r2y + 26}`, '#7DD3FC', 1, '#12305A', 6)}</g>
<g data-s="3">${wire(`M${v1x - 130} 190V206C${v1x - 130} 260 ${v1x - 60} ${v1y} ${v1x - 8} ${v1y}`, '#7DD3FC', 2, '#1D5F99', 6)}</g>
<g data-s="4">${wire('M1160 337H1184', '#8F5B1A', 0, '#D6B98F', 8)}${wire('M1320 470V545H1162', '#8F5B1A', 1, '#D6B98F', 7)}${wire('M296 545H136V474', '#8F5B1A', 2, '#D6B98F', 7)}<path d="M122 492l14-18 14 18" stroke="#8F5B1A" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/></g>`)}
<i class="L-base" style="position:absolute;left:370px;top:392px;width:860px;height:${L.box.base[3] * nk}px;background-size:100% 100%"></i>
${NX(1, 72, 372, 272, 268, 'plc', 'PLC · HMI', '#1E6F66', '주문 생산', '섞인 주문이 작업 지시로', '2명 · 3주', `${pk4(4, 8, .72)}${pk4(82, 8, .72, 6)}${txt(39, 100, '× 2', 20)}${txt(133, 100, '× 1', 20)}`, 190)}
${NX(2, 800, 166, 430, 194, 'robot', '로봇', '#12305A', '스스로 재시도', '실패 기록으로 배워<br>다시 집기', '2명 · 기록이 쌓인 뒤', `<path d="M112 34A50 50 0 1 0 122 82" stroke="#12305A" stroke-width="7" stroke-linecap="round"/><path d="M92 28l22 8-6 22" stroke="#12305A" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/><g transform="translate(76 66) scale(.42)">${lid(0, 0, 20, '#12305A')}</g>`, 150)}
${NX(3, 330, 166, 430, 194, 'cam', '비전 · AI', '#1D5F99', '새 불량까지', '라인 사진을 모아<br>찍힘 · 오염도 학습', todo('인원 · 기간'), `<circle cx="52" cy="66" r="42" fill="${Y}"/><path d="M34 48l16 14-6 10 20 14" stroke="#0F172A" stroke-width="4"/><circle cx="142" cy="66" r="42" fill="${B}"/><path d="M128 54c10-12 30-4 28 10s-18 18-26 10-10-12-2-20Z" fill="#5C3A10"/><rect x="4" y="18" width="96" height="96" rx="8" stroke="${R}" stroke-width="4"/><rect x="94" y="18" width="96" height="96" rx="8" stroke="${R}" stroke-width="4"/>`, 194)}
${NX(4, 1256, 372, 272, 268, 'trace', '데이터', '#8F5B1A', '팩 여권', 'QR을 찍으면 이력이 열림', '1명 · 2주', `${pk4(4, 16, .86)}${qr(110, 24, 64)}`, 190)}
${NX(4, 370, 664, 860, 106, 'db', '데이터', '#8F5B1A', '미리 거르기', '', '', '')}${svg(700, 676, 500, 84, `<g data-s="4">${ig('cell', 40, 14, 56, '#8F5B1A')}${wire('M112 42H196', '#8F5B1A', 0, '#D6B98F', 5)}${ig('measure', 212, 14, 56, '#8F5B1A')}${wire('M284 42H368', '#8F5B1A', 1, '#D6B98F', 5)}${ig('pack', 384, 12, 60, '#8F5B1A')}</g>`)}
<div data-s="5" style="left:72px;top:786px;width:1456px;height:58px;border-radius:12px;background:var(--nv);color:#fff;display:flex;align-items:center;justify-content:space-around;font-size:22px;font-weight:700"><span style="color:#7DD3FC">각자 가져가는 것</span>${['설비를 묶는 제어', '비전과 엮은 로봇', '현장 사진으로 배우는 AI', 'MES · 추적 DB'].map(t => `<span>${t}</span>`).join('')}</div>`, { steps: 5, todo: 1 });

const DID = [['셀 검사 AI', '뚜껑을 찾는 로봇'], ['로봇 3 · PLC 5 · 비전 4', '끝까지 따라가는 불량 신호'], ['팩 번호 하나로 이력', '셀까지 역추적']];
add('정리', 35, `정리하겠습니다. 처음에 제조가 가는 방향 세 가지를 말씀드렸습니다.
로봇은 보고 판단하는 쪽으로, 라인은 여러 종류를 만들도록 연결되는 쪽으로, 제품은 이력이 따라다니는 쪽으로 가고 있습니다. 그래서 현장에는 판단, 연결, 기록 역량이 필요합니다.
(클릭) 저희는 셀 검사 AI와 뚜껑 찾는 로봇으로 판단을, (클릭) 한 라인으로 묶은 로봇과 PLC로 연결을, (클릭) 셀까지 거슬러 가는 이력으로 기록을 직접 만들어 봤습니다.
교육장의 작은 라인이지만, 지금 현장이 찾는 역량을 처음부터 끝까지 해 본 사람들이 저희 2조입니다.
(실물로 안 된 것이 있으면 slides.js의 DID에서 그 줄을 빼거나 고칩니다.)`,
`${head(5, '정리', '제조가 가는 방향에 필요한 역량을, 라인 하나에 직접 담았습니다.')}
${TR3.map(([a, i, c, t], k) => { const y = 180 + k * 222; return `<div class="card rw" style="--i:${k};left:72px;top:${y}px;width:760px;height:204px;overflow:hidden"><div class="abs" style="left:0;top:0;width:230px;height:204px;background:${c};color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px">${ic(i, 66)}<b style="font-size:46px;line-height:1.1">${a}</b></div><div class="abs" style="left:262px;top:28px;right:16px"><b style="display:block;font-size:36px;letter-spacing:-1px;line-height:1.3;margin-top:14px">${t}</b><b class="num" style="display:block;font-size:40px;color:${c};margin-top:8px">${TV[k][0]}</b></div></div>
<div data-s="${k + 1}" style="left:836px;top:${y}px;width:692px;height:204px">${svg(0, 72, 64, 60, wire('M2 30H56', c, k, '#C3CEDC', 6)).replace('style="', 'class="abs" style="')}<div class="card abs" style="left:66px;top:0;width:626px;height:204px;border-left:10px solid ${c};padding:0 34px;display:flex;flex-direction:column;justify-content:center"><div style="font-size:32px;font-weight:700;line-height:1.7">${DID[k].join('<br>')}</div></div></div>`; }).join('')}`, { steps: 3, todo: 1 });

add('감사합니다', 10, `지금까지 팀 CellPacktory였습니다.
들어주셔서 감사합니다.`,
`${ft('end', 0, 0, 1600, 900, '', '') || scene(0, 0, 1600, 900, { k: 1.5, pan: 1 })}<div style="inset:0;background:linear-gradient(90deg,rgba(11,31,58,.96) 30%,rgba(11,31,58,.45))"></div>
<div style="left:90px;top:250px;font-size:120px;font-weight:900;letter-spacing:-5px">감사합니다</div><div style="left:96px;top:426px;font-size:40px;color:#C7D6E6">Q &amp; A</div><img src="${LOGO}" alt="CellPacktory" style="left:90px;top:740px;width:360px">`, { dark: 1, todo: 1 });

// ───────── 부록 (질문용)
add('부록 · 백업 영상', 0, `시연이 멈췄을 때만 엽니다. 왼쪽이 실제 라인, 오른쪽이 같은 순간의 화면입니다. 끝나면 오른쪽 위 "역추적으로"를 눌러 발표로 돌아갑니다.`,
`${head('부록', '백업 영상', '정상 팩과 불량 팩이 라인을 지나가는 모습입니다.')}<button data-go="역추적" class="bk">역추적으로</button>
${ft('line', 72, 180, 900, 640, '실물', '실물 라인 영상<br>정면 고정, 가로 · line.mp4')}${ft('live3d', 996, 180, 532, 640, '화면', '같은 순간의 화면<br>live3d.mp4')}`, { app: 'A0', todo: 1 });
add('부록 · PLC 신호', 0, `"PLC끼리는 어떻게 통하나요?" 질문용. 다섯 대가 모두 R3 PLC(.110)를 거칩니다. 그래서 .110을 맨 먼저 켭니다.`,
`${head('부록', 'PLC 신호', '다섯 대 모두 R3 PLC(.110)를 거쳐 전달')}
<table style="top:190px"><tr><th style="width:340px">구간</th><th>보냄</th><th>받을 수 있음</th><th>NG 표시</th></tr>
${[['R1 → 비전 1', 'B203 → B240 → B140', '–', '–'], ['비전 1 → R2', 'B202 → B230 → B130', 'B209 → B241 → B141', 'B212 → B232 → B132'], ['R2 → 전압', 'B201 → B220 → B120', 'B208 → B231 → B131', 'B211 → B222 → B122'], ['전압 → R3', 'B200 → B300', 'B223 → B123', 'B20D → B30D']].map(r => `<tr>${r.map((c, i) => `<td${i ? ' class="num"' : ' class="k"'}>${c}</td>`).join('')}</tr>`).join('')}</table><div class="src">래더 12/18 ~ 12/19</div>`, { app: 'A1' });
add('부록 · AI 학습', 0, `"AI를 어떻게 학습했나요?" 질문용. 비전 2는 AI를 쓰지 않고 뚜껑 윗선 높이를 재서 판정합니다.`,
`${head('부록', 'AI 학습', '직접 찍은 사진 · 라인 옆 PC에서 실행')}
<table style="top:190px"><tr><th style="width:300px"></th><th style="width:560px">비전 1 · 셀 검사</th><th>R2 · 뚜껑 찾기</th></tr>
${[['모델', 'YOLOv8n', 'YOLO11n-pose + 방향 모델'], ['찾는 것', '+ · − · 빈칸', '뚜껑 위치 · 방향'], ['사진', '학습 163 · 검증 49', '학습 47 · 검증 8'], ['검증 결과', '정밀도 0.995 · 재현율 1.0 · 혼동 0', '각도 오차 중앙값 1.7° · 최대 15.3°'], ['학습한 날', '12/11', '12/18 · 방향 12/20']].map(r => `<tr>${r.map((c, i) => `<td${i ? '' : ' class="k"'}>${c}</td>`).join('')}</tr>`).join('')}</table><div class="src">실물 운전 성공률은 따로 잰다</div>`, { app: 'A2' });
add('부록 · NEXT', 0, `"앞으로 구체적으로 무엇을?" 질문용. 인원과 기간은 지금 팀 속도로 어림한 값입니다.`,
`${head('부록', 'NEXT', '분야별로 풀 문제와 기준')}
<table style="top:190px"><tr><th style="width:170px">분야</th><th style="width:200px">단계</th><th>지금 문제</th><th>추가 개발</th><th>풀리는 기준</th><th>인원 · 기간</th></tr>
${[['PLC · HMI', '주문 생산', '주문과 라인이 따로', '주문 → 작업 지시 → 4셀 · 6셀', '주문마다 실적', '2명 · 3주'], ['로봇', '스스로 재시도', '위치가 어긋나면 사람이 고침', '사진 · 실패 · 조작 기록으로 학습', '사람 없이 다시 집기', '2명 · 기록이 쌓인 뒤'], ['비전 · AI', '새 불량까지', '빈칸 · 극성 · 뚜껑만 봄', '라인 사진을 모아 찍힘 · 오염 학습', '새 불량도 비전 1에서 걸림', todo('인원 · 기간')], ['데이터', '팩 여권', '이력을 사람이 화면에서 찾음', '팩 QR을 찍으면 이력이 열림', '휴대폰으로 조회', '1명 · 2주'], ['데이터', '미리 거르기', '전압은 다 조립한 뒤에 앎', '셀 검사값으로 팩 전압 예측', '조립 전에 NG 조합 표시', '2명 · 4~6주']].map(r => `<tr>${r.map((c, i) => `<td${i ? '' : ' class="k"'}>${c}</td>`).join('')}</tr>`).join('')}</table>`, { app: 'A3', todo: 1 });
const pic = (f, flt, tag = '') => `<div class="pic" style="padding:0 35px"><div class="v1" style="height:380px;width:380px"><img alt="" src="${img(f)}" style="${flt}"></div>${tag ? `<span class="pill" style="position:absolute;left:50px;bottom:14px;font-size:17px;background:#F4C542">${tag}</span>` : ''}</div>`;
im(2, '카메라 색', '카메라 색이 잡힐 때까지 기다린 뒤 찍습니다.', [
  ['문제', '#DC2626', pic('v1_live', 'filter:sepia(1) saturate(5) hue-rotate(165deg) brightness(.8)', '재현 이미지'), '사진이 파랗게 찍혀<br>AI가 잘못 판정'],
  ['원인', '#B45309', `<svg viewBox="0 0 450 380" fill="none"><defs><linearGradient id="wb"><stop stop-color="#2E6BD6"/><stop offset=".55" stop-color="#9DB9E0"/><stop offset=".8" stop-color="#F3EBDD"/><stop offset="1" stop-color="#F7EFE2"/></linearGradient></defs><rect x="40" y="150" width="370" height="64" rx="12" fill="url(#wb)"/><path d="M96 118V150M96 118l-12-16M96 118l12-16" stroke="${R}" stroke-width="5"/>${txt(96, 88, '전에 찍던 때', 21, { c: R })}${txt(40, 250, '켬', 22, { a: 'start' })}${txt(410, 250, '6 ~ 7초', 22, { a: 'end' })}<rect class="swp" x="40" y="142" width="6" height="80" rx="3" fill="#0B1F3A"/>${ig('cam', 190, 280, 72, N)}</svg>`, '카메라를 켠 직후에는<br>색이 덜 잡힘'],
  ['해결', '#15803D', pic('v1_live', ''), '색이 잡힐 때까지<br>기다린 뒤 촬영'],
], `판단을 흔든 카메라 색입니다.
가끔 사진이 파랗게 찍혀서 AI가 잘못 판정했습니다. (클릭) 카메라를 켠 직후에는 색이 아직 덜 잡혀 있었습니다.
(클릭) 6초에서 7초, 색이 잡힐 때까지 기다렸다가 찍게 했습니다.
(왼쪽은 그때 사진이 없어서 정상 사진에 색을 입힌 재현 이미지입니다. 실제 파란 사진이 있으면 바꿉니다.)`, { app: 'A4' });
const tl = (bx, c, after) => `<svg viewBox="0 0 450 380" fill="none"><path d="M36 190H414" stroke="#9FB0C3" stroke-width="6"/>${[[60, '움직임', N], [215, '에러', R], [330, '에러 해제', '#0284C7']].map(([x, t, k], i) => `<circle cx="${x + 20}" cy="190" r="13" fill="${k}"/>${txt(x + 20, 236, t, 20, { c: k })}`).join('')}${ig('hand', bx - 24, 92, 60, '#B45309')}${txt(bx + 4, 78, '재개 누름', 19, { c: '#B45309' })}${after}</svg>`;
im(3, '늦은 재개', '멈춘 뒤에 다시 눌러야 움직입니다. R1과 R3에 넣고 시뮬레이션으로 확인했습니다.', [
  ['문제', '#DC2626', tl(140, R, `${wire('M140 172C180 110 340 60 382 120', R, 0)}<g class="blk">${ig('robot', 352, 112, 70, R)}</g>`), '에러를 푸는 순간<br>로봇이 혼자 움직일 수 있음'],
  ['원인', '#B45309', tl(140, R, `<rect x="94" y="262" width="262" height="70" rx="12" fill="#FFFBEB" stroke="#D97706" stroke-width="3"/>${txt(225, 305, '"재개"가 남아 있음', 24, { c: '#B45309' })}<path d="M140 244V260M350 244V260" stroke="#D97706" stroke-width="3" stroke-dasharray="7 6"/>`), '움직이는 동안 눌린 버튼이<br>나중에 처리됨'],
  ['해결', '#15803D', tl(140, G, `<path d="M104 88l72 72M176 88l-72 72" stroke="${R}" stroke-width="7"/>${ig('hand', 366, 92, 60, '#15803D')}${txt(388, 78, '다시', 19, { c: '#15803D' })}${wire('M396 246V290', G, 0)}${ig('robot', 364, 296, 64, '#15803D')}`), '움직일 때 누른 버튼은 버림<br>멈춘 뒤 다시 눌러야 재개'],
], `로봇과 버튼을 잇는 신호, 안전입니다.
에러를 푸는 순간 로봇이 혼자 다시 움직일 수 있었습니다. (클릭) 움직이는 동안 누른 재개 버튼이 남아 있다가 나중에 처리됐기 때문입니다.
(클릭) 움직일 때 누른 버튼은 버리고, 멈춘 뒤에 다시 눌러야 재개하게 바꿨습니다. R1과 R3에 넣었고, 시뮬레이션으로 확인했습니다.
(12/21에 실물로 확인하면 그렇게 바꿉니다. R2는 충돌 뒤 스스로 복구해 움직이니 "모든 로봇"이라고 말하지 않습니다.)`, { app: 'A5' });

add('부록 · 출처', 0, '', `${head('부록', '출처', '배경에 쓴 숫자')}
<table class="sm" style="top:168px;font-size:18px"><tr><th style="width:620px">내용</th><th>자료</th></tr>
${[['한국 1,066대, 세계 1위 (2025, 제조업 직원 1만 명당)', 'IFR, 2026. 11. 12'], ['중소 제조기업 AI 전환율 1% 수준 → 2030년 10%<br>디지털 전환율 30% → 50%, 5조 원 이상', '중소벤처기업부 발표 · 서울경제 2026. 10. 29<br><span class="mut">m.sedaily.com/article/20107620</span>'], ['휴머노이드 누적 2.3만 대 (2025) → 5,330만 대 (2040)', 'SNE리서치 · ZDNet Korea, 뉴스핌 2026. 02. 04<br><span class="mut">zdnet.co.kr/view/?no=20260204094928</span>'], ['로봇용 배터리: 원통형 · 파우치 · 전고체', '뉴스토마토 · 뉴시스 2026. 01. 29'], ['AI 도입 사업장 42곳: 생산성 +30.1%, 불량률 −15.5%', '산업통상부 발표 · ZDNet Korea, 뉴시스 2026. 08. 04'], ['울산 다차종 · 소량 생산 라인 개발, 총 193억 원 (국비 83억 원)', '울산시 2026. 01. 19 발표'], ['로봇 트렌드: ① AI와 자율성 ② IT · OT 융합', 'IFR Top 5 Global Robotics Trends 2026, 2026. 01. 08'], ['쉐보레 볼트 전 차종 리콜 14만 대 이상, 약 20억 달러 (셀 제조 결함)', 'CNBC · Bloomberg 2021. 10. 12 · NHTSA 21V-650'], ['현대 아이오닉 5 리콜 6대 (미국, 추적 기록으로 찾음)', 'NHTSA 26V-432, 2026. 07. 02'], ['배터리 여권 2027. 02. 18<br>전기차 · 이동수단(LMT) · 산업용 2 kWh 초과', 'EU 배터리 규정 2023/1542, 제77조']].map(([a, b]) => `<tr><td>${a}</td><td>${b}</td></tr>`).join('')}</table>`, { app: 'A6' });
return slides;
};
