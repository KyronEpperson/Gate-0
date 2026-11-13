#!/usr/bin/env python3
"""After run_all.py: summarise checks, compare every rendered s1-s4 string with the handoff,
scan s1-s4 for colours outside the tokens and for retyped copy, and make side-by-side sheets
(prototype above, modular app below) at the same moments. Writes results/summary.json and sheets/*.png."""
import json
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
RES = HERE / "results"
SHOTS = HERE / "shots"
SHEETS = HERE / "sheets"
HANDOFF = Path("/home/claude/gate0_handoff.txt")
SCREENS = APP / "src" / "screens"
OWN = ["s1", "s2", "s3", "s4"]

EXPECT_LINES = {3: 1, 8: 3, 14: 5, 22: 8, 31: 10}   # prototype timeline: 1.2, 3.5, 5.8 | 9.6, 11.9, 14.2 | 18.0, 20.3 | 24.1, 26.4
EXPECT_HANDOFF_MS = 26400 + 2200 + 4500
LINE_TIMES = [1200, 3500, 5800, 9600, 11900, 14200, 18000, 20300, 24100, 26400]


def load(tag):
    p = RES / f"{tag}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def copy_strings():
    node = ("global.window=global;require(process.argv[1]);process.stdout.write(JSON.stringify({s1:Gate0.copy.s1,"
            "s2:Gate0.copy.s2,s3:Gate0.copy.s3,s4:Gate0.copy.s4}))")
    out = subprocess.run(["node", "-e", node, str(APP / "src/core/copy.js")], capture_output=True, text=True)
    return json.loads(out.stdout)


def main():
    summary = {"cases": {}, "copy": {}, "colours": {}, "retyped": {}}
    handoff = HANDOFF.read_text(encoding="utf-8")
    spaced, stripped = re.sub(r"\s+", " ", handoff), re.sub(r"\s+", "", handoff)
    C = copy_strings()
    mono = [l for st in C["s1"]["monologue"] for l in st]

    # ---------------- per-case checks
    all_strings = []
    for p in sorted(RES.glob("*.json")):
        if p.name == "summary.json":
            continue
        r = json.loads(p.read_text(encoding="utf-8"))
        tag, ck = r["tag"], r["checks"]
        out = {"errors": r["errors"]}
        ff = ck.get("first_frame") or {}
        out["first_screen_is_s1"] = ck.get("first_screen") == "s1"
        out["skip_visible_first_frame"] = bool(ff.get("skipText") == "건너뛰기" and ff.get("skipEffectiveOpacity", 0) > 0.5)
        out["first_frame"] = ff
        out["fit"] = ck.get("fit")
        if "overlay_at_start" in ck:
            ov = ck["overlay_at_start"]
            out["only_s1_mounted"] = ov["sections"] == ["s1"]
            out["foreign_visible_elements_over_s1"] = ov["extra"]
            out["shell_layers"] = [(l["cls"], l["z"], l["opacity"], l["blend"], l["children"]) for l in ov["layers"]]
            out["stars"] = (ov["starsMode"], ov["starsAttr"])
            out["frame_background"] = ov["frameBackground"]
        if "plain_at_start" in ck:
            out["plain_at_start"] = ck["plain_at_start"]
            # first-frame pixels: everything that is not a star must be exactly #1B1A3A (no glow, no grain)
            img = Image.open(SHOTS / tag / "00_first_frame.png").convert("RGB")
            px = list(img.getdata())
            bg = (27, 26, 58)
            exact = sum(1 for q in px if q == bg)
            near = sum(1 for q in px if q != bg and max(abs(q[i] - bg[i]) for i in range(3)) <= 6)
            out["first_frame_pixels"] = {"exact_1B1A3A_pct": round(100 * exact / len(px), 2),
                                         "near_but_not_bg_pct": round(100 * near / len(px), 3),
                                         "corners_and_top": [img.getpixel(xy) for xy in ((2, 2), (img.width - 3, 2), (img.width // 2, 4),
                                                             (2, img.height - 3), (img.width // 2, img.height // 3))]}
        if "screens_lifecycle" in ck:
            lc = ck["screens_lifecycle"]
            secs = lc["secs"]
            trans = []
            for a_, b_ in zip(secs, secs[1:]):
                if a_["leaving"] is not None and b_["full"] is not None:
                    trans.append({"from": a_["id"], "to": b_["id"], "old_gone_after_ms": (a_["gone"] or 0) - a_["leaving"],
                                  "new_mounted_after_ms": b_["seen"] - a_["leaving"], "new_fully_in_after_ms": b_["full"] - a_["leaving"]})
            out["never_two_screens"] = lc["maxVisible"] == 1 and not lc["overlaps"]
            out["max_visible_screens"] = lc["maxVisible"]
            out["overlaps"] = lc["overlaps"][:5]
            out["transitions"] = trans
        if "monologue" in ck:
            def expect(at):
                lo = sum(1 for x in LINE_TIMES if x <= at - 150)
                hi = sum(1 for x in LINE_TIMES if x <= at + 150)
                return lo, hi
            out["monologue"] = [{"t": m["t"], "readAtMs": m.get("readAtMs"), "lines": m["lines"],
                                 "expected": expect(m.get("readAtMs", m["t"] * 1000)), "skipOk": m["skip"]["ok"],
                                 "skipOpacity": m["skip"]["opacity"], "shotMs": (m.get("shotStartMs"), m.get("shotEndMs"))}
                                for m in ck["monologue"]]
            out["monologue_pacing_ok"] = all(x["expected"][0] <= x["lines"] <= x["expected"][1] for x in out["monologue"])
            out["skip_visible_all_checkpoints"] = all(m["skip"]["ok"] for m in ck["monologue"])
            out["s1_to_s2_ms"] = (r["times"].get("s1_to_s2_ms"), EXPECT_HANDOFF_MS)
        for k in ("text_rules_s1", "text_rules_s2", "text_rules_s3", "text_rules_s4"):
            if k in ck:
                out[k] = "ok" if not ck[k]["bad"] and not ck[k]["hscroll"] else ck[k]
        if "s3_ready_attr" in ck:
            out["s3_ready"] = ck["s3_ready_attr"]
        if "handoff" in ck:
            out["handoff"] = ck["handoff"]
            out["handoff_ok"] = all(h["screen"] == "s5" and h["night"] == h["night"] for h in ck["handoff"]) and \
                [h["night"] for h in ck["handoff"]] == ["plain", "hopeful", "heavy", "wish"]
        if "extras" in ck:
            out["extras"] = ck["extras"]
        for k in ("strings_s1", "strings_s2", "strings_s3", "strings_s4"):
            for key, val in r.get(k, []):
                all_strings.append((tag, k[-2:], key, val))
        summary["cases"][tag] = out

    # ---------------- copy compare: every rendered string vs the handoff and vs copy.js
    bad, checked = [], 0
    by_screen = {}
    for tag, sid, key, val in all_strings:
        if key in ("stanzas", "signTiles", "signShown"):
            continue
        checked += 1
        ok_handoff = re.sub(r"\s+", " ", val) in spaced or re.sub(r"\s+", "", val) in stripped
        if not ok_handoff:
            bad.append((tag, sid, key, val, "not in handoff"))
        by_screen.setdefault(sid, set()).add((key, val))
    # exact equality with copy.js, in order
    for tag in {t for t, *_ in all_strings}:
        got = {(sid, k): v for t, sid, k, v in all_strings if t == tag}
        lines = [got.get(("s1", f"line{i}")) for i in range(len(mono))]
        if lines != mono: bad.append((tag, "s1", "lines", lines, "lines differ from copy.s1.monologue"))
        if got.get(("s1", "stanzas")) != str(len(C["s1"]["monologue"])): bad.append((tag, "s1", "stanzas", got.get(("s1", "stanzas")), "stanza count"))
        if got.get(("s1", "skip")) != C["s1"]["skip"]: bad.append((tag, "s1", "skip", got.get(("s1", "skip")), "skip"))
        if got.get(("s2", "greet")) not in C["s2"]["greetings"]: bad.append((tag, "s2", "greet", got.get(("s2", "greet")), "greeting"))
        if got.get(("s2", "button")) != C["s2"]["button"]: bad.append((tag, "s2", "button", got.get(("s2", "button")), "button"))
        if got.get(("s3", "signLabel")) != C["s3"]["sign"]: bad.append((tag, "s3", "signLabel", got.get(("s3", "signLabel")), "sign"))
        if got.get(("s3", "signShown")) != "GATE 0 / TERMINAL": bad.append((tag, "s3", "signShown", got.get(("s3", "signShown")), "sign tiles at ready"))
        if [got.get(("s3", "say0")), got.get(("s3", "say1"))] != C["s3"]["lines"]: bad.append((tag, "s3", "say", None, "lines"))
        if got.get(("s3", "button")) != C["s3"]["button"]: bad.append((tag, "s3", "button", got.get(("s3", "button")), "button"))
        if got.get(("s4", "title")) != C["s4"]["title"]: bad.append((tag, "s4", "title", got.get(("s4", "title")), "title"))
        for n in C["s4"]["nights"]:
            if got.get(("s4", "name:" + n["id"])) != n["name"] or got.get(("s4", "desc:" + n["id"])) != n["desc"]:
                bad.append((tag, "s4", n["id"], None, "night"))
    greet_seen = set()
    for c in summary["cases"].values():
        if "extras" in c:
            greet_seen |= set(c["extras"].get("greetings_seen_in_30_entries", []))
    for g in greet_seen:
        checked += 1
        if re.sub(r"\s+", " ", g) not in spaced:
            bad.append(("extras", "s2", "greet", g, "not in handoff"))
    summary["copy"] = {"strings_checked": checked, "distinct": sorted({v for _, _, k, v in all_strings if k not in ("stanzas", "signTiles", "signShown")} | greet_seen),
                       "all_three_greetings_seen": sorted(greet_seen) == sorted(C["s2"]["greetings"]),
                       "mismatches": bad, "ok": not bad}

    # ---------------- static scans of my own files
    allowed_rgb = {"0,0,0", "255,255,255", "27,26,58", "38,37,77", "201,182,228", "244,201,93", "251,249,246"}
    hangul = re.compile(r"[가-힣]")
    for sid in OWN:
        for ext in ("css", "js"):
            f = SCREENS / f"{sid}.{ext}"
            src = f.read_text(encoding="utf-8")
            code = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
            code = re.sub(r"(^|[^:])//.*", r"\1", code)
            hexes = re.findall(r"#[0-9a-fA-F]{3,8}\b", code)
            rgbs = [re.sub(r"\s", "", m) for m in re.findall(r"rgba?\(([^)]*)\)", code)]
            off = [h for h in hexes] + [r for r in rgbs if ",".join(r.split(",")[:3]) not in allowed_rgb]
            named = re.findall(r":\s*(?:[^;]*\s)?(white|black|red|blue|green|gray|grey|purple|navy)\b", code) if ext == "css" else []
            summary["colours"][f.name] = {"outside_tokens": off + named}
            summary["retyped"][f.name] = hangul.findall(code)

    (RES / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---------------- side-by-side sheets
    SHEETS.mkdir(exist_ok=True)
    try:
        font = ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 22)
    except OSError:
        font = ImageFont.load_default()
    groups = {"s1": ["00_first_frame", "01_s1_03s", "01_s1_08s", "01_s1_14s", "01_s1_22s", "01_s1_31s"],
              "s2-s4": ["02_s2", "03_s3_midflap", "04_s3_ready", "05_s4"]}
    pairs = [("proto_blocked_390", "app_blocked_390", "390"), ("proto_blocked_360", "app_blocked_360", "360"),
             ("proto_reduced_390", "app_reduced_390", "390_reduced")]
    made = []
    for ptag, atag, label in pairs:
        for gname, names in groups.items():
            cells = []
            for n in names:
                pa, aa = SHOTS / ptag / f"{n}.png", SHOTS / atag / f"{n}.png"
                if pa.exists() and aa.exists():
                    cells.append((n, Image.open(pa), Image.open(aa)))
            if not cells:
                continue
            cw, ch = cells[0][1].width // 2, cells[0][1].height // 2
            lab = 40
            sheet = Image.new("RGB", (len(cells) * (cw + 12) + 12, 2 * (ch + lab) + 24), (0, 0, 0))
            d = ImageDraw.Draw(sheet)
            for i, (n, a, b) in enumerate(cells):
                x = 12 + i * (cw + 12)
                d.text((x, 8), f"PROTOTYPE  {n}", fill=(251, 249, 246), font=font)
                sheet.paste(a.resize((cw, ch)), (x, lab))
                d.text((x, lab + ch + 12), f"MODULAR APP  {n}", fill=(244, 201, 93), font=font)
                sheet.paste(b.resize((cw, ch)), (x, 2 * lab + ch + 12))
            out = SHEETS / f"side_{label}_{gname}.png"
            sheet.save(out)
            made.append(out.name)
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk not in ("first_frame", "extras", "handoff", "fit", "shell_layers", "frame_background")}
                      for k, v in summary["cases"].items()}, ensure_ascii=False, indent=1))
    print("copy:", json.dumps({k: v for k, v in summary["copy"].items() if k != "distinct"}, ensure_ascii=False))
    print("colours:", summary["colours"])
    print("retyped Hangul in code (outside comments):", summary["retyped"])
    print("sheets:", made)


if __name__ == "__main__":
    main()
