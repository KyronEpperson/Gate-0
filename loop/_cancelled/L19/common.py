"""L19 shared helpers: build the Records test page from the current tree or from the .before copies,
serve it on localhost, open a screen with seeded storage. Test only."""
import functools
import http.server
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EDITED = {
    "src/screens/s6.js": "s6.js.before", "src/screens/s6.css": "s6.css.before",
    "src/screens/universe.js": "universe.js.before", "src/screens/universe.css": "universe.css.before",
    "src/screens/profile.js": "profile.js.before", "src/screens/profile.css": "profile.css.before",
    "src/core/mail-config.js": "mail-config.js.before",
}

PRE = """<script>
(function(){
  var q = new URLSearchParams(location.search);
  try { localStorage.clear(); } catch(e) {}
  if (q.get("seed")) { try { var s = JSON.parse(q.get("seed"));
    Object.keys(s).forEach(function(k){ localStorage.setItem("gate0." + k, JSON.stringify(s[k])); }); } catch(e) {} }
  window.__errors = [];
  window.addEventListener("error", function(e){ window.__errors.push(String(e.message)); });
})();
</script>"""
POST = """<script>
document.addEventListener("DOMContentLoaded", function(){
  setTimeout(function(){
    var q = new URLSearchParams(location.search);
    Gate0.go(q.get("screen") || "s6");
    window.__ready = true;
  }, 50);
});
</script>"""


def build(variant, out_dir):
    """variant 'after' = the working tree; 'before' = the same tree with the L19 .before copies."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    frag = out_dir / "app.html"
    if variant == "after":
        tree = ROOT
        tmp = None
    else:
        tmp = Path(tempfile.mkdtemp(prefix="l19_before_"))
        shutil.copy2(ROOT / "build.py", tmp / "build.py")
        shutil.copytree(ROOT / "src", tmp / "src")
        (tmp / "assets").mkdir()
        if (ROOT / "assets" / "manifest.json").exists():
            shutil.copy2(ROOT / "assets" / "manifest.json", tmp / "assets" / "manifest.json")
        for rel, before in EDITED.items():
            shutil.copy2(HERE / before, tmp / rel)
        tree = tmp
    r = subprocess.run([sys.executable, str(tree / "build.py"), "--screens", "s6,profile,universe,home",
                        "--out", str(frag)], capture_output=True, text=True)
    if tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    if r.returncode != 0:
        print(r.stdout, r.stderr)
        raise SystemExit("build failed (" + variant + ")")
    page = ("<!doctype html><html lang=\"ko\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">"
            + PRE + "</head><body>\n" + frag.read_text(encoding="utf-8") + POST + "</body></html>")
    (out_dir / "page.html").write_text(page, encoding="utf-8")
    return out_dir


def serve(directory):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def open_screen(page, base, screen, seed=None, settle=900):
    q = {"screen": screen}
    if seed is not None:
        q["seed"] = json.dumps(seed, ensure_ascii=False)
    page.goto(base + "/page.html?" + urllib.parse.urlencode(q))
    page.wait_for_function("window.__ready === true")
    page.wait_for_function(f"document.querySelector('section.g0-screen.g0r-{screen}') !== null")
    page.wait_for_timeout(settle)


PROFILE = {"name": "하늘", "year": "2031", "identity": "별을 세는 사람",
           "answers": ["매일 아침 산책해요", "", "작은 책방을 열었어요", "", "편안해요"],
           "createdAt": "2026-11-01T00:00:00Z"}


def entry(date, night="wish", cat="love", ride="comet", summary="그 사람과 다시 편하게 웃으며 이야기",
          action="내일, 하고 싶었던 일 하나를 5분만 시작해보세요", done=False):
    return {"date": date, "night": night, "wishCategory": cat if night == "wish" else None, "ride": ride,
            "summary": summary, "action": action, "actionDone": done, "affirmation": "오늘 밤, 충분히 잘 해냈어요."}
