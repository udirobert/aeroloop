(function () {
  'use strict';

  const api = { mode: 'boot', frames: 0, reducedMotion: false, webgl: false };
  window.__aeroloopAtmosphere = api;

  const body = document.body;
  if (!body) return;

  let host = document.querySelector('.air');
  if (!host) {
    host = document.createElement('div');
    host.className = 'air';
    host.setAttribute('aria-hidden', 'true');
    body.insertBefore(host, body.firstChild);
  }

  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const saveData = Boolean(navigator.connection && navigator.connection.saveData);
  const conserveMotion = reduceMotion || saveData;
  api.reducedMotion = reduceMotion;
  api.saveData = saveData;

  const canvas = document.createElement('canvas');
  canvas.setAttribute('aria-hidden', 'true');
  host.appendChild(canvas);

  const gl = canvas.getContext('webgl', {
    alpha: true,
    antialias: false,
    depth: false,
    stencil: false,
    preserveDrawingBuffer: false,
    powerPreference: 'low-power'
  });

  if (!gl) {
    api.mode = 'css-fallback';
    host.classList.add('air-fallback');
    return;
  }

  const vertexSource = `
    attribute vec2 a_position;
    void main() {
      gl_Position = vec4(a_position, 0.0, 1.0);
    }
  `;

  const fragmentSource = `
    precision mediump float;

    uniform vec2 u_resolution;
    uniform float u_time;
    uniform vec2 u_pointer;
    uniform float u_theme;
    uniform float u_scroll;

    float hash(vec2 p) {
      p = fract(p * vec2(123.34, 456.21));
      p += dot(p, p + 45.32);
      return fract(p.x * p.y);
    }

    float noise(vec2 p) {
      vec2 i = floor(p);
      vec2 f = fract(p);
      vec2 u = f * f * (3.0 - 2.0 * f);
      float a = hash(i);
      float b = hash(i + vec2(1.0, 0.0));
      float c = hash(i + vec2(0.0, 1.0));
      float d = hash(i + vec2(1.0, 1.0));
      return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
    }

    float fbm(vec2 p) {
      float value = 0.0;
      float amplitude = 0.5;
      mat2 rotate_scale = mat2(1.58, 1.18, -1.18, 1.58);
      for (int i = 0; i < 3; i++) {
        value += amplitude * noise(p);
        p = rotate_scale * p + vec2(8.3, 2.1);
        amplitude *= 0.52;
      }
      return value;
    }

    void main() {
      vec2 uv = gl_FragCoord.xy / u_resolution.xy;
      vec2 p = uv - 0.5;
      p.x *= u_resolution.x / u_resolution.y;

      float t = u_time;
      vec2 pointer = (u_pointer - 0.5) * 0.22;
      vec2 flow = vec2(t * 0.018, -t * 0.004);
      vec2 q = p * 1.52 + flow + pointer + vec2(0.0, u_scroll * 0.06);

      float warp = fbm(q * 1.65 + vec2(t * 0.012, -t * 0.009));
      float cloud = fbm(q * 1.18 + vec2(warp * 0.82, -warp * 0.35));
      float wisp_field = fbm(vec2(q.x * 1.4 + q.y * 2.2, q.y * 4.8 - t * 0.025) + warp * 0.28);
      float grains = noise(q * 17.0 + vec2(t * 0.04, -t * 0.015));
      vec2 particle_grid = q * 28.0 + vec2(-t * 0.32, t * 0.07);
      vec2 particle_cell = floor(particle_grid);
      vec2 particle_local = fract(particle_grid);
      float particle_seed = hash(particle_cell);
      vec2 particle_centre = 0.2 + 0.6 * vec2(
        hash(particle_cell + vec2(3.1, 7.7)),
        hash(particle_cell + vec2(9.2, 1.7))
      );
      float particle_dist = length(particle_local - particle_centre);
      float particulate = smoothstep(0.15, 0.025, particle_dist) * smoothstep(0.955, 0.995, particle_seed);

      float bank = smoothstep(0.56, 0.91, cloud);
      float ribbon = smoothstep(0.50, 0.66, wisp_field) * (1.0 - smoothstep(0.67, 0.90, wisp_field));
      float dust = smoothstep(0.78, 0.97, grains);
      float edge = 1.0 - smoothstep(0.22, 1.18, length(p));
      float top_fade = mix(0.72, 1.0, smoothstep(0.0, 0.9, uv.y));

      vec3 teal_light = vec3(0.055, 0.39, 0.50);
      vec3 violet_light = vec3(0.27, 0.24, 0.72);
      vec3 green_light = vec3(0.08, 0.40, 0.24);
      vec3 teal_dark = vec3(0.32, 0.72, 0.86);
      vec3 violet_dark = vec3(0.52, 0.46, 0.94);
      vec3 green_dark = vec3(0.34, 0.70, 0.50);

      float mix_amount = clamp(warp, 0.0, 1.0);
      vec3 teal = mix(teal_light, teal_dark, u_theme);
      vec3 violet = mix(violet_light, violet_dark, u_theme);
      vec3 green = mix(green_light, green_dark, u_theme);
      vec3 color = mix(teal, violet, mix_amount);
      color = mix(color, green, ribbon * 0.28);
      color += (grains - 0.5) * 0.055;
      color = mix(color, mix(vec3(0.04, 0.28, 0.34), vec3(0.62, 0.94, 1.0), u_theme), particulate * 0.62);

      float alpha = (bank * (0.15 + grains * 0.07) + ribbon * 0.095 + dust * 0.022 + particulate * 0.095) * edge * top_fade;
      alpha *= mix(0.84, 1.85, u_theme);

      gl_FragColor = vec4(color * alpha, alpha);
    }
  `;

  function compile(type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      gl.deleteShader(shader);
      return null;
    }
    return shader;
  }

  const vertexShader = compile(gl.VERTEX_SHADER, vertexSource);
  const fragmentShader = compile(gl.FRAGMENT_SHADER, fragmentSource);
  if (!vertexShader || !fragmentShader) {
    api.mode = 'css-fallback';
    host.classList.add('air-fallback');
    return;
  }

  const program = gl.createProgram();
  gl.attachShader(program, vertexShader);
  gl.attachShader(program, fragmentShader);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    api.mode = 'css-fallback';
    host.classList.add('air-fallback');
    return;
  }

  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([
    -1, -1,
     1, -1,
    -1,  1,
    -1,  1,
     1, -1,
     1,  1
  ]), gl.STATIC_DRAW);

  gl.useProgram(program);
  const positionLocation = gl.getAttribLocation(program, 'a_position');
  gl.enableVertexAttribArray(positionLocation);
  gl.vertexAttribPointer(positionLocation, 2, gl.FLOAT, false, 0, 0);

  const uniforms = {
    resolution: gl.getUniformLocation(program, 'u_resolution'),
    time: gl.getUniformLocation(program, 'u_time'),
    pointer: gl.getUniformLocation(program, 'u_pointer'),
    theme: gl.getUniformLocation(program, 'u_theme'),
    scroll: gl.getUniformLocation(program, 'u_scroll')
  };

  api.mode = 'webgl';
  api.webgl = true;
  host.classList.add('atmosphere-live');

  let width = 0;
  let height = 0;
  let pointerTarget = [0.5, 0.52];
  let pointer = [0.5, 0.52];
  let lastFrame = 0;
  let running = true;
  const started = performance.now();
  const frameInterval = innerWidth < 720 ? 66 : 50;

  function resize() {
    const cap = 1;
    const pixelRatio = Math.min(devicePixelRatio || 1, cap);
    const scale = (innerWidth < 720 ? 0.32 : 0.38) * pixelRatio;
    width = Math.max(2, Math.floor(innerWidth * scale));
    height = Math.max(2, Math.floor(innerHeight * scale));
    canvas.width = width;
    canvas.height = height;
    gl.viewport(0, 0, width, height);
  }

  function scrollRatio() {
    const range = Math.max(1, document.documentElement.scrollHeight - innerHeight);
    return Math.min(1, Math.max(0, scrollY / range));
  }

  function draw(now) {
    const elapsed = (now - started) / 1000;
    pointer[0] += (pointerTarget[0] - pointer[0]) * 0.035;
    pointer[1] += (pointerTarget[1] - pointer[1]) * 0.035;

    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform2f(uniforms.resolution, width, height);
    gl.uniform1f(uniforms.time, elapsed);
    gl.uniform2f(uniforms.pointer, pointer[0], pointer[1]);
    gl.uniform1f(uniforms.theme, body.dataset.theme === 'dark' ? 1 : 0);
    gl.uniform1f(uniforms.scroll, scrollRatio());
    gl.drawArrays(gl.TRIANGLES, 0, 6);
    api.frames += 1;
  }

  function frame(now) {
    if (!running) return;
    if (now - lastFrame >= frameInterval) {
      draw(now);
      lastFrame = now;
    }
    if (!conserveMotion) requestAnimationFrame(frame);
  }

  function resume() {
    if (running || conserveMotion) return;
    running = true;
    requestAnimationFrame(frame);
  }

  function pause() {
    running = false;
  }

  resize();
  draw(performance.now());

  if (!conserveMotion) {
    requestAnimationFrame(frame);
  }

  addEventListener('resize', () => {
    resize();
    if (conserveMotion) draw(performance.now());
  }, { passive: true });

  addEventListener('pointermove', event => {
    pointerTarget = [
      event.clientX / Math.max(1, innerWidth),
      1 - (event.clientY / Math.max(1, innerHeight))
    ];
  }, { passive: true });

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) pause(); else resume();
  });

  canvas.addEventListener('webglcontextlost', event => {
    event.preventDefault();
    api.mode = 'css-fallback';
    api.webgl = false;
    host.classList.remove('atmosphere-live');
    host.classList.add('air-fallback');
    pause();
  });
})();
