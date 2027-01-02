/* AeroLoop — The Scan
   The signature evidence-motion moment: a WebGL2 GPGPU particle field where
   the physics IS the evidence.

   A teal scan sheet (the reference monitor's truth) sweeps left to right.
   Ahead of it: unmeasured air — curl-noise turbulence, no order.
   Behind it: measured air — an overdamped spring (k=140, per-particle
   stiffness staggered 0.65–1.35 so arrival feels organic, not mechanical)
   settles particles into two thin laminar streams:
     - the reference stream (teal): the monitor's line
     - the sensor stream (ink): offset from the reference by the audited bias
   The white gap between the streams IS the bias. Evidence you can see.

   Verdicts as formations (the motion grammar, GPU-native):
     fit                    — the two streams merge into one line
     unfit                  — two bands separated by the bias gap; they never merge
     drifting               — streams merged early, diverging downstream
     insufficient_evidence  — the scan stops at the measured aperture
                              (n_days/7 of the field); the unmeasured rest
                              stays void turbulence forever
     unaudited/none         — the scan never runs; all air stays unmeasured

   Implementation notes learned from the reference prototype:
     - point sprites are dropped by some software GL stacks — use small
       instanced quads, positions pulled with texelFetch in the vertex shader
     - hash without sine fringes; avoid curl-noise sinks by damping the field
       away from exact zeroes
     - GLSL3 everywhere, RGBA32F ping-pong, no extensions beyond
       EXT_color_buffer_float (universally available on WebGL2 hardware;
       when missing we fall back to the 2D canvas grammar)
*/
(function(){
'use strict';

const TEX_SIZE = 384;                 // 384×384 = 147,456 particles — dense enough, kinder to GPUs
const COUNT = TEX_SIZE * TEX_SIZE;

const SIM_VERT = `#version 300 es
void main(){
  vec2 p = vec2(float((gl_VertexID<<1)&2), float(gl_VertexID&2));
  gl_Position = vec4(p*2.0-1.0, 0.0, 1.0);
}`;

// ——— simulation step ———
const SIM_FRAG = `#version 300 es
precision highp float;
uniform sampler2D uPos;      // xy: pos in field space [0,1]², z: speed, w: settled flag
uniform int uTexSize;
uniform float uDt;           // seconds since last frame
uniform float uTime;
uniform float uScanX;        // scan front position in field x [0,1]
uniform float uHalt;         // 1 when the sheet is parked at an aperture — containment applies
uniform float uSweeping;     // 1 while the sheet is moving
uniform float uBias;         // signed mean gap, in normalized stream units [0..~0.3]
uniform float uDevs[8];      // per-day signed gaps — the week's actual measurements, scan order
uniform float uHasDays;      // 1.0 when the streams are driven by daily evidence
uniform float uMerge;        // 0 = separated streams, 1 = merged (fit)
uniform float uDrift;        // downstream divergence factor (drifting)
uniform float uAspect;
uniform float uBaseY;
uniform float uTurb;
uniform vec3 uPointer;  // xy: field pos, z: strength (0 idle)
out vec4 outPos;

// fp32-safe hashing: exact uint arithmetic, no fract-of-large-number collapse
uint lowbias32(uint x){
  x ^= x >> 16u; x *= 0x7feb352dU; x ^= x >> 15u; x *= 0x846ca68bU; x ^= x >> 16u;
  return x;
}
float uhash1(uint n){ return float(lowbias32(n)) / 4294967296.0; }
vec2 uhash2(uvec2 v){
  uint h = lowbias32(v.x * 1664525u + v.y * 1013904223u);
  uint h2 = lowbias32(h ^ 0x9e3779b9u);
  return vec2(float(h) / 4294967296.0, float(h2) / 4294967296.0);
}
// lattice hash for value noise — input scaled to integer lattice coords
float lhash(int x, int y){
  return float(lowbias32(uint(x) * 1664525u + uint(y) * 1013904223u)) / 4294967296.0;
}

// value noise on uint lattice — fp32-exact at our scales
float vnoise(vec2 p){
  vec2 i = floor(p), f = fract(p);
  vec2 u = f*f*(3.0-2.0*f);
  ivec2 ii = ivec2(i);
  float a = lhash(ii.x, ii.y), b = lhash(ii.x+1, ii.y);
  float c = lhash(ii.x, ii.y+1), d = lhash(ii.x+1, ii.y+1);
  return mix(mix(a,b,u.x), mix(c,d,u.x), u.y);
}

// curl of the noise field — divergence-free turbulence, no sinks.
// two octaves at incommensurate drift rates, blended by a slow weight: the
// field continuously morphs instead of translating rigidly, so no circulation
// cell survives long enough for a particle to close an orbit — unmeasured air
// never draws persistent shapes, it billows and forgets
vec2 curlonce(vec2 q){
  float e = 0.02;
  float n1 = vnoise(q + vec2(0.0, e));
  float n2 = vnoise(q - vec2(0.0, e));
  float n3 = vnoise(q + vec2(e, 0.0));
  float n4 = vnoise(q - vec2(e, 0.0));
  return vec2(n1 - n2, n4 - n3) / (2.0*e);
}
vec2 curl(vec2 p, float t){
  vec2 c1 = curlonce(p*4.0 + vec2(t*0.13, -t*0.07));
  vec2 c2 = curlonce(p*6.1 + vec2(-t*0.09, t*0.11) + 31.7);
  float w = 0.5 + 0.5*sin(t*0.19);
  return mix(c1, c2, w);
}

void main(){
  ivec2 ij = ivec2(gl_FragCoord.xy);
  vec4 P = texelFetch(uPos, ij, 0);
  vec2 pos = P.xy;

  // stable per-particle identity from texel coords
  vec2 id = (vec2(ij) + 0.5) / float(uTexSize);
  uint pid = uint(ij.x) + uint(ij.y) * uint(uTexSize);
  float h1 = uhash1(pid ^ 0x68bc21ebu);
  float h2 = uhash1(pid ^ 0x02e5be93u);

  float dt = min(uDt, 0.033);

  bool measured = pos.x < uScanX;
  vec2 vel;

  // per-particle spring stiffness: staggered 0.65–1.35 of k=140
  float stagger = 0.65 + 0.7*h1;
  float K = 140.0 * stagger;

  // which stream does this particle belong to? half reference, half sensor
  bool isSensor = h2 > 0.5;

  if(!measured){
    // ——— unmeasured air: curl-noise turbulence, no order ———
    vec2 c = curl(pos * vec2(uAspect, 1.0), uTime);
    vel = c * (0.075 * uTurb);
    pos += vel * dt;
    // a parked sheet is a wall: unmeasured air cannot diffuse upstream into
    // measured space — without this the haze slowly leaks across the boundary
    // and the void empties itself. while the sheet is moving there is no wall:
    // the front overtakes particles and converts them, which is the measurement
    if(uHalt > 0.5 && pos.x < uScanX + 0.006){
      pos.x = uScanX + 0.006 + (uScanX + 0.006 - pos.x) * 0.4;
    }
    // continuous respawn: without it the noise field shears particles into
    // coherent marble-arc artifacts. unmeasured air is a haze, not a texture —
    // a fraction re-enter each frame so no structure can persist
    float rs = uhash1(pid ^ uint(int(uTime*61.0) + 7) ^ 0xc2b2ae3dU);
    if(rs < dt*0.35 && pos.x > uScanX + 0.02){
      float rx = uhash1(pid ^ uint(int(uTime*137.0) + 3) ^ 0x27d4eb2fU);
      float ry = uhash1(pid ^ uint(int(uTime*251.0) + 11) ^ 0x165667b1U);
      pos = vec2(uScanX + 0.03 + rx * (0.97 - uScanX), ry);
    }
  } else {
    // ——— measured air: overdamped spring onto its laminar stream ———
    // the reference stream is level midline with a slow laminar gradient;
    // the sensor stream is offset by the bias (the gap IS the evidence)
    float baseY = uBaseY;
    float streamSlope = 0.02 * sin(pos.x*9.0 + uTime*0.21);
    float refY = baseY + streamSlope;

    // negative bias (sensor reads low) places ink lower on screen — which in
    // this flipped field space means larger field y
    float gapHere = uBias;
    if(uHasDays > 0.5){
      // the gap at this x IS the measured deviation of that day: seven days
      // of audit evidence laid along the field, interpolated smoothly so a
      // sign flip reads as the streams crossing — the swing made visible
      // day centres sit at x = (i + 0.5) / 7 — the deviation of each measured
      // day holds exactly at its centre and interpolates between them. the old
      // mapping (fx = x*6) shifted every day half a segment left and let
      // Sunday's value only asymptotically approach at the right edge — the
      // weekend tear exaggerated Saturday and swallowed Sunday entirely
      float fx = clamp(pos.x * 7.0 - 0.5, 0.0, 6.0);
      int i0 = int(floor(fx));
      int i1 = min(i0 + 1, 6);
      gapHere = mix(uDevs[i0], uDevs[i1], fract(fx));
    } else if(uDrift > 0.0){
      float t = clamp((pos.x - 0.05) / 0.9, 0.0, 1.0);
      gapHere = uBias * smoothstep(0.15, 0.95, t);
    }
    gapHere *= (1.0 - uMerge);
    float spread = (h1 - 0.5) * 0.006;
    float targetY = isSensor ? (refY - gapHere + spread) : (refY + spread);
    // downstream flow: laminar, slow, ordered. deliberately very slow —
    // the deviation target moves as particles cross day boundaries, and only
    // a slow flow lets the spring converge fully: the streams are crisp lines
    // encoding the evidence, not smeared lag behind a moving target
    float flowX = 0.028 + 0.011*h2;
    // the fade keeps freshly scanned air from racing the sheet while it moves.
    // once the sweep ends — parked or complete — the fade must lift entirely:
    // left on, it traps air just short of the recirculation wrap and the field
    // drains into a dead band at the boundary
    flowX *= mix(1.0, smoothstep(0.0, 0.09, uScanX - pos.x), uSweeping);

    // overdamped spring, integrated exactly: the settle constant is frame-rate
    // independent — (1 - exp(-k dt)) converges identically at 30/60/144 Hz
    float k_eff = 3.7 * stagger;
    pos.y += (targetY - pos.y) * (1.0 - exp(-k_eff * dt));
    pos.x += flowX * dt;
    // the evidence boundary while the scan is incomplete: measured air never
    // crosses into the void — it recirculates upstream instead, so density
    // stays in equilibrium and the aperture edge never explodes into noise.
    // when the week is fully scanned the boundary ceases to exist and the
    // normal downstream wrap recycles air as usual

  }

  // the visitor's hand: a radial gust that scatters ALL air. unmeasured air
  // stays scattered; measured air is pulled back by the spring — the reference
  // holds, and watching it re-form is the evidence story
  if(uPointer.z > 0.001){
    vec2 dp = pos - uPointer.xy;
    dp.x *= uAspect;
    float d2 = dot(dp, dp);
    float gust = uPointer.z * exp(-d2 * 38.0);
    vec2 dir = normalize(dp + vec2(0.0001));
    pos += dir * gust * dt * 0.9;
  }

  // recirculation: measured air reaching the end of measured space wraps back
  // to the upstream origin WITH its streamline height preserved — a flume in
  // closed loop. the streams are therefore continuous forever; density never
  // drains, never bunches, never randomizes. at a parked aperture the wrap is
  // the evidence boundary itself; after a full scan it is the field edge
  if(measured){
    float xEnd = (uHalt > 0.5) ? uScanX : 1.0;
    if(pos.x > xEnd) pos.x -= xEnd;
  } else if(pos.x > 1.0){
    pos.x = fract(pos.x);
  }
  pos.y = clamp(pos.y, 0.02, 0.98);

  outPos = vec4(pos, isSensor ? 1.0 : 0.0, measured ? 1.0 : 0.0);
}`;

// ——— render pass: instanced quads, one per particle ———
const DRAW_VERT = `#version 300 es
precision highp float;
uniform sampler2D uPos;
uniform int uTexSize;
uniform vec2 uResolution;
uniform float uPointScale;
out vec2 vUv;
out vec4 vP;
void main(){
  int pid = gl_InstanceID;
  ivec2 ij = ivec2(pid % uTexSize, pid / uTexSize);
  vec4 P = texelFetch(uPos, ij, 0);
  vP = P;
  // small quad corner from gl_VertexID (two triangles, 6 verts)
  const vec2 corners[6] = vec2[6](vec2(-1.0,-1.0), vec2(1.0,-1.0), vec2(-1.0,1.0), vec2(1.0,1.0), vec2(1.0,-1.0), vec2(-1.0,1.0));
  vec2 corner = corners[gl_VertexID];
  vUv = corner;
  float sz = uPointScale / uResolution.y;
  vec2 pos01 = vec2(P.x, P.y);
  vec2 clip = pos01 * 2.0 - 1.0;
  clip.y = -clip.y;
  gl_Position = vec4(clip + corner*sz*vec2(uResolution.y/uResolution.x, 1.0), 0.0, 1.0);
}`;

const DRAW_FRAG = `#version 300 es
precision highp float;
in vec2 vUv;
in vec4 vP;
uniform vec3 uPaper;
uniform vec3 uInk;
uniform vec3 uTeal;
uniform float uScanX;
uniform int uTexSize;
uniform float uTime;
uniform vec4 uMaskRect;      // copy rect in field space (x0,y0,x1,y1), y up; zero rect = no mask
uniform float uAspect;
out vec4 outColor;
${''}
uint lowbias32draw(uint x){
  x ^= x >> 16; x *= 0x7feb352dU; x ^= x >> 15; x *= 0x846ca68bU; x ^= x >> 16;
  return x;
}
float dlhash2(int x, int y){
  uint n = uint(x) * 0x8da6b343u + uint(y) * 0xd8163841u;
  return float(lowbias32draw(n)) / 4294967296.0;
}
float dvnoise(vec2 p){
  ivec2 ii = ivec2(floor(p));
  vec2 f = fract(p);
  vec2 u = f*f*(3.0-2.0*f);
  float a = dlhash2(ii.x, ii.y), b = dlhash2(ii.x+1, ii.y);
  float c = dlhash2(ii.x, ii.y+1), d = dlhash2(ii.x+1, ii.y+1);
  return mix(mix(a,b,u.x), mix(c,d,u.x), u.y);
}
void main(){
  float d = length(vUv);
  float a = smoothstep(1.0, 0.3, d);
  bool measured = vP.w > 0.5;
  vec3 col;
  float alpha;
  if(!measured){
    col = mix(uPaper, uInk, 0.42);
    alpha = 0.44;
    // large-scale density clouds: a low-frequency noise field drifting slowly
    // across the field modulates the haze alpha — the unmeasured air reads as
    // billowing cloud masses rather than uniform boiling static
    vec2 cp = vec2(vP.x * uAspect, vP.y) * 1.3 + vec2(uTime * 0.014, uTime * 0.004);
    float cloud = dvnoise(cp) * 0.7 + dvnoise(cp * 2.1 + 17.0) * 0.3;
    alpha *= clamp(0.55 + cloud * 0.65, 0.15, 1.0);
  } else {
    col = vP.z > 0.5 ? uInk : uTeal;
    alpha = 0.9;
  }
  // the copy mask: the headline's legibility is not negotiable — haze behind
  // the copy rectangle fades to near nothing with a soft falloff. measured
  // streams pass below the copy so they are barely touched
  if(uMaskRect.z > uMaskRect.x){
    vec2 pc = vP.xy;
    float mx0 = uMaskRect.x, my0 = uMaskRect.y, mx1 = uMaskRect.z, my1 = uMaskRect.w;
    float dx = max(max(mx0 - pc.x, pc.x - mx1), 0.0);
    float dy = max(max(my0 - pc.y, pc.y - my1), 0.0);
    float dist = length(vec2(dx * uAspect, dy));
    // 0.045 not 0.12: stream lines are many particles deep, and overlapping
    // alpha accumulates — at 0.12 a dense stream still reads at ~70% behind
    // the copy. at 0.045 it is a whisper: present, honest, never competing
    // with the words
    alpha *= mix(0.01, 1.0, smoothstep(0.0, 0.09, dist));
  }
  outColor = vec4(col, a * alpha);
}`;



const FADE_VERT = `#version 300 es
void main(){
  vec2 p = vec2(float((gl_VertexID<<1)&2), float(gl_VertexID&2));
  gl_Position = vec4(p*2.0-1.0, 0.0, 1.0);
}`;
const FADE_FRAG = `#version 300 es
precision highp float;
uniform vec3 uPaper;
uniform float uFade;
out vec4 outColor;
void main(){ outColor = vec4(uPaper, uFade); }`;

const SHEET_VERT = `#version 300 es
uniform float uScanX;
uniform vec2 uResolution;
out float vX;
void main(){
  // explicit corner table — two proper axis-aligned triangles. the bit-trick
  // order this replaces produced a bowtie: invisible at 30px wide, glaring at
  // the spec'd 10% wash width
  const vec2 corners[6] = vec2[6](vec2(-1.0,-1.0), vec2(1.0,-1.0), vec2(-1.0,1.0), vec2(1.0,1.0), vec2(1.0,-1.0), vec2(-1.0,1.0));
  vec2 corner = corners[gl_VertexID];
  vX = corner.x * 0.5 + 0.5; // 0 at trailing edge, 1 at leading edge
  float cx = uScanX * 2.0 - 1.0;
  float wpx = uResolution.x * 0.10;
  float ww = wpx / uResolution.x * 2.0;
  gl_Position = vec4(cx + (vX - 0.82) * ww, corner.y, 0.0, 1.0);
}`;
const SHEET_FRAG = `#version 300 es
precision highp float;
in float vX;
uniform vec3 uTeal;
uniform float uSheetAlpha;
out vec4 outColor;
void main(){
  // soft wash trailing behind the front, a brighter lit edge at the front line
  float wash = smoothstep(0.0, 0.82, vX) * 0.6;
  float edge = smoothstep(0.90, 0.985, vX) * (1.0 - smoothstep(0.985, 1.0, vX)) * 1.6;
  outColor = vec4(uTeal, uSheetAlpha * (wash + edge));
}`;


function mountScanField(canvas, opts){
  opts = opts || {};
  const gl = canvas.getContext('webgl2', { alpha: false, antialias: false, preserveDrawingBuffer: true });
  if(!gl) return null;
  if(!gl.getExtension('EXT_color_buffer_float')) return null;

  const isDark = () => document.body.dataset.theme === 'dark';

  function compile(type, src){
    const s = gl.createShader(type);
    gl.shaderSource(s, src); gl.compileShader(s);
    if(!gl.getShaderParameter(s, gl.COMPILE_STATUS)){
      console.error('scan shader:', gl.getShaderInfoLog(s));
      return null;
    }
    return s;
  }
  function program(vs, fs){
    const p = gl.createProgram();
    gl.attachShader(p, compile(gl.VERTEX_SHADER, vs));
    gl.attachShader(p, compile(gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(p);
    if(!gl.getProgramParameter(p, gl.LINK_STATUS)){
      console.error('scan link:', gl.getProgramInfoLog(p));
      return null;
    }
    return p;
  }

  const simProg = program(SIM_VERT, SIM_FRAG);
  const drawProg = program(DRAW_VERT, DRAW_FRAG);
  const sheetProg = program(SHEET_VERT, SHEET_FRAG);
  const fadeProg = program(FADE_VERT, FADE_FRAG);
  if(!simProg || !drawProg || !sheetProg || !fadeProg) return null;

  // ping-pong position textures
  function seedData(){
    // xorshift — uniform, collision-free, seeded once on the CPU
    let s = 88172645463325252n;
    const next = () => {
      s ^= s << 13n; s &= 0xffffffffffffffffn;
      s ^= s >> 7n; s ^= s << 17n; s &= 0xffffffffffffffffn;
      return Number(s % 1000000n) / 1000000;
    };
    const buf = new Float32Array(TEX_SIZE*TEX_SIZE*4);
    for(let i = 0; i < TEX_SIZE*TEX_SIZE; i++){
      buf[i*4] = next(); buf[i*4+1] = next();
      buf[i*4+2] = 0; buf[i*4+3] = 0;
    }
    return buf;
  }
  function makeTex(){
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, TEX_SIZE, TEX_SIZE, 0, gl.RGBA, gl.FLOAT, seedData());
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return t;
  }
  let texA = makeTex(), texB = makeTex();
  // start from clean paper — with preserveDrawingBuffer the initial contents are undefined
  {
    const dark0 = (document.body.dataset.theme === 'dark');
    const p0 = dark0 ? [0.075, 0.1, 0.09] : [0.976, 0.965, 0.937];
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.clearColor(p0[0], p0[1], p0[2], 1.0);
    gl.clear(gl.COLOR_BUFFER_BIT);
  }
  const fb = gl.createFramebuffer();

  // state
  const state = {
    scanX: 0.0,
    scanTarget: 1.0,
    scanRate: 1/7,            // full sweep in ~7s at base rate
    bias: 0.06,
    devs: new Float32Array(8),
    hasDays: 0,
    merge: 0.0,
    drift: 0.0,
    running: true,
    sweeping: false,
    time: 0,
  };

  const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function resize(){
    const dpr = Math.min(1.5, window.devicePixelRatio || 1);
    const w = Math.max(1, Math.floor(canvas.clientWidth * dpr));
    const h = Math.max(1, Math.floor(canvas.clientHeight * dpr));
    if(canvas.width !== w || canvas.height !== h){ canvas.width = w; canvas.height = h; }
  }

  const pointer = { x: 0, y: 0, s: 0 };
  {
    const hero = canvas.parentElement || canvas;
    hero.addEventListener('pointermove', (ev) => {
      const r = canvas.getBoundingClientRect();
      if(r.width < 2 || r.height < 2) return;
      const fx = (ev.clientX - r.left) / r.width;
      const fy = (ev.clientY - r.top) / r.height;
      if(fx < -0.05 || fx > 1.05 || fy < -0.05 || fy > 1.05) return;
      pointer.x = fx; pointer.y = 1 - fy; // dom y is down, field y is up
      pointer.s = Math.min(1.4, pointer.s + 0.45);
    }, { passive: true });
  }
  let last = performance.now();
  let raf = 0;
  let onscreen = true;
  let tabVisible = !document.hidden;
  const visible = () => onscreen && tabVisible;

  function frame(now){
    raf = requestAnimationFrame(frame);
    if(state.frozen) return; // static-scan end state: the frame persists, the GPU rests
    if(!visible()) { last = now; return; }
    const dt = Math.min(0.05, (now - last)/1000) * (opts.staticScan ? 5 : 1);
    last = now;
    resize();
    state.time += dt;
    if(opts.staticScan && state.time > 4.5) state.frozen = true;
    pointer.s *= Math.pow(0.12, dt); // gust impulse decays in ~1s

    // advance the scan sheet toward its aperture target
    if(state.sweeping && state.scanX < state.scanTarget){
      state.scanX = Math.min(state.scanTarget, state.scanX + state.scanRate*dt);
      if(state.scanX >= state.scanTarget) state.sweeping = false;
    }

    // ——— simulation step ———
    gl.useProgram(simProg);
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texB, 0);
    gl.viewport(0, 0, TEX_SIZE, TEX_SIZE);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, texA);
    gl.uniform1i(gl.getUniformLocation(simProg, 'uPos'), 0);
    gl.uniform1i(gl.getUniformLocation(simProg, 'uTexSize'), TEX_SIZE);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uDt'), dt);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uTime'), state.time);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uScanX'), state.scanX);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uBias'), state.bias);
    gl.uniform1fv(gl.getUniformLocation(simProg, 'uDevs[0]'), state.devs);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uHasDays'), state.hasDays);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uMerge'), state.merge);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uDrift'), state.drift);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uAspect'), canvas.width/Math.max(1, canvas.height));
    gl.uniform1f(gl.getUniformLocation(simProg, 'uBaseY'), opts.baseY != null ? opts.baseY : 0.5);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uTurb'), opts.turbulence != null ? opts.turbulence : 1.0);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uHalt'), (!state.sweeping && state.scanX < 0.999) ? 1 : 0);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uSweeping'), state.sweeping ? 1 : 0);
    gl.uniform3f(gl.getUniformLocation(simProg, 'uPointer'), pointer.x, pointer.y, pointer.s);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    // swap
    const tmp = texA; texA = texB; texB = tmp;

    // ——— render ———
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, canvas.width, canvas.height);
    const dark = isDark();
    const paper = dark ? [0.075, 0.1, 0.09] : [0.976, 0.965, 0.937];
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    // trail fade: draw paper over the previous frame instead of clearing.
    // unmeasured air streaks like air; the laminar streams hold because they
    // are redrawn every frame in the same place
    gl.useProgram(fadeProg);
    gl.uniform3f(gl.getUniformLocation(fadeProg, 'uPaper'), paper[0], paper[1], paper[2]);
    gl.uniform1f(gl.getUniformLocation(fadeProg, 'uFade'), reduced ? 1.0 : 0.09);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.useProgram(drawProg);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, texA);
    gl.uniform1i(gl.getUniformLocation(drawProg, 'uPos'), 0);
    gl.uniform1i(gl.getUniformLocation(drawProg, 'uTexSize'), TEX_SIZE);
    gl.uniform2f(gl.getUniformLocation(drawProg, 'uResolution'), canvas.width, canvas.height);
    const scaleBase = canvas.height < 240 ? 1.5 : Math.min(1.6, 0.62 * Math.pow(canvas.height / 560, 0.5) + 0.55);
    gl.uniform1f(gl.getUniformLocation(drawProg, 'uPointScale'), scaleBase);
    gl.uniform3f(gl.getUniformLocation(drawProg, 'uPaper'), paper[0], paper[1], paper[2]);
    const ink = dark ? [0.93, 0.96, 0.93] : [0.09, 0.13, 0.11];
    const teal = dark ? [0.36, 0.78, 0.76] : [0.055, 0.486, 0.62];
    gl.uniform3f(gl.getUniformLocation(drawProg, 'uInk'), ink[0], ink[1], ink[2]);
    gl.uniform3f(gl.getUniformLocation(drawProg, 'uTeal'), teal[0], teal[1], teal[2]);
    gl.uniform1f(gl.getUniformLocation(drawProg, 'uScanX'), state.scanX);
    gl.uniform1f(gl.getUniformLocation(drawProg, 'uTime'), state.time);
    gl.uniform1f(gl.getUniformLocation(drawProg, 'uAspect'), canvas.width / Math.max(1, canvas.height));
    // copy mask: the element whose legibility the haze must respect, in field
    // space. recomputed lazily — scroll/resize/move all invalidate it
    let mr = [0, 0, 0, 0];
    if(opts.maskEl){
      const el = typeof opts.maskEl === 'string' ? document.querySelector(opts.maskEl) : opts.maskEl;
      if(el){
        const cr = canvas.getBoundingClientRect();
        const er = el.getBoundingClientRect();
        if(cr.width > 0 && cr.height > 0){
          const x0 = (er.left - cr.left) / cr.width, x1 = (er.right - cr.left) / cr.width;
          // field y is up, dom y is down — flip, with a small padding margin
          const padX = 24 / cr.width, padY = 24 / cr.height;
          const y1 = 1 - (er.top - cr.top) / cr.height + padY;
          const y0 = 1 - (er.bottom - cr.top) / cr.height - padY;
          mr = [x0 - padX, y0, x1 + padX, y1];
        }
      }
    }
    gl.uniform4f(gl.getUniformLocation(drawProg, 'uMaskRect'), mr[0], mr[1], mr[2], mr[3]);
    gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, COUNT);

    // the scan sheet itself: present only while the measurement is in motion
    const sheetVisible = (state.sweeping && state.scanX < state.scanTarget) || (state.scanTarget < 0.999 && state.scanX >= state.scanTarget - 0.001 && state.scanX > 0.01);
    if(sheetVisible){
      gl.useProgram(sheetProg);
      gl.uniform1f(gl.getUniformLocation(sheetProg, 'uScanX'), state.scanX);
      gl.uniform2f(gl.getUniformLocation(sheetProg, 'uResolution'), canvas.width, canvas.height);
      gl.uniform3f(gl.getUniformLocation(sheetProg, 'uTeal'), teal[0], teal[1], teal[2]);
      gl.uniform1f(gl.getUniformLocation(sheetProg, 'uSheetAlpha'), dark ? 0.10 : 0.14);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    }

    if(reduced){ /* render one settled frame then stop sweeping */ }
  }

  // visibility-aware loop
  document.addEventListener('visibilitychange', () => {
    tabVisible = !document.hidden;
    if(tabVisible) last = performance.now();
  });
  if('IntersectionObserver' in window){
    new IntersectionObserver((entries) => { onscreen = entries[0].isIntersecting; }, { threshold: 0.01 }).observe(canvas);
  }
  raf = requestAnimationFrame(frame);

  // deterministic fast-forward — steps the sim n seconds in 60fps increments.
  // used by tests and capture pipelines; the render loop continues normally after
  function stepSeconds(n){
    const steps = Math.floor(n * 60);
    for(let i = 0; i < steps; i++){
      const dt = 1/60;
      state.time += dt;
      if(state.sweeping && state.scanX < state.scanTarget){
        state.scanX = Math.min(state.scanTarget, state.scanX + state.scanRate*dt);
        if(state.scanX >= state.scanTarget) state.sweeping = false;
      }
      gl.useProgram(simProg);
      gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texB, 0);
      gl.viewport(0, 0, TEX_SIZE, TEX_SIZE);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, texA);
      gl.uniform1i(gl.getUniformLocation(simProg, 'uPos'), 0);
      gl.uniform1i(gl.getUniformLocation(simProg, 'uTexSize'), TEX_SIZE);
      gl.uniform1f(gl.getUniformLocation(simProg, 'uDt'), dt);
      gl.uniform1f(gl.getUniformLocation(simProg, 'uTime'), state.time);
      gl.uniform1f(gl.getUniformLocation(simProg, 'uScanX'), state.scanX);
      gl.uniform1f(gl.getUniformLocation(simProg, 'uBias'), state.bias);
    gl.uniform1fv(gl.getUniformLocation(simProg, 'uDevs[0]'), state.devs);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uHasDays'), state.hasDays);
      gl.uniform1f(gl.getUniformLocation(simProg, 'uMerge'), state.merge);
      gl.uniform1f(gl.getUniformLocation(simProg, 'uDrift'), state.drift);
      gl.uniform1f(gl.getUniformLocation(simProg, 'uAspect'), canvas.width/Math.max(1, canvas.height));
      gl.uniform1f(gl.getUniformLocation(simProg, 'uBaseY'), opts.baseY != null ? opts.baseY : 0.5);
      gl.uniform1f(gl.getUniformLocation(simProg, 'uTurb'), opts.turbulence != null ? opts.turbulence : 1.0);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uHalt'), (!state.sweeping && state.scanX < 0.999) ? 1 : 0);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uSweeping'), state.sweeping ? 1 : 0);
      gl.uniform3f(gl.getUniformLocation(simProg, 'uPointer'), pointer.x, pointer.y, pointer.s);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      const tmp2 = texA; texA = texB; texB = tmp2;
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }

  // ——— verdict API ———
  const api = {
    gl,
    stepSeconds,
    debug(){ return { scanX: state.scanX, scanTarget: state.scanTarget, sweeping: state.sweeping,
      time: state.time, hasDays: state.hasDays, frozen: !!state.frozen, devs: Array.from(state.devs) }; },
    destroy(){ cancelAnimationFrame(raf); },
    // setVerdict(verdict, params): params = { bias (µg/m³), nDays }
    setVerdict(verdict, params){
      params = params || {};
      // bias normalisation: map µg/m³ gap onto stream units — 10 µg ≈ 0.09 field units, capped
      const biasNorm = Math.sign(params.bias || 1) * Math.min(0.16, Math.abs(params.bias || 0) * 0.009);
      const nDays = params.nDays != null ? params.nDays : 7;
      state.merge = 0; state.drift = 0; state.bias = Math.abs(biasNorm) < 0.012 ? 0.012*Math.sign(biasNorm||1) : biasNorm;
      // per-day evidence: signed daily gaps (sensor − reference, µg/m³) in scan order.
      // normalised with the same scale as the mean bias so the visual grammar is consistent
      state.hasDays = 0;
      if(params.days && params.days.length){
        const arr = new Float32Array(8);
        for(let i = 0; i < Math.min(7, params.days.length); i++){
          const d = params.days[i];
          // linear in the deviation — the weekend tear must dwarf the weekday
          // drift because it does. the scan now lives in its own strip with the
          // band at vertical centre, so the amplitude can carry the truth:
          // the corpus maximum (+64.5 µg/m³) renders inside the field WITHOUT
          // capping — Saturday and Sunday stay distinct, because they are. the
          // cap survives only as a safety net for future extremes: an
          // off-canvas stream reads as nothing, not as evidence
          arr[i] = d == null ? 0 : Math.sign(d) * Math.min(0.33, Math.abs(d) * 0.005);
        }
        state.devs = arr;
        state.hasDays = 1;
      }
      switch(verdict){
        case 'fit':
          state.merge = 1.0;
          state.scanTarget = 1.0;
          break;
        case 'unfit':
          state.merge = 0.0;
          state.scanTarget = 1.0;
          break;
        case 'drifting':
          state.drift = 1.0;
          state.scanTarget = 1.0;
          break;
        case 'insufficient_evidence':
          state.scanTarget = Math.max(0.2, Math.min(0.95, nDays/7));
          break;
        default: // unaudited — scan barely runs, air stays unmeasured
          state.scanTarget = 0.0;
      }
      // restart the sweep for the new evidence
      state.scanX = 0;
      state.sweeping = state.scanTarget > 0;
    },
  };
  return api;
}

window.mountScanField = mountScanField;
})();
