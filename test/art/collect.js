// In-page measurement for test/art/audit.py (test only). Returns plain data; draws nothing.
// opts: {load: bool (check each slot URL decodes), cards: bool (s9 share/wallpaper canvases)}
async (opts) => {
  opts = opts || {};
  const vw = innerWidth, vh = innerHeight;
  const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child') || document.body;
  const R = r => ({ x: r.left, y: r.top, w: r.width, h: r.height });
  const man = (window.GATE0_MANIFEST && window.GATE0_MANIFEST.images) || {};
  const abs = u => { try { return new URL(u, location.href).href; } catch (e) { return String(u); } };
  const slotOf = src => { for (const k in man) if (man[k] && abs(man[k]) === src) return k; return null; };
  const short = u => (u && u.startsWith('data:')) ? u.slice(0, 30) + '...(' + u.length + ')' : u;
  const opac = el => {
    let o = 1;
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.display === 'none') return 0;
      o *= parseFloat(cs.opacity);
    }
    return o;
  };
  const name = el => {
    let s = el.tagName.toLowerCase();
    if (el.id) s += '#' + el.id;
    const c = Array.from(el.classList).slice(0, 3);
    if (c.length) s += '.' + c.join('.');
    return s;
  };
  const chain = el => {
    const out = [];
    for (let e = el; e && e.nodeType === 1 && e !== document.body; e = e.parentElement) out.push(Array.from(e.classList));
    return out;
  };
  const rgba = s => { const m = /rgba?\(([^)]+)\)/.exec(s || ''); if (!m) return [0, 0, 0, 0];
    const p = m[1].split(/[ ,/]+/).filter(Boolean).map(parseFloat); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };

  // ---------- image slots (CSS backgrounds)
  const slots = [];
  for (const layer of sec.querySelectorAll('.g0-slot')) {
    const img = layer.querySelector('.g0-slot__img'), scrim = layer.querySelector('.g0-slot__scrim');
    if (!img) continue;
    const cs = getComputedStyle(img);
    const m = /url\("?(.*?)"?\)$/.exec(cs.backgroundImage);
    const url = m ? m[1] : null;
    let loaded = null;
    if (opts.load && url) {
      loaded = await new Promise(res => { const i = new Image(); i.onload = () => res([i.naturalWidth, i.naturalHeight]);
        i.onerror = () => res(false); i.src = url; });
    }
    const scs = scrim ? getComputedStyle(scrim) : null;
    slots.push({
      slot: layer.getAttribute('data-slot'), g0slot: layer.getAttribute('data-g0-slot'), layer: R(layer.getBoundingClientRect()), img: R(img.getBoundingClientRect()),
      ow: img.offsetWidth, oh: img.offsetHeight, size: cs.backgroundSize, pos: cs.backgroundPosition,
      repeat: cs.backgroundRepeat, url: short(url), urlAbs: url && !url.startsWith('data:') ? abs(url) : null,
      isData: !!(url && url.startsWith('data:')), opacity: opac(img), loaded,
      scrim: scs ? { bg: scs.backgroundImage, color: scs.backgroundColor, opacity: opac(scrim) } : null,
      section: R(sec.getBoundingClientRect()), classes: chain(layer)
    });
  }

  // ---------- live text boxes
  const texts = [];
  const byEl = new Map();
  // An open modal (the s9 save/share preview) covers the screen: only its own text is on top.
  const modal = Array.from(sec.querySelectorAll('[aria-modal="true"]')).find(m => opac(m) > 0.05) || null;
  const tw = document.createTreeWalker(sec, NodeFilter.SHOW_TEXT);
  for (let n = tw.nextNode(); n; n = tw.nextNode()) {
    if (!n.data.trim()) continue;
    const el = n.parentElement;
    if (!el || el.closest('script,style,noscript')) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility !== 'visible') continue;
    const o = opac(el);
    if (o < 0.05) continue;
    const rg = document.createRange();
    rg.selectNodeContents(n);
    const rects = [];
    for (const r of rg.getClientRects()) {
      const x0 = Math.max(0, r.left), y0 = Math.max(0, r.top), x1 = Math.min(vw, r.right), y1 = Math.min(vh, r.bottom);
      if (x1 - x0 >= 2 && y1 - y0 >= 4) rects.push({ x: x0, y: y0, w: x1 - x0, h: y1 - y0 });
    }
    if (!rects.length) continue;
    let t = byEl.get(el);
    if (!t) {
      const c = rgba(cs.color);
      const ctl = el.closest('button, a[href], [role=button], .s7-card');
      t = { sel: name(el), text: '', inModal: modal ? modal.contains(el) : null, rects: [], color: c, alpha: c[3] * o, fontPx: parseFloat(cs.fontSize),
            weight: cs.fontWeight, shadow: cs.textShadow !== 'none', control: ctl ? name(ctl) : null,
            classes: chain(el) };
      byEl.set(el, t);
      texts.push(t);
    }
    t.text = (t.text + ' ' + n.data.trim()).trim().slice(0, 60);
    t.rects.push(...rects);
  }

  // ---------- canvas draws of her pictures (logged by the init script)
  const st9 = sec.__s9 || null;
  const cardCanvas = new Map();
  if (st9 && st9.cards) for (const k of ['share', 'wallpaper']) { const c = st9.cards[k + 'Ready']; if (c && c.canvas) cardCanvas.set(c.canvas, k); }
  const draws = [];
  for (const d of (window.__g0draws || [])) {
    let role = null;
    if (cardCanvas.has(d.cv)) role = 's9-' + cardCanvas.get(d.cv);
    else if (d.cv.isConnected && sec.contains(d.cv)) {
      role = d.cv.closest('.s7-back') ? 's7-back' : d.cv.closest('.s7-front') ? 's7-front' : name(d.cv.parentElement || d.cv);
    }
    if (!role) continue;
    draws.push({ role, slot: slotOf(d.src), src: short(d.src), nw: d.nw, nh: d.nh, a: d.a, cw: d.cw, ch: d.ch, tf: d.tf, seq: d.seq });
  }

  // ---------- s9 share card and wallpaper canvases
  const cards = {};
  if (opts.cards && st9 && st9.cards) {
    for (const k of ['share', 'wallpaper']) {
      const c = st9.cards[k + 'Ready'];
      if (!c) { cards[k] = { ready: false }; continue; }
      const cv = c.canvas, info = { ready: true, w: cv.width, h: cv.height, blob: c.blob ? c.blob.size : null, file: !!c.file };
      try {
        const x = cv.getContext('2d'), W = cv.width, H = cv.height, d = x.getImageData(0, 0, W, H).data;
        info.tainted = false;
        const lum = (r, g, b) => { const f = v => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
          return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
        // whole-image statistics on a 4px grid (top 30% only: the paper card sits lower)
        let n = 0, s = 0, s2 = 0, bright = 0, nearBg = 0;
        for (let y = 0; y < H * 0.3; y += 4) for (let xx = 0; xx < W; xx += 4) {
          const i = (y * W + xx) * 4, L = 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2];
          n++; s += L; s2 += L * L; if (L > 110) bright++;
          if (Math.abs(d[i] - 27) + Math.abs(d[i + 1] - 26) + Math.abs(d[i + 2] - 58) < 40) nearBg++;
        }
        info.meanL = s / n; info.stdL = Math.sqrt(Math.max(0, s2 / n - (s / n) * (s / n)));
        info.brightFrac = bright / n; info.nearBgFrac = nearBg / n;
        // brand mark on the backdrop: lavender (--text2) at 85%; behind = rows just above and below it
        const u = W / 1080, yb = k === 'wallpaper' ? H * 0.9 : H - 70 * u, x0 = Math.round(W / 2 - 260 * u), x1 = Math.round(W / 2 + 260 * u);
        const lums = [];
        for (const [a, b] of [[yb - 46 * u, yb - 20 * u], [yb + 20 * u, yb + 46 * u]])
          for (let y = Math.round(a); y < Math.round(b); y += 2) for (let xx = x0; xx < x1; xx += 2) {
            if (y < 0 || y >= H) continue; const i = (y * W + xx) * 4; lums.push([lum(d[i], d[i + 1], d[i + 2]), d[i], d[i + 1], d[i + 2]]); }
        lums.sort((p, q) => p[0] - q[0]);
        const worst = lums[Math.floor(lums.length * 0.98)] || [0, 0, 0, 0];
        const fg = [201, 182, 228].map((v, j) => 0.85 * v + 0.15 * worst[j + 1]);
        const Lf = lum(fg[0], fg[1], fg[2]), Lb = worst[0];
        info.brand = { behindP98: worst.slice(1), contrastP98: (Math.max(Lf, Lb) + 0.05) / (Math.min(Lf, Lb) + 0.05) };
        // a small copy for the report
        const sm = document.createElement('canvas'); sm.width = 270; sm.height = Math.round(270 * H / W);
        sm.getContext('2d').drawImage(cv, 0, 0, sm.width, sm.height);
        info.thumb = sm.toDataURL('image/png');
      } catch (e) { info.tainted = true; info.err = String(e).slice(0, 120); }
      cards[k] = info;
    }
  }

  const st = window.Gate0 && Gate0.fx && Gate0.fx.status ? Gate0.fx.status() : null;
  return { screen: window.Gate0 ? Gate0.current() : null, now: Date.now(), vw, vh, slots, texts, draws, cards,
           stars: st, section: R(sec.getBoundingClientRect()) };
}
