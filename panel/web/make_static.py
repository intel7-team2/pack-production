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

HEAD = """<script>(function(){var q=new URLSearchParams(location.hash.slice(1));q.set("k","n");if(!q.get("p"))q.set("p","01");q.set("run","0");q.delete("s");history.replaceState(null,"","#"+q.toString());})();</script>
<style>
#bar .kb,#bar .rbm,#bar #sc,#bar .lbl,#bar label{display:none!important}
body.off #wrap{filter:grayscale(1) opacity(.6)}
.holding{position:relative}
.holding::after{content:"";position:absolute;left:0;bottom:0;height:4px;width:100%;background:#f5b400;transform-origin:left;animation:hold var(--hold,1000ms) linear forwards}
/* 카메라: 시안 사진은 안 씀. 중계 사진이 오면 그것만, 아니면 빈 칸 + 판정 글자 · 상자 */
.tcv .ti,.cmark{display:none!important}.tcv{background:#1b2027}
.tcv .livei{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;display:none}
.tcv[data-live="1"] .livei{display:block}.tcv[data-live="1"] .to,.tcv[data-live="1"] .nocam{display:none}
.nocam{position:absolute;right:10px;bottom:10px;font-size:12px;color:#c9d1da;background:rgba(0,0,0,.35);padding:2px 8px;border-radius:6px}
.rpos{margin-left:8px;font-size:12px;font-weight:600;opacity:.85;white-space:nowrap}
/* 화면 꽉 채우기 (12-21 현장): 위 막대(번지 보기)를 숨기고 1024 × 768 화면을 창 크기에 맞춤. 번지 보기 = 왼쪽 위 로고 2초 누르기 */
#bar{display:none!important}html,body{margin:0;overflow:hidden;background:#0f1a33}#stage{height:100vh;align-items:center}
#quit{height:37px;margin-left:8px;background:#c8302b;color:#fff;border:0;border-radius:10px;padding:0 14px;font:inherit;font-size:15px;font-weight:800;cursor:pointer;flex:none;position:relative;overflow:hidden}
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
/* 4P · 6P 고르기 크게 (12-21 현장: 너무 작음). 알람 줄을 줄이고 그 자리를 씀, 줄 높이 44 → 60 */
.pg.nn>.alm.nalm{width:520px!important;height:60px!important}
.pg.nn>.npts{left:536px!important;width:480px!important;height:60px!important;gap:10px}
.pg.nn>.npts .ptl{font-size:18px}
.pg.nn>.npts .ptb{flex:1;justify-content:center;height:54px;padding:0 18px;border-radius:12px;gap:10px}
.pg.nn>.npts .ptb b{font-size:28px}.pg.nn>.npts .ptb .ptg{width:32px;height:32px}.pg.nn>.npts .ptb .lp{width:16px;height:16px}
.pg.nn>.bigt{top:452px!important;height:226px!important}
/* 트레이: 빈 칸 번호는 안 보이게 (12-21 현장: 칸은 줄었는데 숫자가 남아 보임) */
.tgg i:not(.f){color:transparent!important}
</style>
"""


def main() -> None:
    html = SRC.read_text(encoding="utf-8")
    live = (HERE / "live.js").read_text(encoding="utf-8")
    assert "<head>" in html and "</body>" in html, "시안 HTML 형식이 다름"
    html = html.replace("<head>", "<head>\n" + HEAD, 1)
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
    # 한 부분이 오류 나도 같은 화면의 나머지는 그린다 (전에는 한 칸 오류로 아래 칸이 모두 비었음)
    n = html.count("U.forEach(f => f())")
    assert n >= 5, "그리기 반복 줄이 바뀜"
    old = 'if (J) return "work";'
    assert html.count(old) == 1, "stState"
    html = html.replace(old, 'if (J) { (L.wk = L.wk || {})[k] = Date.now(); return "work"; } '
                        'const RB = { r1: "R1", r2: "R2", r3: "R3" }[k], RO = RB && window.ROBOT && window.ROBOT[RB]; '
                        'if (RO && Date.now() - (RO.movedAt || 0) < 1500) return "work"; '
                        'if (L.wk && Date.now() - (L.wk[k] || 0) < 3000) return "work";', 1)
    old_fit = 'const bh = $("#bar").offsetHeight, s = Math.min(1, (window.innerWidth - 12) / 1024, (window.innerHeight - bh - 10) / 768);'
    assert html.count(old_fit) == 1, "fit 줄이 바뀜"
    html = html.replace(old_fit, 'const s = Math.min(window.innerWidth / 1024, window.innerHeight / 768);', 1)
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
