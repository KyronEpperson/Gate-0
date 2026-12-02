/* Records: tests for src/core/mail-config.js (Gate0.config.mailSend) and core delegation.
   Mailchimp itself is NOT contacted (no account, and this sandbox cannot reach list-manage.com):
   a fake document answers the JSONP request the way the post-json endpoint is documented to.
   Usage: node test/records/mail_test.js */
"use strict";
const path = require("path");
const ROOT = path.resolve(__dirname, "../..");
let fails = 0;
const ok = (c, m) => { console.log((c ? "  ok   " : "  FAIL ") + m); if (!c) fails++; };

let lastSrc = null;
let reply = null; // function(params) -> data | "error" | "silent"
global.window = global;
global.document = {
  head: {
    appendChild(s) {
      lastSrc = s.src;
      s.parentNode = this;
      const u = new URL(s.src);
      const cb = u.searchParams.get("c");
      setTimeout(() => {
        const r = reply ? reply(u.searchParams) : "silent";
        if (r === "error") s.onerror && s.onerror();
        else if (r !== "silent" && typeof window[cb] === "function") window[cb](r);
      }, 5);
    },
    removeChild() {}
  },
  createElement() { return {}; },
  addEventListener() {}, querySelector() { return null; }, readyState: "complete"
};
global.matchMedia = () => ({ matches: false });
global.localStorage = { getItem() { return null; }, setItem() {}, removeItem() {} };

require(path.join(ROOT, "src/core/core.js"));
require(path.join(ROOT, "src/core/copy.js"));
require(path.join(ROOT, "src/core/mail-config.js"));
const G = window.Gate0;
const cfg = G.config.mailchimp;

(async () => {
  console.log("mail-config");
  ok(JSON.stringify(Object.keys(cfg)) === JSON.stringify(["formAction", "userId", "audienceId", "fields"]),
    "config shape: formAction, userId, audienceId, fields");
  ok(cfg.fields.STATE === "STATE" && cfg.fields.VEHICLE === "VEHICLE" && cfg.fields.ACTION === "ACTION", "default merge tags");

  // 1. empty settings -> pending at once, no network
  lastSrc = null;
  const t0 = Date.now();
  let r = await G.config.mailSend("a@b.co", { STATE: "x" });
  ok(r.status === "pending" && lastSrc === null && Date.now() - t0 < 50, "empty settings: pending at once, nothing loaded");
  r = await G.mail.subscribe("a@b.co", { STATE: "x" });
  ok(r.status === "pending", "core Gate0.mail.subscribe delegates -> pending");

  // 2. bad inputs never throw
  for (const bad of [undefined, null, 42, {}, "not-an-email"]) {
    const x = await G.config.mailSend(bad, null);
    ok(x && x.status === "pending", `no settings + email ${JSON.stringify(bad)}: pending, no throw`);
  }

  // 3. configured: request shape
  // pasted straight from the embed code, with &amp;
  cfg.formAction = "https://gmail.us21.list-manage.com/subscribe/post?u=abc123&amp;id=def456&amp;f_id=00a1";
  reply = (q) => ({ result: "success", msg: "Thank you for subscribing!" });
  r = await G.config.mailSend("me@example.com", { STATE: "무거운 밤", VEHICLE: "미스트 크로싱", ACTION: "물 한 잔 마시기" });
  ok(r.status === "sent", "success -> sent");
  const u = new URL(lastSrc);
  ok(u.host === "gmail.us21.list-manage.com" && u.pathname === "/subscribe/post-json", "uses /subscribe/post-json on the form host");
  ok(u.searchParams.get("u") === "abc123" && u.searchParams.get("id") === "def456", "u and id kept");
  ok(u.searchParams.get("EMAIL") === "me@example.com", "EMAIL sent");
  ok(u.searchParams.get("STATE") === "무거운 밤" && u.searchParams.get("VEHICLE") === "미스트 크로싱"
    && u.searchParams.get("ACTION") === "물 한 잔 마시기", "merge fields sent (Korean intact)");
  ok(u.searchParams.has("b_abc123_def456") && u.searchParams.get("b_abc123_def456") === "", "bot-trap field present and empty");
  ok(/^gate0_mc_/.test(u.searchParams.get("c")), "JSONP callback name");
  ok(!Object.keys(window).some(k => /^gate0_mc_/.test(k) && typeof window[k] === "function"), "callback cleaned up");

  // 4. merge tag mapping
  cfg.fields = { STATE: "MMERGE5", VEHICLE: "VEHICLE", ACTION: "ACTION" };
  await G.config.mailSend("me@example.com", { STATE: "평범한 밤", ACTION: "a".repeat(400) });
  const u2 = new URL(lastSrc);
  ok(u2.searchParams.get("MMERGE5") === "평범한 밤" && !u2.searchParams.has("STATE"), "fields map renames tags");
  ok(u2.searchParams.get("ACTION").length === 255, "values cut to 255 characters");
  ok(!u2.searchParams.has("VEHICLE"), "empty merge values are not sent");
  cfg.fields = { STATE: "STATE", VEHICLE: "VEHICLE", ACTION: "ACTION" };

  // 5. u / id from separate fields
  cfg.formAction = "https://gmail.us21.list-manage.com/subscribe/post"; cfg.userId = "U1"; cfg.audienceId = "L1";
  await G.config.mailSend("me@example.com", {});
  const u3 = new URL(lastSrc);
  ok(u3.searchParams.get("u") === "U1" && u3.searchParams.get("id") === "L1", "u / id filled from userId / audienceId");

  // 6. responses
  reply = () => ({ result: "error", msg: "me@example.com is already subscribed to list Gate 0. <a href=\"x\">Click here to update your profile</a>" });
  r = await G.config.mailSend("me@example.com", {});
  ok(r.status === "sent" && r.already === true, "already subscribed -> sent, already:true");
  reply = () => ({ result: "error", msg: "0 - Please enter a value" });
  r = await G.config.mailSend("me@example.com", {});
  ok(r.status === "error" && r.reason === "Please enter a value", "Mailchimp error -> error with clean reason");
  reply = () => "error";
  r = await G.config.mailSend("me@example.com", {});
  ok(r.status === "error" && r.reason === "network", "script blocked / offline -> error network");
  r = await G.config.mailSend("bad email", {});
  ok(r.status === "error" && r.reason === "email", "invalid email with settings -> error email");
  r = await G.mail.subscribe("me@example.com", {});
  ok(r.status === "error", "core passes errors through");

  // 7. refuses non-Mailchimp hosts (never loads a script from elsewhere)
  cfg.userId = ""; cfg.audienceId = "";
  for (const evil of ["https://evil.example.com/subscribe/post?u=a&id=b", "javascript:alert(1)",
    "https://list-manage.com.evil.io/subscribe/post?u=a&id=b", "not a url"]) {
    lastSrc = null;
    cfg.formAction = evil;
    r = await G.config.mailSend("me@example.com", {});
    ok(r.status === "pending" && lastSrc === null, "refuses " + evil);
  }

  // 8. timeout (silent server) -> error after 8s, without blocking
  cfg.formAction = "https://gmail.us21.list-manage.com/subscribe/post?u=abc123&id=def456";
  reply = () => "silent";
  const t1 = Date.now();
  r = await G.config.mailSend("me@example.com", {});
  ok(r.status === "error" && r.reason === "timeout" && Date.now() - t1 >= 7900, "no answer -> error timeout after 8s");

  // 9. createElement throwing -> still resolves
  const ce = document.createElement;
  document.createElement = () => { throw new Error("boom"); };
  r = await G.config.mailSend("me@example.com", {});
  ok(r.status === "error", "exception inside -> resolves error, never throws");
  document.createElement = ce;

  console.log(fails ? `FAILED: ${fails}` : "ALL PASSED");
  process.exit(fails ? 1 : 0);
})();
