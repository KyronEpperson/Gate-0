#!/usr/bin/env python3
"""L26: per-line numbers from the art-audit raw records (loop/L26/audit_before|audit_after), measured the same way
as test/art/audit.py analyse_text (layer = 1 - median share of the picture reaching the screen, white vs black
renders; contrast = 2nd-percentile over the pixels behind each line box, text hidden), but every line is kept,
not only the failing ones. Also: subject-box numbers from the canvas draws (wide/tall), and the no-CORS draws.
Usage: python3 loop/L26/lines.py  -> loop/L26/lines.json + table on stdout"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

L26 = Path(__file__).resolve().parent
APP = L26.parent.parent
spec = importlib.util.spec_from_file_location("art_audit", APP / "test/art/audit.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)


def load(d):
    recs = {}
    for f in sorted((d / "raw").glob("*.json"), key=lambda p: p.stat().st_mtime):
        for r in json.loads(f.read_text())["records"]:
            recs[(r["variant"], r["size"], r["state"])] = r
    return recs


def im(d, rel):
    return np.asarray(Image.open(d / rel).convert("RGB"), dtype=np.float32)


def texts_numbers(d):
    recs = load(d)
    out = {}
    for (v, size, state), rb in recs.items():
        if v != "bright" or not state.startswith("s7"):
            continue
        rw, rk, rd = recs.get(("white", size, state)), recs.get(("black", size, state)), recs.get(("dark", size, state))
        T = (im(d, rw["hid"]) - im(d, rk["hid"])).mean(axis=2) / 255.0
        hb, hd = im(d, rb["hid"]), im(d, rd["hid"])
        for t in rb["texts"]:
            tp = A.pixels(T, t["rects"])
            if tp is None:
                continue
            over = tp > 0.03
            if over.mean() < 0.2:
                continue
            layer = 1 - float(np.median(tp[over]))
            row = out.setdefault(t["sel"], {"layer": [], "bright": [], "dark": [], "fontPx": [], "color": None, "n": 0})
            row["n"] += 1
            row["layer"].append(layer)
            row["fontPx"].append(t["fontPx"])
            row["color"] = [round(x) for x in t["color"][:3]]
            for which, arr in (("bright", hb), ("dark", hd)):
                beh = A.pixels(arr, t["rects"])[over]
                c, a = np.array(t["color"][:3], dtype=np.float32), float(min(1.0, t["alpha"]))
                cr = A.ratio(A.lum(a * c + (1 - a) * beh), A.lum(beh))
                row[which].append(float(np.percentile(cr, 2)))
    res = {}
    for sel, r in out.items():
        res[sel] = {"states": r["n"], "color": r["color"], "fontPx": [min(r["fontPx"]), max(r["fontPx"])],
                    "layerMin": round(min(r["layer"]), 3), "layerMax": round(max(r["layer"]), 3),
                    "worstBright": round(min(r["bright"]), 2), "worstDark": round(min(r["dark"]), 2)}
    return res


def subject(d):
    """Share of the subject box (middle 30%) cut by the canvas, and share under the words' layer (front)."""
    recs = load(d)
    out = {}
    for (v, size, state), r in recs.items():
        if v not in ("wide", "tall", "bright") or not state.startswith("s7 revealed"):
            continue
        last = {}
        for dr in r["draws"]:
            if dr["role"] not in last or dr["seq"] > last[dr["role"]]["seq"]:
                last[dr["role"]] = dr
        dr = last.get("s7-front")
        if not dr:
            continue
        _, vis, _, _ = A.draw_geometry(dr)
        a, tf = dr["a"], dr["tf"]
        dy, dh = tf[3] * a[1] + tf[5], tf[3] * a[3]
        s0, s1 = dy + dh * 0.35, dy + dh * 0.65
        # words layer top on the canvas: top of the first line box minus the fade, from the record's text boxes
        en = next((t for t in r["texts"] if t["sel"].endswith("s7-en")), None)
        k = dr["ch"] / (dr["ch"] / dr["cw"] * dr["cw"])
        card = r.get("extra", {})
        out.setdefault(f"{v} {size}", []).append({"state": state, "visiblePct": round(100 * vis, 1),
                                                  "subjY": [round(s0), round(s1)], "canvasH": dr["ch"], "en": en and round(en["rects"][0]["y"])})
    return out


def main():
    res = {}
    for name in ("audit_before", "audit_after"):
        d = L26 / name
        res[name] = {"lines": texts_numbers(d), "subject": subject(d)}
        nocors = load(d)
        res[name]["nocors"] = sorted({(r["size"], r["state"], ",".join(sorted({dr["role"] + ":" + str(dr["slot"]) for dr in r["draws"]})))
                                      for (v, _, _), r in nocors.items() if v == "nocors"})
    (L26 / "lines.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(f"{'line':14} {'colour before -> after':34} {'layer before':14} {'layer after':14} {'bright b->a':14} {'dark b->a':12}")
    for sel in res["audit_after"]["lines"]:
        b, a = res["audit_before"]["lines"].get(sel, {}), res["audit_after"]["lines"][sel]
        print(f"{sel.split('.')[-1]:14} {str(b.get('color')):17}->{str(a['color']):16} "
              f"{b.get('layerMin')}-{b.get('layerMax')}  {a['layerMin']}-{a['layerMax']}  "
              f"{b.get('worstBright')}->{a['worstBright']}    {b.get('worstDark')}->{a['worstDark']}   ({a['states']} states, {a['fontPx']}px)")


if __name__ == "__main__":
    main()
