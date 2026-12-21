"""이미 만든 그리퍼 손가락 목업 HTML을 새 뷰어 틀(viewer_grip_template.html)로 다시 감싼다. 모델 데이터(D)는 그대로.
    python rewrap_grip_viewer.py ../그리퍼손가락_전문가안_목업_1212.html [...]
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TPL = (HERE / "viewer_grip_template.html").read_text(encoding="utf-8")
HEAD, TAIL = "const D = ", ";\nconst $ = s => document.querySelector(s);"


def rewrap(p):
    t = p.read_text(encoding="utf-8")
    if 'id="xray"' not in t or "flipM" not in t:
        return f"건너뜀(다른 틀): {p.name}"
    a = t.index(HEAD) + len(HEAD)
    b = t.index(TAIL, a)
    data = t[a:b]
    p.write_text(TPL.replace("__DATA__", data), encoding="utf-8")
    return f"다시 감쌈: {p.name} ({len(data) / 1e6:.2f} MB)"


if __name__ == "__main__":
    for f in sys.argv[1:]:
        print(rewrap(Path(f)))
