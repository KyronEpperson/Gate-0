/* Records: the Mailchimp give-up clock counts only shown time (L19).
   Virtual clock (setTimeout, Date.now, performance.now replaced), fake document with real
   visibilitychange listeners, JSONP replies sent by hand. Mailchimp itself is never contacted.
   Usage: node test/records/mail_pause_test.js [path/to/mail-config.js]   (exit 1 on any failure) */
"use strict";
const path = require("path");
const ROOT = path.resolve(__dirname, "../..");
const MAIL = path.resolve(process.argv[2] || path.join(ROOT, "src/core/mail-config.js"));
let fails = 0;
const ok = (c, m) => { console.log((c ? "  ok   " : "  FAIL ") + m); if (!c) fails++; };

// ---------- virtual clock
let now = 0, nextId = 1;
const timers = new Map();
global.setTimeout = (fn, ms) => { const id = nextId++; timers.set(id, { at: now + Math.max(0, ms || 0), fn }); return id; };
global.clearTimeout = (id) => { timers.delete(id); };
global.setInterval = () => 0; global.clearInterval = () => {};
const RealDate = Date;
global.Date = class extends RealDate { static now() { return 1.7e12 + now; } };
Object.defineProperty(global, "performance", { configurable: true, value: { now: () => now } });
const flush = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };
async function advance(ms) {
  const end = now + ms;
  for (;;) {
    let best = null;
    for (const [id, t] of timers) if (t.at <= end && (!best || t.at < best[1].at || (t.at === best[1].at && id < best[0]))) best = [id, t];
    if (!best) break;
    timers.delete(best[0]);
    now = best[1].at;
    best[1].fn();
    await flush();
  }
  now = end;
  await flush();
}

// ---------- fake page
const listeners = {};
const addL = (k) => (type, fn) => { (listeners[k + type] = listeners[k + type] || []).push(fn); };
const fire = (k, type) => (listeners[k + type] || []).slice().forEach((fn) => fn({ type }));
let lastSrc = null;
global.window = global;
global.addEventListener = addL("w:");
global.removeEventListener = () => {};
global.document = {
  hidden: false, visibilityState: "visible",
  head: { appendChild(s) { lastSrc = s.src; s.parentNode = this; }, removeChild() {} },
  createElement() { return {}; },
  addEventListener: addL("d:"), removeEventListener() {}, querySelector() { return null; }, readyState: "complete"
};
global.matchMedia = () => ({ matches: false, addEventListener() {} });
global.localStorage = { getItem() { return null; }, setItem() {}, removeItem() {} };
function hide() { document.hidden = true; document.visibilityState = "hidden"; fire("d:", "visibilitychange"); }
function show() { document.hidden = false; document.visibilityState = "visible"; fire("d:", "visibilitychange"); }
function reply(data) { const cb = new URL(lastSrc).searchParams.get("c"); if (typeof window[cb] === "function") window[cb](data); }

function load(withCore) {
  delete global.Gate0;
  for (const k of Object.keys(require.cache)) if (/src[\\/]core[\\/]|mail-config/.test(k)) delete require.cache[k];
  if (withCore) { require(path.join(ROOT, "src/core/core.js")); require(path.join(ROOT, "src/core/copy.js")); }
  require(MAIL);
  const G = window.Gate0;
  G.config.mailchimp.formAction = "https://gmail.us21.list-manage.com/subscribe/post?u=abc123&id=def456";
  return G;
}
function track(p) { const s = { res: null, at: null }; p.then((r) => { s.res = r; s.at = now; }); return s; }

(async () => {
  console.log("mail give-up clock (shown time only) — " + path.relative(ROOT, MAIL));
  let G = load(true);
  ok(G.ui && typeof G.ui.later === "function", "core loaded: Gate0.ui.later present");

  // A. hidden 30 s mid-request, the reply comes while still hidden -> sent
  let t0 = now;
  let s = track(G.config.mailSend("me@example.com", { STATE: "x" }));
  await advance(1000); hide();
  await advance(30000);
  ok(s.res === null, "A: hidden 30 s (31 s since send, 1 s shown): not given up");
  reply({ result: "success", msg: "Thank you" }); await flush();
  ok(s.res && s.res.status === "sent", "A: reply while hidden -> sent (got " + JSON.stringify(s.res) + ")");
  show(); await advance(20000);
  ok(s.res && s.res.status === "sent", "A: still sent after showing again (no late timeout)");

  // B. hidden 30 s, shown again, reply 1 s later -> sent
  s = track(G.config.mailSend("me@example.com", {}));
  await advance(2000); hide(); await advance(30000); show(); await advance(1000);
  ok(s.res === null, "B: 3 s shown + 30 s hidden: still waiting");
  reply({ result: "success" }); await flush();
  ok(s.res && s.res.status === "sent", "B: reply after return -> sent");

  // C. no reply: gives up only after 8 s of shown time
  t0 = now;
  s = track(G.config.mailSend("me@example.com", {}));
  await advance(3000); hide(); await advance(60000);
  ok(s.res === null, "C: 3 s shown + 60 s hidden: not given up");
  show(); await advance(4900);
  ok(s.res === null, "C: 7.9 s shown: not given up");
  await advance(200);
  ok(s.res && s.res.status === "error" && s.res.reason === "timeout", "C: 8.1 s shown -> error timeout");
  ok(s.at !== null && Math.abs((s.at - t0) - 68000) <= 50, "C: gave up at 8 s shown (63 s hidden excluded), at +" + (s.at - t0) + " ms");
  ok(!Object.keys(window).some((k) => /^gate0_mc_/.test(k) && typeof window[k] === "function"), "C: callback cleaned up");

  // D. other hide signals (pagehide / pageshow) pause too
  t0 = now;
  s = track(G.config.mailSend("me@example.com", {}));
  await advance(1000); fire("w:", "pagehide"); await advance(40000);
  ok(s.res === null, "D: pagehide 40 s: not given up");
  fire("w:", "pageshow"); await advance(7100);
  ok(s.res && s.res.reason === "timeout" && s.at - t0 === 48000, "D: timeout after 8 s shown (+" + (s.at - t0) + " ms)");

  // E. a reply after the give-up is ignored (one answer only)
  reply({ result: "success" }); await flush();
  ok(s.res.status === "error", "E: late reply after give-up does not change the answer");

  // F. empty settings: pending at once, no timer
  G.config.mailchimp.formAction = "";
  const before = timers.size;
  s = track(G.config.mailSend("me@example.com", {})); await flush();
  ok(s.res && s.res.status === "pending" && timers.size === before, "F: empty settings -> pending at once, no timer");

  // H. the screen that sent it leaves mid-request (core clears its timers): the request still ends
  G = load(true);
  t0 = now;
  s = track(G.config.mailSend("me@example.com", {}));
  await advance(2000);
  G._scope().dead = true; // what the core does to a leaving screen's scope (its timers never fire)
  await advance(20000);
  ok(s.res && s.res.reason === "timeout", "H: screen left mid-request -> still resolves (timeout at +" + (s.at - t0) + " ms)");

  // G. bare environment (no core, no Gate0.ui): plain 8 s timer, never throws
  G = load(false);
  ok(!G.ui, "G: bare: no Gate0.ui");
  t0 = now;
  s = track(G.config.mailSend("me@example.com", {}));
  await advance(7900);
  ok(s.res === null, "G: bare: waiting at 7.9 s");
  await advance(200);
  ok(s.res && s.res.reason === "timeout", "G: bare: plain timer gives up at 8 s");
  s = track(G.config.mailSend("me@example.com", {}));
  await advance(10); reply({ result: "success" }); await flush();
  ok(s.res && s.res.status === "sent", "G: bare: reply -> sent");

  console.log(fails ? `FAILED: ${fails}` : "ALL PASSED");
  process.exit(fails ? 1 : 0);
})();
