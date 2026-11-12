/* core/mail-config.js */
(function () {
"use strict";
var G = (window.Gate0 = window.Gate0 || {});
G.config = G.config || {};
G.config.mailchimp = {
formAction: "",
userId: "",
audienceId: "",
fields: { STATE: "STATE", VEHICLE: "VEHICLE", ACTION: "ACTION" }
};
var TIMEOUT_MS = 8000;
var MAX_FIELD = 255;
var seq = 0;
function str(v) { return v == null ? "" : String(v).trim(); }
function endpoint(cfg) {
var action = str(cfg.formAction).replace(/&amp;/g, "&");
if (!action) return null;
var url;
try { url = new URL(action); } catch (e) { return null; }
if (url.protocol !== "https:" && url.protocol !== "http:") return null;
if (!/(^|\.)list-manage\.com$/i.test(url.hostname)) return null;
url.protocol = "https:";
url.pathname = url.pathname.replace(/\/subscribe\/post(-json)?\/?$/, "/subscribe/post-json");
if (!/\/subscribe\/post-json$/.test(url.pathname)) url.pathname = "/subscribe/post-json";
var u = url.searchParams.get("u") || str(cfg.userId);
var id = url.searchParams.get("id") || str(cfg.audienceId);
if (!u || !id) return null;
url.searchParams.set("u", u);
url.searchParams.set("id", id);
url.searchParams.delete("c");
return { url: url, u: u, id: id };
}
function cleanMsg(m) {
return str(m).replace(/<[^>]*>/g, "").replace(/^\d+\s*-\s*/, "").slice(0, 200);
}
G.config.mailSend = function (email, merge) {
return new Promise(function (resolve) {
var done = false, timer = null, script = null, cb = null;
function finish(res) {
if (done) return;
done = true;
if (timer) clearTimeout(timer);
if (cb) { try { delete window[cb]; } catch (e) { window[cb] = undefined; } }
if (script && script.parentNode) { try { script.parentNode.removeChild(script); } catch (e) {} }
resolve(res);
}
try {
var cfg = G.config.mailchimp || {};
var ep = endpoint(cfg);
if (!ep) { finish({ status: "pending" }); return; }
email = str(email);
if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { finish({ status: "error", reason: "email" }); return; }
if (typeof document === "undefined" || !document.createElement) {
finish({ status: "error", reason: "no-document" }); return;
}
var map = cfg.fields || {};
var url = ep.url;
url.searchParams.set("EMAIL", email);
merge = merge || {};
["STATE", "VEHICLE", "ACTION"].forEach(function (k) {
var tag = str(map[k]) || k;
var v = str(merge[k]);
if (v) url.searchParams.set(tag, v.slice(0, MAX_FIELD));
});
url.searchParams.set("b_" + ep.u + "_" + ep.id, "");
cb = "gate0_mc_" + Date.now().toString(36) + "_" + (seq++);
window[cb] = function (data) {
var msg = data && data.msg;
if (data && data.result === "success") finish({ status: "sent" });
else if (/already subscribed/i.test(str(msg))) finish({ status: "sent", already: true });
else finish({ status: "error", reason: cleanMsg(msg) || "mailchimp" });
};
url.searchParams.set("c", cb);
timer = setTimeout(function () { finish({ status: "error", reason: "timeout" }); }, TIMEOUT_MS);
script = document.createElement("script");
script.async = true;
script.onerror = function () { finish({ status: "error", reason: "network" }); };
script.src = url.toString();
(document.head || document.documentElement).appendChild(script);
} catch (e) {
finish({ status: "error", reason: "exception" });
}
});
};
})();
