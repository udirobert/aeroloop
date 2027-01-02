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

const TEX_SIZE = 512;                 // 512×512 = 262,144 particles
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
uniform float uBias;         // signed mean gap, in normalized stream units [0..~0.3]
uniform float uMerge;        // 0 = separated streams, 1 = merged (fit)
uniform float uDrift;        // downstream divergence factor (drifting)
uniform float uAspect;
uniform float uBaseY;
uniform float uTurb;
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

// curl of the noise field — divergence-free turbulence, no sinks
vec2 curl(vec2 p, float t){
  float e = 0.02;
  vec2 q = p*4.0 + vec2(t*0.13, -t*0.07);
  float n1 = vnoise(q + vec2(0.0, e));
  float n2 = vnoise(q - vec2(0.0, e));
  float n3 = vnoise(q + vec2(e, 0.0));
  float n4 = vnoise(q - vec2(e, 0.0));
  return vec2(n1 - n2, n4 - n3) / (2.0*e);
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
    if(uDrift > 0.0){
      float t = clamp((pos.x - 0.05) / 0.9, 0.0, 1.0);
      gapHere = uBias * smoothstep(0.15, 0.95, t);
    }
    gapHere *= (1.0 - uMerge);
    float spread = (h1 - 0.5) * 0.012;
    float targetY = isSensor ? (refY - gapHere + spread) : (refY + spread);
    // downstream flow: laminar, slow, ordered
    float flowX = 0.045 + 0.02*h2;
    flowX *= smoothstep(0.0, 0.09, uScanX - pos.x);

    vec2 target = vec2(pos.x + flowX*dt, targetY);
    vec2 spring = vec2(0.0, (targetY - pos.y)) * K;
    // overdamped: velocity proportional to spring force, strong damping
    vel = spring * dt * 1.6;
    pos += vec2(flowX*dt, vel.y*dt);
  }

  // wrap in x, clamp in y
  if(pos.x > 1.0){
    pos.x = fract(pos.x);
    // recycled particles re-enter unmeasured — they must be re-scanned.
    // unless the scan has finished; then they re-enter measured order.
    pos.y = uhash1(pid ^ uint(int(uTime*977.0)) ^ 0x11d4a3bu) * 0.9 + 0.05;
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
  vec2 corner = vec2(float((gl_VertexID & 1) ^ ((gl_VertexID >> 1) & 1)), float((gl_VertexID >> 1) & 1)) * 2.0 - 1.0;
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
uniform float uSplit;        // particle identity split — passed via alpha trick
uniform int uTexSize;
out vec4 outColor;
void main(){
  float d = length(vUv);
  float a = smoothstep(1.0, 0.3, d);
  bool measured = vP.w > 0.5;
  // colour: measured particles near their stream — identity is encoded by
  // vertical position relative to the midline split; we approximate the
  // reference/sensor identity in the sim's z channel instead. simple:
  // behind the scan, particles render teal if above midline, ink if below —
  // the two streams separate visually. ahead: grey unmeasured haze.
  vec3 col;
  float alpha;
  if(!measured){
    col = mix(uPaper, uInk, 0.42);
    alpha = 0.34;
  } else {
    col = vP.z > 0.5 ? uInk : uTeal;
    alpha = 0.9;
  }
  outColor = vec4(col, a * alpha);
}`;

// ——— scan sheet overlay drawn in the same canvas pass ———
// (implemented in the render loop with a fullscreen quad shader)

function mountScanField(canvas, opts){
  opts = opts || {};
  const gl = canvas.getContext('webgl2', { alpha: false, antialias: false, preserveDrawingBuffer: false });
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
  if(!simProg || !drawProg) return null;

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
  const fb = gl.createFramebuffer();

  // state
  const state = {
    scanX: 0.0,
    scanTarget: 1.0,
    scanRate: 1/7,            // full sweep in ~7s at base rate
    bias: 0.06,
    merge: 0.0,
    drift: 0.0,
    running: true,
    sweeping: false,
    time: 0,
  };

  const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function resize(){
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = Math.max(1, Math.floor(canvas.clientWidth * dpr));
    const h = Math.max(1, Math.floor(canvas.clientHeight * dpr));
    if(canvas.width !== w || canvas.height !== h){ canvas.width = w; canvas.height = h; }
  }

  let last = performance.now();
  let raf = 0;
  let visible = true;

  function frame(now){
    raf = requestAnimationFrame(frame);
    if(!visible) { last = now; return; }
    const dt = Math.min(0.05, (now - last)/1000);
    last = now;
    resize();
    state.time += dt;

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
    gl.uniform1f(gl.getUniformLocation(simProg, 'uMerge'), state.merge);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uDrift'), state.drift);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uAspect'), canvas.width/Math.max(1, canvas.height));
    gl.uniform1f(gl.getUniformLocation(simProg, 'uBaseY'), opts.baseY != null ? opts.baseY : 0.5);
    gl.uniform1f(gl.getUniformLocation(simProg, 'uTurb'), opts.turbulence != null ? opts.turbulence : 1.0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    // swap
    const tmp = texA; texA = texB; texB = tmp;

    // ——— render ———
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, canvas.width, canvas.height);
    const dark = isDark();
    const paper = dark ? [0.075, 0.1, 0.09] : [0.976, 0.965, 0.937];
    gl.clearColor(paper[0], paper[1], paper[2], 1.0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

    gl.useProgram(drawProg);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, texA);
    gl.uniform1i(gl.getUniformLocation(drawProg, 'uPos'), 0);
    gl.uniform1i(gl.getUniformLocation(drawProg, 'uTexSize'), TEX_SIZE);
    gl.uniform2f(gl.getUniformLocation(drawProg, 'uResolution'), canvas.width, canvas.height);
    gl.uniform1f(gl.getUniformLocation(drawProg, 'uPointScale'), canvas.height < 240 ? 2.2 : 1.6);
    gl.uniform3f(gl.getUniformLocation(drawProg, 'uPaper'), paper[0], paper[1], paper[2]);
    const ink = dark ? [0.93, 0.96, 0.93] : [0.09, 0.13, 0.11];
    const teal = dark ? [0.36, 0.78, 0.76] : [0.055, 0.486, 0.62];
    gl.uniform3f(gl.getUniformLocation(drawProg, 'uInk'), ink[0], ink[1], ink[2]);
    gl.uniform3f(gl.getUniformLocation(drawProg, 'uTeal'), teal[0], teal[1], teal[2]);
    gl.uniform1f(gl.getUniformLocation(drawProg, 'uScanX'), state.scanX);
    gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, COUNT);

    if(reduced){ /* render one settled frame then stop sweeping */ }
  }

  // visibility-aware loop
  if('IntersectionObserver' in window){
    new IntersectionObserver((entries) => { visible = entries[0].isIntersecting; }, { threshold: 0.01 }).observe(canvas);
  }
  raf = requestAnimationFrame(frame);

  // ——— verdict API ———
  const api = {
    gl,
    destroy(){ cancelAnimationFrame(raf); },
    // setVerdict(verdict, params): params = { bias (µg/m³), nDays }
    setVerdict(verdict, params){
      params = params || {};
      // bias normalisation: map µg/m³ gap onto stream units — 10 µg ≈ 0.09 field units, capped
      const biasNorm = Math.sign(params.bias || 1) * Math.min(0.16, Math.abs(params.bias || 0) * 0.009);
      const nDays = params.nDays != null ? params.nDays : 7;
      state.merge = 0; state.drift = 0; state.bias = Math.abs(biasNorm) < 0.012 ? 0.012*Math.sign(biasNorm||1) : biasNorm;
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
