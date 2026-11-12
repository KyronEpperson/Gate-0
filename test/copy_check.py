#!/usr/bin/env python3
"""Verify every string in src/core/copy.js occurs in the handoff text.

Normalisation: whitespace only. The handoff was extracted from a PDF, so its line wraps fall anywhere,
including inside Korean words ("당신\\n을"). A string passes when it occurs in the handoff after all
whitespace is removed from both sides. Strings that pass only that way (not with whitespace collapsed to
single spaces) are listed as "wrap-joined" so a human can eyeball the spacing.

Keys named "id" are internal identifiers, not copy, and are skipped.
Usage: python3 test/copy_check.py   (exit code 1 on any mismatch)
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COPY = ROOT / "src" / "core" / "copy.js"
HANDOFF = Path("/home/claude/gate0_handoff.txt")

NODE = r"""
global.window = global;
require(process.argv[1]);
const out = [];
(function walk(v, path) {
  if (typeof v === "string") out.push([path, v]);
  else if (Array.isArray(v)) v.forEach((x, i) => walk(x, path + "[" + i + "]"));
  else if (v && typeof v === "object")
    Object.keys(v).forEach(k => { if (k !== "id") walk(v[k], path ? path + "." + k : k); });
})(window.Gate0.copy, "");
process.stdout.write(JSON.stringify(out));
"""


def main():
    raw = subprocess.run(["node", "-e", NODE, str(COPY)], capture_output=True, text=True)
    if raw.returncode != 0:
        print(raw.stderr)
        sys.exit(2)
    strings = json.loads(raw.stdout)
    text = HANDOFF.read_text(encoding="utf-8")
    stripped = re.sub(r"\s+", "", text)
    spaced = re.sub(r"\s+", " ", text)

    bad, joined = [], []
    for path, s in strings:
        if re.sub(r"\s+", " ", s) in spaced:
            continue
        if re.sub(r"\s+", "", s) in stripped:
            joined.append((path, s))
            continue
        bad.append((path, s))

    print(f"copy_check: {len(strings)} strings checked against {HANDOFF.name}")
    if joined:
        print(f"  {len(joined)} match only across a PDF line wrap (spacing chosen by hand):")
        for p, s in joined:
            print(f"    {p}: {s}")
    if bad:
        print(f"  MISMATCH: {len(bad)} string(s) not found in the handoff:")
        for p, s in bad:
            print(f"    {p}: {s}")
        sys.exit(1)
    print("  OK: every string occurs in the handoff.")


if __name__ == "__main__":
    main()
