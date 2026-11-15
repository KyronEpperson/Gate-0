/* Gate 0 layout audit: runs inside the page (page.evaluate), measures the live screen, returns findings.
   Test only; it changes nothing in the app. Scrolls a container to test reachability, then puts it back.
   Checks: hscroll (page or a box scrolls sideways), offscreen (text or control past the frame edge),
   clipped (text cut by its own box or by a hidden-overflow ancestor), overlap (text on text, text under a
   control, control on control), target (touch target under 44px), measure (a text block wider than 85% of
   the frame), edge (text closer than 16px to the frame edge), unreachable (a control below/beside the fold
   that no user scroll brings into view, or covered by another element at its centre).
   Not measured: text hidden visually for screen readers (an element or ancestor clipped to a box of 2px or
   less: clip / clip-path / overflow on a <=2x2 box, or the classes g0-sr / s9-sr, or [data-g0-announce]).
   The #debug overlay (.g0-debug, a developer strip shown only with #debug) is judged by its own rule only:
   check "debug", kind covers-text (its box over any screen text) or covers-control (its box over the centre
   of a screen control). Its own font size, target size, measure, ellipsis and self-overlap are not findings. */
(opts) => {
  opts = opts || {};
  const MIN_TAP = opts.minTap || 44, MEASURE = opts.measure || 0.85, EDGE = opts.edge || 16;
  const frame = document.querySelector('[data-g0-frame]');
  const fr = frame.getBoundingClientRect();
  const VW = Math.min(innerWidth, fr.right), VH = Math.min(innerHeight, fr.bottom);
  const VL = Math.max(0, fr.left), VT = Math.max(0, fr.top);
  const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
  const out = [];
  const r1 = v => Math.round(v * 10) / 10;

  const desc = e => {
    if (!e || e.nodeType !== 1) return '';
    let s = e.tagName.toLowerCase();
    if (e.id) s += '#' + e.id;
    const cls = typeof e.className === 'string' ? e.className.trim().split(/\s+/).filter(c => c && !/^is-|^g0-shown$|^g0-pending$/.test(c)) : [];
    if (cls.length) s += '.' + cls.slice(0, 3).join('.');
    return s;
  };
  const selector = e => {
    const parts = [];
    for (let n = e; n && n !== frame && parts.length < 3; n = n.parentElement) {
      parts.unshift(desc(n));
      if (n === sec) break;
    }
    return parts.join(' > ');
  };
  const textOf = e => {
    let t = '';
    if (e.tagName === 'INPUT' && (e.type === 'checkbox' || e.type === 'radio')) t = (e.labels && e.labels[0] ? e.labels[0].innerText : '') || '';
    else if (e.tagName === 'INPUT' || e.tagName === 'TEXTAREA') t = e.value || e.placeholder || '';
    else t = e.innerText || e.textContent || '';
    return t.replace(/\s+/g, ' ').trim().slice(0, 70);
  };
  const classesUp = e => {
    const list = [];
    for (let n = e; n && n !== frame; n = n.parentElement) {
      if (typeof n.className === 'string') list.push(n.className.trim().split(/\s+/).filter(Boolean));
      else list.push([]);
    }
    return list;
  };

  // ---------- visibility: display, visibility, cumulative opacity, back faces turned away
  const visCache = new Map();
  const scaleOf = new Map(); // element -> on-screen scale from CSS transforms (for the small-text check)
  const visible = e => {
    if (visCache.has(e)) return visCache.get(e);
    let ok = true, op = 1;
    const chain = [];
    for (let n = e; n && n.nodeType === 1; n = n.parentElement) chain.unshift(n);
    let M = new DOMMatrix();
    for (const n of chain) {
      const cs = getComputedStyle(n);
      if (cs.display === 'none') { ok = false; break; }
      op *= parseFloat(cs.opacity);
      if (cs.transform && cs.transform !== 'none') {
        try { M = M.multiply(new DOMMatrix(cs.transform)); } catch (x) { /* ignore */ }
      }
      if (cs.backfaceVisibility === 'hidden' && M.m33 < -1e-6) { ok = false; break; }
    }
    scaleOf.set(e, Math.hypot(M.a, M.b) || 1);
    if (ok) {
      const cs = getComputedStyle(e);
      if (cs.visibility !== 'visible' || op < 0.05) ok = false;
    }
    if (ok) {
      const r = e.getBoundingClientRect();
      if (r.width < 1 || r.height < 1) ok = false;
    }
    visCache.set(e, ok);
    return ok;
  };

  // ---------- screen-reader-only text (visually hidden) and the #debug overlay: not judged as screen content
  const SR_CLASS = /(^|\s)(g0-sr|s9-sr)(\s|$)/;
  const srCache = new Map();
  const srHidden = e => {
    const chain = [];
    let hit = false;
    for (let n = e; n && n.nodeType === 1 && n !== frame && n !== document.body; n = n.parentElement) {
      if (srCache.has(n)) { hit = srCache.get(n); break; }
      chain.push(n);
      if ((typeof n.className === 'string' && SR_CLASS.test(n.className)) || n.hasAttribute('data-g0-announce')) { hit = true; break; }
      const r = n.getBoundingClientRect();
      if (r.width <= 2 && r.height <= 2) {
        const cs = getComputedStyle(n);
        const clipped = (cs.clip && cs.clip !== 'auto') || (cs.clipPath && cs.clipPath !== 'none') ||
          /hidden|clip/.test(cs.overflowX) || /hidden|clip/.test(cs.overflowY);
        if (clipped) { hit = true; break; }
      }
    }
    chain.forEach(n => srCache.set(n, hit));
    return hit;
  };
  const DEBUG_SEL = '.g0-debug, [data-g0-debug]';
  const isDebug = e => !!(e && e.nodeType === 1 && e.closest(DEBUG_SEL));

  // ---------- what to scan: the live screen and anything layered over it in the frame (debug, dialogs)
  const scanRoots = [];
  if (sec) scanRoots.push(sec);
  frame.querySelectorAll(':scope > :not(.g0-layer):not([data-g0-screens])').forEach(n => scanRoots.push(n));
  // A visible modal dialog is all she can see: scan only inside it (and overlays outside the screen).
  const modal = sec && Array.from(sec.querySelectorAll('[aria-modal=true]')).find(visible);
  const roots = modal ? [modal].concat(scanRoots.slice(1)) : scanRoots;
  const all = [];
  roots.forEach(r => { all.push(r); r.querySelectorAll('*').forEach(n => all.push(n)); });
  const isFx = e => e.closest('canvas, svg, .g0-fxcanvas, .g0-slot');
  const els = all.filter(e => !isFx(e) && !isDebug(e) && !srHidden(e) && visible(e));
  const debugBoxes = Array.from(frame.querySelectorAll(DEBUG_SEL)).filter(d => !d.parentElement.closest(DEBUG_SEL) && visible(d));

  // ---------- text boxes: line rects per text node, grouped by owner element and by block container
  const isBlock = e => { const d = getComputedStyle(e).display; return !/^inline/.test(d) && d !== 'contents'; };
  const blockOf = e => { let n = e; while (n && n !== frame && !isBlock(n)) n = n.parentElement; return n || e; };
  const CONTROL = 'button, [role=button], a[href], input:not([type=hidden]), textarea, select, summary';
  const texts = []; // {owner, block, rects:[DOMRect], control}
  els.forEach(e => {
    if (e.tagName === 'INPUT' || e.tagName === 'TEXTAREA') {
      if (e.type === 'checkbox' || e.type === 'radio') return;
      const r = e.getBoundingClientRect();
      texts.push({ owner: e, block: e, rects: [r], control: e, field: true });
      return;
    }
    const rects = [];
    e.childNodes.forEach(c => {
      if (c.nodeType !== 3 || !c.textContent.trim()) return;
      const rg = document.createRange();
      rg.selectNodeContents(c);
      Array.from(rg.getClientRects()).forEach(r => { if (r.width > 0.5 && r.height > 0.5) rects.push(r); });
    });
    if (!rects.length) return;
    texts.push({ owner: e, block: blockOf(e), rects, control: e.closest(CONTROL) });
  });

  const add = (check, e, numbers, rect, extra) => {
    const r = rect || e.getBoundingClientRect();
    out.push(Object.assign({
      check, selector: selector(e), text: textOf(e), classes: classesUp(e), numbers,
      rect: { x: r1(r.left), y: r1(r.top), w: r1(r.width), h: r1(r.height) }
    }, extra || {}));
  };
  const union = rs => rs.reduce((u, r) => ({ left: Math.min(u.left, r.left), top: Math.min(u.top, r.top),
    right: Math.max(u.right, r.right), bottom: Math.max(u.bottom, r.bottom) }),
    { left: Infinity, top: Infinity, right: -Infinity, bottom: -Infinity });
  const asRect = u => ({ left: u.left, top: u.top, width: u.right - u.left, height: u.bottom - u.top,
    right: u.right, bottom: u.bottom });

  // ---------- 1. horizontal scroll
  const de = document.documentElement;
  if (de.scrollWidth > de.clientWidth + 1 || document.body.scrollWidth > document.body.clientWidth + 1) {
    out.push({ check: 'hscroll', selector: 'html', text: '', classes: [], numbers:
      { scrollWidth: Math.max(de.scrollWidth, document.body.scrollWidth), clientWidth: de.clientWidth },
      rect: { x: 0, y: 0, w: innerWidth, h: innerHeight } });
  }
  els.forEach(e => {
    const cs = getComputedStyle(e);
    if (/auto|scroll/.test(cs.overflowX) && e.scrollWidth > e.clientWidth + 1) {
      add('hscroll', e, { scrollWidth: e.scrollWidth, clientWidth: e.clientWidth });
    }
  });

  // ---------- 2. text past the frame edge, clipped text
  const clipAncestors = e => {
    const list = [];
    for (let n = e.parentElement; n && n !== document.body; n = n.parentElement) {
      const cs = getComputedStyle(n);
      const hx = /hidden|clip/.test(cs.overflowX), hy = /hidden|clip/.test(cs.overflowY);
      const sx = /auto|scroll/.test(cs.overflowX), sy = /auto|scroll/.test(cs.overflowY);
      if (hx || hy || sx || sy) list.push({ n, hx, hy, sx, sy });
    }
    return list;
  };
  const seenClip = new Set();
  texts.forEach(t => {
    const u = union(t.rects);
    const e = t.owner;
    if (t.field) return;
    if (u.left < VL - 1 || u.right > VW + 1) {
      add('offscreen', e, { textLeft: r1(u.left), textRight: r1(u.right), frameLeft: r1(VL), frameRight: r1(VW),
        pastBy: r1(Math.max(VL - u.left, u.right - VW)) }, asRect(u));
    }
    // cut by an ancestor whose overflow is hidden (horizontal or vertical) — the cut part can never be seen
    for (const a of clipAncestors(e)) {
      if (a.n === frame && !(u.left < VL - 1 || u.right > VW + 1)) {
        // the frame itself: vertical cut only matters when the screen cannot scroll it into view
      }
      const b = a.n.getBoundingClientRect();
      const cutX = a.hx && (u.left < b.left - 1 || u.right > b.right + 1);
      const cutY = a.hy && (u.top < b.top - 1 || u.bottom > b.bottom + 1) && !hasScrollBetween(e, a.n);
      if ((cutX || cutY) && !seenClip.has(e)) {
        seenClip.add(e);
        add('clipped', e, { by: desc(a.n), axis: cutX ? 'x' : 'y', text: { l: r1(u.left), t: r1(u.top), r: r1(u.right), b: r1(u.bottom) },
          box: { l: r1(b.left), t: r1(b.top), r: r1(b.right), b: r1(b.bottom) } }, asRect(u));
        break;
      }
      if (a.sx || a.sy) break; // inside a scroll box: the scroll box decides what is reachable
    }
    // cut by its own box
    const cs = getComputedStyle(e);
    if (!seenClip.has(e) && (/hidden|clip/.test(cs.overflowX) && e.scrollWidth > e.clientWidth + 1 ||
        /hidden|clip/.test(cs.overflowY) && e.scrollHeight > e.clientHeight + 1)) {
      seenClip.add(e);
      add('clipped', e, { by: 'own box', scrollWidth: e.scrollWidth, clientWidth: e.clientWidth,
        scrollHeight: e.scrollHeight, clientHeight: e.clientHeight, ellipsis: cs.textOverflow === 'ellipsis' });
    }
  });
  function hasScrollBetween(e, anc) {
    for (let n = e.parentElement; n && n !== anc; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (/auto|scroll/.test(cs.overflowY) && n.scrollHeight > n.clientHeight + 1) return true;
    }
    return false;
  }

  // ---------- 3. overlap
  const related = (a, b) => a === b || a.contains(b) || b.contains(a);
  const inter = (a, b) => {
    const w = Math.min(a.right, b.right) - Math.max(a.left, b.left);
    const h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    return w > 0 && h > 0 ? { w, h, area: w * h } : null;
  };
  const controls = els.filter(e => e.matches(CONTROL) && !(e.type === 'checkbox' || e.type === 'radio'));
  const pairsSeen = new Set();
  for (let i = 0; i < texts.length; i++) {
    for (let j = i + 1; j < texts.length; j++) {
      const A = texts[i], B = texts[j];
      if (related(A.owner, B.owner)) continue;
      if (A.control && B.control && A.control === B.control) continue;
      let best = null, ra = null, rb = null;
      for (const a of A.rects) for (const b of B.rects) {
        const x = inter(a, b);
        if (x && (!best || x.area > best.area)) { best = x; ra = a; rb = b; }
      }
      if (best && best.w > 2 && best.h > 2) {
        const key = selector(A.owner) + '|' + selector(B.owner);
        if (pairsSeen.has(key)) continue;
        pairsSeen.add(key);
        const u = union([ra, rb]);
        add('overlap', A.owner, { kind: 'text-text', with: selector(B.owner), withText: textOf(B.owner),
          overlapW: r1(best.w), overlapH: r1(best.h) }, asRect(u));
      }
    }
  }
  texts.forEach(t => {
    if (t.field) return;
    controls.forEach(c => {
      if (t.control === c || related(t.owner, c)) return;
      const cr = c.getBoundingClientRect();
      let best = null, ra = null;
      for (const a of t.rects) { const x = inter(a, cr); if (x && (!best || x.area > best.area)) { best = x; ra = a; } }
      if (best && best.w > 2 && best.h > 2) {
        const key = selector(t.owner) + '|' + selector(c);
        if (pairsSeen.has(key)) return;
        pairsSeen.add(key);
        add('overlap', t.owner, { kind: 'text-control', with: selector(c), withText: textOf(c),
          overlapW: r1(best.w), overlapH: r1(best.h) }, asRect(union([ra, cr])));
      }
    });
  });
  for (let i = 0; i < controls.length; i++) for (let j = i + 1; j < controls.length; j++) {
    const a = controls[i], b = controls[j];
    if (related(a, b)) continue;
    const ar = a.getBoundingClientRect(), br = b.getBoundingClientRect();
    const x = inter(ar, br);
    if (x && x.w > 2 && x.h > 2) add('overlap', a, { kind: 'control-control', with: selector(b), withText: textOf(b),
      overlapW: r1(x.w), overlapH: r1(x.h) }, asRect(union([ar, br])));
  }

  // ---------- 4. touch targets
  const targetRect = c => {
    let r = c.getBoundingClientRect();
    if (c.type === 'checkbox' || c.type === 'radio') {
      const rs = [r];
      (c.labels ? Array.from(c.labels) : []).forEach(l => { if (visible(l)) rs.push(l.getBoundingClientRect()); });
      r = asRect(union(rs));
    }
    return r;
  };
  const targets = all.filter(e => !isFx(e) && !isDebug(e) && !srHidden(e) && e.matches(CONTROL)).filter(c => {
    if (visible(c)) return true;
    // a hidden checkbox whose label is visible: the label is the target
    return (c.type === 'checkbox' || c.type === 'radio') && c.labels && Array.from(c.labels).some(visible);
  });
  targets.forEach(c => {
    const r = targetRect(c);
    if (r.width < MIN_TAP - 0.5 || r.height < MIN_TAP - 0.5) {
      add('target', c, { width: r1(r.width), height: r1(r.height), min: MIN_TAP, disabled: !!c.disabled }, r);
    }
  });

  // ---------- 5. text block wider than 85% of the frame; 6. text near the frame edge
  const blocks = new Map();
  texts.forEach(t => {
    if (t.control || t.field) return;
    if (!blocks.has(t.block)) blocks.set(t.block, []);
    blocks.get(t.block).push(...t.rects);
  });
  const FW = fr.width;
  blocks.forEach((rs, b) => {
    const u = union(rs);
    const w = u.right - u.left;
    if (w > MEASURE * FW + 1) {
      add('measure', b, { inkWidth: r1(w), boxWidth: r1(b.getBoundingClientRect().width), frameWidth: r1(FW),
        pct: r1(100 * w / FW), maxPct: MEASURE * 100 }, asRect(u));
    }
    const gapL = u.left - fr.left, gapR = fr.right - u.right;
    if ((gapL < EDGE - 0.5 || gapR < EDGE - 0.5) && u.left >= VL - 1 && u.right <= VW + 1) {
      add('edge', b, { leftGap: r1(gapL), rightGap: r1(gapR), min: EDGE }, asRect(u));
    }
  });

  // ---------- 6b. small text (informational): rendered font size under 12px, including transform scale
  const MIN_FS = opts.minFont || 12;
  texts.forEach(t => {
    if (t.field) return;
    const fs = parseFloat(getComputedStyle(t.owner).fontSize) * (scaleOf.get(t.owner) || 1);
    if (fs < MIN_FS - 0.05) add('small', t.owner, { fontPx: r1(fs), cssPx: r1(parseFloat(getComputedStyle(t.owner).fontSize)),
      scale: r1(scaleOf.get(t.owner) || 1), min: MIN_FS }, asRect(union(t.rects)));
  });

  // ---------- 6c. the #debug overlay: a finding only where its box covers screen text or a control's centre
  debugBoxes.forEach(d => {
    const D = d.getBoundingClientRect();
    texts.forEach(t => {
      let best = null, ra = null;
      for (const a of t.rects) { const x = inter(a, D); if (x && (!best || x.area > best.area)) { best = x; ra = a; } }
      if (best && best.w > 2 && best.h > 2) add('debug', t.owner, { kind: 'covers-text', with: selector(d),
        overlapW: r1(best.w), overlapH: r1(best.h) }, asRect(union([ra, D])));
    });
    targets.forEach(c => {
      const r = targetRect(c);
      const cx = (r.left + r.right) / 2, cy = (r.top + r.bottom) / 2;
      if (cx >= D.left && cx <= D.right && cy >= D.top && cy <= D.bottom) add('debug', c, { kind: 'covers-control',
        with: selector(d), centreX: r1(cx), centreY: r1(cy) }, r);
    });
  });

  // ---------- 7. reachability: below the fold with no user scroll, or covered at the centre
  const scrollers = [];
  for (const c of targets) {
    if (c.disabled && opts.skipDisabledReach) continue;
    // Deliberately inert (pointer-events:none, e.g. the other cards after a choice): not a reach problem.
    if (getComputedStyle(c).pointerEvents === 'none' && !(c.labels && Array.from(c.labels).some(l => getComputedStyle(l).pointerEvents !== 'none'))) continue;
    const r0 = targetRect(c);
    const inView = r => r.top >= VT - 1 && r.bottom <= VH + 1 && r.left >= VL - 1 && r.right <= VW + 1;
    let needScroll = false, reachable = true, how = '';
    if (!inView(r0)) {
      needScroll = true;
      // remember every scroll position, let the browser bring it into view, then check who moved
      const before = [];
      for (let n = c.parentElement; n; n = n.parentElement) before.push([n, n.scrollTop, n.scrollLeft]);
      before.push([document.scrollingElement, document.scrollingElement.scrollTop, document.scrollingElement.scrollLeft]);
      // scroll the visible part of the target (a hidden checkbox's label) to the middle of the view
      const big = (c.type === 'checkbox' || c.type === 'radio') && c.labels && c.labels.length ? c.labels[0] : c;
      big.scrollIntoView({ block: 'center', inline: 'nearest' });
      const r = targetRect(c);
      let cheated = false;
      before.forEach(([n, t, l]) => {
        if (n.scrollTop !== t || n.scrollLeft !== l) {
          const cs = getComputedStyle(n);
          const userY = n === document.scrollingElement ? !/hidden/.test(getComputedStyle(document.body).overflowY) : /auto|scroll/.test(cs.overflowY);
          const userX = n === document.scrollingElement ? true : /auto|scroll/.test(cs.overflowX);
          if ((n.scrollTop !== t && !userY) || (n.scrollLeft !== l && !userX)) cheated = true;
        }
      });
      reachable = inView(r) && !cheated;
      if (!reachable) {
        // part of it stays out of view, but if its centre is on screen and takes the tap it can still be used
        // (tested where a user can get it: after user scrolling, or where it was when only a hidden box moved)
        if (cheated) before.forEach(([n, t, l]) => { n.scrollTop = t; n.scrollLeft = l; });
        const rr = cheated ? targetRect(c) : r;
        const cx = (rr.left + rr.right) / 2, cy = (rr.top + rr.bottom) / 2;
        const h0 = cy > VT && cy < VH && cx > VL && cx < VW ? document.elementFromPoint(cx, cy) : null;
        if (h0 && (isDebug(h0) || c.contains(h0) || (c.labels && Array.from(c.labels).some(l => l.contains(h0))))) {
          add('cut', c, { top: r1(rr.top), bottom: r1(rr.bottom), viewTop: r1(VT), viewBottom: r1(VH),
            why: 'part of it can never be scrolled into view; its centre still takes the tap' }, rr);
          before.forEach(([n, t, l]) => { n.scrollTop = t; n.scrollLeft = l; });
          continue;
        }
      }
      how = !inView(r) ? 'still out of view after scrolling every scroll box' : cheated ? 'only a hidden-overflow box could bring it into view' : '';
      if (reachable) {
        // centre hit test while it is in view
        const cx = (r.left + r.right) / 2, cy = (r.top + r.bottom) / 2;
        const hit = document.elementFromPoint(cx, cy);
        if (hit && !isDebug(hit) && !(c.contains(hit) || (c.labels && Array.from(c.labels).some(l => l.contains(hit))))) {
          reachable = false; how = 'covered at its centre by ' + selector(hit);
        }
      }
      before.forEach(([n, t, l]) => { n.scrollTop = t; n.scrollLeft = l; });
      if (!reachable) add('unreachable', c, { top: r1(r0.top), bottom: r1(r0.bottom), viewportBottom: r1(VH), why: how }, r0);
    } else {
      const cx = (r0.left + r0.right) / 2, cy = (r0.top + r0.bottom) / 2;
      const hit = document.elementFromPoint(cx, cy);
      if (hit && !isDebug(hit) && !(c.contains(hit) || (c.labels && Array.from(c.labels).some(l => l.contains(hit))))) {
        // something visible sits on it; pointer-events:none layers are ignored by the hit test
        add('unreachable', c, { why: 'covered at its centre by ' + selector(hit) + ' "' + textOf(hit).slice(0, 30) + '"' }, r0);
      }
    }
    if (needScroll && reachable) {
      scrollers.push(selector(c));
      // reachable, but only by scrolling: reported low, so the lead can see what sits below the fold
      if (!c.disabled) add('fold', c, { top: r1(r0.top), bottom: r1(r0.bottom), viewportBottom: r1(VH) }, r0);
    }
  }

  return {
    screen: window.Gate0 ? Gate0.current() : null,
    frame: { w: r1(fr.width), h: r1(fr.height) },
    viewport: { w: innerWidth, h: innerHeight },
    secScroll: sec ? { scrollHeight: sec.scrollHeight, clientHeight: sec.clientHeight } : null,
    needScroll: scrollers,
    modal: !!modal,
    counts: { elements: els.length, texts: texts.length, controls: targets.length },
    findings: out
  };
}
