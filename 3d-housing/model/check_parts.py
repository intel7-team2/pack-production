"""부품 형상 유효성 + 조립 간섭 확인 (parts.py 와 같은 배치)"""
import itertools
import cadquery as cq
import battery_pack as b
import parts as P

shapes = {
    "5201": P.keystone_5201(10.5), "5201_work": P.keystone_5201(b.SPRING_WORK), "5223": P.keystone_5223(),
    "magnet": P.magnet_8x3(), "screw": P.screw_m3x10(), "cell": P.cell_18650(), "pad": P.gold_pad(),
}
for k, s in shapes.items():
    v = s.val()
    bb = v.BoundingBox()
    kind = type(v).__name__
    print(f"{k:10s} valid={v.isValid()} {kind:9s} vol={v.Volume():8.1f}  bbox {bb.xlen:.2f}×{bb.ylen:.2f}×{bb.zlen:.2f}")

asm = P.build()
solids = {}
for name, child in [(c.name, c) for c in asm.children]:
    solids[name] = child.obj.val().moved(child.loc)

pla = ["03_plate", "02_body", "01_lid"]
print("\n간섭(겹친 부피 > 0.05 mm³):")
hits = 0
for a, c in itertools.combinations(solids, 2):
    if a in pla and c in pla:
        continue
    if "screw" in a or "screw" in c:        # 나사는 밑구멍에 일부러 파고듦 (셀프 태핑)
        continue
    inter = solids[a].intersect(solids[c])
    vol = inter.Volume() if inter else 0
    if vol > 0.05:
        hits += 1
        print(f"  {a:22s} ↔ {c:22s} {vol:8.2f} mm³")
print(f"  총 {hits}건")
