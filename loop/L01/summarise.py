#!/usr/bin/env python3
"""Summarise a probe JSON: python3 loop/L01/summarise.py loop/L01/probe_before.json"""
import json, sys
r = json.load(open(sys.argv[1]))
reach = [x for x in r if x['s5FullMs'] is not None and x['s5FullMs'] <= 3000 and x['s5Mounts'] == 1 and x['sessionNight'] == x['night']]
print(f"cases {len(r)}; reached S5 (shown <=3000 ms, one mount, right night): {len(reach)}")
print("every card top element at its centre in every case:", all(x['allCardsTop'] for x in r),
      "| off-screen cards:", sorted({n for x in r for n in x['offscreen']}) or "none", "| blockers:", sorted({b for x in r for b in x['blockers']}) or "none")
print("page errors:", sum(len(x['errors']) for x in r))
vis = [x for x in r if x['pressedVisibleMs'] is not None]
print(f"pressed state visible (gold border, screen >=0.9 opaque) in {len(vis)}/{len(r)}; "
      f"max screen opacity while gold: {min(x['goldMaxOpacity'] for x in r)}..{max(x['goldMaxOpacity'] for x in r)}")
if vis: print("  pressed visible ms: max", max(x['pressedVisibleMs'] for x in vis))
s5 = [x['s5FullMs'] for x in r if x['s5FullMs'] is not None]
print("S5 fully shown after input (ms): min", min(s5), "max", max(s5))
print("double-tap S5 mounts:", sorted({x['s5Mounts'] for x in r if x['double']}))
print("three stand-in loaded:", sorted({(x['three'], x['threeLoaded']) for x in r}))
print("ok (probe criteria):", sum(x['ok'] for x in r), "/", len(r))
