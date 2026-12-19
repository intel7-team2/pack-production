/* 3D scene of a watch page: Indy7 arm, gripper, flat boxes with white edges, callouts whose lines follow the machine.
   Needs three.min.js, OrbitControls.js, watch.js, indy7_cad.js. mm, z up, robot base at the origin. */
'use strict';
window.Twin = (() => {
  const V = (...a) => new THREE.Vector3(...a);
  const flat = (color, o = {}) => new THREE.MeshLambertMaterial({ color, transparent: !!o.a, opacity: o.a || 1, depthWrite: !o.a });

  function edged(g, color, o = {}) {
    const gr = new THREE.Group();
    gr.add(new THREE.Mesh(g, flat(color, o)),
      new THREE.LineSegments(new THREE.EdgesGeometry(g, 30), new THREE.LineBasicMaterial({ color: o.e || 0xe6ecf3, transparent: true, opacity: o.eo || .8 })));
    return gr;
  }
  const block = (w, d, h, color, o) => edged(new THREE.BoxGeometry(w, d, h), color, o);

  /* pneumatic gripper as on R2 (12/19 photos): mounting rings, cylinder, an aluminium plate on each side, white printed tips
     with a dark pad, two air fittings with tubes. Sizes read off the photos (about +-5 mm). Returns the two jaws; their
     position.x is the jaw centre, the pad face is 6 mm further in. end = flange -> tip end.
     tip 'finger' = R1 (12/19 photos): white wedges step inwards to a flat ribbed blade on each side of one cell */
  function gripper(flange, { open, closed, end = 210, tip = 'plate' }) {
    const AL = 0xc3cbd5, HOLE = 0x2b3340, put3 = (p, o, x, y, z) => { o.position.set(x, y, z); p.add(o); return o; };
    const rod = (r, h, color, axis) => { const g = new THREE.CylinderGeometry(r, r, h, 24); if (axis === 'x') g.rotateZ(Math.PI / 2); if (axis === 'z') g.rotateX(Math.PI / 2); return new THREE.Mesh(g, flat(color)); };
    const ring = (r, h, color) => { const g = new THREE.CylinderGeometry(r, r, h, 40); g.rotateX(Math.PI / 2); return edged(g, color); };
    put3(flange, ring(39, 11, AL), 0, 0, 5.5); put3(flange, rod(36, 4, HOLE, 'z'), 0, 0, 13); put3(flange, ring(41, 12, AL), 0, 0, 21);
    put3(flange, block(60, 44, 56, 0xa4aebb), 0, 0, 55); put3(flange, block(60.6, 44.6, 2.5, 0x6d7887), 0, 0, 68);
    [[-13, 0xd2463b, 3.2], [13, 0xbcd3ea, 2.4]].forEach(([x, color, r], i) => {
      put3(flange, rod(6, 14, 0xe3e7ec), x, -28, 58);
      const c = new THREE.CatmullRomCurve3([V(x, -34, 58), V(x - 14, -46, 60), V(-58, -50, 44), V(-84, -40, 4 + i * 6), V(-80, -18, -48), V(-58, -6, -92)]);
      flange.add(new THREE.Mesh(new THREE.TubeGeometry(c, 40, r, 10), flat(color)));
    });
    const up = Math.max(0, 38 - closed);                             // the plates ride outside the cylinder, narrow grips step inwards
    return [-1, 1].map(s => {
      const j = new THREE.Group(), x = s * up;
      put3(j, block(11, 46, 62, AL), x, 0, 62);
      for (const [y, z, bolt] of [[-11, 46, 0], [11, 46, 1], [-11, 70, 1], [11, 70, 0]]) { put3(j, rod(6.5, 1, HOLE, 'x'), x + s * 5.6, y, z); if (bolt) put3(j, rod(4, 3, 0xe3e7ec, 'x'), x + s * 6, y, z); }
      if (tip === 'finger') {
        put3(j, block(9, 18, 8, AL), x, 0, 94);
        // wedge: two ribs with a scooped slope between them; blade: flat, tip cut at an angle, ribbed on the grip side
        const o = up + 6, pull = (pts, d, y) => { const g = new THREE.ExtrudeGeometry(new THREE.Shape(pts.map(p => new THREE.Vector2(s * p[0], p[1]))), { depth: d, bevelEnabled: false }); g.rotateX(Math.PI / 2); g.translate(0, y + d / 2, 0); j.add(edged(g, 0xe9edf2)); };
        const rib = [[o, 96], [o, 127], [-6, 127], [-6, 113], [5, 111], [o - 12, 96]];
        pull(rib, 5, 13); pull(rib, 5, -13); pull([[o, 96], [o, 127], [-6, 127], [-6, 116], [5, 116], [o - 8, 106], [o - 8, 96]], 21, 0);
        pull([[-5, 127], [-5, end], [0, end], [4, end - 5], [4, 127]], 15, 0);
        for (let z = 132; z < end - 2; z += 4) put3(j, new THREE.Mesh(new THREE.BoxGeometry(1.4, 14, 1.6), flat(0xc9d1da)), -s * 5.5, 0, z);
        return put3(flange, j, s * open, 0, 0);
      }
      if (up > 2) put3(j, block(up + 11, 40, 8, AL), x / 2, 0, 97);
      put3(j, block(9, 18, 40, AL), up > 2 ? s * 1.5 : x, -13, 112);
      put3(j, block(9, 46, end - 112, 0xe9edf2), s * 1.5, 0, (end + 112) / 2); put3(j, block(3, 42, end - 122, 0x54443f, { eo: .25 }), -s * 4.5, 0, (end + 120) / 2);
      for (const [y, z] of [[-13, 124], [13, 124], [0, end - 28]]) put3(j, rod(3.6, 4, 0x98a3b0, 'x'), s * 7, y, z);
      return put3(flange, j, s * open, 0, 0);
    });
  }

  /* opt: {box, home:{pos, target}, jaw:{open, closed, end}, frame()} -> scene handle */
  async function create(opt) {
    const { $, put, esc } = Watch, box = opt.box;
    box.insertAdjacentHTML('afterbegin', '<canvas></canvas><svg class="lead"></svg><div class="cos"></div>');
    const canvas = box.querySelector('canvas'), leads = box.querySelector('.lead'), cos = box.querySelector('.cos');
    const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(30, 1, 10, 9000); cam.up.set(0, 0, 1);
    const ren = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true }); ren.setPixelRatio(Math.min(devicePixelRatio, 2));
    const ctl = new THREE.OrbitControls(cam, canvas); ctl.enableDamping = true;
    const home = () => { cam.position.set(...opt.home.pos); ctl.target.set(...opt.home.target); ctl.update(); };
    home(); canvas.addEventListener('dblclick', home);
    const a = new THREE.DirectionalLight(0xffffff, .55), b = new THREE.DirectionalLight(0xffffff, .22);
    a.position.set(900, 500, 1600); b.position.set(-700, -900, 500); scene.add(new THREE.AmbientLight(0xffffff, .55), a, b);
    const arm = await Indy7.create(); scene.add(arm.root);
    const add = (o, x = 0, y = 0, z = 0) => { o.position.set(x, y, z); scene.add(o); return o; };
    add(block(260, 260, 14, 0x5c6b7f), 0, 0, -7);
    const jaws = gripper(arm.flange, opt.jaw);
    const T = { scene, arm, add, block, edged, marks: [], q: null, closed: false, home };
    let qn = null, w = 0, h = 0;

    function size() {
      w = box.clientWidth; h = box.clientHeight; if (!w || !h) return;
      ren.setSize(w, h, false); cam.aspect = w / h; cam.fov = w / h < 1.4 ? 40 : 30; cam.updateProjectionMatrix(); arm.resize(w, h);
    }
    new ResizeObserver(size).observe(box); size();

    /* marks: {id, name, text, kind, pos:[x,y] share of the window, at: Vector3} */
    T.draw = () => put(cos, T.marks.map(m => `<div class="co ${m.kind || ''}" id="co-${m.id}"><b>${esc(m.name)}</b><span class="num">${esc(m.text)}</span></div>`).join(''));
    function leaders() {
      put(leads, T.marks.map(m => {
        const el = $('#co-' + m.id); if (!el) return '';
        const p = m.at.clone().project(cam), ax = Math.round((p.x + 1) / 2 * w), ay = Math.round((1 - p.y) / 2 * h), bw = el.offsetWidth, bh = el.offsetHeight;
        const bx = Math.round(m.pos[0] * w), by = Math.round(m.pos[1] * h); el.style.transform = `translate(${bx}px,${by}px)`;
        const side = ay > by && ay < by + bh, ey = side ? ay : ay >= by + bh ? by + bh : by;
        const ex = side ? (ax < bx ? bx : bx + bw) : Math.min(Math.max(ax, bx + 10), bx + bw - 10);
        return `<g class="${m.kind || ''}"><path d="M${ex} ${ey}L${ax} ${ay}"/><circle cx="${ax}" cy="${ay}" r="5"/></g>`;
      }).join(''));
    }
    (function loop() {
      requestAnimationFrame(loop);
      if (T.q) { qn = qn ? qn.map((v, i) => v + (T.q[i] - v) * .3) : T.q.slice(); arm.setQ(qn); }
      const x = T.closed ? opt.jaw.closed : opt.jaw.open;
      jaws.forEach((j, i) => { j.position.x += ((i ? x : -x) - j.position.x) * .25; });
      ctl.update(); ren.render(scene, cam); leaders();
      if (opt.frame) opt.frame();
    })();
    return T;
  }
  return { create, gripper, block, edged, V };
})();
