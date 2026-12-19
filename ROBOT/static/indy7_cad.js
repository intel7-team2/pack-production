/* Indy7 arm for the watch pages (three.js r128). Real CAD links from indy7_cad.bin (Neuromeka,
   BSD-3, see indy7_cad.NOTICE.md); without that file a plain arm on the same joints. Joint frames match indy7_kin.py.
   Units mm, angles deg. Look: flat grey, white outlines, like the HMI line drawing. */
'use strict';
window.Indy7 = (() => {
  const H = Math.PI / 2;
  const A = new THREE.Matrix4().makeRotationY(H).multiply(new THREE.Matrix4().makeRotationX(H));
  const B = new THREE.Matrix4().makeRotationZ(H).multiply(new THREE.Matrix4().makeRotationX(-H));
  const CHAIN = [[[0, 0, 77.5]], [[0, -109, 222], A], [[-450, 0, -30.5]], [[-267, 0, -75], B], [[0, -114, 83], A], [[-168, 0, 69], B]];
  const FLANGE = 60, DARK = [0, 4];

  // one thin line around any shape: back faces pushed out along the normal by a fixed number of pixels
  const hullMat = (color, px) => new THREE.ShaderMaterial({
    side: THREE.BackSide, uniforms: { c: { value: new THREE.Color(color) }, px: { value: px }, res: { value: new THREE.Vector2(1, 1) } },
    vertexShader: `uniform float px;uniform vec2 res;void main(){vec4 p=projectionMatrix*modelViewMatrix*vec4(position,1.);
      vec4 n=projectionMatrix*vec4(normalMatrix*normal,0.);vec2 d=n.xy*res;float l=length(d);if(l>0.)p.xy+=d/l*px*2./res*p.w;gl_Position=p;}`,
    fragmentShader: 'uniform vec3 c;void main(){gl_FragColor=vec4(c,1.);}' });

  function parse(buf) {
    const links = []; let o = 0;
    for (let i = 0; i < 7; i++) {
      const [v, n, e] = new Uint32Array(buf, o, 3); o += 12;
      const take = (T, len) => { const a = new T(buf, o, len); o += len * 4; return a; };
      links.push({ pos: take(Float32Array, v * 3), nor: take(Float32Array, v * 3), idx: take(Uint32Array, n), edge: take(Float32Array, e * 3) });
    }
    return links;
  }

  async function create(url = '/static/indy7_cad.bin') {
    const root = new THREE.Group(), joints = [], nodes = [root];
    for (const [p, rot] of CHAIN) {
      const base = new THREE.Group(), j = new THREE.Group();
      if (rot) base.quaternion.setFromRotationMatrix(rot);
      base.position.set(...p); base.add(j); nodes[nodes.length - 1].add(base); nodes.push(j); joints.push(j);
    }
    const flange = new THREE.Group(); flange.position.z = FLANGE; joints[5].add(flange);
    const light = new THREE.MeshLambertMaterial({ color: 0xb9c2cd }), dark = new THREE.MeshLambertMaterial({ color: 0x66717f });
    const line = new THREE.LineBasicMaterial({ color: 0xeef3f9, transparent: true, opacity: .5 });
    const hull = hullMat(0xf4f7fb, 1.4);
    let cad = false;
    try {
      const r = await fetch(url); if (!r.ok) throw new Error(r.status);
      parse(await r.arrayBuffer()).forEach((L, i) => {
        const g = new THREE.BufferGeometry(), e = new THREE.BufferGeometry();
        g.setAttribute('position', new THREE.BufferAttribute(L.pos, 3)); g.setAttribute('normal', new THREE.BufferAttribute(L.nor, 3));
        g.setIndex(new THREE.BufferAttribute(L.idx, 1)); e.setAttribute('position', new THREE.BufferAttribute(L.edge, 3));
        nodes[i].add(new THREE.Mesh(g, DARK.includes(i) ? dark : light), new THREE.Mesh(g, hull), new THREE.LineSegments(e, line));
      });
      cad = true;
    } catch (err) {                                   // no CAD file on this PC: tubes between the joints
      console.warn('indy7_cad.bin missing, plain arm', err);
      const ends = [...CHAIN.map(c => c[0]), [0, 0, FLANGE]];
      ends.forEach((p, i) => {
        const v = new THREE.Vector3(...p), len = v.length(), g = new THREE.CylinderGeometry(i < 3 ? 58 : 44, i < 3 ? 62 : 46, len, 28);
        g.translate(0, len / 2, 0); g.applyMatrix4(new THREE.Matrix4().makeRotationFromQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), v.normalize())));
        nodes[i].add(new THREE.Mesh(g, DARK.includes(i) ? dark : light), new THREE.Mesh(g, hull));
        const s = new THREE.SphereGeometry(i < 3 ? 66 : 50, 24, 16); nodes[i].add(new THREE.Mesh(s, light), new THREE.Mesh(s, hull));
      });
    }
    return { root, joints, flange, cad, hull, light, dark,
      setQ: q => q.forEach((a, i) => { joints[i].rotation.z = a * Math.PI / 180; }),
      outline: (color, px = 1.4) => { hull.uniforms.c.value.set(color); hull.uniforms.px.value = px; },
      resize: (w, h) => hull.uniforms.res.value.set(w, h) };
  }
  return { create, hullMat };
})();
