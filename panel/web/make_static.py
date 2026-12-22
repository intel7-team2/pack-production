"""시안 12 화면(한 파일 HTML) → 패널 화면 panel/static/index.html.  py -3 -I panel/web/make_static.py [시안 html]

- 새 형식(k=n)으로 열고, 형식 · 상황 고르기 같은 시안용 막대는 숨긴다
- 흉내 라인을 멈추고 실물 값을 넣는 live.js 를 붙인다
- 시안 HTML이 바뀌면 이 스크립트만 다시 돌리면 된다 (화면 코드는 고치지 않는다)
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"E:\busanseojung\HMI_1217\시안12\HMI_시안12_1221.html")
OUT = HERE.parent / "static" / "index.html"

HEAD = """<link rel="icon" href="data:,">
<script>(function(){var d=Object.getOwnPropertyDescriptor(Node.prototype,"textContent");
Object.defineProperty(Node.prototype,"textContent",{configurable:true,enumerable:d.enumerable,get:d.get,set:function(v){
if(this.nodeType===1){var f=this.firstChild;v=v==null?"":String(v);if(f?(f===this.lastChild&&f.nodeType===3&&f.data===v):v==="")return;}
d.set.call(this,v);}});})();</script>
<script>(function(){var q=new URLSearchParams(location.hash.slice(1));q.set("k","n");if(!q.get("p"))q.set("p","01");q.set("run","0");q.delete("s");history.replaceState(null,"","#"+q.toString());})();</script>
<style>
#bar .kb,#bar .rbm,#bar #sc,#bar .lbl,#bar label{display:none!important}
body.off #wrap{filter:grayscale(1) opacity(.6)}
.holding{position:relative}
.holding::after{content:"";position:absolute;left:0;bottom:0;height:4px;width:100%;background:#f5b400;transform-origin:left;animation:hold var(--hold,1000ms) linear forwards}
/* 카메라: 판정 순간의 사진 한 장 (캔버스). 찍는 중 · 안 옴이면 앞 사진을 어둡게 해서 지금 팩 것이 아님을 알린다 */
.tcv .ti,.cmark{display:none!important}.tcv{background:#1b2027}
.tcv .shot{position:absolute;left:0;top:0;width:100%;height:100%}
.tcv[data-shot=wait] .shot,.tcv[data-shot=late] .shot,.tcv[data-shot=off] .shot{opacity:.35}
.tcv[data-shot=late] .nocam{background:#B45309;color:#fff}.tcv[data-shot=wait] .nocam{background:#2563D8;color:#fff}
.nocam{position:absolute;right:10px;bottom:10px;font-size:12px;color:#c9d1da;background:rgba(0,0,0,.35);padding:2px 8px;border-radius:6px}
.rpos{margin-left:8px;font-size:12px;font-weight:600;opacity:.85;white-space:nowrap}
/* 화면 꽉 채우기 (12-21 현장): 위 막대(번지 보기)를 숨기고 1024 × 768 화면을 창 크기에 맞춤. 번지 보기 = 왼쪽 위 로고 2초 누르기 */
#bar{display:none!important}html,body{margin:0;overflow:hidden;background:#0f1a33}#stage{position:fixed;left:0;top:0;right:0;bottom:0}#wrap{position:absolute;left:0;top:0;transform-origin:0 0!important}#screen{-webkit-user-select:none;user-select:none}
#quit{height:37px;margin-left:0;background:#c8302b;color:#fff;border:0;border-radius:10px;padding:0 14px;font:inherit;font-size:15px;font-weight:800;cursor:pointer;flex:none;position:relative;overflow:hidden}
/* 수동 조작 창 */
#man{position:fixed;inset:0;z-index:60;background:rgba(10,18,35,.55);display:grid;place-items:center}#man[hidden]{display:none}
#man .mbox{width:min(94vw,940px);background:#fff;border-radius:18px;padding:18px;box-shadow:0 20px 60px rgba(0,0,0,.35);font-family:inherit}
#man .mhd{display:flex;align-items:center;gap:14px;margin-bottom:14px}#man .mhd b{font-size:24px;color:#13213a}#man .mhd span{color:#5b6675;font-size:15px}
#man .mx{margin-left:auto;font:inherit;font-size:18px;font-weight:800;border:0;border-radius:12px;padding:12px 22px;background:#e6eaef;color:#13213a}
#man .mcols{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
#man .mcol{background:#f3f5f8;border-radius:14px;padding:12px;display:flex;flex-direction:column;gap:10px}
#man .mt{font-size:19px;font-weight:800;color:#13213a;display:flex;align-items:center;justify-content:space-between}
#man .mt i{font-style:normal;font-size:13px;font-weight:700;padding:3px 9px;border-radius:999px;background:#e6eaef;color:#5b6675}#man .mt i.ok{background:#d7f5e6;color:#0d7a45}
#man .mb{position:relative;overflow:hidden;min-height:78px;border:0;border-radius:12px;background:#13213a;color:#fff;font:inherit;text-align:left;padding:12px 14px;display:flex;flex-direction:column;gap:4px;cursor:pointer}
#man .mb b{font-size:20px}#man .mb small{font-size:13px;opacity:.8;min-height:16px}
#man .mb.warn{background:#9a3412}#man .mb.arm{background:#c8302b;animation:none}
#man .mb[disabled]{background:#cfd5dd;color:#5b6675;cursor:not-allowed}
#bye{position:fixed;inset:0;z-index:99;display:grid;place-items:center;background:#0f1a33;color:#fff;font:600 28px sans-serif;text-align:center}
#bar{display:flex;align-items:center}
@keyframes hold{from{transform:scaleX(0)}to{transform:scaleX(1)}}
#scr{position:fixed;top:8px;left:50%;transform:translateX(-50%);z-index:50;display:flex;flex-direction:column;gap:6px}
#scr .si{background:#13213a;color:#fff;font-size:16px;font-weight:600;padding:10px 14px;border-radius:12px;box-shadow:0 6px 20px rgba(0,0,0,.25);display:flex;align-items:center;gap:10px;white-space:nowrap}
#scr.ro .si{background:#5b6675;font-size:14px;padding:6px 12px}
#scr button{font:inherit;font-weight:800;border:0;border-radius:9px;padding:10px 18px;background:#f5b400;color:#13213a;cursor:pointer}
#scr button.no{background:#e6eaef}
#scr .si.lost{background:#c8302b}
/* 4P · 6P 고르기 크게 (12-21 현장: 너무 작음). 알람 줄을 줄이고 그 자리를 씀, 줄 높이 44 → 60 */
.pg.nn>.alm.nalm{width:520px!important;height:60px!important}
.pg.nn>.npts{left:536px!important;width:480px!important;height:60px!important;gap:10px}
.pg.nn>.npts .ptl{font-size:18px}
.pg.nn>.npts .ptb{flex:1;justify-content:center;height:54px;padding:0 18px;border-radius:12px;gap:10px}
.pg.nn>.npts .ptb b{font-size:28px}.pg.nn>.npts .ptb .ptg{width:32px;height:32px}.pg.nn>.npts .ptb .lp{width:16px;height:16px}
.pg.nn>.bigt{top:452px!important;height:226px!important}
/* 트레이: 빈 칸 번호는 안 보이게 (12-21 현장: 칸은 줄었는데 숫자가 남아 보임) */
.tgg i:not(.f){color:transparent!important}
/* 알림 창 (종) */
#bellw{position:fixed;inset:0;z-index:60;background:rgba(10,18,35,.55);display:grid;place-items:center}#bellw[hidden]{display:none}
#bellw .bbox{width:min(94vw,940px);background:#fff;border-radius:18px;padding:18px;box-sizing:border-box;font-family:inherit;display:flex;flex-direction:column;gap:14px}
#bellw .bhd{display:flex;align-items:center;gap:14px}#bellw .bhd b{font-size:24px;color:#13213a}#bellw .bhd span{font-size:16px;font-weight:700;color:#4a5563}
#bellw .bx2{margin-left:auto;font:inherit;font-size:18px;font-weight:800;border:0;border-radius:12px;padding:12px 22px;background:#e6eaef;color:#13213a;cursor:pointer}
#bellw .bcols{display:grid;grid-template-columns:1.2fr 1fr;gap:14px}
#bellw .bcol{background:#f3f5f8;border-radius:14px;padding:12px;display:flex;flex-direction:column;gap:8px;height:500px;box-sizing:border-box;overflow:hidden}
#bellw h4{margin:0 0 2px;font-size:17px;color:#13213a}#bellw h4 i{font-style:normal;font-weight:600;font-size:13px;color:#4a5563;margin-left:6px}
#bellw .bal{background:#fff;border-radius:10px;padding:10px 10px 10px 14px;display:flex;align-items:center;gap:10px;border-left:6px solid #c98a00}
#bellw .bal.st{border-left-color:#c8302b}#bellw .bal>div{flex:1;min-width:0;display:flex;flex-direction:column;gap:3px}
#bellw .bal b{font-size:17px;color:#13213a}#bellw .bal small{font-size:14px;color:#3f4a59;line-height:1.35}
#bellw .bgo{flex:none;font:inherit;font-size:15px;font-weight:800;border:0;border-radius:10px;height:46px;padding:0 14px;background:#13213a;color:#fff;cursor:pointer}
#bellw .blg{display:flex;gap:10px;font-size:14.5px;color:#2b3442;padding:6px 2px;border-bottom:1px solid #e1e5ea}
#bellw .blg i{font-style:normal;color:#4a5563;font-variant-numeric:tabular-nums;flex:none}#bellw .blg span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#bellw .blg.wn span{color:#9a3412;font-weight:700}
#bellw .bno{color:#4a5563;font-size:15px;margin:6px 2px}
/* 머리줄: CellPacktory 로고, 종료는 회색 (빨강은 긴급 정지에만) */
.nbr .nbi{width:auto;height:30px;border-radius:0;background:none;margin-left:-4px}.nbr .nbi svg{height:30px;width:auto;display:block}
.ntabs .tab,.nrp,.npt,.ndt small{white-space:nowrap}
#quit{background:rgba(255,255,255,.12)!important;border:1px solid rgba(255,255,255,.25)!important;color:#E6ECF5!important}
/* 긴급 정지: 네 화면 모두 아래 줄 맨 오른쪽, 같은 크기 */
#estop{flex:0 0 172px;height:100%;background:#D91E18;color:#fff;border:3px solid #FFD43B;border-radius:14px;font:inherit;cursor:pointer;touch-action:none}
#estop b{font-size:23px;font-weight:800}#estop[data-on="1"]{background:#fff;color:#B4120D;border-color:#D91E18}
/* 구간 정지 ↔ 재개 */
.ubtns .btn[data-z=run]{background:#26314B;border-color:#26314B;color:#fff}.ubtns .btn[data-z=run] .bi{background:rgba(255,255,255,.14);color:#fff}
.ubtns .btn[data-z=end]{background:#FFF1C2;border-color:#E9B949;color:#5B3B00}.ubtns .btn[data-z=end] .bi{background:#FFE08A;color:#5B3B00}
.ubtns .btn[data-z=stop],.ubtns .btn[data-z=error]{background:#E4EEFF!important;border-color:#2563D8!important;color:#1B3F8F!important}.ubtns .btn[data-z=stop] .bi,.ubtns .btn[data-z=error] .bi{background:#2563D8;color:#fff}
#esw{position:fixed;left:0;top:0;right:0;bottom:0;z-index:70;background:rgba(120,10,10,.55);display:grid;place-items:center}#esw[hidden]{display:none}
#esw .ebox{width:min(94vw,660px);background:#fff;border-radius:18px;border:6px solid #D91E18;padding:16px 20px;box-sizing:border-box;font-family:inherit;color:#13213a}
#esw .again{border-color:#0d7a45}#esw .eh{display:flex;align-items:center}#esw .eh b{font-size:30px;color:#B4120D}#esw .again .eh b{color:#0d7a45}
#esw .emin{margin-left:auto;font:inherit;font-size:17px;font-weight:700;border:0;border-radius:12px;height:48px;padding:0 20px;background:#e6eaef;color:#13213a}
#esw .ebad{margin-top:10px;background:#B4120D;color:#fff;border-radius:12px;padding:12px 16px;display:flex;flex-direction:column}#esw .ebad b{font-size:20px}#esw .ebad span{font-size:24px;font-weight:800}
#esw ul{list-style:none;margin:10px 0 0;padding:0}#esw li{display:flex;align-items:center;min-height:46px;border-bottom:1px solid #e1e5ea;font-size:19px}
#esw li b{margin-left:auto;font-size:19px;color:#0d7a45}#esw li[data-s=bad] b{color:#B4120D}#esw li[data-s=off] b{color:#9a3412}#esw li[data-s=wait] b{color:#4a5563}
#esw p{margin:12px 0 0;font-size:16px;font-weight:700;color:#B4120D}
#esw .eoff{position:relative;overflow:hidden;width:100%;height:68px;margin-top:14px;border:0;border-radius:14px;background:#FFC83D;color:#2A2100;font:inherit;display:flex;align-items:center;justify-content:center;gap:12px}
#esw .eoff b{font-size:24px}#esw .eoff small{font-size:16px}#esw .eoff[disabled]{background:#cfd5dd;color:#4a5563}
#esw .erel{position:relative;overflow:hidden;width:100%;height:48px;margin-top:8px;border:1px solid #cfd5dd;border-radius:12px;background:#fff;color:#4a5563;font:inherit;font-size:16px;font-weight:700}
</style>
"""

# V4 (12-21 밤, 사용자 선택): 글자 · 누름 자리 다듬기 + 알람만 깜빡임. 화면 원래 규칙 뒤에 와야 이긴다 → </head> 바로 앞에 넣는다
TAIL = "<style>\n" + (HERE / "v4_text_touch.css").read_text(encoding="utf-8") + "\n" + (HERE / "v4_motion.css").read_text(encoding="utf-8") + "\n</style>\n"


def main() -> None:
    html = SRC.read_text(encoding="utf-8")
    live = (HERE / "live.js").read_text(encoding="utf-8")
    assert "<head>" in html and "</body>" in html, "시안 HTML 형식이 다름"
    html = html.replace("<head>", "<head>\n" + HEAD, 1)
    assert html.count("</head>") == 1, "</head> 가 하나가 아님"
    html = html.replace("</head>", TAIL + "</head>", 1)
    i = html.rfind("</body>")
    html = html[:i] + "<script>\n" + live + "\n</script>\n" + html[i:]
    d = 'const DATE = "12월 21일 (월)"'
    assert d in html, "DATE 줄 없음"
    html = html.replace(d, 'const DATE = (d => `${d.getMonth() + 1}월 ${d.getDate()}일 (${"일월화수목금토"[d.getDay()]})`)(new Date())', 1)
    html = html.replace("<title>", "<title>팩 라인 패널 · ", 1)
    # 실물: 화면 원본은 시뮬레이션이라 '지난 결과'가 늘 있다고 본다. 첫 팩 전(PLC 값 없음)에도 그려지게
    v1 = "if (!J) { const p = last || L.pals.find(q => q.n === L.v1last.n)"
    assert html.count(v1) == 1, "TCamV1 줄이 바뀜"
    html = html.replace(v1, 'if (!J && !last && !L.v1last) { e.over(""); e.ban("팩 기다림", "idle"); e.cap("", ""); return "off"; } ' + v1, 1)
    # R2 카메라 위 뚜껑 좌표 · 각도 그림은 시뮬레이션이 지어낸 값이다 (PLC에 없음) → 그리지 않는다
    assert html.count("function r2hud(k, J) {") == 1, "r2hud 줄이 바뀜"
    html = html.replace("function r2hud(k, J) {", 'function r2hud(k, J) { return "";', 1)
    # R2 칸: 뚜껑 수가 4를 넘거나 비어도 그려지게, 보정 mm(시뮬레이션 값)는 빼기
    for old, new in (("R2S[Math.min(3, 4 - L.lids)][0]", "(R2S[Math.max(0, Math.min(3, 4 - (L.lids | 0)))] || [\"\"])[0]"),
                     ("`보정 ${fx(J.p.dxy[0])} · ${fx(J.p.dxy[1])} mm`", "\"\"")):
        assert html.count(old) == 1, old
        html = html.replace(old, new, 1)
    # 머리줄 왼쪽: CellPacktory 로고 (어두운 바탕용). 원본 docs/brand/cellpacktory-logo-reverse.svg 그대로
    old = '<div class="nbr"><span class="nbi">${I("line")}</span><b>배터리 팩 라인</b></div>'
    assert html.count(old) == 1, "머리줄 로고 줄이 바뀜"
    html = html.replace(old, '<div class="nbr"><span class="nbi">' + (HERE / "brand_logo_reverse.svg").read_text(encoding="utf-8").strip() + "</span></div>", 1)
    # 측정 · 분류 버튼이 6개 → 5개 (R3 정지 · 재개를 합침). 위아래로 쌓는 모양은 그대로 둔다
    old = "const many = BTNS[pn].length >= 6"
    assert html.count(old) == 1, "버튼 줄이 바뀜"
    html = html.replace(old, "const many = BTNS[pn].length >= 5", 1)
    # V4.1: 카메라 칸 위 흉내 상자는 만들지도 않는다
    over = 'e.over = html => { if (e._o !== html) { e._o = html; svg.innerHTML = html; } };'
    assert html.count(over) == 1, "TCam over 줄이 바뀜"
    html = html.replace(over, "e.over = () => {};", 1)
    # V4.1: 비전 1 NG 의 까닭은 PLC에 없다 → '극성 반대' 를 고른 것처럼 칠하지 않는다
    old = '<li class="${ng ? "al" : ""}">${I("x")}<span>극성 반대'
    assert html.count(old) == 1, "V1Result 줄이 바뀜"
    html = html.replace(old, '<li>${I("x")}<span>극성 반대', 1)
    # V4.1: 비전 2 네 항목은 PLC가 알려 준 것만 칠한다. PASS = 모두 확인, 201 = 유무, 202 = 방향 · 들뜸 가운데 하나(둘 다 표시), 그 밖 NG = 모두 '·'
    old = 'C = [["유무", "M246", r !== "none"], ["방향", "M247", true], ["들뜸", "M248", r !== "lift"], ["기울기", "M249", true]];'
    assert html.count(old) == 1, "V2Result 줄이 바뀜"
    html = html.replace(old, 'K = { ok: [1, 1, 1, 1], none: [0, null, null, null], lift: [1, 0, 0, null] }[r] || [null, null, null, null], '
                        'C = [["유무", "M246", K[0]], ["방향", "M247", K[1]], ["들뜸", "M248", K[2]], ["기울기", "M249", K[3]]];', 1)
    old = '`<li class="${!r || st === "in" ? "" : ok ? "ok" : "al"}">${!r || st === "in" ? "<i>·</i>" : I(ok ? "check" : "x")}<span>${n}</span>${ad(a)}</li>`'
    assert html.count(old) == 1, "V2Result 항목 줄이 바뀜"
    html = html.replace(old, old.replace('!r || st === "in"', 'ok === null || !r || st === "in"'), 1)
    # 한 부분이 오류 나도 같은 화면의 나머지는 그린다 (전에는 한 칸 오류로 아래 칸이 모두 비었음)
    n = html.count("U.forEach(f => f())")
    assert n >= 5, "그리기 반복 줄이 바뀜"
    seen = 'last ? `<span class="r3st">직전 ${JN[last.j]}</span>'
    assert html.count(seen) == 1, "R3 직전 판정 줄이 바뀜"
    html = html.replace(seen, 'last && JN[last.j] ? `<span class="r3st">직전 ${JN[last.j]}</span>', 1)   # 판정 값이 없던 팩이면 '직전 undefined' 가 보였음
    loop = "setInterval(() => { if (RUN) tick(0.25); PG.upd(); }, 250);"
    assert html.count(loop) == 1, "그리기 반복(setInterval) 줄이 바뀜"
    html = html.replace(loop, "", 1)
    old = 'if (J) return "work";'
    assert html.count(old) == 1, "stState"
    html = html.replace(old, 'if (J) { (L.wk = L.wk || {})[k] = Date.now(); return "work"; } '
                        'const RB = { r1: "R1", r2: "R2", r3: "R3" }[k], RO = RB && window.ROBOT && window.ROBOT[RB]; '
                        'if (RO && Date.now() - (RO.movedAt || 0) < 2500) return "work"; '
                        'if (L.wk && Date.now() - (L.wk[k] || 0) < 3000) return "work";', 1)
    old_fit = 'const bh = $("#bar").offsetHeight, s = Math.min(1, (window.innerWidth - 12) / 1024, (window.innerHeight - bh - 10) / 768);'
    assert html.count(old_fit) == 1, "fit 줄이 바뀜"
    # 화면 맞추기: 줄인 뒤 크기로 가운데를 잡는다. 전에는 줄이기 전 768 로 가운데를 잡아서, 창이 768 보다 낮으면 위가 잘리고 아래가 비었다 (12-22 패널 .13 · .104)
    html = html.replace(old_fit, 'const W = window.innerWidth, H = window.innerHeight, s = Math.min(W / 1024, H / 768); fit.w = W; fit.h = H;', 1)
    old = 'w.style.transform = `scale(${s})`; w.parentElement.style.height = 768 * s + "px";'
    assert html.count(old) == 1, "fit 아래 줄이 바뀜"
    html = html.replace(old, 'w.style.transform = `translate(${Math.round((W - 1024 * s) / 2)}px,${Math.round((H - 768 * s) / 2)}px) scale(${s})`;', 1)
    html = html.replace("U.forEach(f => f())", "U.forEach(f => { try { f(); } catch (err) { (window.PART_ERR = window.PART_ERR || []).push(String(err && err.stack || err).split(String.fromCharCode(10)).slice(0, 3).join(' | ')); } })")
    OUT.parent.mkdir(exist_ok=True)
    # 패널 PC 메모리 줄이기 (화질은 패널 해상도의 1.7배 유지)
    #  - 허브 라인 바탕 그림 2912 → 1456 (line_base_1456.txt, 그린 뒤 메모리 13 MB → 3 MB)
    #  - 쓰지 않는 시안 카메라 사진(cam · real)은 빈 그림으로 (카메라 칸은 중계 사진만 씀)
    import re
    small = (HERE / "line_base_1456.txt").read_text(encoding="ascii").strip()
    m = re.search(r'(const IMG = \{"line":\{"base":")(data:image/webp;base64,[A-Za-z0-9+/=]+)', html)
    if m and small.startswith("data:image/webp"):
        html = html[:m.start(2)] + small + html[m.end(2):]
    blank = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"
    for dic in ("cam", "real"):
        m = re.search(r'"%s":\{' % dic, html)
        if m:
            end = html.index("}", m.end())
            body = re.sub(r'data:image/webp;base64,[A-Za-z0-9+/=]+', blank, html[m.end():end])
            html = html[:m.end()] + body + html[end:]
    OUT.write_text(html, encoding="utf-8")
    print(f"{OUT}  {len(html) // 1024} KB  (원본 {SRC.name})")


if __name__ == "__main__":
    main()
