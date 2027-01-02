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
      ? { mote: '226,232,222', anchor: '#4ec8b8', paper: '#0d1210' }
      : { mote: '26,36,32', anchor: '#0E7C9E', paper: '#f6f2e9' };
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
      // ——— verdict grammar (docs/design/review-2027-01.md, D6) ———
      // motion encodes the verdict; it is never colour alone.
      mode: 'ring',          // ring=fit | tear=unfit | scan=insufficient | bend=drifting | drift=unaudited
      gap: 0.18,             // tear: stream separation, fraction of height — encode the bias here
      aperture: 0.62,        // scan: fraction of width the measurement covers — encode n_days/7 here
      material: 'solid',     // solid | wire — wire is the synthetic demo material, never evidence
      trails: true,          // verdict fields streak like air; ambient haze stays quiet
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
    var scanStart = mountTime;   // scan mode: the sweep begins at mount/update
    var tearOnset = mountTime;   // tear mode: order almost-forms, THEN rips

    function surfaceColor() {
      var el = host;
      while (el && el !== document.documentElement) {
        var bg = getComputedStyle(el).backgroundColor;
        var m = bg && bg.match(/rgba?\(([^)]+)\)/);
        if (m) {
          var parts = m[1].split(',').map(function (v) { return parseFloat(v); });
          if (parts.length === 3 || parts[3] > 0.9) return 'rgb(' + parts.slice(0, 3).map(Math.round).join(',') + ')';
        }
        el = el.parentElement;
      }
      return null;
    }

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

    // the torn stream: where the sensor disagrees with the monitor, half the
    // air belongs to a divergent curve. The separation is the bias made visible.
    function tornHomeFor(p, x) {
      // one coherent divergent stream, not a spray: narrow per-particle
      // variance, and the separation grows downstream of the reference —
      // the disagreement opens like a tear, widest after the anchor
      var t = Math.max(0, Math.min(1, x / W));
      var downstream = 0.55 + 0.45 * t;
      return homeFor(p, x) + H * options.gap * downstream *
        (0.85 + 0.15 * Math.sin(p.phase * 3.1));
    }

    // drifting shear: coherent at the left (earlier days), bending away at
    // the right — the error moving over time, as a gradient in the flow
    function bentHomeFor(p, x) {
      var t = Math.max(0, Math.min(1, x / W));
      var shear = t > 0.45 ? Math.pow((t - 0.45) / 0.55, 1.6) : 0;
      return homeFor(p, x) + shear * H * options.gap;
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
        var z = options.depth ? 0.45 + Math.random() * 1.25 : 1.0;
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
          side: Math.random() < 0.5 ? -1 : 1,   // tear: which stream this mote belongs to
          scanJit: Math.random(),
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
    var firstFrame = true;
    var cachedSurface = null;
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
      // trails: fade toward paper instead of clearing — the motion streaks,
      // reading as air rather than dust. the fade rate is frame-corrected too.
      ctx.globalAlpha = firstFrame || !options.trails ? 1 : 1 - Math.pow(0.84, dt * 60);
      if (options.trails) {
        if (!cachedSurface) cachedSurface = surfaceColor();
        ctx.fillStyle = cachedSurface || theme.paper;
        ctx.fillRect(0, 0, W, H);
      } else {
        ctx.clearRect(0, 0, W, H);
      }
      ctx.globalAlpha = 1;
      firstFrame = false;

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

        // ——— verdict grammar modes ———
        var hy = homeFor(p, p.x);
        var modeScale = 1;   // extra per-mode spring scaling
        if (options.mode === 'tear' && pstrength > 0) {
          // the tear lives inside the reference's reach: half the air answers
          // the monitor, half follows the sensor's divergent stream
          var reach2 = Math.exp(-Math.pow((p.x - pax) / (W * 0.24), 2));
          // smoothstep: decisive separation inside the domain, no gradient smear
          reach2 = reach2 * reach2 * (3 - 2 * reach2);
          // the drama: the formation holds unified for a breath, then rips —
          // a tear that was never whole is just noise; the loss of order is
          // the information
          var tearT = Math.max(0, Math.min(1, (now - tearOnset - 0.9) / 0.9));
          tearT = tearT * tearT * (3 - 2 * tearT);
          if (p.side > 0) {
            hy = hy + (tornHomeFor(p, p.x) - hy) * reach2 * tearT;
          }
        } else if (options.mode === 'bend') {
          hy = bentHomeFor(p, p.x);
        } else if (options.mode === 'scan') {
          // the scan sweeps once; behind it, partial order inside the aperture,
          // ahead of it the air stays unmeasured. Then the field rests.
          var elapsedScan = now - scanStart;
          var scanX = Math.min(1, elapsedScan / 1.6) * options.aperture * W;
          var inside = p.x < scanX;
          var restDamp = elapsedScan > 2.4 ? 0.25 : 1;
          modeScale = inside ? 0.55 * restDamp : 0.12;
        }

        // spring toward the filament — weak in the haze, vice-like at the reference
        var k = springK(p, pax, pstrength) * modeScale;
        var freedom = 1 / (1 + k * 0.35);
        p.vy += (hy - p.y) * k * dt * 3.2;

        // restless jitter, scaled by honest turbulence — mostly along the flow,
        // so filaments stay filaments; perpendicular noise only where free
        var turb = turbulence;
        if (options.mode === 'tear') {
          // the tear never settles: the streams tremble but hold their shape —
          // the disagreement is continuous, not chaotic
          turb = turbulence * (1 + axReach * 0.6);
        } else if (options.mode === 'scan') {
          var elapsed2 = now - scanStart;
          if (elapsed2 > 2.4) turb = turbulence * 0.15;   // measured and resting
        }
        p.jit += dt * (1.2 + turb);
        p.vx += Math.sin(p.jit * 1.7) * turb * 3.2 * dt * freedom * 1.4;
        p.vy += Math.cos(p.jit * 2.3) * turb * 1.6 * dt * freedom;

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

        var damp = Math.pow(0.94, dt * 60);
        p.vx *= damp; p.vy *= damp;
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
        if (options.material === 'wire') {
          // synthetic demo material: hollow motes, never solid tint —
          // not evidence, readable at a glance
          ctx.fill();
          ctx.globalAlpha = Math.min(1, alpha * 1.4);
          ctx.strokeStyle = ctx.fillStyle;
          ctx.lineWidth = 0.7;
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.r + 1.1, 0, Math.PI * 2);
          ctx.stroke();
        } else {
          ctx.fill();
        }
      }
      ctx.globalAlpha = 1;

      // scan mode: the aperture — a crisp boundary of what was measured,
      // drawn once the sweep lands. A microscope's field edge, not an error.
      if (options.mode === 'scan') {
        var elapsedA = now - scanStart;
        var sweepX = Math.min(1, elapsedA / 1.6) * options.aperture * W;
        if (elapsedA < 1.7) {
          // the sweep itself: one pass, then gone
          ctx.strokeStyle = tint;
          ctx.globalAlpha = 0.5;
          ctx.lineWidth = 1.2;
          ctx.beginPath();
          ctx.moveTo(sweepX, 0);
          ctx.lineTo(sweepX, H);
          ctx.stroke();
        } else {
          // the aperture boundary, settled and labelled by shape not colour
          ctx.strokeStyle = tint;
          ctx.globalAlpha = 0.55;
          ctx.lineWidth = 1.2;
          ctx.setLineDash([3, 4]);
          ctx.beginPath();
          ctx.moveTo(options.aperture * W, H * 0.08);
          ctx.lineTo(options.aperture * W, H * 0.92);
          ctx.stroke();
          ctx.setLineDash([]);
        }
        ctx.globalAlpha = 1;
      }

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
        if (options.mode === 'tear' && pstrength > 0 && p.side > 0) {
          var reach3 = Math.exp(-Math.pow((p.x - pax) / (W * 0.24), 2));
          reach3 = reach3 * reach3 * (3 - 2 * reach3);
          hy = hy + (tornHomeFor(p, p.x) - hy) * reach3;
        } else if (options.mode === 'bend') {
          hy = bentHomeFor(p, p.x);
        }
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
    listen(document, 'aeroloop:themechange', function () { cachedSurface = null; firstFrame = true; if (conserve) renderStatic(); });
    listen(document, 'visibilitychange', function () {
      if (document.hidden) stop(); else if (visible) start();
    });

    resize();
    start();

    return {
      host: host,
      canvas: canvas,
      update: function (newOpts) {
        var prevMode = options.mode;
        options = Object.assign(options, newOpts || {});
        // re-derive anchors from the merged options
        anchors = [];
        if (options.anchors && options.anchors.length) {
          anchors = options.anchors.map(function (a) {
            return { x: a.x, strength: a.strength || 0, tint: a.tint || null, delay: a.delay || 0 };
          }).sort(function (a, b) { return a.x - b.x; });
        } else if (options.anchorStrength > 0) {
          anchors = [{ x: options.anchorX, strength: options.anchorStrength, tint: options.anchorColor, delay: 0 }];
        }
        // particles keep their positions and velocities — the morph is the
        // formation tearing or gathering in place, not a new field
        for (var pi2 = 0; pi2 < particles.length; pi2++) {
          var pp = particles[pi2];
          if (anchors.length) {
            var best2 = 1e9, ai2 = -1;
            for (var a2 = 0; a2 < anchors.length; a2++) {
              var ad2 = Math.abs(pp.x / W - anchors[a2].x);
              if (ad2 < best2) { best2 = ad2; ai2 = a2; }
            }
            pp.anchor = ai2;
          } else {
            pp.anchor = -1;
          }
        }
        if (options.mode === 'scan' && prevMode !== 'scan') {
          scanStart = performance.now() / 1000;
        }
        if (options.mode === 'tear' && prevMode !== 'tear') {
          tearOnset = performance.now() / 1000;
        }
        if (conserve) renderStatic();
      },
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
      trails: false,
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
