#!/usr/bin/env python3
"""Probe which headless-Chrome mechanisms really pause timers / change visibility (L07)."""
import functools, http.server, json, threading, time, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

D = Path(sys.argv[1]); D.mkdir(exist_ok=True)
(D / "a.html").write_text("""<!doctype html><meta charset=utf-8><body>a<script>
window.ev=[];['visibilitychange','freeze','resume','pagehide','pageshow','focus','blur'].forEach(function(t){
 (t==='pagehide'||t==='pageshow'||t==='focus'||t==='blur'?window:document).addEventListener(t,function(e){
  ev.push([t,Math.round(performance.now()),document.visibilityState,e.persisted===undefined?null:e.persisted]);});});
window.arm=function(ms){window.fired=null;window.armed=performance.now();setTimeout(function(){window.fired=performance.now();},ms);};
</script>""")
(D / "b.html").write_text("<!doctype html><body>b")
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
h = http.server.ThreadingHTTPServer(("127.0.0.1",0), functools.partial(Q, directory=str(D)))
threading.Thread(target=h.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{h.server_address[1]}/"
out = {}
def res(p, t0):
    return p.evaluate(f"() => ({{firedAfterArm: window.fired==null?null:Math.round(window.fired-window.armed), wallSinceArm: Math.round(performance.now()-window.armed), ev: ev}})")
with sync_playwright() as pw:
    for label, kw in (("default", {}), ("bfcache", {"ignore_default_args": ["--disable-back-forward-cache"]})):
        b = pw.chromium.launch(**kw)
        c = b.new_context(); p = c.new_page(); p.goto(U+"a.html")
        cdp = c.new_cdp_session(p)
        # A: lifecycle frozen 1 s
        p.evaluate("() => { ev.length=0; arm(200); }")
        cdp.send("Page.setWebLifecycleState", {"state": "frozen"}); time.sleep(1.0)
        cdp.send("Page.setWebLifecycleState", {"state": "active"}); time.sleep(0.1)
        out[label+"_frozen"] = res(p, 0)
        # B: second page brought to front (real visibility?)
        p.evaluate("() => { ev.length=0; arm(200); }")
        p2 = c.new_page(); p2.bring_to_front(); time.sleep(1.0)
        hid = p.evaluate("() => document.visibilityState")
        p.bring_to_front(); time.sleep(0.1)
        r = res(p, 0); r["stateWhileBehind"] = hid; out[label+"_otherTab"] = r; p2.close()
        # C: virtual time pause 1 s
        p.evaluate("() => { ev.length=0; arm(200); }")
        cdp.send("Emulation.setVirtualTimePolicy", {"policy": "pause"}); time.sleep(1.0)
        r = p.evaluate("() => ({fired: window.fired==null?null:'yes', nowSinceArm: Math.round(performance.now()-window.armed)})")
        cdp.send("Emulation.setVirtualTimePolicy", {"policy": "advance"}); time.sleep(0.4)
        r["after"] = res(p, 0); out[label+"_virtualPause"] = r
        # D: bfcache navigate away and back
        p2 = c.new_page(); p2.goto(U+"a.html")
        p2.evaluate("() => { ev.length=0; arm(200); }")
        p2.goto(U+"b.html"); time.sleep(1.0); p2.go_back(); time.sleep(0.1)
        try: out[label+"_bfcache"] = res(p2, 0)
        except Exception as e: out[label+"_bfcache"] = str(e)
        b.close()
h.shutdown()
print(json.dumps(out, indent=1))
