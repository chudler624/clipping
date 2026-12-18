// Motion-graphics runtime: every layer is a pure function of time. MG.seek(t) draws the exact frame for t, so a headless
// browser can render any frame in any order (deterministic; no requestAnimationFrame, no wall clock, no network).
(function () {
  const W = 1080, H = 1920;
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const lerp = (a, b, p) => a + (b - a) * p;
  const E = {
    outCubic: p => 1 - Math.pow(1 - p, 3),
    inCubic: p => p * p * p,
    inOutSine: p => -(Math.cos(Math.PI * p) - 1) / 2,
    outExpo: p => (p >= 1 ? 1 : 1 - Math.pow(2, -10 * p)),
    outBack: p => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(p - 1, 3) + c1 * Math.pow(p - 1, 2); },
    spring: p => (p >= 1 ? 1 : 1 - Math.exp(-6.5 * p) * Math.cos(11 * p)),
  };
  const el = (tag, cls, parent, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; (parent || stage).appendChild(e); return e; };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  let stage;

  // envelope: 0 before t0, ramps in over ein, holds, ramps out over eout before t1
  function env(t, L, ein = 0.35, eout = 0.25) {
    if (t < L.t0 || t > L.t1) return null;
    return { pin: clamp((t - L.t0) / ein), pout: clamp((L.t1 - t) / eout), local: t - L.t0, span: L.t1 - L.t0 };
  }
  function show(e, on) { e.style.display = on ? "" : "none"; }

  // Ken Burns: smooth scale/pan across the layer's life
  function kb(img, L, t) {
    const k = L.kb || {};
    const p = E.inOutSine(clamp((t - L.t0) / Math.max(0.01, L.t1 - L.t0)));
    const s = lerp(k.s0 || 1.06, k.s1 || 1.16, p), x = lerp(k.x0 || 0, k.x1 || 0, p), y = lerp(k.y0 || 0, k.y1 || 0, p);
    img.style.transform = `translate(${x}%, ${y}%) scale(${s})`;
  }

  const C = {};

  C.watermark = L => {
    const img = el("img", "abs"); img.src = L.src; img.style.width = L.w + "px"; img.style.left = (W - L.w) / 2 + "px"; img.style.top = (L.y - L.h / 2) + "px";
    return t => show(img, t >= L.t0 && t <= L.t1);
  };

  C.disclosure = L => {
    const d = el("div", "abs", null, esc(L.text));
    Object.assign(d.style, { left: "50%", transform: "translateX(-50%)", top: L.y + "px", padding: "8px 18px", borderRadius: "10px",
      background: "rgba(0,0,0,.62)", color: "#fff", font: "700 30px 'Segoe UI', Arial", whiteSpace: "nowrap" });
    return t => show(d, t >= L.t0 && t <= L.t1);
  };

  C.gradient = L => {
    const g = el("div", "abs");
    Object.assign(g.style, { left: 0, width: W + "px", top: L.y0 + "px", height: (L.y1 - L.y0) + "px",
      background: `linear-gradient(to bottom, rgba(0,0,0,0), rgba(0,0,0,${L.alpha || 0.55}))` });
    return t => show(g, t >= L.t0 && t <= L.t1);
  };

  C.hook_pill = L => {
    const p = el("div", "pill", null, esc(L.text));
    p.style.top = L.y + "px";
    return t => {
      const e = env(t, L, 0.28, 0.22); if (!e) return show(p, false); show(p, true);
      const s = lerp(0.55, 1, E.outBack(e.pin)) * lerp(0.92, 1, e.pout);
      p.style.opacity = Math.min(e.pin * 2, e.pout); p.style.transform = `translateX(-50%) scale(${s}) rotate(${lerp(-3, 0, E.outCubic(e.pin))}deg)`;
    };
  };

  C.captions = L => {
    const box = el("div", "cap"); box.style.top = (L.y - L.size * 0.6) + "px"; box.style.fontSize = L.size + "px";
    if (L.italic) box.style.fontStyle = "italic";
    if (L.upper) box.style.textTransform = "uppercase";
    box.style.fontFamily = L.font || "'Segoe UI Black', 'Segoe UI', Arial";
    let cur = -1, spans = [];
    return t => {
      let gi = -1;
      for (let i = 0; i < L.groups.length; i++) { const g = L.groups[i]; if (t >= g.t0 && t < g.t1) { gi = i; break; } }
      if (gi < 0) { show(box, false); cur = -1; return; }
      show(box, true);
      const g = L.groups[gi];
      if (gi !== cur) {
        box.innerHTML = ""; spans = g.words.map(w => { const s = el("span", "w", box, esc(w.w)); return s; }); cur = gi;
      }
      g.words.forEach((w, i) => {
        const active = t >= w.t0 - 0.02;
        spans[i].style.color = w.kw ? L.kw_color : (active ? "#fff" : "rgba(255,255,255,.55)");
        if (!L.reveal_all && !active) spans[i].style.color = "rgba(255,255,255,0)";
      });
      const p = clamp((t - g.t0) / 0.09);
      const fit = Math.min(1, (L.max_w || 960) / Math.max(1, box.scrollWidth));
      box.style.transform = `scale(${lerp(0.82, 1, E.outBack(p)) * fit})`;
    };
  };

  C.photo_card = L => {
    const c = el("div", "card"); c.style.top = L.y + "px"; c.style.height = L.h + "px";
    if (L.x != null) c.style.left = L.x + "px"; if (L.w) c.style.width = L.w + "px";
    const img = el("img", null, c); img.src = L.src;
    let lab = null; if (L.label) lab = el("div", "label", c, esc(L.label));
    if (L.kicker) { const k = el("div", "kicker abs", c, esc(L.kicker)); Object.assign(k.style, { left: "34px", top: "26px", textShadow: "0 2px 10px rgba(0,0,0,.8)" }); }
    return t => {
      const e = env(t, L, 0.42, 0.28); if (!e) return show(c, false); show(c, true);
      const pi = E.outBack(e.pin), po = E.inCubic(1 - e.pout);
      c.style.opacity = Math.min(1, e.pin * 2.5) * (1 - po);
      c.style.transform = `translateY(${lerp(90, 0, pi) + po * 40}px) scale(${lerp(0.86, 1, pi) - po * 0.06})`;
      kb(img, L, t);
    };
  };

  C.fullscreen_photo = L => {
    const wrap = el("div", "abs"); Object.assign(wrap.style, { left: 0, top: 0, width: W + "px", height: H + "px", overflow: "hidden", background: "#000" });
    const img = el("img", null, wrap); Object.assign(img.style, { position: "absolute", left: 0, top: 0, width: "100%", height: "100%", objectFit: "cover", transformOrigin: "50% 50%" });
    img.src = L.src;
    const shade = el("div", null, wrap); Object.assign(shade.style, { position: "absolute", left: 0, top: 0, right: 0, bottom: 0,
      background: "linear-gradient(to bottom, rgba(0,0,0,.25), rgba(0,0,0,0) 30%, rgba(0,0,0,0) 55%, rgba(0,0,0,.6))" });
    let lab = null;
    if (L.title) { lab = el("div", null, wrap, esc(L.title)); Object.assign(lab.style, { position: "absolute", left: "60px", right: "60px", top: (L.title_y || 1180) + "px",
      textAlign: "center", color: "#fff", font: "900 104px/1 'Segoe UI Black', Arial", letterSpacing: ".02em", textTransform: "uppercase",
      textShadow: "0 8px 30px rgba(0,0,0,.7)" }); }
    let kick = null;
    if (L.kicker) { kick = el("div", "kicker", wrap, esc(L.kicker)); Object.assign(kick.style, { position: "absolute", left: 0, right: 0, textAlign: "center", top: ((L.title_y || 1180) - 54) + "px", textShadow: "0 2px 12px rgba(0,0,0,.9)" }); }
    return t => {
      const e = env(t, L, L.ein || 0.22, L.eout || 0.18); if (!e) return show(wrap, false); show(wrap, true);
      const mode = L.enter || "whip";
      let tx = 0, op = 1, sc = 1;
      if (mode === "whip") { tx = lerp(W * 1.0, 0, E.outCubic(e.pin)); wrap.style.filter = `blur(${lerp(14, 0, E.outCubic(e.pin))}px)`; }
      else if (mode === "zoom") { sc = lerp(1.25, 1, E.outCubic(e.pin)); op = e.pin; }
      if (e.pout < 1) { if ((L.exit || "whip") === "whip") { tx += lerp(-W, 0, E.outCubic(e.pout)); } else { op *= e.pout; } }
      wrap.style.transform = `translateX(${tx}px) scale(${sc})`; wrap.style.opacity = op;
      kb(img, L, t);
      if (lab) { const lp = clamp((e.local - 0.15) / 0.3); lab.style.opacity = lp; lab.style.transform = `translateY(${lerp(30, 0, E.outCubic(lp))}px)`; }
      if (kick) { const kp = clamp((e.local - 0.05) / 0.3); kick.style.opacity = kp; }
    };
  };

  C.stat_counter = L => {
    const c = el("div", "card"); c.style.top = L.y + "px"; c.style.height = (L.h || 430) + "px";
    c.style.background = "linear-gradient(160deg,#101a2e,#070b14)";
    const k = el("div", "kicker abs", c, esc(L.kicker || "")); Object.assign(k.style, { left: 0, right: 0, top: "46px", textAlign: "center" });
    const n = el("div", "abs", c); Object.assign(n.style, { left: 0, right: 0, top: "104px", textAlign: "center", color: "#fff",
      font: "900 172px/1 'Segoe UI Black', Arial", letterSpacing: "-.01em", fontVariantNumeric: "tabular-nums" });
    const s = el("div", "abs", c, esc(L.sub || "")); Object.assign(s.style, { left: 0, right: 0, top: (L.h || 430) - 100 + "px", textAlign: "center",
      color: "rgba(255,255,255,.82)", font: "700 40px 'Segoe UI', Arial" });
    const fmt = v => (L.compact ? (v >= 1e6 ? (v / 1e6).toFixed(v >= 1e7 ? 0 : 1) + "M" : v >= 1e3 ? Math.round(v / 1e3) + "K" : String(Math.round(v)))
                                : Math.round(v).toLocaleString("en-US"));
    return t => {
      const e = env(t, L, 0.4, 0.28); if (!e) return show(c, false); show(c, true);
      const pi = E.outBack(e.pin), po = E.inCubic(1 - e.pout);
      c.style.opacity = Math.min(1, e.pin * 2.5) * (1 - po);
      c.style.transform = `translateY(${lerp(80, 0, pi)}px) scale(${lerp(0.88, 1, pi) - po * 0.05})`;
      const cp = E.outExpo(clamp((e.local - (L.count_delay || 0.25)) / (L.count_dur || 1.6)));
      n.textContent = (L.prefix || "") + fmt(lerp(0, L.value, cp)) + (L.suffix || "");
      n.style.fontSize = ""; const nf = Math.min(1, 860 / Math.max(1, n.scrollWidth)); if (nf < 1) n.style.fontSize = Math.floor(172 * nf) + "px";
      const done = clamp((e.local - (L.count_delay || 0.25) - (L.count_dur || 1.6)) / 0.25);
      n.style.color = done > 0 ? `rgb(255,${Math.round(lerp(255, 210, done))},${Math.round(lerp(255, 31, done))})` : "#fff";
      n.style.transform = `scale(${1 + 0.08 * Math.sin(Math.PI * done)})`;
    };
  };

  C.list_build = L => {
    const c = el("div", "card"); c.style.top = L.y + "px"; c.style.height = L.h + "px"; c.style.background = "linear-gradient(160deg,#101a2e,#070b14)";
    const k = el("div", "kicker abs", c, esc(L.kicker)); Object.assign(k.style, { left: 0, right: 0, top: "34px", textAlign: "center" });
    const tiles = L.items.map((it, i) => {
      const d = el("div", "tile", c, esc(it.text));
      const cols = L.cols || 2, tw = (920 - 60 - (cols - 1) * 24) / cols, th = L.tile_h || 120;
      Object.assign(d.style, { left: 30 + (i % cols) * (tw + 24) + "px", top: 100 + Math.floor(i / cols) * (th + 22) + "px", width: tw + "px", height: th + "px" });
      if (it.accent) { d.style.background = "#FFD21F"; }
      return d;
    });
    return t => {
      const e = env(t, L, 0.38, 0.26); if (!e) return show(c, false); show(c, true);
      const pi = E.outBack(e.pin), po = E.inCubic(1 - e.pout);
      c.style.opacity = Math.min(1, e.pin * 2.5) * (1 - po);
      c.style.transform = `translateY(${lerp(80, 0, pi)}px) scale(${lerp(0.88, 1, pi) - po * 0.05})`;
      L.items.forEach((it, i) => { const p = clamp((t - it.t) / 0.22); tiles[i].style.opacity = p; tiles[i].style.transform = `scale(${lerp(0.6, 1, E.outBack(p))})`; });
    };
  };

  C.stamps = L => {
    const ds = L.items.map(it => { const d = el("div", "stamp", null, esc(it.text)); d.style.left = it.x + "px"; d.style.top = it.y + "px"; return d; });
    return t => {
      L.items.forEach((it, i) => {
        const d = ds[i]; if (t < it.t || t > L.t1) return show(d, false); show(d, true);
        const p = clamp((t - it.t) / 0.16), q = clamp((L.t1 - t) / 0.2);
        const shake = p < 1 ? 0 : Math.exp(-14 * (t - it.t - 0.16)) * Math.sin(70 * (t - it.t)) * 6;
        d.style.opacity = Math.min(1, p * 3) * q;
        d.style.transform = `translate(${shake}px, 0) rotate(${it.rot}deg) scale(${lerp(1.7, 1, E.inCubic(p))})`;
      });
    };
  };

  C.route_map = L => {
    const c = el("div", "card"); c.style.top = L.y + "px"; c.style.height = L.h + "px"; c.style.background = "radial-gradient(circle at 50% 30%,#16233d,#060a12)";
    const svgNS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNS, "svg"); svg.setAttribute("width", 920); svg.setAttribute("height", L.h); svg.style.position = "absolute"; c.appendChild(svg);
    // faint grid
    for (let gx = 40; gx < 920; gx += 60) { const l = document.createElementNS(svgNS, "line"); Object.entries({ x1: gx, y1: 0, x2: gx, y2: L.h, stroke: "rgba(255,255,255,.05)" }).forEach(([a, b]) => l.setAttribute(a, b)); svg.appendChild(l); }
    const A = L.a, B = L.b, mx = (A.x + B.x) / 2, my = Math.min(A.y, B.y) - (L.arc || 150);
    const path = document.createElementNS(svgNS, "path"); path.setAttribute("d", `M${A.x},${A.y} Q${mx},${my} ${B.x},${B.y}`);
    Object.entries({ fill: "none", stroke: "#FFD21F", "stroke-width": 8, "stroke-linecap": "round", "stroke-dasharray": "2 22" }).forEach(([a, b]) => path.setAttribute(a, b));
    svg.appendChild(path);
    const len = path.getTotalLength();
    const mask = document.createElementNS(svgNS, "path"); mask.setAttribute("d", path.getAttribute("d"));
    const pins = [A, B].map(P => {
      const g = document.createElementNS(svgNS, "g"); svg.appendChild(g);
      const ring = document.createElementNS(svgNS, "circle"); Object.entries({ cx: P.x, cy: P.y, r: 22, fill: "none", stroke: "#fff", "stroke-width": 4 }).forEach(([a, b]) => ring.setAttribute(a, b));
      const dot = document.createElementNS(svgNS, "circle"); Object.entries({ cx: P.x, cy: P.y, r: 11, fill: "#E3242B" }).forEach(([a, b]) => dot.setAttribute(a, b));
      g.appendChild(ring); g.appendChild(dot);
      const tx = document.createElementNS(svgNS, "text"); Object.entries({ x: P.x, y: P.y + 64, fill: "#fff", "text-anchor": "middle", "font-size": 40, "font-weight": 900, "font-family": "Segoe UI Black, Arial" }).forEach(([a, b]) => tx.setAttribute(a, b));
      tx.textContent = P.label; g.appendChild(tx); return { g, ring };
    });
    const mover = document.createElementNS(svgNS, "circle"); Object.entries({ r: 14, fill: "#FFD21F" }).forEach(([a, b]) => mover.setAttribute(a, b)); svg.appendChild(mover);
    const k = el("div", "kicker abs", c, esc(L.kicker || "")); Object.assign(k.style, { left: 0, right: 0, top: "30px", textAlign: "center" });
    return t => {
      const e = env(t, L, 0.38, 0.26); if (!e) return show(c, false); show(c, true);
      const pi = E.outBack(e.pin), po = E.inCubic(1 - e.pout);
      c.style.opacity = Math.min(1, e.pin * 2.5) * (1 - po);
      c.style.transform = `translateY(${lerp(80, 0, pi)}px) scale(${lerp(0.88, 1, pi) - po * 0.05})`;
      const a = clamp((t - L.a.t) / 0.3), b = clamp((t - L.b.t) / 0.3), r = E.inOutSine(clamp((t - L.a.t - 0.2) / Math.max(0.3, L.b.t - L.a.t)));
      pins[0].g.style.opacity = a; pins[1].g.style.opacity = b;
      pins[0].ring.setAttribute("r", 22 + 10 * Math.sin(t * 6)); pins[1].ring.setAttribute("r", 22 + 10 * Math.sin(t * 6 + 1));
      // the arc grows behind the moving dot (solid dash of length r)
      path.setAttribute("pathLength", 1000);
      path.setAttribute("stroke-dasharray", `${(1000 * r).toFixed(1)} 2000`);
      path.style.opacity = r > 0 ? 1 : 0;
      const pt = path.getPointAtLength(len * r); mover.setAttribute("cx", pt.x); mover.setAttribute("cy", pt.y); mover.style.opacity = r > 0 && r < 1 ? 1 : 0;
    };
  };

  C.name_title = L => {
    const box = el("div", "abs"); Object.assign(box.style, { left: "70px", top: L.y + "px" });
    const bar = el("div", null, box); Object.assign(bar.style, { position: "absolute", left: 0, top: "4px", width: "10px", height: "118px", background: "#FFD21F", borderRadius: "6px" });
    const n = el("div", null, box, esc(L.name)); Object.assign(n.style, { marginLeft: "32px", color: "#fff", font: "900 66px/1.05 'Segoe UI Black', Arial", textShadow: "0 4px 20px rgba(0,0,0,.8)", whiteSpace: "nowrap" });
    const s = el("div", null, box, esc(L.title)); Object.assign(s.style, { marginLeft: "34px", color: "rgba(255,255,255,.92)", font: "700 36px 'Segoe UI', Arial", textShadow: "0 3px 14px rgba(0,0,0,.9)", whiteSpace: "nowrap" });
    return t => {
      const e = env(t, L, 0.45, 0.3); if (!e) return show(box, false); show(box, true);
      const p = E.outCubic(e.pin); box.style.opacity = Math.min(p * 1.5, e.pout); box.style.transform = `translateX(${lerp(-60, 0, p)}px)`;
      bar.style.transform = `scaleY(${p})`;
    };
  };

  C.flash = L => {
    const f = el("div", "abs"); Object.assign(f.style, { left: 0, top: 0, width: W + "px", height: H + "px", background: L.color || "#fff" });
    return t => { const d = Math.abs(t - L.t); if (d > L.dur) return show(f, false); show(f, true); f.style.opacity = (L.peak || 0.7) * (1 - d / L.dur); };
  };

  // bottom half lane of photos (stacked split-screen layout)
  C.lane = L => {
    const wrap = el("div", "abs"); Object.assign(wrap.style, { left: 0, top: L.y + "px", width: W + "px", height: L.h + "px", overflow: "hidden", background: "#05070b", zIndex: 0, isolation: "isolate" });
    const imgs = L.items.map(it => { const i = el("img", null, wrap); Object.assign(i.style, { position: "absolute", left: 0, top: 0, width: "100%", height: "100%", objectFit: "cover", transformOrigin: "50% 50%" }); i.src = it.src; return i; });
    const labs = L.items.map(it => { if (!it.label) return null; const d = el("div", "label", wrap, esc(it.label)); d.style.zIndex = 5; d.style.bottom = "60px"; return d; });
    const seam = el("div", null, wrap); Object.assign(seam.style, { position: "absolute", left: 0, top: 0, width: "100%", height: "6px", background: "#FFD21F" });
    return t => {
      if (t < L.t0 || t > L.t1) return show(wrap, false); show(wrap, true);
      let k = 0; for (let i = 0; i < L.items.length; i++) if (t >= L.items[i].t0) k = i;
      L.items.forEach((it, i) => {
        const on = i === k || (i === k - 1 && t - L.items[k].t0 < 0.25);
        show(imgs[i], on); if (labs[i]) { show(labs[i], i === k); labs[i].style.opacity = clamp((t - it.t0 - 0.15) / 0.2); }
        if (!on) return;
        const sub = { t0: it.t0, t1: (L.items[i + 1] || { t0: L.t1 }).t0 + 0.25, kb: it.kb };
        kb(imgs[i], sub, t);
        if (i === k) { const p = clamp((t - it.t0) / 0.25); imgs[i].style.opacity = i === 0 ? 1 : p; imgs[i].style.zIndex = 2; }
        else { imgs[i].style.opacity = 1; imgs[i].style.zIndex = 1; }
      });
      if (L.flash_on_cut) { /* handled by separate flash layers */ }
    };
  };

  const MG = {
    updaters: [],
    async init(spec) {
      stage = document.getElementById("stage");
      for (const L of spec.layers) {
        const f = C[L.type]; if (!f) throw new Error("unknown layer type " + L.type);
        this.updaters.push(f(L));
      }
      const imgs = [...document.images];
      await Promise.all(imgs.map(i => (i.complete ? Promise.resolve() : new Promise(r => { i.onload = r; i.onerror = r; }))));
      await Promise.all(imgs.map(i => i.decode().catch(() => null)));
      if (document.fonts) await document.fonts.ready;
      const bad = imgs.filter(i => !i.naturalWidth).map(i => i.src);
      return { ok: bad.length === 0, bad, layers: spec.layers.length };
    },
    seek(t) { for (const u of this.updaters) u(t); return true; },
  };
  window.MG = MG;
})();
