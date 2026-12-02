#!/usr/bin/env python3
"""Compare every ride string and loading line shown on the page (shots/strings.json, written by
run_ride.py) with the handoff text.

1. Each string must occur in /home/claude/gate0_handoff.txt, compared like test/copy_check.py: exact with
   whitespace collapsed, or (PDF line wraps fall inside Korean words) with all whitespace removed.
2. The announce line must be the handoff template with [이름] = that ride's Korean name.
3. Pairing: each ride's name, description, quote and tag must be the row reassembled from the scrambled
   ride table (EXPECTED below, written from the handoff by hand), so a mix-up between rows is caught.
4. The four S8 lines must be the handoff's four lines, in order.
The board button label is not handoff text (she names none) and is reported, not checked.
"""
import json
import re
import sys
from pathlib import Path

HANDOFF = Path("/home/claude/gate0_handoff.txt").read_text(encoding="utf-8")
STRIPPED = re.sub(r"\s+", "", HANDOFF)
SPACED = re.sub(r"\s+", " ", HANDOFF)
DATA = json.loads((Path(__file__).parent / "shots" / "strings.json").read_text(encoding="utf-8"))

EXPECTED = {
    "train": ("Starlight Train", "별빛 열차", "천천히, 하지만 확실하게. 당신을 새로운 세계로 데려가는 열차예요.",
              '"때로는, 천천히 가는 것이 더 멀리 가요."', "A KINDER TOMORROW"),
    "ferry": ("Resonance Ferry", "레조넌스 페리", "고요한 물 위를 건너는 페리. 익숙한 경계를 넘어, 새로운 가능성으로.",
              '"흐르는 대로, 결국 닿게 될 거예요."', "A CALMER WORLD"),
    "comet": ("Comet Carriage", "코멧 캐리지", "별똥별을 타고, 찰나의 순간에. 당신의 소원이 향하는 곳으로 이동해요.",
              '"지금, 상상하는 그곳이 이미 가까워요."', "A BOLDER ME"),
    "liner": ("Drift Liner", "드리프트 라이너", "정해진 노선은 없어요. 어디로 갈지는 타봐야 알 수 있어요.",
              '"모르는 길이 더 멋진 풍경을 보여줄지 몰라요."', "A FREER ME"),
    "mist": ("Mist Crossing", "미스트 크로싱", "안개 속을 지나, 보이지 않는 반대편으로. 지금은 흐릿해도, 분명히 닿을 수 있어요.",
             '"보이지 않아도, 길은 이어져 있어요."', "A DEEPER ME"),
    "elevator": ("Moon Elevator", "문 엘리베이터", "달빛을 따라, 다른 층의 현실로. 지금보다 조금 더 높은 시선으로 이동해요.",
                 '"지금, 한 층 더 올라가 볼까요?"', "A HIGHER PERSPECTIVE"),
}
LINES = ["우주 항로를 계산 중입니다.", "당신의 현실이 재구성되고 있습니다.",
         "지금 느끼는 불안감은 새로운 차원으로 이동하는 중력가속도일 뿐입니다.", "가장 완벽한 엔딩을 향해 정렬 중입니다."]
TEMPLATE = "오늘 당신을 태울 탈것은 [이름]입니다. 어디로 향할지는 도착하기 전까지 알 수 없습니다."

bad, wrapped, n = [], set(), 0


def in_handoff(where, s):
    global n
    n += 1
    if re.sub(r"\s+", " ", s) in SPACED:
        return
    if re.sub(r"\s+", "", s) in STRIPPED:
        wrapped.add(s)
        return
    bad.append(f"{where}: not in handoff: {s!r}")


for i, l in enumerate(LINES):  # the expectations themselves come from the handoff
    in_handoff("expected", l)
in_handoff("expected", TEMPLATE)
for row in EXPECTED.values():
    for s in row:
        in_handoff("expected", s)

boards = set()
for rec in DATA:
    w = rec["where"]
    if "lines" in rec:
        for s in rec["lines"]:
            in_handoff(w, s)
        if rec["lines"] != LINES:
            bad.append(f"{w}: S8 lines differ or out of order: {rec['lines']}")
        continue
    ride = rec["ride"]
    exp = EXPECTED[ride]
    got = (rec["en"], rec["ko"], rec["desc"], rec["quote"], rec["tag"])
    for s in got + (rec["lead"],):
        in_handoff(w, s)
    if got != exp:
        bad.append(f"{w}: ride row mismatch\n   got {got}\n   exp {exp}")
    if rec["announce"] != TEMPLATE.replace("[이름]", rec["ko"]):
        bad.append(f"{w}: announce {rec['announce']!r}")
    if rec["lead"] != "오늘 당신을 데리러 올 것은...":
        bad.append(f"{w}: lead {rec['lead']!r}")
    boards.add(rec["board"])

print(f"compare_copy: {n} strings from {len(DATA)} page records checked against the handoff")
if wrapped:
    print(f"  {len(wrapped)} distinct strings match only across a PDF line wrap (spacing chosen by hand):")
    for s in sorted(wrapped):
        print("    " + s)
print(f"  board button label (not handoff text): {sorted(boards)}")
if bad:
    print("  MISMATCH:")
    for b in bad:
        print("   " + b)
    sys.exit(1)
print("  OK: every ride string, lead, announce and loading line matches the handoff.")
