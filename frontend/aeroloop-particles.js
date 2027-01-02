/* AeroLoop particle medium — the single material the site is made of.
 *
 * PM2.5 and PM10 are particles suspended in air; measuring air quality is
 * estimating a continuous field from discrete particle observations. This
 * module renders that truth as the site's visual identity, in three densities
 * of one species:
 *
 *   ambient — sparse depth-layered haze behind every page: the unmeasured
 *             world, restless in proportion to the corpus's live raw error.
 *   field   — the homepage hero: dense, interactive, order resolving toward
 *             a reference anchor. Cursor is wind; watch what the reference holds.
 *   strip   — verdicts rendered as behaviour, not colour: formation where
 *             verified, partial order where ingredients exist, haze where
 *             nothing is verified yet.
 *
 * No dependencies. Respects prefers-reduced-motion (static formation).
 * Pauses offscreen and when hidden. Pure canvas 2D.
 */
(function () {
  'use strict';

  var reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  var saveData = Boolean(navigator.connection && navigator.connection.saveData);
  var conserve = reduced || saveData;

  // one fetch for the whole page: restlessness scales with the mean raw MAE
  // of the latest sensor audits — calm air when the corpus is clean
  var turbulencePromise = null;
  function liveTurbulence(dataUrl) {
    if (!turbulencePromise) {
      turbulencePromise = fetch(dataUrl).then(function (r) { return r.ok ? r.json() : []; }).then(function (rows) {
        var maes = rows.map(function (a) { return (a.score && a.score.mae_raw) || 0; }).filter(function (v) { return v > 0; });
        if (!maes.length) return 1.0;
        var mean = maes.reduce(function (s, v) { return s + v; }, 0) / maes.length;
        // MAE of ~2 µg/m³ is calm air; ~12 is genuinely restless
        return Math.max(0.6, Math.min(2.2, mean / 5));
      }).catch(function () { return 1.0; });
    }
    return turbulencePromise;
  }

  function ink() {
    var dark = document.body.dataset.theme === 'dark';
    return dark
      ? { mote: '226,232,222', anchor: '#4ec8b8' }
      : { mote: '26,36,32', anchor: '#0E7C9E' };
  }

  function mount(host, opts) {
    var options = Object.assign({
      density: 2.6,          // particles per 1000 px²
      maxParticles: 900,
      rows: 0,               // 0 = auto from height
      anchorX: 0.78,         // reference anchor, fraction of width
      anchorY: 0.5,
      anchorStrength: 1.0,   // 0 = no reference: pure unverified haze
      orderProfile: 'ramp',  // 'ramp': haze-left → order-right | 'peak': centred on anchor
      interactive: true,
      driftScale: 1.0,
      alphaScale: 1.0,
      depth: false,          // depth-layered parallax volume (ambient)
      anchorColor: null,     // verdict strips tint the reference by status
      frameInterval: 0,      // ms throttle; 0 = every frame
      dataUrl: '/sensor-trust?species=PM25',
    }, opts || {});

    // normalize references: one anchor (legacy hero/strip usage) or many —
    // a registry of references, each with its own strength, tint and the
    // moment its formation snaps in. strength 0 = unresolved: haze.
    var anchors = [];
    if (options.anchors && options.anchors.length) {
      anchors = options.anchors.map(function (a) {
        return { x: a.x, strength: a.strength || 0, tint: a.tint || null, delay: a.delay || 0 };
      }).sort(function (a, b) { return a.x - b.x; });
    } else if (options.anchorStrength > 0) {
      anchors = [{ x: options.anchorX, strength: options.anchorStrength, tint: options.anchorColor, delay: 0 }];
    }
    var mountTime = performance.now() / 1000;

    var canvas = document.createElement('canvas');
    canvas.setAttribute('aria-hidden', 'true');
    canvas.style.display = 'block';
    canvas.style.width = '100%';
    canvas.style.height = '100%';
    host.appendChild(canvas);
    var ctx = canvas.getContext('2d');

    var W = 0, H = 0, dpr = 1;
    var particles = [];
    var turbulence = 1.0;
    var running = false, rafId = 0, visible = true, destroyed = false;
    var lastFrame = 0;
    var pointer = { x: -9999, y: -9999, vx: 0, vy: 0, active: false };
    var gust = null;

    function resize() {
      var rect = host.getBoundingClientRect();
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      W = Math.max(1, Math.round(rect.width));
      H = Math.max(1, Math.round(rect.height));
      canvas.width = W * dpr;
      canvas.height = H * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      seed();
    }

    // flow-line homes: parametric curves echoing drifting air streams
    function homeFor(p, x) {
      var t = x / W;
      return p.baseY + p.amp * Math.sin(t * p.freq * Math.PI * 2 + p.phase);
    }

    function seed() {
      particles = [];
      var n = Math.min(options.maxParticles, Math.round(W * H / 1000 * options.density));
      var rows = options.rows || Math.max(2, Math.min(8, Math.round(H / 90)));
      var rowCurves = [];
      for (var r = 0; r < rows; r++) {
        rowCurves.push({
          amp: H * (0.04 + Math.random() * 0.03),
          freq: 0.7 + Math.random() * 0.5,
          phase: Math.random() * Math.PI * 2,
        });
      }
      for (var i = 0; i < n; i++) {
        var row = i % rows;
        var rc = rowCurves[row];
        // rows spread edge to edge with a small margin; slight per-particle jitter
        var baseY = H * ((row + 0.5) / rows) + (Math.random() - 0.5) * H * (0.5 / rows);
        var x = Math.random() * W;
        var z = options.depth ? 0.35 + Math.random() * 0.65 : 1.0;
        var ai = -1;
        if (anchors.length) {
          var best = 1e9;
          for (var a = 0; a < anchors.length; a++) {
            var adist = Math.abs(x / W - anchors[a].x);
            if (adist < best) { best = adist; ai = a; }
          }
        }
        var p = {
          x: x, y: 0, vx: 0, vy: 0,
          anchor: ai,
          baseY: baseY,
          amp: rc.amp,
          freq: rc.freq,
          phase: rc.phase + (Math.random() - 0.5) * 0.14,
          drift: (7 + Math.random() * 8) * options.driftScale * z,
          r: (0.9 + Math.random() * 1.2) * z,
          z: z,
          jit: Math.random() * Math.PI * 2,
        };
        p.y = homeFor(p, x);
        particles.push(p);
      }
    }

    // the snap: a reference's formation strength ramps in over ~1.1s after
    // its delay — truth landing made visible. Reduced-motion skips it via
    // the static renderer, which draws the resolved state directly.
    function effStrength(a, now) {
      if (!a || a.strength <= 0) return 0;
      var elapsed = now - mountTime - a.delay;
      if (elapsed <= 0) return 0;
      var tt = Math.min(1, elapsed / 1.1);
      return a.strength * (tt * tt * (3 - 2 * tt));
    }

    function anchorOf(p) {
      return p.anchor >= 0 ? anchors[p.anchor] : null;
    }

    function springK(p, ax, strength) {
      // order resolves toward the reference: stiffness rises along x and peaks
      // at the anchor ('ramp'), or falls off symmetrically around it ('peak').
      // strength scales the whole effect — zero means unverified haze.
      if (strength <= 0) return 0.35;
      var t = Math.max(0, Math.min(1, p.x / W));
      var d = Math.abs(p.x - ax) / W;
      var peak = 14.0 * Math.exp(-d * d * 22);
      var ramp = options.orderProfile === 'ramp'
        ? Math.pow(Math.max(0, Math.min(1, t / (ax / W))), 2.2) * 3.2
        : 0;
      return 0.35 + (ramp + peak) * strength;
    }

    var last = 0;
    function frame(ts) {
      if (!running || destroyed) return;
      if (options.frameInterval && ts - lastFrame < options.frameInterval) {
        rafId = requestAnimationFrame(frame);
        return;
      }
      lastFrame = ts;
      var dt = Math.min(0.05, (ts - last) / 1000 || 0.016);
      last = ts;
      var theme = ink();
      var tint = (typeof options.anchorColor === 'function' ? options.anchorColor() : options.anchorColor) || theme.anchor;
      ctx.clearRect(0, 0, W, H);

      var ax = W * options.anchorX, ay = H * options.anchorY;
      pointer.vx *= 0.9; pointer.vy = pointer.vy * 0.9;
      var now = ts / 1000;

      for (var pi = 0; pi < particles.length; pi++) {
        var p = particles[pi];
        var pa = anchorOf(p);
        var pax = pa ? pa.x * W : ax;
        var pstrength = effStrength(pa, now);
        // ambient drift along the flow line — but the reference holds what it
        // has verified: drift slows to near-zero inside the anchor's reach
        var axReach = pstrength > 0
          ? Math.exp(-Math.pow((p.x - pax) / (W * 0.07), 2)) * pstrength
          : 0;
        p.x += p.drift * dt * (1 - axReach * 0.85);
        if (p.x > W + 8) { p.x = -8; p.vx = 0; }

        var hy = homeFor(p, p.x);

        // spring toward the filament — weak in the haze, vice-like at the reference
        var k = springK(p, pax, pstrength);
        var freedom = 1 / (1 + k * 0.35);
        p.vy += (hy - p.y) * k * dt * 3.2;

        // restless jitter, scaled by honest turbulence — mostly along the flow,
        // so filaments stay filaments; perpendicular noise only where free
        p.jit += dt * (1.2 + turbulence);
        p.vx += Math.sin(p.jit * 1.7) * turbulence * 3.2 * dt * freedom * 1.4;
        p.vy += Math.cos(p.jit * 2.3) * turbulence * 1.6 * dt * freedom;

        // wind from pointer
        if (options.interactive && pointer.active) {
          var dx = p.x - pointer.x, dy = p.y - pointer.y;
          var d2 = dx * dx + dy * dy;
          var radius = 110;
          if (d2 < radius * radius && d2 > 1) {
            var d = Math.sqrt(d2);
            var f = (1 - d / radius) * 430 * dt;
            p.vx += (dx / d) * f + pointer.vx * dt * (1 - d / radius) * 34;
            p.vy += (dy / d) * f + pointer.vy * dt * (1 - d / radius) * 34;
          }
        }

        // gust burst — a click scattering, then the formation re-proves itself
        if (gust) {
          var age = now - gust.t;
          if (age < 1.4) {
            var gdx = p.x - gust.x, gdy = p.y - gust.y;
            var gd2 = gdx * gdx + gdy * gdy;
            var gradius = 170;
            if (gd2 < gradius * gradius && gd2 > 1) {
              var gd = Math.sqrt(gd2);
              var gf = (1 - gd / gradius) * (1 - age / 1.4) * 420 * dt;
              p.vx += (gdx / gd) * gf;
              p.vy += (gdy / gd) * gf;
            }
          } else gust = null;
        }

        p.vx *= 0.94; p.vy *= 0.94;
        p.x += p.vx * dt; p.y += p.vy * dt;

        // draw: particles near their reference take its tint — verified.
        // in a multi-anchor field each reference may carry its own verdict colour
        var nearness = pstrength > 0
          ? Math.exp(-Math.pow((p.x - pax) / (W * 0.09), 2)) *
            Math.exp(-Math.pow((p.y - ay) / (H * 0.5), 2)) * pstrength
          : 0;
        var alpha = (0.28 + nearness * 0.5) * options.alphaScale * (0.55 + p.z * 0.45);
        if (nearness > 0.22) {
          var atint = pa && pa.tint
            ? (typeof pa.tint === 'function' ? pa.tint() : pa.tint)
            : tint;
          ctx.fillStyle = atint;
          ctx.globalAlpha = alpha;
        } else {
          ctx.fillStyle = 'rgba(' + theme.mote + ',1)';
          ctx.globalAlpha = alpha * 0.8;
        }
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;

      // the references themselves: quiet rings, fixed points of truth
      for (var ri = 0; ri < anchors.length; ri++) {
        var ra = anchors[ri];
        var rs = effStrength(ra, now);
        if (rs <= 0.3) continue;
        var rtint = ra.tint
          ? (typeof ra.tint === 'function' ? ra.tint() : ra.tint)
          : tint;
        ctx.strokeStyle = rtint;
        ctx.globalAlpha = 0.55 * options.alphaScale * Math.min(1, rs);
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.arc(ra.x * W, ay, 7 + Math.sin(now * 1.8) * 1.2, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;

      rafId = requestAnimationFrame(frame);
    }

    function renderStatic() {
      // reduced motion: one honest formation, no animation
      var theme = ink();
      var staticTint = (typeof options.anchorColor === 'function' ? options.anchorColor() : options.anchorColor) || theme.anchor;
      ctx.clearRect(0, 0, W, H);
      var ax = W * options.anchorX;
      for (var pi = 0; pi < particles.length; pi++) {
        var p = particles[pi];
        var pa = anchorOf(p);
        var pax = pa ? pa.x * W : ax;
        var pstrength = pa ? pa.strength : 0;
        var hy = homeFor(p, p.x);
        var nearness = pstrength > 0
          ? Math.exp(-Math.pow((p.x - pax) / (W * 0.09), 2)) * pstrength
          : 0;
        var ptint = pa && pa.tint
          ? (typeof pa.tint === 'function' ? pa.tint() : pa.tint)
          : staticTint;
        ctx.fillStyle = nearness > 0.22 ? ptint : 'rgba(' + theme.mote + ',1)';
        ctx.globalAlpha = (0.3 + nearness * 0.4) * options.alphaScale;
        ctx.beginPath();
        ctx.arc(p.x, hy, p.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    }

    function start() {
      if (destroyed) return;
      if (conserve) { renderStatic(); return; }
      if (running || !visible) return;
      running = true;
      last = performance.now();
      rafId = requestAnimationFrame(frame);
    }
    function stop() {
      running = false;
      cancelAnimationFrame(rafId);
    }

    if (options.dataUrl) {
      liveTurbulence(options.dataUrl).then(function (t) { turbulence = t; });
    }

    var removeListeners = [];
    function listen(el, ev, fn, opts2) {
      el.addEventListener(ev, fn, opts2);
      removeListeners.push(function () { el.removeEventListener(ev, fn, opts2); });
    }

    if (options.interactive && !conserve) {
      var lastPx = 0, lastPy = 0;
      listen(host, 'pointermove', function (e) {
        var rect = host.getBoundingClientRect();
        var x = e.clientX - rect.left, y = e.clientY - rect.top;
        pointer.vx = x - lastPx; pointer.vy = y - lastPy;
        lastPx = x; lastPy = y;
        pointer.x = x; pointer.y = y; pointer.active = true;
      }, { passive: true });
      listen(host, 'pointerleave', function () { pointer.active = false; pointer.x = -9999; }, { passive: true });
      listen(host, 'pointerdown', function (e) {
        var rect = host.getBoundingClientRect();
        gust = { x: e.clientX - rect.left, y: e.clientY - rect.top, t: performance.now() / 1000 };
      }, { passive: true });
    }

    var ro = new ResizeObserver(function () { resize(); if (conserve) renderStatic(); });
    ro.observe(host);
    var io = new IntersectionObserver(function (entries) {
      visible = entries[0].isIntersecting;
      if (visible) start(); else stop();
    });
    io.observe(host);
    listen(document, 'aeroloop:themechange', function () { if (conserve) renderStatic(); });
    listen(document, 'visibilitychange', function () {
      if (document.hidden) stop(); else if (visible) start();
    });

    resize();
    start();

    return {
      host: host,
      canvas: canvas,
      destroy: function () {
        destroyed = true;
        stop();
        ro.disconnect();
        io.disconnect();
        removeListeners.forEach(function (fn) { fn(); });
        if (canvas.parentNode) canvas.parentNode.removeChild(canvas);
      },
    };
  }

  window.__aeroloopParticles = { mount: mount };

  // ——— auto-mount: the ambient air of the site ———
  // sparse depth-layered haze behind every page. The unmeasured world is
  // restless in proportion to live raw error; there is no anchor here,
  // because most of the world has no reference yet — that is the honest state.
  function mountAmbient() {
    var host = document.querySelector('.air');
    if (!host) {
      host = document.createElement('div');
      host.className = 'air';
      host.setAttribute('aria-hidden', 'true');
      document.body.insertBefore(host, document.body.firstChild);
    }
    mount(host, {
      density: innerWidth < 720 ? 0.16 : 0.3,
      maxParticles: 420,
      anchorStrength: 0,
      interactive: false,
      driftScale: 0.55,
      alphaScale: 0.5,
      depth: true,
      frameInterval: 33,
    });
  }

  // ——— auto-mount: declared fields (the homepage hero) ———
  // mounts are exposed so a page can destroy and re-mount them with new
  // parameters — the verdict grammar drives the field from the evidence
  function mountDeclared() {
    window.__aeroloopParticles.declared = [];
    document.querySelectorAll('[data-proof-particles]').forEach(function (el) {
      var inst = mount(el, el.dataset.proofParticles ? JSON.parse(el.dataset.proofParticles) : {});
      window.__aeroloopParticles.declared.push({ host: el, instance: inst });
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { mountAmbient(); mountDeclared(); });
  } else {
    mountAmbient();
    mountDeclared();
  }
})();
