/* AeroLoop proof particles — the product thesis as a tactile field.
 *
 * Particles drift along invisible flow lines. A reference anchor sits in the
 * field; the closer a particle's home is to the anchor, the stronger its
 * spring — so order emerges near the reference and chaos persists far from
 * it. Cursor and touch are wind: disturb the field and watch the verified
 * particles snap back into formation while the rest wander.
 *
 * The restlessness is honest: baseline turbulence scales with the mean raw
 * error of the latest sensor audits (fetched live, graceful fallback).
 *
 * No dependencies. Respects prefers-reduced-motion (renders one static
 * formation). Pauses offscreen. Pure canvas 2D.
 */
(function () {
  'use strict';

  function mount(host, opts) {
    const options = Object.assign({
      anchorX: 0.78,        // reference anchor, fraction of width
      anchorY: 0.5,
      density: 2.6,         // particles per 1000 px²
      maxParticles: 900,
      dataUrl: '/sensor-trust?species=PM25',
      interactive: true,
    }, opts || {});

    const canvas = document.createElement('canvas');
    canvas.setAttribute('aria-hidden', 'true');
    canvas.style.display = 'block';
    canvas.style.width = '100%';
    canvas.style.height = '100%';
    host.appendChild(canvas);
    const ctx = canvas.getContext('2d');

    let W = 0, H = 0, dpr = 1;
    let particles = [];
    let rowCurves = [];
    let turbulence = 1.0;   // scaled by live audit error when available
    let running = false, rafId = 0, visible = true;
    let pointer = { x: -9999, y: -9999, vx: 0, vy: 0, active: false };
    let gust = null;        // click/tap burst: {x, y, t}

    const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

    function themeInk() {
      const dark = document.body.dataset.theme === 'dark';
      return dark
        ? { mote: '226,232,222', anchor: '#4ec8b8', plumeAlpha: 0.05 }
        : { mote: '26,36,32', anchor: '#0E7C9E', plumeAlpha: 0.07 };
    }

    function resize() {
      const rect = host.getBoundingClientRect();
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
      const t = x / W;
      return p.baseY + p.amp * Math.sin(t * p.freq * Math.PI * 2 + p.phase);
    }

    function seed() {
      rowCurves = Array.from({ length: 6 }, () => ({
        amp: H * (0.04 + Math.random() * 0.03),
        freq: 0.7 + Math.random() * 0.5,
        phase: Math.random() * Math.PI * 2,
      }));
      particles = [];
      const n = Math.min(options.maxParticles, Math.round(W * H / 1000 * options.density));
      const rows = 6;
      for (let i = 0; i < n; i++) {
        const row = i % rows;
        const x = Math.random() * W;
        // filaments: rows share baseY tightly so lines read as lines;
        // per-row shared curve params keep each filament coherent
        const rowCurve = rowCurves[row];
        const baseY = H * (0.14 + row * 0.145) + (Math.random() - 0.5) * H * 0.018;
        const p = {
          x, y: 0, vx: 0, vy: 0,
          baseY,
          amp: rowCurve.amp,
          freq: rowCurve.freq,
          phase: rowCurve.phase + (Math.random() - 0.5) * 0.14,
          drift: 7 + Math.random() * 8,     // px/s along x
          r: 0.9 + Math.random() * 1.2,
          jit: Math.random() * Math.PI * 2, // jitter phase
        };
        p.y = homeFor(p, x);
        particles.push(p);
      }
    }

    function springK(p, ax) {
      // order resolves toward the reference: stiffness rises along x and
      // peaks at the anchor. Left of the field is haze; at the reference,
      // filaments hold formation — the thesis in one gradient.
      const t = p.x / W;
      const ramp = Math.pow(Math.max(0, Math.min(1, t / (ax / W))), 2.2);
      const d = Math.abs(p.x - ax) / W;
      const peak = 14.0 * Math.exp(-d * d * 22);
      return 0.35 + 3.2 * ramp + peak;
    }

    let last = 0;
    function frame(ts) {
      if (!running) return;
      const dt = Math.min(0.05, (ts - last) / 1000 || 0.016);
      last = ts;
      const ink = themeInk();
      ctx.clearRect(0, 0, W, H);

      const ax = W * options.anchorX, ay = H * options.anchorY;

      // pointer wind velocity decay
      pointer.vx *= 0.9; pointer.vy *= 0.9;
      const now = ts / 1000;

      for (const p of particles) {
        // ambient drift along the flow line — but the reference holds what it
        // has verified: drift slows to near-zero inside the anchor's reach
        const axReach = Math.exp(-Math.pow((p.x - ax) / (W * 0.07), 2));
        p.x += p.drift * dt * (1 - axReach * 0.85);
        if (p.x > W + 8) { p.x = -8; p.vx = 0; }

        const hx = p.x;
        const hy = homeFor(p, hx);

        // spring toward the filament — weak in the haze, vice-like at the reference
        const k = springK(p, ax);
        const freedom = 1 / (1 + k * 0.35);   // how much this particle may wander
        p.vy += (hy - p.y) * k * dt * 3.2;

        // restless jitter, scaled by honest turbulence — mostly along the flow,
        // so filaments stay filaments; perpendicular noise only where free
        p.jit += dt * (1.2 + turbulence);
        p.vx += Math.sin(p.jit * 1.7) * turbulence * 3.2 * dt * freedom * 1.4;
        p.vy += Math.cos(p.jit * 2.3) * turbulence * 1.6 * dt * freedom;

        // wind from pointer
        if (options.interactive && pointer.active) {
          const dx = p.x - pointer.x, dy = p.y - pointer.y;
          const d2 = dx * dx + dy * dy;
          const radius = 110;
          if (d2 < radius * radius && d2 > 1) {
            const d = Math.sqrt(d2);
            const f = (1 - d / radius) * 430 * dt;
            p.vx += (dx / d) * f + pointer.vx * dt * (1 - d / radius) * 34;
            p.vy += (dy / d) * f + pointer.vy * dt * (1 - d / radius) * 34;
          }
        }

        // gust burst — a click scattering, then the formation re-proves itself
        if (gust) {
          const age = now - gust.t;
          if (age < 1.4) {
            const dx = p.x - gust.x, dy = p.y - gust.y;
            const d2 = dx * dx + dy * dy;
            const radius = 170;
            if (d2 < radius * radius && d2 > 1) {
              const d = Math.sqrt(d2);
              const f = (1 - d / radius) * (1 - age / 1.4) * 420 * dt;
              p.vx += (dx / d) * f;
              p.vy += (dy / d) * f;
            }
          } else gust = null;
        }

        // damping & integrate
        p.vx *= 0.94; p.vy *= 0.94;
        p.x += p.vx * dt; p.y += p.vy * dt;

        // draw: particles near the anchor take the reference tint — verified
        const nearness = Math.exp(-Math.pow((p.x - ax) / (W * 0.09), 2)) *
                         Math.exp(-Math.pow((p.y - ay) / (H * 0.5), 2));
        const alpha = 0.28 + nearness * 0.5;
        if (nearness > 0.22) {
          ctx.fillStyle = ink.anchor;
          ctx.globalAlpha = alpha;
        } else {
          ctx.fillStyle = `rgba(${ink.mote},1)`;
          ctx.globalAlpha = alpha * 0.8;
        }
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;

      // the reference anchor itself: a quiet ring, the fixed point of truth
      ctx.strokeStyle = ink.anchor;
      ctx.globalAlpha = 0.55;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.arc(ax, ay, 7 + Math.sin(now * 1.8) * 1.2, 0, Math.PI * 2);
      ctx.stroke();
      ctx.globalAlpha = 1;

      rafId = requestAnimationFrame(frame);
    }

    function renderStatic() {
      // reduced motion: one honest formation, no animation
      const ink = themeInk();
      ctx.clearRect(0, 0, W, H);
      const ax = W * options.anchorX;
      for (const p of particles) {
        const hy = homeFor(p, p.x);
        const nearness = Math.exp(-Math.pow((p.x - ax) / (W * 0.09), 2));
        ctx.fillStyle = nearness > 0.22 ? ink.anchor : `rgba(${ink.mote},1)`;
        ctx.globalAlpha = 0.3 + nearness * 0.4;
        ctx.beginPath();
        ctx.arc(p.x, hy, p.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    }

    function start() {
      if (reduced) { renderStatic(); return; }
      if (running || !visible) return;
      running = true;
      last = performance.now();
      rafId = requestAnimationFrame(frame);
    }
    function stop() {
      running = false;
      cancelAnimationFrame(rafId);
    }

    // live turbulence: mean raw MAE of the latest audits, normalised — the
    // field's restlessness is the corpus's real, current raw error
    if (options.dataUrl) {
      fetch(options.dataUrl).then(r => r.ok ? r.json() : []).then(rows => {
        const maes = rows.map(a => (a.score && a.score.mae_raw) || 0).filter(v => v > 0);
        if (!maes.length) return;
        const mean = maes.reduce((s, v) => s + v, 0) / maes.length;
        // MAE of ~2 µg/m³ is calm air; ~12 is genuinely restless
        turbulence = Math.max(0.6, Math.min(2.2, mean / 5));
      }).catch(() => {});
    }

    if (options.interactive) {
      let lastPx = 0, lastPy = 0;
      host.addEventListener('pointermove', (e) => {
        const rect = host.getBoundingClientRect();
        const x = e.clientX - rect.left, y = e.clientY - rect.top;
        pointer.vx = x - lastPx; pointer.vy = y - lastPy;
        lastPx = x; lastPy = y;
        pointer.x = x; pointer.y = y; pointer.active = true;
      }, { passive: true });
      host.addEventListener('pointerleave', () => { pointer.active = false; pointer.x = -9999; }, { passive: true });
      host.addEventListener('pointerdown', (e) => {
        const rect = host.getBoundingClientRect();
        gust = { x: e.clientX - rect.left, y: e.clientY - rect.top, t: performance.now() / 1000 };
      }, { passive: true });
    }

    const ro = new ResizeObserver(() => { resize(); if (reduced) renderStatic(); });
    ro.observe(host);
    const io = new IntersectionObserver((entries) => {
      visible = entries[0].isIntersecting;
      if (visible) start(); else stop();
    });
    io.observe(host);
    document.addEventListener('aeroloop:themechange', () => { if (reduced) renderStatic(); });

    resize();
    start();
    return { host, canvas };
  }

  window.__aeroloopProofParticles = { mount };

  // auto-mount any container asking for it
  document.querySelectorAll('[data-proof-particles]').forEach((el) => {
    mount(el, el.dataset.proofParticles ? JSON.parse(el.dataset.proofParticles) : {});
  });
})();
