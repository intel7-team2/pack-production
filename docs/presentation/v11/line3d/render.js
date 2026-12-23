// node render.js : scene.html을 그려서 ../media/line.json으로 (저장소 루트를 127.0.0.1로 잠깐 띄운다). 크롬 필요
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os'), { spawn } = require('child_process');
const ROOT = path.join(__dirname, '../../../..'), T = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.svg': 'image/svg+xml', '.bin': 'application/octet-stream' };
const srv = http.createServer((q, r) => { const f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0])); if (!f.startsWith(ROOT) || !fs.existsSync(f)) return r.writeHead(404).end(); r.writeHead(200, { 'content-type': T[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(r); }).listen(0, '127.0.0.1', async () => {
  const U = `http://127.0.0.1:${srv.address().port}/docs/presentation/v11/line3d/scene.html`, port = 9800 + Math.floor(Math.random() * 100), w = ms => new Promise(r => setTimeout(r, ms));
  const c = spawn(process.env.CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', `--remote-debugging-port=${port}`, `--user-data-dir=${path.join(os.tmpdir(), 'line3d' + port)}`, U]);
  await w(3000); const t = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(x => x.type === 'page'), ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
  let id = 0; const P = {}; ws.onmessage = m => { const d = JSON.parse(m.data); if (P[d.id]) P[d.id](d.result); else if (d.method === 'Runtime.exceptionThrown') console.log(d.params.exceptionDetails.exception?.description); };
  const s = (method, params = {}) => new Promise(r => { P[++id] = r; ws.send(JSON.stringify({ id, method, params })); }), ev = async e => (await s('Runtime.evaluate', { expression: e, returnByValue: true })).result.value;
  await s('Runtime.enable'); for (let i = 0; i < 90 && await ev('document.title') !== 'ready'; i++) await w(1000);
  const o = await ev('JSON.stringify(window.OUT||null)'); if (o && o !== 'null') { fs.writeFileSync(path.join(__dirname, '../media/line.json'), o); console.log('line.json', Math.round(o.length / 1024) + ' KB', Object.keys(JSON.parse(o).img).join(' ')); } else console.log('그리지 못함');
  await Promise.race([s('Browser.close'), w(1500)]); c.kill(); srv.close(); process.exit();
});
