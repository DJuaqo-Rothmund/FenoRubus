import * as THREE from "./three.min.js";
import * as X from "./texturas.js";
import { ALTO, ANCHO, LARGO, BORDE, HOYO, camellon, suelo, fijarHilera, enHoyo, hoyos } from "./terreno.js";
import { Mulch } from "./mulch.js";
import { MACROS, ESTADIOS, estadio, cosecha, COSECHAS, METROS_HA, cargaDe, fechaDe, esperaDe, temporada } from "./estadios.js";
import { Planta, ALAMBRE, TIRON } from "./planta.js";
import { enS, mapaFruto } from "./formas.js";
import { hornear, montar, desechar, sitios } from "./hilera.js";
import { armar, separar } from "./lupa.js";
import { PARTES, madurez } from "./datos.js";

const $ = (i) => document.getElementById(i), V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
const svg = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;
const QUIETO = matchMedia("(prefers-reduced-motion:reduce)").matches;

function arrancar(previo) {
  // ================================================================ escena
  const lienzo = $("c"), gl = new THREE.WebGLRenderer({ canvas: lienzo, antialias: true, powerPreference: "high-performance" });
  gl.setPixelRatio(Math.min(devicePixelRatio, 2)); gl.shadowMap.enabled = true; gl.shadowMap.autoUpdate = false;
  gl.toneMapping = THREE.ACESFilmicToneMapping; gl.toneMappingExposure = 1.12; gl.localClippingEnabled = true;
  const esc = new THREE.Scene(), cam = new THREE.PerspectiveCamera(34, 1, .02, 60);
  { const c = document.createElement("canvas"); c.width = 4; c.height = 256; const g = c.getContext("2d"), f = g.createLinearGradient(0, 0, 0, 256);
    [[0, "#a9cbd6"], [.55, "#dbe8e2"], [1, "#e9ead6"]].forEach(([p, k]) => f.addColorStop(p, k)); g.fillStyle = f; g.fillRect(0, 0, 4, 256); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; esc.background = t; }
  { // luz ambiente a partir de un cielo simple (da el brillo del plástico)
    const s = new THREE.Scene(), g = new THREE.SphereGeometry(10, 24, 16), p = g.attributes.position, k = new Float32Array(p.count * 3), c = new THREE.Color();
    for (let i = 0; i < p.count; i++) { const y = p.getY(i) / 10; c.set(y < -.05 ? "#54483a" : "#dce7ea").lerp(new THREE.Color(y < 0 ? "#6d5d49" : "#6fa3c4"), Math.min(1, Math.abs(y) * 1.2)); k.set([c.r, c.g, c.b], i * 3); }
    g.setAttribute("color", new THREE.BufferAttribute(k, 3)); s.add(new THREE.Mesh(g, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide })));
    const l = new THREE.Mesh(new THREE.SphereGeometry(1.5), new THREE.MeshBasicMaterial({ color: new THREE.Color(14, 12.5, 10) })); l.position.set(4, 7, 3); s.add(l);
    const pm = new THREE.PMREMGenerator(gl); esc.environment = pm.fromScene(s, .03).texture; esc.environmentIntensity = .62; }
  const sol = new THREE.DirectionalLight("#fff1d6", 3.1); sol.position.set(1.9, 3.6, 1.7); sol.target.position.set(0, .7, 0); sol.castShadow = true; sol.shadow.mapSize.set(2048, 2048);
  Object.assign(sol.shadow.camera, { left: -2.1, right: 2.1, top: 2.3, bottom: -1.9, near: .5, far: 8 }); sol.shadow.bias = -.0004; sol.shadow.normalBias = .006; sol.shadow.radius = 3; esc.add(sol, sol.target, new THREE.HemisphereLight("#cfe3ee", "#5d4a36", .5));

  // viento: todo lo que crece se mece junto, más mientras más alto
  const reloj = { value: 0 };
  const viento = (m, extra) => { m.onBeforeCompile = (s) => { s.uniforms.uT = reloj;
    s.vertexShader = "uniform float uT;\n" + s.vertexShader.replace("#include <project_vertex>", `vec4 mvPosition=vec4(transformed,1.0);
#ifdef USE_INSTANCING
mvPosition=instanceMatrix*mvPosition;
#endif
vec4 wp=modelMatrix*mvPosition;float hh=max(0.0,wp.y-.45);wp.xz+=vec2(sin(uT*1.25+wp.x*1.6+wp.z),cos(uT*1.05+wp.z*1.8))*hh*hh*.011;
mvPosition=viewMatrix*wp;gl_Position=projectionMatrix*mvPosition;`); extra?.(s); }; return m; };
  const std = (o) => new THREE.MeshStandardMaterial(o), mf = mapaFruto(), th = X.hoja(), cf = X.corteza("floricana"), cp = X.corteza("primocana"), tt = X.tierra();
  const mat = { ancho: th.ancho,
    hoja: viento(std({ map: th.color, bumpMap: th.relieve, bumpScale: 2.6, alphaTest: .4, alphaToCoverage: true, roughness: .58, side: THREE.DoubleSide }), (s) => { // envés blanquecino y algo de luz que traspasa
      s.fragmentShader = s.fragmentShader.replace("#include <color_fragment>", `#include <color_fragment>
if(!gl_FrontFacing){float l=dot(diffuseColor.rgb,vec3(.3,.6,.1));diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.50,.57,.44)*(.72+l*1.6),.82);}`).replace("#include <emissivemap_fragment>", "#include <emissivemap_fragment>\ntotalEmissiveRadiance+=diffuseColor.rgb*vec3(.10,.13,.03);"); }),
    verde: viento(std({ color: "#fff", roughness: .6 })), aguijon: viento(std({ color: "#fff", roughness: .5 })), flor: viento(std({ vertexColors: true, roughness: .62, side: THREE.DoubleSide }), (s) => { s.fragmentShader = s.fragmentShader.replace("#include <emissivemap_fragment>", "#include <emissivemap_fragment>\ntotalEmissiveRadiance+=diffuseColor.rgb*.16;"); }),
    fruto: viento(new THREE.MeshPhysicalMaterial({ map: mf[0], bumpMap: mf[1], bumpScale: 5, vertexColors: true, roughness: .36, clearcoat: .3, clearcoatRoughness: .4, sheen: .12, sheenRoughness: .6, sheenColor: new THREE.Color("#ffb3bf"), side: THREE.DoubleSide })),
    floricana: viento(std({ map: cf.color, bumpMap: cf.relieve, bumpScale: 1.4, roughness: .85 })), primocana: viento(std({ map: cp.color, bumpMap: cp.relieve, bumpScale: .5, roughness: .55 })),
    lateral: viento(std({ map: cp.color, color: "#e4efc8", roughness: .6 })), ramillete: viento(std({ color: "#8fa65a", roughness: .6 })), receptaculo: viento(std({ vertexColors: true, bumpMap: mf[1], bumpScale: 2.2, roughness: .75, side: THREE.DoubleSide })), raiz: std({ color: "#a98458", roughness: .9 }), resalte: viento(std({ color: "#f5cf52", emissive: "#7a5c00", roughness: .5 })),
    corona: std({ map: cf.color, bumpMap: cf.relieve, bumpScale: 5, color: "#a08a80", roughness: .95 }), tocon: std({ map: cf.color, color: "#ffe9c4", roughness: .9 }),
    corte: { floricana: viento(std({ map: X.seccion("floricana"), roughness: .7 })), primocana: viento(std({ map: X.seccion("primocana"), roughness: .55 })) } };

  // ================================================================ camellón (dos mitades: la de adelante se puede sacar)
  const msuelo = std({ map: tt.color, bumpMap: tt.relieve, bumpScale: 3, roughness: 1 }), mitades = [];
  const perfilTierra = (() => { const c = document.createElement("canvas"); c.width = c.height = 512; const g = c.getContext("2d"); g.drawImage(tt.color.image, 0, 0); const f = g.createLinearGradient(0, 0, 0, 512); f.addColorStop(0, "#0000"); f.addColorStop(.62, "#0000"); f.addColorStop(.78, "#6a3d1c70"); f.addColorStop(1, "#7a451c99"); g.fillStyle = f; g.fillRect(0, 0, 512, 512);
    for (let i = 0; i < 70; i++) { g.fillStyle = ((k) => `rgba(${k},${k * .93},${k * .84},.5)`)(105 + Math.random() * 70); g.beginPath(); g.ellipse(Math.random() * 512, 180 + Math.random() * 330, 3 + Math.random() * 9, 2 + Math.random() * 6, Math.random() * 3, 0, 7); g.fill(); }
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = THREE.RepeatWrapping; return std({ map: t, roughness: 1, side: THREE.DoubleSide }); })();
  const FONDO = -.24, bulto = (x, z) => { const l = Math.abs(x) - BORDE, b = Math.exp(-(l * l) / .0011) * .024, libre = Math.min(1, Math.max(0, l * 9)); return camellon(x) + b + libre * (.012 * Math.sin(z * 23 + x * 17) * Math.sin(x * 31 - z * 9)) - (enHoyo(x, z) ? .006 : .013 * Math.min(1, Math.max(0, (BORDE - .02 - Math.abs(x)) * 14))); };   // bajo el plástico, un poco más abajo
  const tierra = () => { for (const g of mitades.splice(0)) { esc.remove(g); g.children.forEach((m) => m.geometry.dispose()); }
  for (const lado of [-1, 1]) {
    const g = new THREE.Group(), nx = 110, nz = Math.round(LARGO * 20), a = new THREE.PlaneGeometry(ANCHO, LARGO / 2, nx, nz); a.rotateX(-Math.PI / 2); a.translate(0, 0, lado * LARGO / 4);
    const p = a.attributes.position, u = a.attributes.uv; for (let i = 0; i < p.count; i++) { p.setY(i, bulto(p.getX(i), p.getZ(i))); u.setXY(i, p.getX(i) * 2.7, p.getZ(i) * 2.7); } a.computeVertexNormals(); g.add(new THREE.Mesh(a, msuelo));
    const pared = (f, n) => { const v = [], w = [], q = []; for (let i = 0; i <= n; i++) { const [x, z, s] = f(i / n), h = bulto(x, z); v.push(x, h, z, x, FONDO, z); w.push(s * 2, 1 - (ALTO - h) / (ALTO - FONDO), s * 2, 0); if (i) q.push(i * 2 - 2, i * 2 - 1, i * 2, i * 2, i * 2 - 1, i * 2 + 1); }
      const b = new THREE.BufferGeometry(); b.setAttribute("position", new THREE.Float32BufferAttribute(v, 3)); b.setAttribute("uv", new THREE.Float32BufferAttribute(w, 2)); b.setIndex(q); b.computeVertexNormals(); g.add(new THREE.Mesh(b, perfilTierra)); };
    pared((t) => [(t - .5) * ANCHO, lado * LARGO / 2, t * ANCHO], 120); pared((t) => [(t - .5) * ANCHO, 0, t * ANCHO], 120); for (const s of [-1, 1]) pared((t) => [s * ANCHO / 2, lado * t * LARGO / 2, t * LARGO / 2], 40);
    g.children.forEach((m) => { m.receiveShadow = true; m.userData.suelo = true; }); g.children[0].castShadow = true; g.children[2].visible = false; mitades.push(g); esc.add(g);
  } };
  // piedrecitas y terrones fuera del plástico
  const piedra = (() => { const g = new THREE.IcosahedronGeometry(1, 1), p = g.attributes.position; for (let i = 0; i < p.count; i++) { const k = 1 + .25 * Math.sin(p.getX(i) * 5 + p.getY(i) * 7 + p.getZ(i) * 3); p.setXYZ(i, p.getX(i) * k, p.getY(i) * k * .7, p.getZ(i) * k); } g.computeVertexNormals(); const m = new THREE.InstancedMesh(g, std({ map: tt.color, roughness: 1 }), 900); m.castShadow = m.receiveShadow = true; m.frustumCulled = false; m.raycast = () => {}; esc.add(m); return m; })();
  const piedras = () => { const r = X.azar(21), m = piedra, M = new THREE.Matrix4(), c = new THREE.Color(), enH = Math.min(420, hoyos.length * 55), total = m.count = Math.min(900, enH + Math.round(LARGO * 124)); for (let i = 0; i < total; i++) { let x, z, d = 0; if (i < enH) { const [hx, hz] = hoyos[i % hoyos.length]; const a = r() * 6.28, q = Math.sqrt(r()) * HOYO * .9; x = hx + Math.cos(a) * q; z = hz + Math.sin(a) * q; d = 1; } else { x = (r() < .5 ? -1 : 1) * (BORDE + .01 + r() * (ANCHO / 2 - BORDE - .03)); z = (r() - .5) * LARGO * .98; }
      const s = (d ? .003 : .004) + r() ** 3 * (d ? .006 : .016); M.compose(V(x, bulto(x, z) + s * .2, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(r() * 6, r() * 6, r() * 6)), V(s, s, s)); m.setMatrixAt(i, M); const k = .7 + r() * .7; m.setColorAt(i, c.setRGB(k, k * .97, k * .93)); }
    m.instanceMatrix.needsUpdate = m.instanceColor.needsUpdate = true; };

  // ================================================================ mulch
  const mulch = new Mulch(), corteDelante = new THREE.Plane(V(0, 0, -1), 0), PLAST = { malla: ["Malla", "#ffffff", .62], negro: ["Plástico negro", "#15171a", .34], plata: ["Plateado", "#aeb4b8", .3], blanco: ["Blanco", "#e4e6e2", .42] };
  const mplast = std({ color: PLAST.negro[1], roughness: .34, bumpMap: null, bumpScale: 1.1, side: THREE.DoubleSide, envMapIntensity: 1.5 });
  const trama = X.malla(), pliegues = X.arrugas();
  mplast.onBeforeCompile = (s) => { s.fragmentShader = s.fragmentShader.replace("#include <color_fragment>", "#include <color_fragment>\nif(!gl_FrontFacing)diffuseColor.rgb=vec3(.010,.011,.012);"); };
  let gm = null, vm = -1, mmulch = new THREE.Mesh(new THREE.BufferGeometry(), mplast); mmulch.castShadow = mmulch.receiveShadow = true; mmulch.frustumCulled = false; mmulch.userData.mulch = true; esc.add(mmulch);
  const verMulch = () => {
    if (vm !== mulch.version) { vm = mulch.version; gm?.dispose(); gm = new THREE.BufferGeometry(); gm.setAttribute("position", new THREE.BufferAttribute(mulch.pos.slice(0, mulch.n * 3), 3)); gm.setAttribute("uv", new THREE.BufferAttribute(mulch.uv.slice(0, mulch.n * 2), 2)); gm.setIndex(mulch.tris.flat()); mmulch.geometry = gm; }
    gm.attributes.position.array.set(mulch.pos.subarray(0, mulch.n * 3)); gm.attributes.position.needsUpdate = true; gm.computeVertexNormals(); gm.boundingSphere = new THREE.Sphere(V(0, .4, 0), 9); };

  // ================================================================ conducción: postes, alambres y pita
  const guia = new THREE.Group(), pita = new THREE.Group(); esc.add(guia, pita); guia.visible = pita.visible = false;
  const palo = std({ color: "#bfa981", bumpMap: cf.relieve, bumpScale: 1.2, roughness: .92 }), acero = std({ color: "#aab4ba", metalness: .85, roughness: .35 }), matPita = std({ color: "#f3f1e8", roughness: .7 });
  const postes = () => { guia.children.slice().forEach((m) => { m.geometry.dispose(); guia.remove(m); }); const zf = LARGO / 2 - .07, H = ALTO + ALAMBRE.arriba;
    for (const z of [-zf, zf]) { const g = new THREE.CylinderGeometry(.042, .046, H + .20 - .06, 16); g.translate(0, (H + .20 + .06) / 2, z); g.attributes.uv.array.forEach((v, i, a) => { if (i % 2) a[i] = v * 7; }); guia.add(new THREE.Mesh(g, palo)); }
    const hilo = (x, y) => { const g = new THREE.CylinderGeometry(.0024, .0024, LARGO, 6); g.rotateX(Math.PI / 2); g.translate(x, y, 0); guia.add(new THREE.Mesh(g, acero)); }; hilo(0, H); hilo(-.052, ALTO + ALAMBRE.medio); hilo(.052, ALTO + ALAMBRE.medio);
    guia.children.forEach((m) => { m.castShadow = m.receiveShadow = true; m.raycast = () => {}; }); };
  const atar = (planta, pita) => {                  // lazadas de pita blanca alrededor de las cañas, donde de verdad pasan
    pita.children.slice().forEach((m) => { m.geometry.dispose(); pita.remove(m); }); const blanco = matPita, cs = [...planta.org.values()].filter((o) => o.atada && !o.cuerpo && o.padre), r = X.azar(5); if (!cs.length) return;
    const lazo = (s, alambre) => { const ps = cs.filter((o) => o.m[o.m.length - 1].s > s && o.m[0].s < s).map((o) => { const k = enS(o.m, s); return { p: o.obj.localToWorld(k.p.clone()), t: k.t, r: k.r }; }); if (!ps.length) return; if (alambre) ps.push({ p: V(0, ALTO + ALAMBRE.arriba, ps[0].p.z), t: ps[0].t, r: .002 });
      const c = V(), t = V(); ps.forEach((k) => { c.add(k.p); t.add(k.t); }); c.divideScalar(ps.length); t.normalize(); const q = new THREE.Quaternion().setFromUnitVectors(V(0, 0, 1), t), inv = q.clone().invert(), l = ps.map((k) => k.p.clone().sub(c).applyQuaternion(inv));
      for (let v = 0; v < 2; v++) { const pts = []; for (let i = 0; i < 22; i++) { const a = i / 22 * 6.283; let m = 0; l.forEach((k, j) => { m = Math.max(m, k.x * Math.cos(a) + k.y * Math.sin(a) + ps[j].r); }); m += .0022; pts.push(V(Math.cos(a) * m, Math.sin(a) * m, (v - .5) * .006 + Math.sin(a * 2 + v) * .003).applyQuaternion(q).add(c)); } const g = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts, true), 44, .0021, 5, true); pita.add(new THREE.Mesh(g, blanco)); if (v) for (const d of [1, -1]) pita.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([pts[0], pts[0].clone().add(V(.012, .004, d * .010)), pts[0].clone().add(V(.022, -.018 - r() * .02, d * .018))]), 10, .0018, 5), blanco)); } };
    lazo(ALAMBRE.atado); lazo(ALAMBRE.medio); const A = ALAMBRE.arriba - .17, a = A + .267; lazo(A - .12); [.02, .24, .46, .68, .90].forEach((d) => lazo(a + d, true)); pita.children.forEach((m) => { m.castShadow = true; m.raycast = () => {}; }); };

  // Medidas del nudo: cuál es, a qué altura está y cuánto mide su entrenudo
  const cm = (m) => (m * 100).toLocaleString("es-CL", { maximumFractionDigits: 1 }) + " cm";
  const notaDe = (o) => { if (o.peso) return ` ${o.madurez > .72 ? "Pesa" : "Maduro pesará"} ${o.peso.toLocaleString("es-CL", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} g.`; if (o.nudos) return ` Tiene ${o.nudos.length} nudos en ${cm(o.nudos[o.nudos.length - 1].s)}.` + (o.medida ? " Es la caña medida en terreno." : ""); const k = o.nota; return k ? ` Nudo ${k.n}, a ${cm(k.alt)} de la base. Entrenudo de ${cm(k.ent)}. ${k.actual ? `${k.t === "P" ? "Lateral con fruta" : "Brote solo de hojas"} de ${cm(k.actual)}${k.largo - k.actual > .004 ? `; llega a ${cm(k.largo)}` : ""}.` : `De esta yema sale un ${k.t === "P" ? "lateral con fruta" : "brote solo de hojas"} de ${cm(k.largo)}.`}${k.real ? " Medido en terreno." : ""}` : ""; };

  // ================================================================ planta, historia y deshacer
  const planta = new Planta(esc, mat);
  // Hilera: la planta activa es completa; las vecinas son copias livianas que se van armando de a una por cuadro.
  const molde = new Planta(new THREE.Scene(), mat), pitaMolde = new THREE.Group(), vecinas = new THREE.Group(); esc.add(vecinas); molde.oculto = planta.oculto; molde.vecina = true;
  let hilera = { n: 1, d: 0, desorden: false, cm: 8, ...previo?.hilera }, plan = null, act = 0, cola = [], moldes = new Map(), viejos = [];
  const semillaDe = (k) => semilla + plan.lista[k].v * 977;
  const armarHilera = () => {
    plan = sitios(hilera.n, hilera.d, hilera.desorden); act = plan.centro; fijarHilera(plan.largo, plan.lista.map((q) => [q.x, q.z])); tierra(); piedras(); postes(); const e = LARGO - 2.9;
    sol.position.set(1.9, 3.6, 1.7).multiplyScalar(1 + e * .2); Object.assign(sol.shadow.camera, { left: -2.1 - e * .42, right: 2.1 + e * .42, top: 2.3 + e * .35, bottom: -1.9 - e * .35, far: 8 + e * 2.2 }); sol.shadow.camera.updateProjectionMatrix();
  };
  const ubicar = () => { const q = plan.lista[act]; planta.base.position.x = q.x; planta.base.position.z = q.z; planta.base.rotation.y = amarre ? 0 : q.giro; vestir(planta, q); planta.desvio = q.x; planta.vigor = q.vigor; planta.vecina = act !== plan.centro; };
  const colgar = (q, piezas) => { if (q.grupo) vecinas.remove(q.grupo); q.grupo = montar(piezas); q.grupo.position.set(amarre ? 0 : q.x, 0, q.z); q.grupo.rotation.y = amarre ? 0 : q.giro; q.grupo.userData.sitio = q.i; vecinas.add(q.grupo); verVecinas(); sombra = 2; };
  const vestir = (pl, q) => { const d = hilera.d || .7; pl.floris = Math.round(hilera.cm * d + [0, -.3, .3, -.3, .3][q.v]); pl.primos = Math.max(2, Math.round(d * 5.7)); pl.carga = cargaDe(hilera.cm); };      // cuántas cañas lleva cada planta
  const hacerMolde = (q) => { vestir(molde, q); molde.desvio = q.x; molde.vigor = q.vigor; molde.base.position.x = amarre ? q.x : 0; molde.crear(semilla + q.v * 977, etapa, amarre); if (amarre) atar(molde, pitaMolde); return hornear(molde, amarre ? pitaMolde.children : null, matPita); };
  const verVecinas = () => { vecinas.visible = !cerca && !(+$("despiece").value > 0); const raices = mitades[1] && !mitades[1].visible; for (const q of plan.lista) if (q.grupo) q.grupo.visible = q.i !== act && !(raices && q.z > .05); };
  const refrescar = () => { cola = plan.lista.map((q) => q.i).sort((a, b) => Math.abs(a - act) - Math.abs(b - act)); if (plan.lista.length < 2) cola = []; moldes.forEach((p) => viejos.push(p)); moldes = new Map(); if (!cola.length) viejos.splice(0).forEach(desechar); };
  const avanzarCola = () => {           // una vecina por cuadro, para que la pantalla no se pegue
    const q = plan.lista[cola.shift()]; if (!cola.length) viejos.splice(0).forEach(desechar); if (q.ops.length) { if (q.i === act) return; molde.desvio = q.x; const p = conCortes(q); if (q.piezas) desechar(q.piezas); q.piezas = p; colgar(q, p); return; }
    if (!moldes.has(q.v)) moldes.set(q.v, hacerMolde(q)); colgar(q, moldes.get(q.v));
  };
  const conCortes = (q) => { hacerMolde(q).forEach((p) => p.mio && p.geo.dispose()); for (const op of q.ops) hacer(op, false, molde); molde.sincronizar(molde.raiz); if (amarre) atar(molde, pitaMolde); return hornear(molde, amarre ? pitaMolde.children : null, matPita); };
  const activar = (k) => {              // la vecina tocada pasa a ser la planta completa
    if (k === act) return; const q = plan.lista[act]; q.ops = ops; if (ops.length) cola.push(act); act = k; ops = plan.lista[k].ops; crece = 0; rehacer(); verVecinas(); botones();
  };
  const cambiarHilera = (h) => { hilera = { ...hilera, ...h }; if (hilera.d) hilera.n = Math.min(Math.max(2, hilera.n), maxPlantas(hilera.d)); else hilera.n = 1; vecinas.clear(); ops = []; historia.length = 0; cerca = false; armarHilera(); if ($("capa-6").checked) raicesVista(true); mulch.nuevo(); rehacer(); refrescar(); botones(); encuadrar(); };
  const maxPlantas = (d) => Math.floor(3.55 / d) + 1;
  let semilla = previo?.semilla || 4, ano = previo?.ano || 1, etapa = (temporada(ano), previo?.turno) ? cosecha(previo.turno) : estadio(previo?.etapa), amarre = !!previo?.amarre, ops = [], sombra = 2, crece = 0;
  const historia = [];                  // {ops} o {mulch: copia}
  const hacer = (op, vivo, planta_ = planta) => { const planta = planta_;         // una acción sobre la planta; vivo: lo que se suelta cae de verdad
    const o = planta.org.get(op.id); if (!o) return null;
    let q = o; if (op.s !== undefined) { q = planta.cortar(o, op.s); if (!q) return null; }
    let raiz = o; while (raiz.padre) raiz = raiz.padre;
    const c = planta.soltar(q); planta.sincronizar(q); if (raiz.cuerpo && raiz !== q) raiz.cuerpo.medir();
    if (vivo && q.atada && amarre && q !== o) c.colgado = true;            // cortada, pero todavía atada al alambre
    if (!vivo) planta.quitar(c); return c;
  };
  const accion = (op) => { historia.push({ ops: ops.slice(), k: act }); if (historia.length > 40) historia.shift(); const c = hacer(op, true); if (!c) { historia.pop(); return null; } ops.push(op); sombra = 2; botones(); return c; };
  const rehacer = () => { ubicar(); planta.crear(semillaDe(act), etapa, amarre); for (const op of ops) hacer(op, false); if (amarre) atar(planta, pita); pita.visible = amarre && !planta.viaje; sombra = 2; elegir(null); };
  const conFlori = () => etapa.flori > 0, amarrar = (si) => { if (si) { guia.visible = true; if (!conFlori()) { etapa = estadio("00"); plan.lista.forEach((q) => (q.ops = [])); ops = []; planta.crear(semillaDe(act), etapa, false); } } amarre = si; const f = planta.foto(); rehacer(); refrescar(); if (!QUIETO) { planta.transicion(f); pita.visible = false; } if (cerca) { cerca = false; encuadrar(); } botones(); };
  const recordarMulch = () => { historia.push({ mulch: mulch.copia() }); if (historia.filter((h) => h.mulch).length > 12) historia.splice(historia.findIndex((h) => h.mulch), 1); botones(); };
  const pintarHilera = () => { $("ncm").value = hilera.cm; $("tcm").textContent = hilera.cm; for (const b of $("distancias").children) b.setAttribute("aria-pressed", +b.dataset.d === hilera.d); for (const b of $("orden").children) b.setAttribute("aria-pressed", (b.dataset.o === "1") === hilera.desorden); $("masfila").hidden = !hilera.d;
    if (hilera.d) { $("nplantas").max = maxPlantas(hilera.d); $("nplantas").value = hilera.n; $("ncuantas").textContent = hilera.n; $("densidad").textContent = `${(1 / hilera.d).toLocaleString("es-CL", { maximumFractionDigits: 1 })} plantas por metro de hilera. Toca una planta para trabajar en ella.`; } };
  // Cuentas de la cosecha: frutos de la planta que se está viendo, llevados a hectárea.
  const kilos = (g) => (g / 1000).toLocaleString("es-CL", { maximumFractionDigits: 1, minimumFractionDigits: 1 }), porHa = () => METROS_HA * hilera.cm / planta.floris;      // plantas como la que se ve, para completar las cañas de una hectárea
  const cuentas = () => { const s = { hoy: 0, gramos: 0, antes: 0, total: 0, n: 0 }; for (const o of planta.org.values()) if (o.turno && o.pesa) { s.n++; s.total += o.pesa; if (o.turno === etapa.turno) { s.hoy++; s.gramos += o.pesa; } else if (o.turno < etapa.turno) s.antes += o.pesa; } return s; };
  const textoDe = () => { if (!etapa.turno) return etapa.texto; const c = cuentas(); return `${fechaDe(etapa.turno)}.${esperaDe(etapa.turno)} Salen ${c.hoy} frutos, ${Math.round(c.gramos / 10) * 10} g por planta. Con esto llevas ${kilos(c.antes + c.gramos)} de ${kilos(c.total)} kg.`; };
  const pintarCosecha = () => { $("vercos").hidden = !!etapa.turno; $("cosfila").hidden = !etapa.turno; if (!etapa.turno) return; const c = cuentas(), t = (g) => (g / 1e6 * porHa()).toLocaleString("es-CL", { maximumFractionDigits: 1 }); $("ncos").max = COSECHAS; $("ncos").value = etapa.turno; $("tcos").textContent = `${etapa.turno} de ${COSECHAS}, ${fechaDe(etapa.turno)}`;
    $("cuentas").textContent = `Hoy: ${t(c.gramos)} t/ha. Acumulado: ${t(c.antes + c.gramos)} t/ha. Temporada completa: ${COSECHAS} cosechas, hasta el ${fechaDe(COSECHAS)}, y ${t(c.total)} t/ha, con ${hilera.cm} floricañas por metro. Esta planta tiene ${planta.floris} y lleva ${c.n.toLocaleString("es-CL")} frutos.`; };
  const botones = () => { $("deshacer").disabled = !historia.length; $("estado").textContent = etapa.turno ? etapa.nombre : /^\d/.test(etapa.cod) ? `${etapa.cod} · ${etapa.nombre}` : etapa.nombre; $("detalle").textContent = textoDe(); $("sigue").hidden = !etapa.turno; $("sigue").disabled = etapa.turno === COSECHAS; pintarCosecha(); tira(); $("alambres").setAttribute("aria-pressed", guia.visible); $("alambres").textContent = guia.visible ? "Sacar alambres" : "Poner alambres"; pintarHilera(); $("amarrar").setAttribute("aria-pressed", amarre); $("amarrar").textContent = amarre ? "Soltar amarras" : "Amarrar floricañas"; };
  $("deshacer").onclick = () => { const h = historia.pop(); if (!h) return; if (h.mulch) mulch.restaurar(h.mulch); else { activar(h.k ?? act); ops = h.ops; rehacer(); } sombra = 2; botones(); };
  // Estadios: E° muestra u oculta los macroestadios; tocar el elegido muestra u oculta sus códigos.
  // Lo que se está viendo no cambia al plegar.
  let abierto = false, micros = true;
  const tira = () => {
    $("fases").setAttribute("aria-expanded", abierto); $("fases").innerHTML = `E° <b>${etapa.cod}</b>`; $("fases").setAttribute("aria-label", `Estadios fenológicos. Ahora: ${etapa.cod}, ${etapa.nombre}`);
    $("macros").hidden = !abierto; $("codigos").hidden = !abierto || !micros;
    if ($("codigos").dataset.m !== etapa.macro) { $("codigos").dataset.m = etapa.macro; $("codigos").innerHTML = ESTADIOS.filter((e) => e.macro === etapa.macro).map((e) => `<button data-c="${e.cod}" aria-label="${e.cod}, ${e.nombre}">${e.cod}</button>`).join("") + (etapa.macro === "8" ? `<button data-c="cos">Cosechas</button>` : ""); }
    for (const [caja, k, v] of [["macros", "m", etapa.macro], ["codigos", "c", etapa.turno ? "cos" : etapa.cod]]) for (const b of $(caja).children) { const si = b.dataset[k] === v; b.setAttribute("aria-pressed", si); if (k === "m") { b.setAttribute("aria-expanded", si && micros); b.lastChild.hidden = !si; } if (si) $(caja).scrollTo({ left: b.offsetLeft - $(caja).clientWidth / 2 + b.offsetWidth / 2, behavior: QUIETO ? "auto" : "smooth" }); }
  };
  // «Ver de cerca»: lleva la cámara a donde se nota cada estadio (la yema, la punta del lateral o la primocaña)
  let cerca = false;
  const capa = (k) => $("capas").children[CAPAS.findIndex((c) => c[1][0] === k)].querySelector("input").checked;
  const encuadrar = () => {
    verVecinas(); const m = etapa.macro, sola = cerca && m === "3"; planta.ocultar(["floricana"], sola || !capa("floricana")); sombra = 2; $("detalle").textContent = textoDe() + (sola ? " Oculté las floricañas para verla sola." : "");
    $("cerca").textContent = cerca ? "Ver entera" : "Ver de cerca"; if (!cerca) { meta = { ...entera(), a: .55, b: .17 }; return; }
    const todos = [...planta.org.values()], fin = (o) => o.obj.localToWorld(o.m ? o.m[o.m.length - 1].p.clone() : V()), fuera = (o) => { const p = fin(o); return Math.hypot(p.x, p.z); }; let o, f = 1, d = m === "5" ? .34 : .46;
    if (["3", "9", "p"].includes(m)) { o = todos.find((k) => k.tipo === "primocana" && k.padre); f = .5; d = .45 + etapa.primo * (m === "9" ? .6 : 1.15); }
    else { const con = todos.filter((k) => k.nota && k.padre && k.nota.t === "P" && k.nota.largo > .3); if (m === "0") { o = con.sort((x, y) => Math.abs(x.nota.n - 14) - Math.abs(y.nota.n - 14))[0]; d = .34; if (!o) { o = todos.find((k) => k.nudos); f = .57; } } else o = con.sort((x, y) => fuera(y) - fuera(x))[0]; }      // el lateral que más sale: su punta queda despejada
    if (!o) return; const p = o.obj.localToWorld(o.m ? enS(o.m, o.m[o.m.length - 1].s * f).p.clone() : V()); meta = { c: p, d, a: Math.atan2(p.x, p.z) + .15, b: m === "0" || m === "3" ? .12 : -.02 };
  };
  const nueva = (s, e, animar = true) => { semilla = s; etapa = typeof e === "string" ? estadio(e) : e; ops = []; plan.lista.forEach((q) => (q.ops = [])); if (!conFlori()) amarre = false; historia.splice(0, historia.length, ...historia.filter((h) => h.mulch)); rehacer(); refrescar(); crece = animar && !QUIETO && !amarre ? .001 : 0; botones(); if (cerca) encuadrar(); };

  // ================================================================ cámara
  const orb = { c: V(0, 1.08, 0), d: 6, a: .55, b: .17, va: 0, vb: 0 }, orbL = { c: V(), d: 5, a: .5, b: .35, va: 0, vb: 0 }; let lupa = null, orbita = orb;
  const entera = () => { const k = Math.min(1, innerWidth / innerHeight); return { d: Math.max(5.8, 2.9 / k + 2.6) + (LARGO - 2.9) * (k < .75 ? .55 : .7), c: V(0, k < .75 ? 1.28 : 1.12, 0) }; };       // en el teléfono la planta queda bajo la tira de estadios
  const encuadre = () => { const w = innerWidth, h = innerHeight; gl.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix(); const e = entera(); orb.d = e.d; orb.c.copy(e.c); };
  addEventListener("resize", encuadre); encuadre();
  const camara = () => { const o = orbita, cb = Math.cos(o.b); cam.position.set(o.c.x + Math.sin(o.a) * cb * o.d, o.c.y + Math.sin(o.b) * o.d, o.c.z + Math.cos(o.a) * cb * o.d); if (!lupa) { const h = suelo(cam.position.x, cam.position.z); if (cam.position.y < h + .05) cam.position.y = h + .05; } cam.lookAt(o.c); if (despejar && (lupa || o.d > .7 && !meta)) despejar = 0; const n = despejar ? Math.max(.02, o.d - despejar) : .02; if (n !== cam.near) { cam.near = n; cam.updateProjectionMatrix(); } };

  // ================================================================ qué se tocó
  const rayo = new THREE.Raycaster(), punt = new THREE.Vector2(), apuntar = (x, y) => { punt.set(x / innerWidth * 2 - 1, 1 - y / innerHeight * 2); cam.updateMatrixWorld(); rayo.setFromCamera(punt, cam); return rayo; };
  const enPlanta = (x, y) => {
    const prueba = (px, py) => { for (const h of apuntar(px, py).intersectObjects(planta.mallas(), false)) { if (!h.object.visible) continue; const b = h.object.userData.banco, o = b ? b.dueno[h.instanceId] : h.object.userData.org; if (o && planta.visible(o)) return { o, p: h.point, d: h.distance }; } return null; };
    let r = prueba(x, y); for (let k = 0; !r && k < 8; k++) r = prueba(x + Math.cos(k * .785) * 11, y + Math.sin(k * .785) * 11); return r; };
  const enMulch = (x, y) => apuntar(x, y).intersectObject(mmulch, false).find((h) => mitades[1].visible || h.point.z < 0);
  const enSuelo = (x, y) => apuntar(x, y).intersectObjects(mitades.filter((m) => m.visible).flatMap((m) => m.children), false).find((h) => h.object.visible);
  const tocado = (x, y) => { const p = enPlanta(x, y), m = enMulch(x, y), s = enSuelo(x, y), d = Math.min(p?.d ?? 99, m?.distance ?? 99, s?.distance ?? 99); if (d === 99) return null; return p && p.d <= d + .012 ? p : m && m.distance <= d ? { mulch: m } : { suelo: s }; };
  const plano = new THREE.Plane(), haciaPlano = (p) => plano.setFromNormalAndCoplanarPoint(cam.getWorldDirection(V()), p), enPlano = (x, y) => apuntar(x, y).ray.intersectPlane(plano, V());
  const sDe = (o, p) => { const q = o.obj.worldToLocal(p.clone()); let m = 9, s = 0; for (let i = 1; i < o.m.length; i++) { const a = o.m[i - 1], b = o.m[i], ab = b.p.clone().sub(a.p), f = Math.min(1, Math.max(0, q.clone().sub(a.p).dot(ab) / ab.lengthSq())), d = a.p.clone().addScaledVector(ab, f).distanceToSquared(q); if (d < m) { m = d; s = a.s + (b.s - a.s) * f; } } return s; };

  // ================================================================ herramientas
  const HERR = {
    mirar: ["Mirar", "Arrastra para girar, pellizca para acercar y toca una parte para conocerla", '<path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>'],
    mano: ["Mano", "Agarra y tira: hojas, frutos, cañas o el plástico", '<path d="M8 12V5.5a1.5 1.5 0 0 1 3 0V11m0-6.5a1.5 1.5 0 0 1 3 0V11m0-4.500a1.500 1.500 0 0 1 3 0V13m0-3a1.500 1.500 0 0 1 3 0v4.500c0 4-2.500 6.500-6.500 6.500-3 0-4.500-1.200-6-3.500L4 13.200c-.8-1.400 1.200-2.700 2.300-1.500L8 13.500"/>'],
    tijeras: ["Tijeras", "Apoya en una caña, desliza hasta el punto y suelta para cortar", '<circle cx="6" cy="18" r="3"/><circle cx="18" cy="18" r="3"/><path d="M8 15.800 17 3M16 15.800 7 3"/>'],
    cuchillo: ["Cuchillo", "Desliza sobre el plástico, en cualquier dirección", '<path d="M4 20 14 10l3 3L8 21l-4-1ZM14 10l5.500-5.500a1.500 1.500 0 0 1 2.200 2L17 13"/>'],
    lupa: ["Lupa", "Toca una flor, fruto, hoja o caña para desarmarla", '<circle cx="10.500" cy="10.500" r="6.500"/><path d="m15.500 15.500 5.500 5.500M8 10.500h5M10.500 8v5"/>'] };
  let herr = "mirar"; const ayuda = (t) => { $("ayuda").textContent = t; const libre = $("ficha").hidden && !lupa, info = libre && herr === "mirar"; $("info").hidden = !info; $("ayuda").hidden = !t || !libre || info; };
  const usar = (k) => { herr = k; [...$("barra").children].forEach((b) => b.setAttribute("aria-pressed", b.dataset.k === k)); elegir(null); ayuda(HERR[k][1]); };
  $("barra").innerHTML = Object.entries(HERR).map(([k, [n, , d]]) => `<button data-k="${k}" id="h-${k}" aria-pressed="false">${svg(d)}<span>${n}</span></button>`).join("");
  $("barra").onclick = (e) => { const b = e.target.closest("button"); if (b) usar(b.dataset.k); };

  // ficha de la parte elegida, con el camino hasta la planta entera
  let elegido = null;
  function elegir(o, punto) {
    if (elegido) planta.tenir(elegido, false); elegido = o && o.tipo && o.obj ? o : null; $("ficha").hidden = !o; ayuda(o ? "" : HERR[herr][1]); if (!o) return;
    const t = o.tipo || o, [n, d] = PARTES[t]; $("fn").textContent = n + (o.madurez !== undefined ? ` ${madurez(o.madurez)}` : ""); $("ft").textContent = d + notaDe(o); $("ruta").textContent = ""; $("fa").textContent = "";
    if (!elegido) return; planta.tenir(o, true);
    const camino = []; for (let k = o.padre; k; k = k.padre) camino.unshift(k);
    camino.forEach((k) => { const b = document.createElement("button"); b.textContent = k.tipo === "corona" ? "Planta" : PARTES[k.tipo][0]; b.onclick = () => elegir(k); $("ruta").append(b); });
    const pon = (txt, f, c) => { const b = document.createElement("button"); b.textContent = txt; if (c) b.className = c; b.onclick = f; $("fa").append(b); };
    if (t !== "corona" && t !== "raiz") pon("Desarmar", () => abrirLupa(o), "fuerte");
    pon(o.cuerpo ? "Botar" : t === "corona" ? "Sacar la planta" : "Arrancar", () => { elegir(null); if (o.cuerpo) { planta.quitar(o.cuerpo); sombra = 2; return; } const c = accion({ id: o.id }); if (c) { const f = o.dir.clone().setY(.5); c.v.copy(f.multiplyScalar(t === "corona" ? 0 : .8)); if (t === "corona") c.v.set(.9, 2.6, .5); } });
    if (o.m && t !== "raiz") pon("Cortar en la base", () => { elegir(null); if (cortarEn(o, o.m[0].s + .02)) verCorte(o); });
  }
  $("fx").onclick = () => elegir(null);
  const cortarEn = (o, s) => { const c = accion(o.m ? { id: o.id, s } : { id: o.id }); if (c) { c.v.set((Math.random() - .5) * .3, .1, (Math.random() - .5) * .3); navigator.vibrate?.(18); } return c; };

  // marca del corte (anillo sobre la caña) y tijeras en pantalla
  const anillo = new THREE.Mesh(new THREE.TorusGeometry(1, .16, 8, 30), new THREE.MeshBasicMaterial({ color: "#ffd35c", depthTest: false })); anillo.renderOrder = 9; anillo.visible = false; esc.add(anillo);
  const punta = (x, y, t, giro = 24) => { const p = $("punta"); p.hidden = x === null; if (x === null) return; p.style.left = x + "px"; p.style.top = y + "px";
    if (!p.firstChild) p.innerHTML = `<svg viewBox="0 0 24 24" stroke="currentColor"><g><path d="M12 12 9 1.500q-2.500 5 1.800 10.500Z" fill="#e8ecee"/><path d="M12 12q2.500 6-.5 11" stroke="#d81f52" stroke-width="2.600"/></g><g><path d="M12 12 15 1.500q2.500 5-1.800 10.500Z" fill="#cfd6d9"/><path d="M12 12q-2.500 6 .5 11" stroke="#d81f52" stroke-width="2.600"/></g><circle cx="12" cy="12" r="1.200" fill="#fff"/></svg><b></b>`;
    const g = p.querySelectorAll("g"); g[0].setAttribute("transform", `rotate(${-giro} 12 12)`); g[1].setAttribute("transform", `rotate(${giro} 12 12)`); p.querySelector("b").textContent = t || ""; p.querySelector("b").hidden = !t; };
  const marcar = (o, s) => { const k = enS(o.m, s), q = o.obj.getWorldQuaternion(new THREE.Quaternion()); anillo.position.copy(o.obj.localToWorld(k.p.clone())); anillo.quaternion.setFromUnitVectors(V(0, 0, 1), k.t.applyQuaternion(q)); anillo.scale.setScalar(k.r * 1.7 + .002); anillo.visible = true; return anillo.position.y; };

  // ================================================================ dedos y ratón
  // ¿Se tocó una vecina? Solo si no hay nada de la planta activa (ni el mulch) por delante.
  const vecinaEn = (x, y) => { if (!vecinas.visible || plan.lista.length < 2) return -1; const h = apuntar(x, y).intersectObjects(vecinas.children.filter((q) => q.visible), true)[0]; if (!h) return -1; const t = tocado(x, y), p = t && (t.p || t.mulch?.point); if (p && p.distanceTo(cam.position) < h.distance + .01) return -1; return h.object.parent.userData.sitio; };
  const dedos = new Map(); let g = null;                   // g: gesto en curso
  const soltarGesto = () => { if (g?.cuerpo) g.cuerpo.tirar = null; if (g?.dobla) planta.liberar(g.o); if (g?.mulch) mulch.soltar(); if (g?.corta) { mulch.ultimo = -1; mulch.nuevoTrazo = true; mulch.pasos = 0; g.foto.geometry.dispose(); } anillo.visible = false; punta(null); g = null; };
  lienzo.addEventListener("pointerdown", (e) => {
    lienzo.setPointerCapture(e.pointerId); dedos.set(e.pointerId, [e.clientX, e.clientY]); $("panel").hidden = true; $("abre").setAttribute("aria-expanded", false); orbita.va = orbita.vb = 0;
    if (dedos.size > 1) { soltarGesto(); g = { orbita: 1, zoom: 1 }; return; }
    const [x, y] = [e.clientX, e.clientY]; g = { x0: x, y0: y, t0: performance.now(), orbita: 1 };
    if (e.button === 2 || lupa) { if (lupa && e.button !== 2) { const h = apuntar(x, y).intersectObjects(lupa.g.userData.piezas, false)[0]; if (h) { g.pieza = h.object; haciaPlano(h.point); g.p = h.point.clone(); } } return; }
    if (herr === "mirar" || herr === "lupa") return;
    if (herr !== "cuchillo") { const k = vecinaEn(x, y); if (k >= 0) activar(k); }
    const t = tocado(x, y); if (!t) return;
    if (herr === "mano") {
      if (t.o) { let o = t.o; if (o.tipo === "corona" || o.tipo === "raiz") { let r = o; while (r.padre) r = r.padre; if (!r.cuerpo) return; o = r; } g = { x0: x, y0: y, t0: g.t0, o, p: t.p.clone(), dobla: 1 }; let r = o; while (r.padre) r = r.padre;
        if (r.cuerpo && r === o) { g.dobla = 0; agarrar(r.cuerpo, t.p); } haciaPlano(t.p); planta.muelles.delete(o); if (g.dobla) { o.obj.quaternion.copy(o.q); planta.sincronizar(o); } }
      else if (t.mulch) { recordarMulch(); const f = t.mulch.face, P = mulch.pos, v = [f.a, f.b, f.c].sort((a, b) => V(P[a * 3], P[a * 3 + 1], P[a * 3 + 2]).distanceTo(t.mulch.point) - V(P[b * 3], P[b * 3 + 1], P[b * 3 + 2]).distanceTo(t.mulch.point))[0]; mulch.tomar(v); haciaPlano(t.mulch.point); g = { x0: x, y0: y, mulch: 1 }; }
    } else if (herr === "tijeras") { if (t.o && !["corona", "raiz"].includes(t.o.tipo)) { g = { x0: x, y0: y, tijera: 1 }; apuntarTijera(x, y); } }
    else if (herr === "cuchillo" && t.mulch) { recordarMulch(); const m = new THREE.Mesh(gm.clone(), mplast); m.updateMatrixWorld(); g = { corta: 1, foto: m, uv: [t.mulch.uv.x, t.mulch.uv.y], x, y, hizo: 0 }; mulch.ultimo = -1; punta(x, y, "", 6); }
  });
  function apuntarTijera(x, y) { const t = enPlanta(x, y); g.blanco = null; anillo.visible = false; if (!t || t.o.tipo === "corona" || t.o.tipo === "raiz") { punta(x, y - 6, "", 24); return; }
    if (t.o.m) { const s = sDe(t.o, t.p), h = marcar(t.o, s); g.blanco = { o: t.o, s }; punta(x, y - 6, `${PARTES[t.o.tipo][0]}${t.o.cuerpo || h < ALTO ? "" : `, a ${Math.round((h - ALTO) * 100)} cm`}`, 24); } else { g.blanco = { o: t.o }; punta(x, y - 6, PARTES[t.o.tipo][0], 24); } }
  const agarrar = (c, p) => { g.cuerpo = c; c.despertar(); c.tirar = { local: c.obj.worldToLocal(p.clone()), meta: p.clone() }; };
  lienzo.addEventListener("pointermove", (e) => {
    if (!dedos.has(e.pointerId)) return; const a = dedos.get(e.pointerId), x = e.clientX, y = e.clientY, dx = x - a[0], dy = y - a[1];
    if (dedos.size === 2) { const o = [...dedos].find(([i]) => i !== e.pointerId)[1], d0 = Math.hypot(a[0] - o[0], a[1] - o[1]), d1 = Math.hypot(x - o[0], y - o[1]); acercar(d0 / Math.max(20, d1)); desplazar(dx / 2, dy / 2); dedos.set(e.pointerId, [x, y]); return; }
    dedos.set(e.pointerId, [x, y]); if (!g) return;
    if (g.pieza) { if (g.arr || Math.hypot(x - g.x0, y - g.y0) > 6) { g.arr = 1; const p = enPlano(x, y); if (p) { const q = lupa.g.getWorldQuaternion(new THREE.Quaternion()).invert(); g.pieza.userData.mio.add(p.clone().sub(g.p).applyQuaternion(q)); g.p.copy(p); separar(lupa.g, +$("le").value); } } }
    else if (g.orbita) { if (e.buttons === 2 && !lupa) desplazar(dx, dy); else { orbita.a -= dx * .0062; orbita.b = Math.min(1.45, Math.max(lupa ? -1.45 : -.25, orbita.b + dy * .0052)); orbita.va = -dx * .0062; orbita.vb = dy * .0052; } }
    else if (g.tijera) apuntarTijera(x, y);
    else if (g.corta) { const pasos = Math.max(1, Math.ceil(Math.hypot(x - g.x, y - g.y) / 14)); for (let i = 1; i <= pasos; i++) { const h = apuntar(g.x + (x - g.x) * i / pasos, g.y + (y - g.y) * i / pasos).intersectObject(g.foto, false)[0]; if (!h) { mulch.ultimo = -1; g.uv = null; continue; } const uv = [h.uv.x, h.uv.y]; if (g.uv && Math.hypot(uv[0] - g.uv[0], uv[1] - g.uv[1]) > .004) { if (!g.hizo && mulch.ultimo < 0) { const b = mulch.bordeCerca(g.uv); if (b) { mulch.cortar(b, g.uv); } } if (mulch.cortar(g.uv, uv)) g.hizo = 1; g.uv = uv; } else if (!g.uv) g.uv = uv; } g.x = x; g.y = y; punta(x, y, "", 5 + 9 * Math.abs(Math.sin(performance.now() / 90))); }
    else { const p = enPlano(x, y); if (!p) return; if (g.mulch) { mulch.agarre.meta = [p.x, Math.max(p.y, -.2), p.z]; }
      else if (g.cuerpo) g.cuerpo.tirar.meta.copy(p); else if (g.dobla) { const o = g.o, l = p.distanceTo(g.p); planta.doblar(o, g.p, p, { floricana: o.atada ? .05 : .32, primocana: .42, lateral: .6 }[o.tipo] ?? 1.1); g.lejos = l; sombra = 2; const lim = (TIRON[o.tipo] || .06) * (o.tipo === "fruto" ? (o.madurez > .72 ? .45 : 1.5) : 1); if (l > lim) { g.dobla = 0; const c = accion({ id: o.id }); if (c) { agarrar(c, o.obj.getWorldPosition(V()).lerp(p, .2)); c.tirar.meta.copy(p); navigator.vibrate?.(12); } } } }
  });
  const fin = (e) => {
    if (!dedos.delete(e.pointerId)) return; if (!g) return; const x = e.clientX, y = e.clientY, toque = g.t0 && Math.hypot(x - g.x0, y - g.y0) < 9 && performance.now() - g.t0 < 450 && e.type === "pointerup";
    if (dedos.size) { g = { orbita: 1 }; return; }
    if (lupa) { if (toque) { const p = g.pieza; elegirPieza(p); } }
    else if (g.tijera) { const b = g.blanco; if (b && e.type === "pointerup") { punta(x, y - 6, "", 0); const c = cortarEn(b.o, b.s); soltarGesto(); punta(x, y - 6, "", 0); setTimeout(() => punta(null), 260); if (c && b.o.m) { $("ficha").hidden = true; verCorte(b.o); } return; } }
    else if (g.corta) { if (!g.hizo) { historia.pop(); botones(); } else if (g.uv) { const u = mulch.ultimo; const b = u >= 0 && mulch.bordeCercaLibre(g.uv); if (b) mulch.cortar(g.uv, b); } }
    else if (toque && g.orbita) { const k = vecinaEn(x, y); if (k >= 0) activar(k); const t = tocado(x, y); if (herr === "lupa") { if (t?.o && !["corona", "raiz"].includes(t.o.tipo)) abrirLupa(t.o); else ayuda("Toca justo sobre una flor, un fruto, una hoja o una caña"); } else elegir(t ? t.o || (t.mulch ? "mulch" : "suelo") : null); }
    soltarGesto();
  };
  lienzo.addEventListener("pointerup", fin); lienzo.addEventListener("pointercancel", fin); lienzo.addEventListener("contextmenu", (e) => e.preventDefault());
  const acercar = (k) => { orbita.d = Math.min(lupa ? 14 : 11 + (LARGO - 2.9) * 1.6, Math.max(lupa ? 1.6 : .28, orbita.d * k)); }, desplazar = (dx, dy) => { if (lupa) return; const k = orb.d * .00062 * 1000 / innerHeight, r = V(1, 0, 0).applyQuaternion(cam.quaternion), u = V(0, 1, 0).applyQuaternion(cam.quaternion); orb.c.addScaledVector(r, -dx * k).addScaledVector(u, dy * k); orb.c.clamp(V(-.9, -.1, .65 - LARGO / 2), V(.9, 2, LARGO / 2 - .65)); };
  lienzo.addEventListener("wheel", (e) => { e.preventDefault(); acercar(Math.exp(e.deltaY * .0011)); }, { passive: false });
  lienzo.addEventListener("keydown", (e) => { const k = { ArrowLeft: [-.12, 0], ArrowRight: [.12, 0], ArrowUp: [0, .08], ArrowDown: [0, -.08] }[e.key]; if (k) { orbita.a += k[0]; orbita.b = Math.min(1.45, Math.max(-.25, orbita.b + k[1])); e.preventDefault(); } if (e.key === "+" || e.key === "-") acercar(e.key === "+" ? .9 : 1.1); });
  addEventListener("keydown", (e) => { if (e.key === "Escape") lupa ? cerrarLupa() : elegir(null); if ((e.ctrlKey || e.metaKey) && e.key === "z") { e.preventDefault(); $("deshacer").click(); } });

  // después de podar: ofrecer mirar por dentro
  function verCorte(o) { $("ficha").hidden = false; ayuda(""); $("ruta").textContent = ""; $("fn").textContent = "Corte hecho"; const cuelga = planta.cuerpos.some((c) => c.colgado); $("ft").textContent = cuelga ? "La caña quedó colgando, todavía amarrada al alambre. Sácala con la mano o suelta las amarras." : o.tipo === "floricana" ? "En la cara del corte se ve la madera (xilema) alrededor de la médula clara." : "En la cara del corte se ven los haces vasculares alrededor de una médula grande."; $("fa").textContent = "";
    const b = document.createElement("button"); b.className = "fuerte"; b.textContent = "Ver por dentro"; b.onclick = () => abrirLupa(o); const z = document.createElement("button"); z.textContent = "Acercarse al corte"; z.onclick = () => { elegir(null); const f = o.m[o.m.length - 1]; meta = { c: o.obj.localToWorld(f.p.clone()), d: .13, b: 1.05 }; despejar = .022; }; $("fa").append(b, z); }

  // ================================================================ lupa
  let meta = null, despejar = 0;           // despejar: al mirar un corte, lo que está más cerca de la cámara no tapa
  function abrirLupa(o) { elegir(null); const t = ["lateral", "ramillete"].includes(o.tipo) ? "primocana" : o.tipo; const g = armar(t, o, mat); lupa = { g, esc: new THREE.Scene(), o }; const n = lupa.esc; n.background = new THREE.Color("#10241a"); n.environment = esc.environment; n.environmentIntensity = .75; const l = new THREE.DirectionalLight("#fff1d6", 2.6); l.position.set(3, 5, 4); n.add(l, g); orbita = orbL; Object.assign(orbL, { a: .5, b: .3, d: g.userData.r * (innerWidth < innerHeight ? 6.6 : 4.6) }); orbL.c.set(0, -.12 * orbL.d * .5, 0);
    for (const i of ["estadios", "info", "arriba", "barra", "ayuda", "ficha", "panel"]) $(i).hidden = true; $("lupa").hidden = false; $("le").value = 0; $("ln").textContent = t === "floricana" || t === "primocana" ? `${PARTES[o.tipo][0]} por dentro` : PARTES[t][0]; $("lt").textContent = t === "floricana" || t === "primocana" ? "Azul: agua que sube por el xilema. Naranjo: azúcares que bajan por el floema." : "Desliza para separar. Toca una pieza para saber qué es, o arrástrala.";
    const ini = performance.now(); if (!QUIETO) lupa.anima = (t2) => { const f = Math.min(1, (t2 - ini - 350) / 1100); if (f <= 0) return; $("le").value = .55 * (1 - (1 - f) ** 3); separar(g, +$("le").value); if (f >= 1) lupa.anima = null; }; else { $("le").value = .55; separar(g, .55); } }
  function cerrarLupa() { lupa.g.traverse((m) => m.geometry?.dispose()); lupa = null; orbita = orb; $("lupa").hidden = true; for (const i of ["estadios", "arriba", "barra"]) $(i).hidden = false; ayuda(HERR[herr][1]); sombra = 2; }
  let pieza = null; const luz = (p, si) => { if (!p) return; if (si) { p.userData.m0 = p.material; p.material = p.material.clone(); p.material.onBeforeCompile = p.userData.m0.onBeforeCompile; p.material.emissive?.set("#8a6a00"); } else if (p.userData.m0) { p.material = p.userData.m0; } };
  function elegirPieza(p) { luz(pieza, false); pieza = p || null; if (p) { luz(p, true); $("ln").textContent = p.userData.n; $("lt").textContent = p.userData.t; } }
  $("lx").onclick = cerrarLupa; $("le").oninput = () => { lupa.anima = null; if (+$("le").value === 0) lupa.g.userData.piezas.forEach((k) => k.userData.mio.set(0, 0, 0)); separar(lupa.g, +$("le").value); };

  // ================================================================ panel
  $("abre").onclick = () => { const a = $("panel").hidden; $("panel").hidden = !a; $("abre").setAttribute("aria-expanded", a); if (a) elegir(null); };
  $("cerca").onclick = () => { cerca = !cerca; elegir(null); encuadrar(); };
  $("vercos").onclick = () => nueva(semilla, cosecha(1), false); $("otratemp").onclick = () => { ano++; temporada(ano); nueva(semilla, cosecha(1), false); }; $("sigue").onclick = () => nueva(semilla, cosecha(etapa.turno + 1), false); $("ncos").oninput = () => { $("tcos").textContent = `${$("ncos").value} de ${COSECHAS}, ${fechaDe(+$("ncos").value)}`; }; $("ncos").onchange = () => nueva(semilla, cosecha(+$("ncos").value), false);
  $("macros").innerHTML = MACROS.map(([m, n]) => `<button data-m="${m}" aria-label="${n}"><b>${m.toUpperCase()}</b><span hidden>${n}</span></button>`).join("");
  $("fases").onclick = () => { abierto = !abierto; tira(); };
  $("macros").onclick = (e) => { const m = e.target.closest("button")?.dataset.m; if (!m) return; if (m === etapa.macro) { micros = !micros; tira(); } else { micros = true; nueva(semilla, ESTADIOS.find((k) => k.macro === m), false); } };      // otro macroestadio parte en su primer código
  $("codigos").onclick = (e) => { const b = e.target.closest("button"); if (b) nueva(semilla, b.dataset.c === "cos" ? cosecha(etapa.turno || 1) : b.dataset.c, false); };
  $("regenerar").onclick = () => nueva((semilla * 31 + 17) % 9973 + 1, etapa); $("alambres").onclick = () => { const si = !guia.visible; if (!si && amarre) amarrar(false); guia.visible = si; sombra = 2; botones(); }; $("amarrar").onclick = () => { amarrar(!amarre); $("panel").hidden = true; $("abre").setAttribute("aria-expanded", false); };
  $("cero").onclick = () => { mulch.nuevo(); guia.visible = amarre = false; historia.length = 0; $("despiece").value = 0; planta.separar(0); nueva((semilla * 31 + 17) % 9973 + 1, "Nueva"); };
  $("mulchnuevo").onclick = () => { recordarMulch(); mulch.nuevo(); sombra = 2; }; $("limpiar").onclick = () => { planta.limpiar(); sombra = 2; };
  $("despiece").oninput = () => { verVecinas(); planta.separar(+$("despiece").value); planta.sincronizar(planta.raiz); sombra = 2; };
  const CAPAS = [["Floricañas", ["floricana"]], ["Primocañas", ["primocana"]], ["Hojas", ["hoja"]], ["Flores", ["flor"]], ["Frutos", ["fruto"]], ["Mulch", "mulch"], ["Raíces a la vista", "raices"]];
  $("capas").innerHTML = CAPAS.map(([n, k], i) => `<label><input type="checkbox" id="capa-${i}" data-i="${i}"${k === "raices" ? "" : " checked"}>${n}</label>`).join("");
  $("capas").onchange = (e) => { const k = CAPAS[e.target.dataset.i][1], si = e.target.checked; if (k === "mulch") mmulch.visible = si; else if (k === "raices") { if (si) activar(plan.centro); raicesVista(si); if (si) meta = { c: V(0, .5, 0), d: Math.max(2.6, orb.d * .75), a: .25, b: .12 }; } else { planta.ocultar(k, !si); refrescar(); } sombra = 2; };
  const raicesVista = (si) => { mitades[1].visible = !si; mitades[0].children[2].visible = si; mplast.clippingPlanes = si ? [corteDelante] : null; mplast.needsUpdate = true; verVecinas(); };
  const DIST = [[0, "Una planta"], [.7, "70 cm"], [.5, "50 cm"], [.35, "35 cm"]];
  $("distancias").innerHTML = DIST.map(([d, n]) => `<button data-d="${d}">${n}</button>`).join(""); $("distancias").onclick = (e) => { const b = e.target.closest("button"); if (b) { const d = +b.dataset.d; cambiarHilera({ d, n: d ? Math.round(2.8 / d) + 1 : 1 }); } };
  $("ncm").oninput = () => { $("tcm").textContent = $("ncm").value; }; $("ncm").onchange = () => { hilera.cm = +$("ncm").value; nueva(semilla, etapa, false); };
  $("orden").onclick = (e) => { const b = e.target.closest("button"); if (b) cambiarHilera({ desorden: b.dataset.o === "1" }); }; $("nplantas").onchange = () => cambiarHilera({ n: +$("nplantas").value }); $("nplantas").oninput = () => { $("ncuantas").textContent = $("nplantas").value; };
  const plastico = (k) => { mplast.color.set(PLAST[k][1]); mplast.roughness = PLAST[k][2]; const t = k === "malla"; mplast.map = t ? trama.color : null; mplast.bumpMap = t ? trama.relieve : pliegues; mplast.envMapIntensity = t ? .9 : 1.5; mplast.needsUpdate = true; [...$("plasticos").children].forEach((b) => b.setAttribute("aria-pressed", b.dataset.k === k)); };
  $("plasticos").innerHTML = Object.entries(PLAST).map(([k, [n]]) => `<button data-k="${k}" id="p-${k}">${n}</button>`).join(""); $("plasticos").onclick = (e) => { const b = e.target.closest("button"); if (b) plastico(b.dataset.k); }; plastico("malla");

  // ================================================================ bucle
  guia.visible = !!previo?.guia || amarre; armarHilera(); if (hilera.n > 1) mulch.nuevo(); ops = previo?.ops || []; rehacer(); refrescar(); botones(); usar("mirar"); verMulch();
  self.claude?.hot?.snapshot?.(() => ({ semilla, etapa: etapa.cod, turno: etapa.turno || 0, ano, ops, amarre, guia: guia.visible, hilera }));
  let ant = performance.now(), acum = 0, lentos = 0, cuadros = 0;
  const cuadro = (t) => {
    requestAnimationFrame(cuadro); const real = Math.min(.1, (t - ant) / 1000), dt = Math.min(.033, real); ant = t; reloj.value = QUIETO ? 0 : t / 1000;
    if (!dedos.size) { orbita.a += orbita.va; orbita.b = Math.min(1.45, Math.max(-1.45, orbita.b + orbita.vb)); orbita.va *= .92; orbita.vb *= .9; }
    if (meta) { const f = 1 - Math.exp(-dt * 6); orb.c.lerp(meta.c, f); orb.d += (meta.d - orb.d) * f; if (meta.b !== undefined) orb.b += (meta.b - orb.b) * f; if (meta.a !== undefined) orb.a += (meta.a - orb.a) * f; if (orb.c.distanceTo(meta.c) < .004 && Math.abs(orb.d - meta.d) < .01 || dedos.size) meta = null; }
    if (lupa) { lupa.anima?.(t); lupa.g.traverse((m) => m.userData.savia?.(t / 1000)); camara(); gl.render(lupa.esc, cam); return; }
    if (crece) { crece = Math.min(1, crece + dt / 1.1); const k = 1 - (1 - crece) ** 3; planta.base.scale.set(.25 + .75 * k, .05 + .95 * k, .25 + .75 * k); planta.sincronizar(planta.raiz); sombra = 2; if (crece === 1) crece = 0; }
    acum += dt; let m = false, n = 0; while (acum >= 1 / 60 && n++ < 2) { acum -= 1 / 60; m = mulch.paso(1 / 60, t / 1000) || m; } if (n > 2) acum = 0;
    if (m || vm !== mulch.version) { verMulch(); sombra = Math.max(sombra, 1); } const viaja = !!planta.viaje; if (planta.mover(dt)) sombra = Math.max(sombra, 1); if (viaja && !planta.viaje && amarre) { atar(planta, pita); pita.visible = true; sombra = 2; }
    if (sombra > 0 && (cuadros % 2 === 0 || sombra > 1)) { gl.shadowMap.needsUpdate = true; sombra--; } if (cola.length && !planta.viaje && !cerca) avanzarCola(); camara(); planta.detalle(orb.d); gl.render(esc, cam);
    if (++cuadros > 30 && real > .036) { if (++lentos === 40 && gl.getPixelRatio() > 1) { gl.setPixelRatio(Math.max(1, gl.getPixelRatio() * .72)); encuadre(); lentos = 0; } } else if (lentos) lentos -= .5;   // teléfono lento: menos resolución
  };
  requestAnimationFrame(cuadro); requestAnimationFrame(() => { $("carga").style.opacity = 0; setTimeout(() => $("carga").remove(), 450); });
  window.lab = { cambiarHilera, activar, listo: () => !cola.length, sitio: () => act, vecinas, amarrar, accion, toca: tocado, camP: (a) => { const v = V(...a).project(cam); return [(v.x + 1) / 2 * innerWidth, (1 - v.y) / 2 * innerHeight]; }, planta, mulch, orb, usar, abrirLupa, elegir, nueva, info: () => gl.info.render, quieta: () => !meta, gesto: () => g && { dobla: g.dobla, tipo: g.o?.tipo, id: g.o?.id, lejos: g.lejos, orbita: g.orbita, cuerpo: !!g.cuerpo }, get herr() { return herr; }, get lupa() { return lupa; } };
}
const fallo = (e) => { const c = $("carga"); if (c) { c.style.opacity = 1; c.textContent = "Este equipo no pudo abrir el 3D. " + (e?.message || ""); } console.error(e); };
setTimeout(() => { try { const h = self.claude?.hot; h?.ready ? h.ready((d) => { try { arrancar(d); } catch (e) { fallo(e); } }) : arrancar(h?.data); } catch (e) { fallo(e); } }, 30);
