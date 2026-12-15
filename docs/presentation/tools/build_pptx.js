// PPTX from the deck HTML: each slide = captured PNG (image frames hidden) + native empty frames on top + speaker notes.
// node build_pptx.js <deck.html> <shots dir> <out.pptx>
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const [htmlPath, shots, out] = process.argv.slice(2);
const html = fs.readFileSync(htmlPath, "utf8");
const secs = [...html.matchAll(/<section class="slide ([^"]*)" id="s(\d+)"[^>]*>([\s\S]*?)<\/section>/g)];
const px = (v) => v / 160; // 1600px -> 10in
const unesc = (s) => s.replace(/&lt;/g, "<").replace(/&amp;/g, "&");
const pres = new pptxgen();
pres.layout = "LAYOUT_16x9";
pres.title = "CellPacktory 2C 발표";
// 1x1 transparent PNG, stretched over agenda items as a click-to-slide link
const CLEAR = "image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABpfZFQAAAAABJRU5ErkJggg==";
for (const [, cls, n, body] of secs) {
  const dark = cls.includes("dark");
  const s = pres.addSlide();
  s.background = { path: `${shots}/c${n}.png` };
  for (const m of body.matchAll(/<div class="slot[^"]*" data-slot="([^"]*)" style="left:(\d+)px;top:(\d+)px;width:(\d+)px;height:(\d+)px"><b>이미지 자리<\/b><span>[^<]*<\/span>(?:<i>([^<]*)<\/i>)?/g)) {
    const [, label, x, y, w, h, hint] = m;
    s.addText(
      [
        { text: "이미지 자리", options: { fontSize: 9, bold: true, color: "22B573", breakLine: true } },
        { text: label, options: { fontSize: 14, bold: true, color: dark ? "C7D3DE" : "53677E", breakLine: !!hint } },
        ...(hint ? [{ text: hint, options: { fontSize: 10, color: dark ? "8FA0B3" : "7E8D9C" } }] : []),
      ],
      {
        x: px(+x), y: px(+y), w: px(+w), h: px(+h), isTextBox: true,
        shape: pres.ShapeType.roundRect, rectRadius: 0.1,
        fill: { color: dark ? "22344F" : "F3F6F9" },
        line: { color: dark ? "53677E" : "A9B8C7", width: 1.5, dashType: "dash" },
        align: "center", valign: "middle", fontFace: "Malgun Gothic",
        objectName: `이미지 자리 - ${label}`,
      }
    );
  }
  for (const m of body.matchAll(/<a class="jump" data-to="(\d+)" style="left:(\d+)px;top:(\d+)px;width:(\d+)px;height:(\d+)px">/g)) {
    const [, to, x, y, w, h] = m;
    s.addImage({ data: CLEAR, x: px(+x), y: px(+y), w: px(+w), h: px(+h), hyperlink: { slide: to, tooltip: `${to}번 장으로` }, objectName: `링크 - ${to}번 장` });
  }
  const notes = body.match(/<aside class="notes">([\s\S]*?)<\/aside>/);
  if (notes) s.addNotes(unesc(notes[1]));
}
pres.writeFile({ fileName: out }).then(() => console.log("wrote", out, secs.length, "slides"));
