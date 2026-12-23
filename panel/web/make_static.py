"""시안 12 화면(한 파일 HTML) → 패널 화면 panel/static/index.html.  py -3 panel/web/make_static.py [시안 html]

화면은 네 조각을 이 순서로 이어 붙인 것이다 (V4.5 에서 정리, 12-23)
  1. 시안 HTML 의 코드     머리줄 · 3D 라인 그림 · 카메라 칸 · 게이지 같은 바탕 부품 (여기서는 꼭 고칠 줄만 바꿔 끼운다)
  2. parts45.js            네 화면의 배치와 칸 (시안의 같은 이름 부품을 덮는다)
  3. live.js               실물 연결 · 버튼 · 창. `//@include 파일` 자리에 live_win.js · live_cam.js 가 들어간다
  4. v45.css               모양은 이 한 장이 전부. 시안에 들어 있던 스타일(쓰지 않는 시안 열 개분, 160 KB)은 버린다
글꼴은 fonts/ 의 Pretendard 두 굵기(600 · 700). 한글 2,350자가 다 들어 있어 어떤 말이 와도 다른 글꼴이 섞이지 않는다
"""
import base64
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = Path(r"E:\busanseojung\HMI_1217\시안12\HMI_시안12_1221.html")
OUT = HERE.parent / "static" / "index.html"
BLANK = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"

# 같은 글자를 다시 넣으면 브라우저가 아무것도 안 하게 (0.25초마다 그리므로) · 늘 새 형식(k=n)으로, 흉내 라인은 멈춘 채로
HEAD = """<link rel="icon" href="data:,">
<script>(function(){var d=Object.getOwnPropertyDescriptor(Node.prototype,"textContent");
Object.defineProperty(Node.prototype,"textContent",{configurable:true,enumerable:d.enumerable,get:d.get,set:function(v){
if(this.nodeType===1){var f=this.firstChild;v=v==null?"":String(v);if(f?(f===this.lastChild&&f.nodeType===3&&f.data===v):v==="")return;}
d.set.call(this,v);}});})();</script>
<script>(function(){var q=new URLSearchParams(location.hash.slice(1));q.set("k","n");if(!q.get("p"))q.set("p","01");q.set("run","0");q.delete("s");history.replaceState(null,"","#"+q.toString());})();</script>
"""


def read(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


def fonts() -> str:
    out = []
    for w, n in ((600, "SemiBold"), (700, "Bold")):
        b = base64.b64encode((HERE / "fonts" / f"Pretendard-{n}.panel.woff2").read_bytes()).decode()
        out.append(f'@font-face{{font-family:"PretendardS";font-weight:{w};font-style:normal;font-display:block;src:url(data:font/woff2;base64,{b}) format("woff2")}}')
    return "\n".join(out)


def live() -> str:
    """live.js 의 `//@include 파일` 자리에 그 파일을 넣는다"""
    return re.sub(r"^//@include (\S+)\s*$", lambda m: read(m.group(1)).rstrip() + "\n", read("live.js"), flags=re.M)


def main(src: Path = SRC, out: Path = OUT, css: str | None = None) -> None:
    html = src.read_text(encoding="utf-8")
    assert html.count("<head>") == 1 and html.count("</head>") == 1 and "</body>" in html, "시안 HTML 형식이 다름"

    def swap(old, new, what):
        nonlocal html
        assert html.count(old) == 1, f"{what} 줄이 바뀜 ({html.count(old)})"
        html = html.replace(old, new, 1)

    # ---- 시각 · 날짜: 서버 PC의 벽시계 (live.js 가 값을 받을 때마다 SRV.off 를 맞춘다). 패널 윈도우의 시계는 쓰지 않는다
    swap('const DATE = "12월 21일 (월)";', 'const SRV = { off: 0, tz: 32400, now: () => new Date(Date.now() + SRV.off) }, DATE = { toString() { const d = SRV.now(); return `${d.getMonth() + 1}월 ${d.getDate()}일 (${"일월화수목금토"[d.getDay()]})`; } };', "DATE")
    swap('pt.dataset.s = L.pt ? "" : "al"; e.querySelector(".clk").textContent = clock();', 'if (LV.nopt) setH(pt, `${I("warn")}<b>팩 종류 없음</b>`); pt.dataset.s = L.pt && !LV.nopt ? "" : "al"; e.querySelector(".clk").textContent = clock(); e.querySelector(".ndt small").textContent = String(DATE);', "머리줄")
    swap('<div class="nbr"><span class="nbi">${I("line")}</span><b>배터리 팩 라인</b></div>', '<div class="nbr"><span class="nbi">' + read("brand_logo_reverse.svg").strip() + "</span></div>", "머리줄 로고 (원본 docs/brand/cellpacktory-logo-reverse.svg)")
    swap("target: 200,", "target: 10,", "오늘 목표 10팩")
    # ---- 셀이 들어간 칸: 앞에서부터 센 수가 아니라 칸마다 (리워크는 가운데 한 칸만 빈다)
    swap('st = i < n ? "d " + (m ? "m" : "p") : J && n < N && v === i + 1 ? (halt ? "w" : "n") : "e";', 'got = J && J.p.in ? J.p.in[i] : i < n, st = got ? "d " + (m ? "m" : "p") : J && n < N && v === i + 1 ? (halt ? "w" : "n") : "e";', "칸 그림")
    swap('if (i < n) g += `<circle cx="${x + 36}" cy="${y + 36}" r="13" class="okc"/>', 'if (got) g += `<circle cx="${x + 36}" cy="${y + 36}" r="13" class="okc"/>', "칸 체크")
    swap('if (k === "r1") return s.k === "arr" ? 0 : s.k === "rel" ? 5 : (s.c || 0) + 1;', 'if (k === "r1") return s.k === "arr" ? 0 : s.k === "rel" ? SLOT.length + 1 : (s.c || 0) + 1;', "R1 단계")
    swap("""i === v && tone === "in" ? '<b class="pl"></b>' : i}</i>""", """i === v && tone === "in" ? '<b class="pl"></b>' : i + 1}</i>""", "단계 번호 1 부터")
    # ---- 전압: 정상 범위는 팩 종류마다. 4P 14.70 ~ 15.30 (12-22 저녁 팀 확인) · 6P 21.60 ~ 25.20 (측정기 펌웨어). 판정은 PLC 가 적은 것을 그대로 쓴다
    # 4P 는 측정기(ESP32) 설정이 14.40 ~ 16.80 이라, 화면 글자와 실제 판정이 같아지려면 측정기도 같이 바꿔야 한다
    swap("const VLO = 14.70, VHI = 15.30;", "const VR4 = [14.70, 15.30, 14.10, 15.90], VR6 = [21.60, 25.20, 19.80, 27.00]; let [VLO, VHI, G_LO, G_HI] = VR4;", "전압 범위")
    swap("const G_LO = 14.10, G_HI = 15.90;", "", "게이지 범위")
    swap("function setPT(n) { L.pt = n;", "function setPT(n) { L.pt = n; [VLO, VHI, G_LO, G_HI] = n === 6 ? VR6 : VR4;", "setPT")
    i = html.index('  ms: p => p.pt === 6 ? [{'); j = html.index("    : p.skipMs ? [{", i)
    html = html[:i] + "  ms: p => p.skipMs ? [{" + html[j + len("    : p.skipMs ? [{"):]                  # 6P 도 잰다
    swap("function vGauge(W, H, v) {", "function vGauge(W, H, v, bad) {", "게이지")
    swap("const t = G_LO + i * 0.2, [x1, y1] = P(t, R - sw / 2 - 6)", "const t = G_LO + i * (G_HI - G_LO) / 9, [x1, y1] = P(t, R - sw / 2 - 6)", "게이지 눈금")
    swap("else { const ng = v < VLO || v > VHI, [mx, my] = P(v, R)", "else { const ng = !!bad, [mx, my] = P(v, R)", "게이지 판정")
    swap('<span class="vt">${clkAt(x.t)}</span>', '<span class="vt">${x.at || clkAt(x.t)}</span>', "전압 목록 시각")
    swap("const sk = x.v == null, ng = !sk && (x.v < VLO || x.v > VHI);\n    return `<li", "const sk = x.v == null, ng = !sk && (x.ok != null ? !x.ok : x.v < VLO || x.v > VHI);\n    return `<li", "전압 목록 판정")
    swap('${sk ? (x.pt === 6 ? "측정 안 함" : "—") : x.v.toFixed(2) + " V"}', '${sk ? "—" : x.v.toFixed(2) + " V"}', "전압 목록 값")
    swap('${x.pt === 6 ? " p6" : ""}', "", "전압 목록 6P 흐림")
    swap('${sk ? (x.pt === 6 ? "6P" : "건너뜀") : ng ? "F-NG" : "OK"}', '${sk ? "건너뜀" : ng ? "F-NG" : "OK"}', "전압 목록 글자")
    # ---- 수동 칸 이름
    swap('<button data-m="test">${I("test")}시험</button>', '<button data-m="test">${I("hand")}수동</button>', "수동 칸 이름")
    swap('<span><i class="n"></i>대기</span>', '<span><i class="n"></i>기다림</span>', "라인 그림 색 풀이 (칸의 말과 같게)")
    # ---- 그리기: 시안의 반복은 끄고 live.js 가 값이 올 때만 그린다. 한 부분이 오류 나도 나머지는 그린다
    swap("setInterval(() => { if (RUN) tick(0.25); PG.upd(); }, 250);", "", "그리기 반복")
    n = html.count("U.forEach(f => f())")
    assert n >= 5, "그리기 줄이 바뀜"
    html = html.replace("U.forEach(f => f())", "U.forEach(f => { try { f(); } catch (err) { (window.PART_ERR = window.PART_ERR || []).push(String(err && err.stack || err).split(String.fromCharCode(10)).slice(0, 3).join(' | ')); } })")
    # ---- 화면 맞추기: 1024 × 768 을 창 크기에 맞추고 가운데에
    swap('const bh = $("#bar").offsetHeight, s = Math.min(1, (window.innerWidth - 12) / 1024, (window.innerHeight - bh - 10) / 768);', 'const W = window.innerWidth, H = window.innerHeight, s = Math.min(W / 1024, H / 768); fit.w = W; fit.h = H; document.documentElement.style.setProperty("--s", s.toFixed(4));', "fit")
    swap('w.style.transform = `scale(${s})`; w.parentElement.style.height = 768 * s + "px";', 'w.style.transform = `translate(${Math.round((W - 1024 * s) / 2)}px,${Math.round((H - 768 * s) / 2)}px) scale(${s})`;', "fit 아래")
    swap("build(); fit();\n", "fit();\n", "첫 그리기 (부품을 다 덮은 뒤 live.js 가 그린다)")
    html = html.replace("<title>", "<title>팩 라인 패널 · ", 1)

    # ---- 패널 PC 메모리 줄이기: 쓰지 않는 그림(시안 라인 정지 그림 · 카메라 사진)은 빈 그림으로
    for dic in ("line", "cam", "real"):
        m = re.search(r'"%s":\{' % dic, html)
        assert m, f"그림 묶음 {dic} 이 없음"
        end = html.index("}", m.end())
        html = html[:m.end()] + re.sub(r"data:image/webp;base64,[A-Za-z0-9+/=]+", BLANK, html[m.end():end]) + html[end:]

    # ---- 모양: 시안의 스타일은 버리고 v45.css 한 장
    if css is None:
        html, k = re.subn(r"<style>.*?</style>\s*", "", html, flags=re.S)
        assert k >= 1, "시안 스타일이 없음"
        css = fonts() + "\n" + read("v45.css")
    html = html.replace("<head>", "<head>\n" + HEAD, 1).replace("</head>", "<style>\n" + css + "\n</style>\n</head>", 1)
    i = html.rfind("</body>")
    html = html[:i] + "".join(f"<script>\n{s}\n</script>\n" for s in (read("parts45.js"), live())) + html[i:]
    out.parent.mkdir(exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"{out}  {len(html.encode('utf-8')) // 1024} KB  (원본 {src.name})")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else SRC)
