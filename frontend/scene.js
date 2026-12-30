// Proof of Air — spectral evidence scene.
// Modelled fields are visibly claims, reference monitors are truth anchors,
// synthetic demo rows are separated from evidence, and real sensor audits can
// be inspected as a city-independent trust atlas.
// ?capture — deterministic frame-stepped capture for video generation:
// no RAF loop, HUD hidden, window.__step(i) renders frame i at 30fps.
const CAPTURE = new URLSearchParams(location.search).has('capture');
import * as THREE from 'three';
import { OrbitControls } from '/static/vendor/OrbitControls.js';
import { EffectComposer } from '/static/vendor/postprocessing/EffectComposer.js';
import { RenderPass } from '/static/vendor/postprocessing/RenderPass.js';
import { UnrealBloomPass } from '/static/vendor/postprocessing/UnrealBloomPass.js';
import { OutputPass } from '/static/vendor/postprocessing/OutputPass.js';

// ---------- projection: local tangent-plane, metres ----------
const LAT0 = 51.515, LON0 = -0.165;
const M_LAT = 111320, M_LON = 111320 * Math.cos(LAT0 * Math.PI / 180);
const X = lon => (lon - LON0) * M_LON;
const Z = lat => -(lat - LAT0) * M_LAT;

// ---------- palette ----------
const COL = {
  bg: 0x02030a,
  buildings: 0x5f6cff,
  towers: 0x8fa8ff,
  roads: 0x1f6f7a,
  beacon: 0x67e8f9,
  wispOver: 0xf0abfc,
  wispUnder: 0x67e8f9,
  synthetic: 0xfbbf24,
  unknown: 0x8d96ad,
  unrated: 0x667085,
  reference: 0x67e8f9,
  action: 0xf59e0b,
};
const COL_DAY = { bg: 0xEAF2F0, buildings: 0x8AA0B5, towers: 0x4A6B8A, roads: 0x9DB8AD, beacon: 0x0E7C9E, wispOver: 0x9d4edd, wispUnder: 0x0E7C9E, synthetic: 0x9a6b25, unknown: 0x6f7b73, unrated: 0x8a978e, reference: 0x0E7C9E, action: 0x9a6b25 };
const STATUS_COLORS = {
  fit: 0x4ade80,
  drifting: 0xfbbf24,
  unfit: 0xfb7185,
  insufficient_evidence: 0xa78bfa,
  unknown: 0x8d96ad,
};
const STATUS_COLORS_DAY = {
  fit: 0x1b7a3d,
  drifting: 0x9a6b25,
  unfit: 0xbe3451,
  insufficient_evidence: 0x6550a8,
  unknown: 0x6f7b73,
};
function statusColorFor(status) {
  return (DAY ? STATUS_COLORS_DAY : STATUS_COLORS)[status] || (DAY ? STATUS_COLORS_DAY : STATUS_COLORS).unknown;
}
let DAY = false;
try { DAY = document.body.dataset.theme === 'day'; } catch (e) {}
function pal(name) { return DAY ? (COL_DAY[name] ?? COL[name]) : COL[name]; }
function spectralDay(t) { tmpC.setHSL(0.13 - 0.11 * t, 0.72, 0.52 - 0.12 * t); return tmpC; }

const WIND_VIS_SPEED = 9;
const SMALL_SCREEN = matchMedia('(max-width: 720px)').matches;
const SAVE_DATA = navigator.connection?.saveData === true;
const HAZE_N = SMALL_SCREEN || SAVE_DATA ? 8000 : 15000;

// ---------- data ----------
async function j(url, opts) { const r = await fetch(url, opts); if (!r.ok) throw new Error(url); return r.json(); }

const [city, tl, sceneState] = await Promise.all([
  j('/static/london-city.json'), j('/fields-timeline?hours=24'), j('/scene-state'),
]);

let hour = tl.hours.length - 1;
const wb = { west: tl.bbox.west, east: tl.bbox.east, south: tl.bbox.south, north: tl.bbox.north };
const wind = { h: { nx: tl.nx, ny: tl.ny }, u: tl.wind_u[hour], v: tl.wind_v[hour] };
const aq = { pm: tl.pm25[hour], nx: tl.nx, ny: tl.ny, b: tl.bbox };

function setHour(h) {
  hour = Math.max(0, Math.min(tl.hours.length - 1, h));
  wind.u = tl.wind_u[hour];
  wind.v = tl.wind_v[hour];
  aq.pm = tl.pm25[hour];
  document.getElementById('timeLabel').textContent = tl.hours[hour].replace('T', ' ') + ' UTC';
}

function esc(value) {
  return String(value ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}
function fmt(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
  return Number(value).toFixed(digits);
}
function shortHash(hash) { return hash ? `${hash.slice(0, 10)}…${hash.slice(-6)}` : '—'; }

// ---------- bilinear field samplers ----------
function bilinear(arr, nx, ny, bbox, lat, lon) {
  const fx = Math.min(Math.max((lon - bbox.west) / (bbox.east - bbox.west), 0), 1) * (nx - 1);
  const fy = Math.min(Math.max((bbox.north - lat) / (bbox.north - bbox.south), 0), 1) * (ny - 1);
  const x0 = Math.floor(fx), y0 = Math.floor(fy);
  const x1 = Math.min(x0 + 1, nx - 1), y1 = Math.min(y0 + 1, ny - 1);
  const tx = fx - x0, ty = fy - y0;
  const a = arr[y0 * nx + x0], b = arr[y0 * nx + x1];
  const c = arr[y1 * nx + x0], d = arr[y1 * nx + x1];
  return (a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty;
}
const windAt = (x, z) => {
  const lon = x / M_LON + LON0, lat = -z / M_LAT + LAT0;
  return [bilinear(wind.u, wind.h.nx, wind.h.ny, wb, lat, lon),
          bilinear(wind.v, wind.h.nx, wind.h.ny, wb, lat, lon)];
};
const pm25At = (x, z) => {
  const lon = x / M_LON + LON0, lat = -z / M_LAT + LAT0;
  return bilinear(aq.pm, aq.nx, aq.ny, aq.b, lat, lon);
};

// ---------- renderer / scene ----------
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: CAPTURE, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, SMALL_SCREEN ? 1.5 : 2));
renderer.setSize(innerWidth, innerHeight);
renderer.setClearColor(COL.bg);
document.getElementById('scene').appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.fog = new THREE.Fog(COL.bg, 3500, 17000);
const camera = new THREE.PerspectiveCamera(55, innerWidth / innerHeight, 1, 1200000);
camera.position.set(-4500, 6500, 5200);

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(innerWidth, innerHeight), 0.55, 0.55, 0.32);
composer.addPass(bloom);
composer.addPass(new OutputPass());

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 0, 0);
controls.enableDamping = true;
controls.dampingFactor = 0.06;
controls.maxPolarAngle = Math.PI * 0.495;

const londonGroup = new THREE.Group();
const atlasGroup = new THREE.Group();
atlasGroup.visible = false;
scene.add(londonGroup, atlasGroup);
const interactiveTargets = [];
const pulseMaterials = [];

// ---------- London city geometry ----------
function ringSegs(ring, y, out, step = 1) {
  for (let i = 0; i < ring.length - step; i += step) {
    const a = ring[i], b = ring[i + step];
    out.push(X(a[0]), y, Z(a[1]), X(b[0]), y, Z(b[1]));
  }
}

const cityMaterials = [];
function buildCity(city) {
  const lo = [], hi = [];
  for (const b of city.buildings) {
    const r = b.ring, h = b.h, tgt = h >= 35 ? hi : lo;
    ringSegs(r, 0.5, tgt);
    ringSegs(r, h, tgt);
    if (h >= 12) {
      const step = Math.max(1, Math.floor(r.length / 5));
      for (let i = 0; i < r.length - 1; i += step) {
        const p = r[i];
        tgt.push(X(p[0]), 0.5, Z(p[1]), X(p[0]), h, Z(p[1]));
      }
    }
  }
  const mk = (verts, colorName, opacity, dayOpacity) => {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(verts, 3));
    const material = new THREE.LineBasicMaterial({
      color: pal(colorName), transparent: true, opacity: DAY ? dayOpacity : opacity,
      blending: DAY ? THREE.NormalBlending : THREE.AdditiveBlending, depthWrite: false,
    });
    const m = new THREE.LineSegments(g, material);
    cityMaterials.push({ mat: material, colorName, nightOpacity: opacity, dayOpacity });
    londonGroup.add(m); return m;
  };
  mk(lo, 'buildings', 0.10, 0.34);
  mk(hi, 'towers', 0.22, 0.52);

  const rv = [];
  for (const rd of city.roads) {
    const pts = rd.line;
    for (let i = 0; i < pts.length - 1; i++) {
      rv.push(X(pts[i][0]), 0.4, Z(pts[i][1]), X(pts[i + 1][0]), 0.4, Z(pts[i + 1][1]));
    }
  }
  mk(rv, 'roads', 0.16, 0.38);
}
buildCity(city);

// ---------- soft sprite texture ----------
function softDot(size = 64, inner = 'rgba(255,255,255,1)') {
  const c = document.createElement('canvas');
  c.width = c.height = size;
  const ctx = c.getContext('2d');
  const g = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  g.addColorStop(0, inner);
  g.addColorStop(0.35, 'rgba(255,255,255,.55)');
  g.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, size, size);
  return new THREE.CanvasTexture(c);
}
const dotTex = softDot();

// ---------- modelled PM2.5 haze advected by wind ----------
const hazePos = new Float32Array(HAZE_N * 3);
const hazeCol = new Float32Array(HAZE_N * 3);
const hazeAge = new Float32Array(HAZE_N);
const hazeTTL = new Float32Array(HAZE_N);
const tmpC = new THREE.Color();

function spectral(t) {
  if (DAY) return spectralDay(t);
  tmpC.setHSL(0.78 - 0.12 * t, 0.85, 0.28 + 0.35 * t);
  return tmpC;
}
const cb = city.bbox;
function respawn(i) {
  hazePos[i * 3] = X(cb.west) + Math.random() * (X(cb.east) - X(cb.west));
  hazePos[i * 3 + 1] = 10 + Math.pow(Math.random(), 2.4) * 140;
  hazePos[i * 3 + 2] = Z(cb.south) + Math.random() * (Z(cb.north) - Z(cb.south));
  hazeAge[i] = 0;
  hazeTTL[i] = 8 + Math.random() * 14;
}
for (let i = 0; i < HAZE_N; i++) { respawn(i); hazeAge[i] = Math.random() * hazeTTL[i]; }

const hazeGeo = new THREE.BufferGeometry();
hazeGeo.setAttribute('position', new THREE.BufferAttribute(hazePos, 3));
hazeGeo.setAttribute('color', new THREE.BufferAttribute(hazeCol, 3));
const haze = new THREE.Points(hazeGeo, new THREE.PointsMaterial({
  size: 105, map: dotTex, vertexColors: true, transparent: true, opacity: 0.6,
  blending: THREE.AdditiveBlending, depthWrite: false, sizeAttenuation: true,
}));
londonGroup.add(haze);

const xMin = X(cb.west), xMax = X(cb.east);
const zMin = Z(cb.north), zMax = Z(cb.south);

function updateHaze(dt) {
  for (let i = 0; i < HAZE_N; i++) {
    const ix = i * 3;
    const x = hazePos[ix], z = hazePos[ix + 2];
    const [u, v] = windAt(x, z);
    hazePos[ix] = x + u * dt * WIND_VIS_SPEED;
    hazePos[ix + 2] = z - v * dt * WIND_VIS_SPEED;
    hazeAge[i] += dt;
    const out = hazePos[ix] < xMin - 300 || hazePos[ix] > xMax + 300 ||
                hazePos[ix + 2] < zMin - 300 || hazePos[ix + 2] > zMax + 300;
    if (out || hazeAge[i] > hazeTTL[i]) { respawn(i); continue; }
    const pm = pm25At(hazePos[ix], hazePos[ix + 2]);
    const t = Math.min(1, pm / 35);
    const fade = Math.min(1, hazeAge[i] / 2, (hazeTTL[i] - hazeAge[i]) / 2);
    const c = spectral(t);
    const k = (0.45 + 0.75 * t) * fade;
    hazeCol[ix] = c.r * k; hazeCol[ix + 1] = c.g * k; hazeCol[ix + 2] = c.b * k;
  }
  hazeGeo.attributes.position.needsUpdate = true;
  hazeGeo.attributes.color.needsUpdate = true;
}

// ---------- type sprites ----------
function textSprite(lines, color = '#cfd6ee', size = 34) {
  const c = document.createElement('canvas');
  c.width = 640; c.height = 160;
  const ctx = c.getContext('2d');
  ctx.font = `600 ${size}px "Avenir Next", system-ui, sans-serif`;
  ctx.textAlign = 'center';
  ctx.shadowColor = DAY ? 'rgba(255,255,255,.95)' : 'rgba(0,0,0,.9)';
  ctx.shadowBlur = 12;
  ctx.fillStyle = color;
  lines.forEach((l, i) => ctx.fillText(l, 320, 52 + i * 48));
  const t = new THREE.CanvasTexture(c);
  const s = new THREE.Sprite(new THREE.SpriteMaterial({
    map: t, transparent: true, depthWrite: false, opacity: 0.95 }));
  s.scale.set(700, 175, 1);
  return s;
}

// ---------- London stations: evidence vs synthetic provenance ----------
const stations = [];
const stationById = new Map();
const labelSprites = [];
const beaconMats = [];

function stationVisual(st) {
  const p = st.provenance || {};
  if (st.error == null) return { key: 'awaiting', palette: 'unknown', color: pal('unknown'), label: 'awaiting truth', evidence: false };
  if (p.state === 'synthetic_demo') return { key: 'synthetic', palette: 'synthetic', color: pal('synthetic'), label: 'synthetic demo — not evidence', evidence: false };
  if (!String(p.state || '').startsWith('reference')) return { key: 'unknown', palette: 'unknown', color: pal('unknown'), label: p.label || 'truth provenance unknown', evidence: false };
  const over = st.error >= 0;
  return {
    key: over ? 'over' : 'under',
    palette: over ? 'wispOver' : 'wispUnder',
    color: over ? pal('wispOver') : pal('wispUnder'),
    label: `${over ? 'over-prediction' : 'under-prediction'} · reference evidence`,
    evidence: true,
    over,
  };
}

function buildStations(state) {
  for (const st of state.stations) {
    const x = X(st.lon), z = Z(st.lat);
    const visual = stationVisual(st);
    const grp = new THREE.Group();
    grp.position.set(x, 0, z);

    const shaftMat = new THREE.MeshBasicMaterial({
      color: visual.color, transparent: true, opacity: visual.evidence ? 0.3 : 0.2,
      blending: DAY ? THREE.NormalBlending : THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide,
    });
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(8, 22, 900, 14, 1, true), shaftMat);
    shaft.position.y = 450;
    grp.add(shaft);
    beaconMats.push({ mat: shaftMat, evidence: visual.evidence });

    const ring = new THREE.Mesh(
      new THREE.RingGeometry(60, visual.key === 'synthetic' ? 72 : 90, 48),
      new THREE.MeshBasicMaterial({ color: visual.color, transparent: true, opacity: visual.evidence ? 0.5 : 0.38,
        blending: DAY ? THREE.NormalBlending : THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide }));
    ring.rotation.x = -Math.PI / 2;
    ring.position.y = 1;
    grp.add(ring);

    const errLine = st.error != null
      ? `${st.error >= 0 ? 'over +' : 'under −'}${Math.abs(st.error).toFixed(1)} µg/m³`
      : 'awaiting truth';
    const label = textSprite(
      [st.id.replace(/_/g, ' '), errLine, visual.label],
      visual.key === 'synthetic' ? '#ffd98a' : (visual.key === 'over' ? '#f0abfc' : '#9fd8e8'), 30);
    label.position.y = 980;
    label.scale.set(1100, 275, 1);
    grp.add(label);
    labelSprites.push(label);

    let wisp = null;
    if ((visual.evidence || visual.key === 'synthetic') && Math.abs(st.error) > 0.3) {
      const n = 60, wp = new Float32Array(n * 3), wc = new Float32Array(n * 3), seed = new Float32Array(n);
      for (let i = 0; i < n; i++) { seed[i] = Math.random(); wp[i * 3] = (Math.random() - 0.5) * 26; wp[i * 3 + 2] = (Math.random() - 0.5) * 26; }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(wp, 3));
      g.setAttribute('color', new THREE.BufferAttribute(wc, 3));
      const wispMat = new THREE.PointsMaterial({
        size: visual.key === 'synthetic' ? 18 : 26, map: dotTex, vertexColors: true, transparent: true, opacity: visual.key === 'synthetic' ? 0.58 : 0.9,
        blending: DAY ? THREE.NormalBlending : THREE.AdditiveBlending, depthWrite: false });
      const pts = new THREE.Points(g, wispMat);
      grp.add(pts);
      wisp = { geo: g, mat: wispMat, seed, n, strength: Math.min(1, Math.abs(st.error) / 6) * (visual.key === 'synthetic' ? 0.58 : 1), sign: st.error >= 0 ? 1 : -1, color: visual.color };
    }

    const hit = new THREE.Mesh(
      new THREE.CylinderGeometry(160, 160, 1100, 10),
      new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.002, depthWrite: false }));
    hit.position.y = 520;
    hit.userData = { type: 'station', id: st.id };
    grp.add(hit);
    interactiveTargets.push(hit);

    const item = { grp, wisp, st, visual, shaftMat, ringMat: ring.material };
    stations.push(item);
    stationById.set(st.id, item);
    londonGroup.add(grp);
  }
}
buildStations(sceneState);
const londonLabelCount = labelSprites.length;
const londonTargetCount = interactiveTargets.length;
const atlasLabelSprites = [];
let labelsOn = true;

// ---------- trust atlas projection and objects ----------
const sensorEvidence = sceneState.sensor_evidence || { audits: [], sensor_nodes: [], counts: {} };
const auditByKey = new Map();
for (const a of sensorEvidence.audits || []) auditByKey.set(`${a.uid}|${a.species}`, a);

function validCoord(lat, lon) {
  return Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) > 0.001 && Math.abs(lon) > 0.001;
}
const atlasPoints = [];
for (const n of sensorEvidence.sensor_nodes || []) {
  if (validCoord(n.lat, n.lon)) atlasPoints.push([n.lat, n.lon]);
}
for (const a of sensorEvidence.audits || []) {
  if (validCoord(a.sensor_lat, a.sensor_lon)) atlasPoints.push([a.sensor_lat, a.sensor_lon]);
  if (validCoord(a.ref_lat, a.ref_lon)) atlasPoints.push([a.ref_lat, a.ref_lon]);
}
if (!atlasPoints.length) atlasPoints.push([LAT0, LON0]);
const atlats = atlasPoints.map(p => p[0]), atlons = atlasPoints.map(p => p[1]);
function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)] || 0;
}
function quantile(values, q) {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * q))] || 0;
}
// Robust median/quantile projection: one bad or distant listing must not shrink
// the actual audited evidence cluster into a corner of the scene.
const AC_LAT = median(atlats);
const AC_LON = median(atlons);
const A_M_LON = 111320 * Math.cos(AC_LAT * Math.PI / 180);
const AX = lon => (lon - AC_LON) * A_M_LON;
const AZ = lat => -(lat - AC_LAT) * M_LAT;
const atlasRadii = atlasPoints.map(([lat, lon]) => Math.hypot(AX(lon), AZ(lat)));
const auditRadii = (sensorEvidence.audits || []).flatMap(a => [
  validCoord(a.sensor_lat, a.sensor_lon) ? Math.hypot(AX(a.sensor_lon), AZ(a.sensor_lat)) : 0,
  validCoord(a.ref_lat, a.ref_lon) ? Math.hypot(AX(a.ref_lon), AZ(a.ref_lat)) : 0,
]);
const atlasScale = Math.max(
  30000,
  quantile(atlasRadii, 0.95) * 1.05,
  Math.max(...auditRadii, 0) * 1.18);

let atlasSpecies = (sensorEvidence.audits || []).some(a => a.species === 'PM10') ? 'PM10' : 'PM25';
let speciesGroup = null;
const auditObjects = new Map();

function buildAtlasBase() {
  const nodes = (sensorEvidence.sensor_nodes || []).filter(n => validCoord(n.lat, n.lon) && !n.audited);
  if (!nodes.length) return;
  const pos = new Float32Array(nodes.length * 3);
  const col = new Float32Array(nodes.length * 3);
  const c = new THREE.Color(COL.unrated);
  const indoorC = new THREE.Color(0x475069);
  nodes.forEach((n, i) => {
    pos[i * 3] = AX(n.lon);
    pos[i * 3 + 1] = 0;
    pos[i * 3 + 2] = AZ(n.lat);
    const cc = n.indoor ? indoorC : c;
    col[i * 3] = cc.r * 0.55; col[i * 3 + 1] = cc.g * 0.55; col[i * 3 + 2] = cc.b * 0.55;
  });
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  const pts = new THREE.Points(g, new THREE.PointsMaterial({
    size: atlasScale * 0.012, map: dotTex, vertexColors: true, transparent: true,
    opacity: 0.55, depthWrite: false, sizeAttenuation: true,
  }));
  atlasGroup.add(pts);

  const ground = new THREE.Mesh(
    new THREE.CircleGeometry(atlasScale * 1.08, 96),
    new THREE.MeshBasicMaterial({ color: 0x182142, transparent: true, opacity: DAY ? 0.08 : 0.16, depthWrite: false, side: THREE.DoubleSide }));
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = -2;
  atlasGroup.add(ground);
}

function lineBetween(a, b, color, opacity = 0.5) {
  const g = new THREE.BufferGeometry().setFromPoints([a, b]);
  return new THREE.Line(g, new THREE.LineBasicMaterial({
    color, transparent: true, opacity, blending: THREE.NormalBlending, depthWrite: false }));
}

function rebuildAtlasSpecies() {
  interactiveTargets.length = londonTargetCount;
  labelSprites.length = londonLabelCount;
  atlasLabelSprites.length = 0;
  pulseMaterials.length = 0;
  if (speciesGroup) {
    atlasGroup.remove(speciesGroup);
    speciesGroup.traverse(obj => {
      if (obj.geometry) obj.geometry.dispose();
      if (obj.material && obj.material.map) obj.material.map.dispose();
      if (obj.material) obj.material.dispose();
    });
  }
  auditObjects.clear();
  speciesGroup = new THREE.Group();
  atlasGroup.add(speciesGroup);

  const audits = (sensorEvidence.audits || []).filter(a =>
    a.species === atlasSpecies && validCoord(a.sensor_lat, a.sensor_lon) && validCoord(a.ref_lat, a.ref_lon));
  const actionH = atlasScale * 0.20;
  const nodeR = atlasScale * 0.008;
  const refR = atlasScale * 0.010;
  const allPeaks = audits.flatMap(a => (a.daily_points || []).flatMap(p => [p.subject || 0, p.reference || 0]));
  const heightDenom = atlasSpecies === 'PM10' ? 190 : Math.max(1, ...allPeaks);

  audits.forEach((a, auditIndex) => {
    const sx = AX(a.sensor_lon), sz = AZ(a.sensor_lat);
    const rx = AX(a.ref_lon), rz = AZ(a.ref_lat);
    const statusColor = statusColorFor(a.status);
    const peakS = Math.max(...(a.daily_points || []).map(p => p.subject || 0), 0);
    const peakR = Math.max(...(a.daily_points || []).map(p => p.reference || 0), 0);
    const sH = Math.max(nodeR * 1.5, actionH * Math.min(1.25, (peakS || 0) / heightDenom));
    const rH = Math.max(refR * 1.5, actionH * Math.min(1.25, (peakR || 0) / heightDenom));

    speciesGroup.add(lineBetween(
      new THREE.Vector3(sx, 0, sz), new THREE.Vector3(rx, 0, rz), statusColor, 0.32));
    speciesGroup.add(lineBetween(
      new THREE.Vector3(sx, 0, sz), new THREE.Vector3(sx, sH, sz), statusColor, 0.62));
    speciesGroup.add(lineBetween(
      new THREE.Vector3(rx, 0, rz), new THREE.Vector3(rx, rH, rz), pal('reference'), 0.48));

    const sensorNode = new THREE.Mesh(
      new THREE.SphereGeometry(nodeR, 18, 12),
      new THREE.MeshBasicMaterial({ color: statusColor, transparent: true, opacity: 0.92 }));
    sensorNode.position.set(sx, sH, sz);
    speciesGroup.add(sensorNode);

    const refNode = new THREE.Mesh(
      new THREE.SphereGeometry(refR, 18, 12),
      new THREE.MeshBasicMaterial({ color: pal('reference'), transparent: true, opacity: 0.78, blending: THREE.NormalBlending }));
    refNode.position.set(rx, rH, rz);
    speciesGroup.add(refNode);

    const ring = new THREE.Mesh(
      new THREE.RingGeometry(nodeR * 1.5, nodeR * 2.15, 40),
      new THREE.MeshBasicMaterial({ color: statusColor, transparent: true, opacity: 0.46, depthWrite: false, side: THREE.DoubleSide }));
    ring.rotation.x = -Math.PI / 2;
    ring.position.set(sx, 1, sz);
    speciesGroup.add(ring);
    pulseMaterials.push({ mat: ring.material, base: 0.32, amp: 0.18 });

    const label = textSprite([
      a.uid.replace(/^sc:/, 'sensor '),
      `${a.status || 'unknown'} · ${a.evidence_tier || 'direct'} · ${fmt(a.distance_m, 0)} m`,
    ], '#cfe6ff', 32);
    const side = auditIndex % 2 ? 1 : -1;
    const row = (auditIndex % 3) - 1;
    label.position.set(
      sx + side * atlasScale * 0.010,
      Math.max(sH, rH) + atlasScale * (0.030 + (auditIndex % 3) * 0.010),
      sz + row * atlasScale * 0.006);
    label.scale.set(atlasScale * 0.13, atlasScale * 0.0325, 1);
    label.visible = labelsOn;
    label.userData.auditKey = `${a.uid}|${a.species}`;
    speciesGroup.add(label);
    labelSprites.push(label);
    atlasLabelSprites.push(label);

    const hit = new THREE.Mesh(
      new THREE.SphereGeometry(nodeR * 3.2, 12, 8),
      new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.002, depthWrite: false }));
    hit.position.set(sx, Math.max(sH, nodeR * 2), sz);
    hit.userData = { type: 'audit', uid: a.uid, species: a.species };
    speciesGroup.add(hit);
    interactiveTargets.push(hit);
    auditObjects.set(`${a.uid}|${a.species}`, { hit, sensorNode, refNode, ring, label, audit: a });
  });

  if (atlasSpecies === 'PM10' && audits.length) {
    const grid = new THREE.GridHelper(atlasScale * 2.05, 10, pal('action'), pal('action'));
    grid.position.y = actionH;
    grid.material.transparent = true;
    grid.material.opacity = DAY ? 0.075 : 0.055;
    grid.material.depthWrite = false;
    speciesGroup.add(grid);

    const actionLabel = textSprite(['190 µg/m³ PM10 action-level context', 'visual threshold only — not compliance'], '#ffd98a', 30);
    actionLabel.position.set(atlasScale * 0.45, actionH + atlasScale * 0.035, -atlasScale * 0.72);
    actionLabel.scale.set(atlasScale * 0.32, atlasScale * 0.08, 1);
    actionLabel.visible = labelsOn;
    speciesGroup.add(actionLabel);
    labelSprites.push(actionLabel);
  }
}
buildAtlasBase();
rebuildAtlasSpecies();

// ---------- UI: legend, sources, selects, audit split ----------
const legendEl = document.getElementById('legend');
const sourcesEl = document.getElementById('sources');
const inspectSelect = document.getElementById('inspectSelect');
const speciesSelect = document.getElementById('speciesSelect');
speciesSelect.value = atlasSpecies;

sourcesEl.innerHTML =
  `<span>geometry <b>${esc(city.source || 'OpenStreetMap')}</b></span>` +
  `<span>fields <b>${esc(tl.kind)} · ${esc(tl.source)}</b></span>` +
  `<span>trust atlas <b>${sensorEvidence.counts?.audited_pairs || 0} audited pairs · ${sensorEvidence.counts?.sensor_nodes || 0} outdoor listed sensors</b></span>`;

function updateLegend() {
  if (MODE === 'atlas') {
    legendEl.innerHTML =
      `<i style="background:#667085"></i> outdoor listed sensors — unrated, no fitness implied<br>` +
      `<i style="background:#4ade80"></i><i style="background:#fbbf24"></i><i style="background:#fb7185"></i> audited status — fit / drifting / unfit (indicative)<br>` +
      `<i style="background:#67e8f9"></i> reference monitors and verified direct evidence; vertical lines show peak daily concentrations<br>` +
      (atlasSpecies === 'PM10'
        ? `<i style="background:#f59e0b"></i> amber grid — 190 µg/m³ PM10 action-level context, not compliance<br>`
        : '') +
      `<span class="legend-note">Zoom in for labels, or use “inspect” for provenance and metrics.</span>`;
  } else {
    legendEl.innerHTML =
      `<i style="background:#b455f0"></i> violet haze — modelled PM2.5, a claim not a measurement<br>` +
      `<i style="background:#67e8f9"></i> beacons — reference monitors; blue/pink error direction when evidenced<br>` +
      `<i style="background:#f0abfc"></i> over-prediction rises · <i style="background:#67e8f9"></i> under-prediction falls<br>` +
      `<i style="background:#fbbf24"></i> amber — synthetic demo layer, never evidence<br>` +
      `<span class="legend-note">The audit split below is separate from the 24-hour weather-field scrubber.</span>`;
  }
}

function renderAuditSplit() {
  const split = sceneState.correction_timeline || {};
  const bar = document.getElementById('splitBar');
  const text = document.getElementById('splitText');
  bar.textContent = '';
  if (!split.available) {
    text.textContent = split.reason || 'No chronological audit split available.';
    return;
  }
  const tunePairs = split.tune?.pairs || 0;
  const holdoutPairs = split.holdout?.pairs || 0;
  const total = Math.max(1, tunePairs + holdoutPairs);
  const tune = document.createElement('span');
  tune.className = 'split-tune';
  tune.style.flexGrow = String(Math.max(1, tunePairs));
  tune.title = `tune: ${split.tune?.start || '—'} → ${split.tune?.end || '—'}`;
  bar.appendChild(tune);
  const windows = split.holdout_windows?.length ? split.holdout_windows : [{ pairs: holdoutPairs, index: 1 }];
  for (const w of windows) {
    const hw = document.createElement('span');
    hw.className = 'split-holdout split-window';
    hw.style.flexGrow = String(Math.max(1, w.pairs || 1));
    hw.title = `hidden future window ${w.index}: ${w.start || '—'} → ${w.end || '—'}`;
    bar.appendChild(hw);
  }
  const src = Object.entries(split.source_breakdown || {}).map(([k, v]) => `${v} ${k}`).join(' · ');
  text.textContent = `${tunePairs} tune pairs → ${holdoutPairs} hidden-future pairs in ${windows.length} window(s). ${src}.`;
}

function populateInspectSelect() {
  inspectSelect.textContent = '';
  const first = document.createElement('option');
  first.value = '';
  first.textContent = MODE === 'atlas' ? 'inspect audited sensor…' : 'inspect monitor…';
  inspectSelect.appendChild(first);
  if (MODE === 'atlas') {
    for (const a of (sensorEvidence.audits || []).filter(x => x.species === atlasSpecies)) {
      const o = document.createElement('option');
      o.value = `${a.uid}|${a.species}`;
      o.textContent = `${a.uid} · ${a.status || 'unknown'}`;
      inspectSelect.appendChild(o);
    }
  } else {
    for (const item of stations) {
      const o = document.createElement('option');
      o.value = item.st.id;
      o.textContent = `${item.st.id.replace(/_/g, ' ')} · ${item.visual.label}`;
      inspectSelect.appendChild(o);
    }
  }
}

// ---------- mode and deep links ----------
const initialQuery = new URLSearchParams(location.search);
let MODE = initialQuery.get('mode') === 'atlas' ? 'atlas' : 'london';
let currentSubject = null;
let linkFieldTime = initialQuery.has('field');
let linkTheme = initialQuery.has('theme');

function updateQuery() {
  const q = new URLSearchParams(location.search);
  q.set('mode', MODE);
  if (MODE === 'atlas') q.set('species', atlasSpecies); else q.delete('species');
  q.delete('subject');
  q.delete('station');
  q.delete('intro');
  if (MODE === 'london' && linkFieldTime) q.set('field', tl.hours[hour]); else q.delete('field');
  if (linkTheme) q.set('theme', DAY ? 'light' : 'dark'); else q.delete('theme');
  if (currentSubject?.type === 'audit') q.set('subject', currentSubject.uid);
  if (currentSubject?.type === 'station') q.set('station', currentSubject.id);
  const qs = q.toString();
  history.replaceState(null, '', `${location.pathname}${qs ? '?' + qs : ''}`);
}

function londonHome() {
  controls.maxDistance = 22000;
  camera.position.set(-4500, 6500, 5200);
  controls.target.set(0, 0, 0);
  scene.fog.near = DAY ? 4000 : 3500;
  scene.fog.far = DAY ? 19000 : 17000;
}
function atlasHome() {
  controls.maxDistance = atlasScale * 4;
  camera.position.set(0, atlasScale * 1.32, atlasScale * 1.08);
  controls.target.set(0, 0, 0);
  scene.fog.near = atlasScale * 1.1;
  scene.fog.far = atlasScale * 4.2;
}

function applyMode(mode, update = true) {
  MODE = mode === 'atlas' ? 'atlas' : 'london';
  londonGroup.visible = MODE === 'london';
  atlasGroup.visible = MODE === 'atlas';
  document.getElementById('btnLondon').classList.toggle('active', MODE === 'london');
  document.getElementById('btnAtlas').classList.toggle('active', MODE === 'atlas');
  document.getElementById('scrubber').style.display = MODE === 'london' ? 'flex' : 'none';
  speciesSelect.disabled = MODE !== 'atlas';
  speciesSelect.style.display = MODE === 'atlas' ? '' : 'none';
  if (!filming) {
    if (MODE === 'atlas') atlasHome(); else londonHome();
  }
  updateLegend();
  populateInspectSelect();
  if (update) updateQuery();
}

document.getElementById('btnLondon').onclick = () => { closeInspector(false); applyMode('london'); };
document.getElementById('btnAtlas').onclick = () => { closeInspector(false); applyMode('atlas'); };
speciesSelect.onchange = () => { closeInspector(false); setSpecies(speciesSelect.value); }
function setSpecies(species, update = true) {
  atlasSpecies = species === 'PM25' ? 'PM25' : 'PM10';
  speciesSelect.value = atlasSpecies;
  rebuildAtlasSpecies();
  updateLegend();
  populateInspectSelect();
  if (update) updateQuery();
}

// ---------- evidence inspector ----------
const inspector = document.getElementById('inspector');
const inspectorRows = document.getElementById('inspectorRows');
const inspectorLinks = document.getElementById('inspectorLinks');
const inspectorState = document.getElementById('inspectorState');

function addRow(label, value) {
  const dt = document.createElement('dt');
  dt.textContent = label;
  const dd = document.createElement('dd');
  dd.textContent = value ?? '—';
  inspectorRows.append(dt, dd);
}
function addLink(label, href) {
  const a = document.createElement('a');
  a.href = href;
  a.textContent = label;
  a.target = '_blank';
  a.rel = 'noopener';
  inspectorLinks.appendChild(a);
}
function addCopyButton() {
  const b = document.createElement('button');
  b.type = 'button';
  b.textContent = 'copy evidence link';
  b.onclick = async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      b.textContent = 'link copied';
    } catch (e) {
      b.textContent = 'copy unavailable';
    }
    setTimeout(() => { b.textContent = 'copy evidence link'; }, 1800);
  };
  inspectorLinks.appendChild(b);
}
function openInspector(kicker, title, stateLabel, stateClass, caveat) {
  document.getElementById('inspectorKicker').textContent = kicker;
  document.getElementById('inspectorTitle').textContent = title;
  inspectorState.textContent = stateLabel;
  inspectorState.className = stateClass;
  inspectorRows.textContent = '';
  inspectorLinks.textContent = '';
  document.getElementById('inspectorCaveat').textContent = caveat || '';
  inspector.hidden = false;
}

function openStationInspector(id) {
  const item = stationById.get(id);
  if (!item) return;
  currentSubject = { type: 'station', id };
  updateQuery();
  const st = item.st, p = st.provenance || {}, visual = item.visual;
  const cls = visual.key === 'synthetic' ? 'synthetic' : (visual.evidence ? 'evidence' : 'unknown');
  openInspector(
    'Reference checkpoint', st.id.replace(/_/g, ' '), visual.label, cls,
    p.state === 'reference_hindcast'
      ? 'Hindcast rows compare against already-published truth; they must not be read as pre-truth commitments.'
      : visual.key === 'synthetic'
        ? 'This row came from the labelled synthetic demo path. It demonstrates mechanics but is not evidence about a real sensor.'
        : 'Reference truth and prediction provenance are shown exactly as available; missing commitment metadata is not inferred.'
  );
  addRow('visual meaning', visual.evidence ? (visual.over ? 'over-prediction rises' : 'under-prediction falls') : visual.label);
  addRow('predicted PM2.5', st.latest_pred == null ? '—' : `${fmt(st.latest_pred, 2)} µg/m³`);
  addRow('truth value', st.latest_actual == null ? '—' : `${fmt(st.latest_actual, 2)} µg/m³`);
  addRow('signed error', st.error == null ? 'awaiting truth' : `${st.error >= 0 ? '+' : '−'}${fmt(Math.abs(st.error), 2)} µg/m³`);
  addRow('timestamp', st.ts || '—');
  addRow('truth source', p.reading_source || 'not exposed');
  addRow('commitment kind', p.commit_kind || 'not exposed');
  addRow('commit hash', shortHash(p.commit_hash));
  addRow('strategy', st.strategy_version || '—');
  if (p.commitment_url) addLink('verify commitment JSON', p.commitment_url);
  addLink('open audit dashboard', '/');
  addCopyButton();
}

function openAuditInspector(uid, species) {
  const a = auditByKey.get(`${uid}|${species}`);
  if (!a) return;
  currentSubject = { type: 'audit', uid, species };
  updateQuery();
  const score = a.score || {}, daily = score.daily || {}, drift = score.drift || {};
  openInspector(
    `Sensor evidence · ${species === 'PM25' ? 'PM2.5' : species}`, a.uid,
    `${a.status || 'unknown'} · ${a.evidence_tier || 'direct'} evidence`,
    ['fit', 'drifting', 'unfit', 'insufficient_evidence'].includes(a.status) ? a.status : 'evidence',
    `${a.standard || 'Indicative trust comparison, not certification.'} ${a.action_context?.note || ''}`
  );
  addRow('status', a.status || 'unknown');
  addRow('evidence tier', `${a.evidence_tier || 'direct'} — ${a.tier_note || 'directly scored'}`);
  addRow('reference', `${a.reference} · ${a.reference_name || 'reference monitor'}`);
  addRow('network', a.reference_network || '—');
  addRow('distance', `${fmt(a.distance_m, 0)} m`);
  addRow('window', `${a.window_start || '—'} → ${a.window_end || '—'}`);
  addRow('paired hours', a.paired_hours ?? '—');
  addRow('days scored', score.n_days ?? '—');
  addRow('completeness', score.completeness == null ? '—' : `${fmt(score.completeness * 100, 1)}%`);
  addRow('R² / slope', `${fmt(daily.r2, 2)} / ${fmt(daily.slope, 2)}`);
  addRow('daily bias', `${fmt(daily.bias, 2)} µg/m³`);
  addRow('drift heuristic', drift.drift_flag ? `flagged (${fmt(drift.bias_shift, 2)} µg/m³ shift)` : 'not flagged');
  if (a.action_context) {
    addRow('peak vs 190 µg/m³', `${fmt(a.action_context.peak_ug_m3, 1)} µg/m³ · ${fmt((a.action_context.peak_fraction_of_threshold || 0) * 100, 1)}% of threshold`);
  }
  if (score.rescored_from_stored_daily_points) {
    const original = score.original_status ? `; stored row originally ${score.original_status}` : '';
    addRow('score provenance', `recomputed from stored daily points under the species-specific standard${original}`);
  }
  addLink('open verification appendix', a.appendix_html_url);
  addLink('appendix JSON', a.appendix_json_url);
  addCopyButton();
}

function closeInspector(update = true) {
  inspector.hidden = true;
  currentSubject = null;
  inspectSelect.value = '';
  if (update) updateQuery();
}
document.getElementById('inspectorClose').onclick = () => closeInspector();
inspectSelect.onchange = () => {
  if (!inspectSelect.value) return;
  if (MODE === 'atlas') {
    const [uid, species] = inspectSelect.value.split('|');
    openAuditInspector(uid, species);
  } else {
    openStationInspector(inspectSelect.value);
  }
};

// ---------- pointer inspection ----------
const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let downAt = null;
renderer.domElement.addEventListener('pointerdown', ev => { downAt = [ev.clientX, ev.clientY]; });
renderer.domElement.addEventListener('pointerup', ev => {
  if (!downAt) return;
  const moved = Math.hypot(ev.clientX - downAt[0], ev.clientY - downAt[1]);
  downAt = null;
  if (moved > 6) return;
  pointer.x = (ev.clientX / innerWidth) * 2 - 1;
  pointer.y = -(ev.clientY / innerHeight) * 2 + 1;
  raycaster.setFromCamera(pointer, camera);
  const hits = raycaster.intersectObjects(interactiveTargets, false);
  if (!hits.length) return;
  const data = hits[0].object.userData;
  if (data.type === 'station' && MODE === 'london') openStationInspector(data.id);
  if (data.type === 'audit' && MODE === 'atlas') openAuditInspector(data.uid, data.species);
});

// ---------- film mode ----------
const capEl = document.getElementById('caption');
const verdictEl = document.getElementById('verdict');
let filming = false, filmT = 0;

function flashVerdict(text, rejected) {
  verdictEl.textContent = text;
  verdictEl.className = rejected ? 'rejected' : '';
  verdictEl.style.opacity = 1;
  setTimeout(() => verdictEl.style.opacity = 0, 2200);
}

function filmShots() {
  const S = atlasScale;
  return [
    { mode: 'london', dur: 9, pos: [-4200, 6800, 5200], look: [0, 0, 0],
      cap: 'This violet field is a modelled claim about London’s air — not a measurement.' },
    { mode: 'london', dur: 9, pos: [-900, 2600, 2100], look: [0, 120, -200],
      cap: 'These beacons are reference monitors. Their truth arrives later.' },
    { mode: 'london', dur: 8, pos: [350, 900, 700], look: [X(-0.1546), 250, Z(51.5226)],
      cap: 'AeroLoop commits each correction before that truth is known.' },
    { mode: 'london', dur: 8, pos: [X(-0.1546) - 260, 120, Z(51.5226) + 420], look: [X(-0.1546), 320, Z(51.5226)],
      cap: 'When truth lands, error appears. It cannot be quietly edited away.' },
    { mode: 'atlas', species: 'PM10', dur: 9, pos: [0, S * 1.28, S * 1.02], look: [0, 0, 0],
      cap: 'Across real sensor networks, directly evidenced devices expose their audit status; everything else remains visibly unrated.' },
    { mode: 'atlas', species: 'PM10', dur: 9, pos: [S * 0.7, S * 0.66, S * 0.72], look: [0, S * 0.08, 0],
      cap: 'For construction dust, the amber grid marks the 190 µg/m³ action-level context — not a compliance verdict.' },
    { mode: 'london', dur: 8, pos: [-4500, 6500, 5200], look: [0, 0, 0],
      cap: 'Rejected corrections stay in the record. That is what makes the evidence independent.' },
  ];
}

function startFilm() {
  inspector.hidden = true;
  currentSubject = null;
  inspectSelect.value = '';
  updateQuery();
  filming = true;
  filmT = 0;
  playFilm._shot = -1;
  playFilm._verdict = false;
  controls.enabled = false;
  document.getElementById('btnFilm').textContent = '■ stop proof';
  document.getElementById('btnFilm').classList.add('active');
}
function stopFilm() {
  filming = false;
  controls.enabled = true;
  capEl.style.opacity = 0;
  document.getElementById('btnFilm').textContent = '▶ play the proof';
  document.getElementById('btnFilm').classList.remove('active');
}
document.getElementById('btnFilm').onclick = () => filming ? stopFilm() : startFilm();

document.getElementById('btnLabels').onclick = (e) => {
  labelsOn = !labelsOn;
  labelSprites.forEach(s => { s.visible = labelsOn; });
  e.target.classList.toggle('active', labelsOn);
};

document.getElementById('btnDemo').onclick = async () => {
  try {
    const d = await j('/demo-day?hours=24', { method: 'POST' });
    capEl.textContent = `Synthetic demo injected ${d.simulated_pairs} labelled rows across ${d.stations.length} stations. Reload to inspect them; they remain visually separated and are never evidence.`;
  } catch (e) {
    capEl.textContent = 'The synthetic demo is admin-gated or unavailable here. Existing synthetic rows remain labelled and visually separated.';
  }
  capEl.style.opacity = 1;
  setTimeout(() => { if (!filming) capEl.style.opacity = 0; }, 6500);
};

// ---------- time scrubber + lineage ----------
const scrubEl = document.getElementById('scrub');
scrubEl.max = tl.hours.length - 1;
let initialHour = tl.hours.length - 1;
const requestedField = initialQuery.get('field');
if (requestedField) {
  const requestedMs = Date.parse(requestedField);
  if (Number.isFinite(requestedMs)) {
    initialHour = tl.hours.reduce((best, value, index) => {
      const ms = Date.parse(value);
      if (!Number.isFinite(ms)) return best;
      return Math.abs(ms - requestedMs) < Math.abs(Date.parse(tl.hours[best]) - requestedMs) ? index : best;
    }, initialHour);
  } else {
    const exact = tl.hours.indexOf(requestedField);
    if (exact >= 0) initialHour = exact;
  }
}
scrubEl.value = initialHour;
scrubEl.oninput = () => { linkFieldTime = true; setHour(+scrubEl.value); updateQuery(); };
setHour(initialHour);

let timePlaying = false, timeAcc = 0;
document.getElementById('btnTime').onclick = (e) => {
  timePlaying = !timePlaying;
  e.target.textContent = timePlaying ? '❚❚' : '▶';
  if (timePlaying && hour >= tl.hours.length - 1) setHour(scrubEl.value = 0);
};

(function buildLineage() {
  const rowH = 24, nodeR = 4;
  const strats = sceneState.strategies || [];
  if (!strats.length) return;
  const yOf = {};
  let y = 18, svg = '';
  for (const s of strats) {
    const py = yOf[s.parent];
    if (s.kept) {
      if (py != null) svg += `<line x1="14" y1="${py}" x2="14" y2="${y}" stroke="#3b4a6b"/>`;
      svg += `<circle cx="14" cy="${y}" r="${nodeR}" fill="#8b7cff"/>` +
             `<text x="26" y="${y + 3}" class="verdict-kept" fill="#a5f3c8" font-size="10">${esc(s.version)}</text>`;
      yOf[s.version] = y;
    } else {
      const ay = py != null ? py : y - 8;
      svg += `<line x1="14" y1="${ay}" x2="58" y2="${y}" stroke="#4a3f6e" stroke-dasharray="3 3"/>` +
             `<circle cx="62" cy="${y}" r="${nodeR}" fill="none" stroke="#8d83b8" stroke-dasharray="2 2"/>` +
             `<text x="72" y="${y + 3}" fill="#8d83b8" font-size="10" font-style="italic">${esc(s.version)} · rejected</text>`;
    }
    y += rowH;
  }
  document.getElementById('lineage').innerHTML = `<svg width="190" height="${y + 10}">${svg}</svg>`;
})();

const smooth = t => t * t * (3 - 2 * t);
function playFilm(dt) {
  filmT += dt;
  const SHOTS = window.__FILM_OVERRIDE || filmShots();
  let acc = 0;
  for (const k of SHOTS) {
    if (filmT < acc + k.dur) {
      const i = SHOTS.indexOf(k);
      if (playFilm._shot !== i) {
        playFilm._shot = i;
        if (k.species) setSpecies(k.species, false);
        if (k.mode) applyMode(k.mode, false);
      }
      const prev = i ? SHOTS[i - 1] : { pos: k.pos, look: k.look };
      const t = smooth(Math.min(1, (filmT - acc) / Math.min(3, k.dur)));
      camera.position.set(
        prev.pos[0] + (k.pos[0] - prev.pos[0]) * t,
        prev.pos[1] + (k.pos[1] - prev.pos[1]) * t,
        prev.pos[2] + (k.pos[2] - prev.pos[2]) * t);
      const lx = prev.look[0] + (k.look[0] - prev.look[0]) * t;
      const ly = prev.look[1] + (k.look[1] - prev.look[1]) * t;
      const lz = prev.look[2] + (k.look[2] - prev.look[2]) * t;
      camera.lookAt(lx, ly, lz);
      if (CAPTURE) return;
      capEl.textContent = k.cap;
      capEl.style.opacity = (filmT - acc) > 0.6 && (filmT - acc) < k.dur - 0.8 ? 1 : 0;
      if (i === 4 && !playFilm._verdict) {
        playFilm._verdict = true;
        const last = (sceneState.strategies || []).at(-1);
        if (last) flashVerdict(last.kept ? `${last.version} — KEPT` : `${last.version} — REJECTED`, !last.kept);
      }
      return;
    }
    acc += k.dur;
  }
  stopFilm();
  applyMode('london');
}

// ---------- intro ----------
const intro = document.getElementById('intro');
function hideIntro(persist = true) {
  intro.hidden = true;
  if (persist) {
    try { localStorage.setItem('aeroloop-proof-intro-seen', '1'); } catch (e) {}
  }
}
let introSeen = false;
try { introSeen = localStorage.getItem('aeroloop-proof-intro-seen') === '1'; } catch (e) {}
const hasDeepLink = initialQuery.has('subject') || initialQuery.has('station');
if (!CAPTURE && (!introSeen || initialQuery.has('intro')) && !hasDeepLink) intro.hidden = false;
document.getElementById('introPlay').onclick = () => { hideIntro(); startFilm(); };
document.getElementById('introExplore').onclick = () => hideIntro();

// ---------- animation loop ----------
const clock = new THREE.Clock();
let t0 = 0;
function stepWorld(dt) {
  t0 += dt;
  if (londonGroup.visible) updateHaze(dt);
  for (let i = 0; i < londonLabelCount; i++) {
    if (labelSprites[i]) labelSprites[i].visible = labelsOn;
  }
  const atlasZoom = camera.position.distanceTo(controls.target) / Math.max(1, atlasScale);
  const showAtlasLabels = labelsOn && MODE === 'atlas' && atlasZoom < 1.22;
  const selectedAuditKey = currentSubject?.type === 'audit' ? `${currentSubject.uid}|${currentSubject.species}` : null;
  for (const label of atlasLabelSprites) {
    label.visible = showAtlasLabels || (selectedAuditKey !== null && label.userData.auditKey === selectedAuditKey);
  }
  beaconMats.forEach((b, i) => {
    const base = DAY ? (b.evidence ? 0.34 : 0.22) : (b.evidence ? 0.18 : 0.11);
    b.mat.opacity = base + 0.12 * (0.5 + 0.5 * Math.sin(t0 * 1.8 + i * 1.3));
  });
  pulseMaterials.forEach((p, i) => {
    p.mat.opacity = p.base + p.amp * (0.5 + 0.5 * Math.sin(t0 * 1.5 + i * 0.8));
  });
  for (const s of stations) {
    if (!s.wisp) continue;
    const { geo, seed, n, strength, sign, color } = s.wisp;
    const pos = geo.attributes.position.array, col = geo.attributes.color.array;
    const c = new THREE.Color(color);
    for (let i = 0; i < n; i++) {
      const ph = (t0 * 0.14 + seed[i]) % 1;
      pos[i * 3 + 1] = sign > 0 ? ph * 150 : 130 - ph * 110;
      const k = strength * (1 - ph) * Math.min(1, ph * 8);
      col[i * 3] = c.r * k; col[i * 3 + 1] = c.g * k; col[i * 3 + 2] = c.b * k;
    }
    geo.attributes.position.needsUpdate = true;
    geo.attributes.color.needsUpdate = true;
  }
}
function tick() {
  requestAnimationFrame(tick);
  const dt = Math.min(0.05, clock.getDelta());
  stepWorld(dt);
  if (timePlaying && MODE === 'london') {
    timeAcc += dt;
    if (timeAcc > 1.1) {
      timeAcc = 0;
      if (hour < tl.hours.length - 1) setHour(scrubEl.value = hour + 1);
      else { timePlaying = false; document.getElementById('btnTime').textContent = '▶'; }
    }
  }
  if (filming) playFilm(dt); else controls.update();
  composer.render();
}

if (CAPTURE) {
  document.getElementById('hud').style.display = 'none';
  document.getElementById('scrubber').style.display = 'none';
  document.getElementById('lineage').style.display = 'none';
  document.getElementById('caption').style.display = 'none';
  intro.hidden = true;
  startFilm();
  const FDT = 1 / 30;
  window.__step = (i) => {
    filmT = i * FDT;
    stepWorld(FDT);
    playFilm(0);
    filming = true;
    composer.render();
  };
  window.__capture = async (n, base) => {
    for (let i = 0; i < n; i++) {
      window.__step(i);
      const blob = await new Promise(r => renderer.domElement.toBlob(r, 'image/png'));
      const r = await fetch((base || 'http://127.0.0.1:8799') + '/frame?i=' + i,
        { method: 'POST', body: blob });
      if (!r.ok) return 'frame ' + i + ' upload failed: ' + r.status;
    }
    return 'done ' + n;
  };
  window.__ready = true;
} else {
  tick();
}

// ---------- theme ----------
function applyTheme(persist = false) {
  document.body.dataset.theme = DAY ? 'day' : 'night';
  if (persist) {
    try { localStorage.setItem('aeroloop-theme', DAY ? 'light' : 'dark'); } catch (e) {}
  }
  const b = document.getElementById('btnTheme');
  if (b) {
    b.textContent = DAY ? 'dark' : 'light';
    b.setAttribute('aria-label', DAY ? 'Switch to the dark evidence scene' : 'Switch to the light evidence scene');
  }
  renderer.setClearColor(DAY ? COL_DAY.bg : COL.bg);
  scene.background = new THREE.Color(DAY ? COL_DAY.bg : COL.bg);
  scene.fog.color.set(DAY ? COL_DAY.bg : COL.bg);
  if (MODE === 'london') {
    scene.fog.near = DAY ? 4000 : 3500;
    scene.fog.far = DAY ? 19000 : 17000;
  }
  bloom.strength = DAY ? 0.15 : 0.55;
  for (const cm of cityMaterials) {
    cm.mat.color.set(pal(cm.colorName));
    cm.mat.opacity = DAY ? cm.dayOpacity : cm.nightOpacity;
    cm.mat.blending = DAY ? THREE.NormalBlending : THREE.AdditiveBlending;
    cm.mat.needsUpdate = true;
  }
  for (const item of stations) {
    const c = pal(item.visual.palette || 'unknown');
    item.visual.color = c;
    item.shaftMat.color.set(c);
    item.ringMat.color.set(c);
    item.shaftMat.blending = DAY ? THREE.NormalBlending : THREE.AdditiveBlending;
    item.ringMat.blending = DAY ? THREE.NormalBlending : THREE.AdditiveBlending;
    item.ringMat.opacity = DAY ? (item.visual.evidence ? 0.72 : 0.52) : (item.visual.evidence ? 0.5 : 0.38);
    item.shaftMat.needsUpdate = true;
    item.ringMat.needsUpdate = true;
    if (item.wisp) {
      item.wisp.color = c;
      item.wisp.mat.blending = DAY ? THREE.NormalBlending : THREE.AdditiveBlending;
      item.wisp.mat.needsUpdate = true;
    }
  }
  for (const label of labelSprites) {
    label.material.color.set(DAY ? 0x596573 : 0xffffff);
    label.material.needsUpdate = true;
  }
  haze.material.opacity = DAY ? 0.5 : 0.6;
  haze.material.size = DAY ? 88 : 105;
  haze.material.blending = DAY ? THREE.NormalBlending : THREE.AdditiveBlending;
  haze.material.needsUpdate = true;
}
const btnTheme = document.getElementById('btnTheme');
if (btnTheme) btnTheme.onclick = () => { DAY = !DAY; linkTheme = true; rebuildAtlasSpecies(); applyTheme(true); updateQuery(); };

// ---------- initial mode/deep links, resize, ready ----------
renderAuditSplit();
updateLegend();
applyMode(MODE, false);
if (initialQuery.get('species')) setSpecies(initialQuery.get('species'), false);
applyTheme();
const initialSubject = initialQuery.get('subject');
const subjectAudit = initialSubject
  ? (sensorEvidence.audits || []).find(a => a.uid === initialSubject)
  : null;
const initialSpecies = initialQuery.get('species') || subjectAudit?.species || atlasSpecies;
if (initialSubject) {
  applyMode('atlas', false);
  setSpecies(initialSpecies, false);
  openAuditInspector(initialSubject, initialSpecies);
} else if (initialQuery.get('station')) {
  applyMode('london', false);
  openStationInspector(initialQuery.get('station'));
} else {
  updateQuery();
}

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
  composer.setSize(innerWidth, innerHeight);
});

window.__proofScene = {
  setMode: applyMode,
  setSpecies,
  openStationInspector,
  openAuditInspector,
  screenPosition(kind, id) {
    const obj = kind === 'station'
      ? stationById.get(id)?.grp.children.at(-1)
      : auditObjects.get(`${id}|${atlasSpecies}`)?.hit;
    if (!obj) return null;
    const v = new THREE.Vector3();
    obj.getWorldPosition(v);
    v.project(camera);
    return {
      x: (v.x + 1) * 0.5 * innerWidth,
      y: (-v.y + 1) * 0.5 * innerHeight,
      inViewport: v.z < 1 && Math.abs(v.x) <= 1 && Math.abs(v.y) <= 1,
    };
  },
  sceneState,
};

const lo = document.getElementById('loading');
lo.style.opacity = 0;
setTimeout(() => lo.remove(), 1300);
