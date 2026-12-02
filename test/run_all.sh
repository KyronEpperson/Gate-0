#!/usr/bin/env bash
# Gate 0: run every test runner in sequence, under the shared lock, and write test/summary.json.
#
#   bash test/run_all.sh            full mode: every runner listed below (17). layout, regress and art build
#                                   the working tree into the log folder; layout and art fail only on findings
#                                   not in their baseline (test/layout/known_issues.json, test/art/known_issues.json);
#                                   regress fails when a loop check's count differs from test/regress/manifest.json
#   bash test/run_all.sh --quick    copy check, node --check on every src JS file, full flow
#   add --min to either             also build with build.py --min (into the log folder) and run the
#                                   full flow on that page (runner full_flow_min, after full_flow)
#   add --list to either            print the runners that mode would run (name and command), run nothing
#
# The shared lock (/tmp/gate0.lock) is taken ONCE for the whole run (the script re-runs itself under
# flock), so do not wrap this command in flock yourself. One failing or hanging runner never stops the
# rest: each runs with a time limit (GATE0_RUNNER_TIMEOUT seconds, default 1500). The helper server that
# test/arrival/run.py needs (python3 -m http.server 8765 in the app folder) is started and stopped here;
# if one is already serving this app folder on 8765 it is reused and left alone.
# Exit code: 0 when every runner passed, 1 otherwise. Logs: one file per runner in $GATE0_LOG_DIR
# (default: a fresh /tmp/gate0_run_all.XXXXXX); the path is printed and stored in the summary.
set -u

APP="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$APP/test/run_all.sh"

MODE=full
WITH_MIN=0
LIST=0
for a in "$@"; do
  case "$a" in
    --quick) MODE=quick ;;
    --full) MODE=full ;;
    --min) WITH_MIN=1 ;;
    --list) LIST=1 ;;
    -h|--help) sed -n '2,/^set -u/{/^set -u/d;p}' "$SELF"; LIST=1 ;;
    *) echo "unknown option: $a (use --quick, --min, --list or nothing)" >&2; exit 2 ;;
  esac
done

if [ "$LIST" = 0 ] && [ -z "${GATE0_LOCK_HELD:-}" ]; then
  echo "waiting for /tmp/gate0.lock ..."
  exec env GATE0_LOCK_HELD=1 flock /tmp/gate0.lock bash "$SELF" "$@"
fi

TIMEOUT="${GATE0_RUNNER_TIMEOUT:-1500}"
SERVER_PID=""
cleanup() { if [ -n "$SERVER_PID" ]; then kill "$SERVER_PID" 2>/dev/null; wait "$SERVER_PID" 2>/dev/null; fi; }
if [ "$LIST" = 1 ]; then
  LOGS='$LOGS'
  N_LISTED=0
  echo "runners ($MODE mode$([ "$WITH_MIN" = 1 ] && echo ', with --min flow')):"
else
LOGS="${GATE0_LOG_DIR:-$(mktemp -d /tmp/gate0_run_all.XXXXXX)}"
mkdir -p "$LOGS"
TSV="$LOGS/results.tsv"
: > "$TSV"
trap cleanup EXIT INT TERM
fi

cd "$APP" || exit 2
[ "$LIST" = 1 ] || echo "Gate 0 tests ($MODE mode$([ "$WITH_MIN" = 1 ] && echo ', with --min flow')), logs in $LOGS"

# run NAME COMMAND...   runs one runner, logs its output, records exit code and seconds
run() {
  local name="$1"; shift
  if [ "$LIST" = 1 ]; then N_LISTED=$((N_LISTED + 1)); printf '  %2d %-14s %s\n' "$N_LISTED" "$name" "$*"; return 0; fi
  local log="$LOGS/$name.log" t0 t1 code
  printf '  %-16s ... ' "$name"
  t0=$(date +%s.%N)
  timeout --kill-after=10 "$TIMEOUT" "$@" > "$log" 2>&1
  code=$?
  t1=$(date +%s.%N)
  printf 'exit %s\n' "$code"
  printf '%s\t%s\t%s\t%s\n' "$name" "$code" "$(echo "$t1 - $t0" | bc)" "$*" >> "$TSV"
}

# node --check on every JS file under src/ (one log, one result)
node_check() {
  local f bad=0 n=0
  while IFS= read -r f; do
    n=$((n + 1))
    if node --check "$f" 2>&1; then echo "ok   $f"; else echo "FAIL $f"; bad=$((bad + 1)); fi
  done < <(find src -name '*.js' | sort)
  echo "node_check: $n files, $bad failed"
  [ "$bad" -eq 0 ]
}
export -f node_check

# Start the arrival helper server on 8765 unless one already serves this folder.
arrival_server() {
  [ "$LIST" = 1 ] && return 0
  if curl -fsS -o /dev/null "http://localhost:8765/test/arrival/run.py" 2>/dev/null &&
     cmp -s <(curl -fsS "http://localhost:8765/test/arrival/run.py") test/arrival/run.py; then
    echo "  (port 8765 already serves this app folder; reusing it)"
    return 0
  fi
  python3 -m http.server 8765 > "$LOGS/http_server_8765.log" 2>&1 &
  SERVER_PID=$!
  for _ in $(seq 1 50); do
    curl -fsS -o /dev/null "http://localhost:8765/test/arrival/index.html" 2>/dev/null && return 0
    kill -0 "$SERVER_PID" 2>/dev/null || break
    sleep 0.2
  done
  echo "  (could not start python3 -m http.server 8765; see $LOGS/http_server_8765.log)"
  return 1
}

run copy_check   python3 test/copy_check.py
run node_check   bash -c 'node_check'
run full_flow    python3 test/full_flow.py
if [ "$WITH_MIN" = 1 ]; then
  # The --min build goes to the log folder (dist/ is left alone); screenshots there too.
  # (one line: run() stores the command in a one-line-per-runner TSV)
  run full_flow_min bash -c 'python3 build.py --min --out "$1/index.min.html" && python3 test/full_flow.py --page "$1/index.min.html" --shots "$1/full_flow_min_shots"' _ "$LOGS"
fi

if [ "$MODE" = full ]; then
  run probe_built    python3 test/ride/probe_built.py runall   # uses test/full_flow_page.html from full_flow
  run core           python3 test/core/run_core.py
  run entrance       python3 test/entrance/run_all.py
  run mind           python3 test/mind/run.py
  run ride           python3 test/ride/run_ride.py
  run ride_copy      python3 test/ride/compare_copy.py           # uses shots/strings.json from ride
  run records        python3 test/records/run.py
  run records_mail   node test/records/mail_test.js
  arrival_server
  run arrival        python3 test/arrival/run.py
  cleanup; SERVER_PID=""
  run s8direct       python3 test/core/s8direct/run.py
  run layout_probe   python3 test/core/layout_probe.py "$LOGS/layout_probe.json"
  run layout         python3 test/layout/run_layout.py --out "$LOGS/layout"   # audit vs known_issues.json
  # the loop's per-iteration checks on one build of the working tree, counts vs test/regress/manifest.json
  run regress        bash -c 'python3 build.py --out "$1/regress_page.html" >/dev/null && python3 test/regress/run.py --page "$1/regress_page.html" --logs "$1/regress"' _ "$LOGS"
  run art            python3 test/art/run_art.py --out "$LOGS/art"          # picture audit vs test/art/known_issues.json
fi

if [ "$LIST" = 1 ]; then echo "$N_LISTED runners"; exit 0; fi

python3 - "$TSV" "$LOGS" "$MODE" "$APP/test/summary.json" <<'PY'
import json, re, sys
from pathlib import Path

tsv, logs, mode, out = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
APP = out.parent.parent
ERR = re.compile(r"FAIL|Error|error:|Traceback|MISMATCH|cannot |not found")


def ints(m):
    return {k: int(v) for k, v in m.groupdict().items()} if m else {}


def counts(name, text):
    """Pull the runner's own numbers out of its output (only what it prints)."""
    if name == "copy_check":
        c = ints(re.search(r"copy_check: (?P<strings>\d+) strings", text))
        m = re.search(r"MISMATCH: (\d+)", text)
        c["mismatches"] = int(m.group(1)) if m else 0
        return c
    if name == "node_check":
        return ints(re.search(r"node_check: (?P<files>\d+) files, (?P<failed>\d+) failed", text))
    if name in ("full_flow", "full_flow_min"):
        rows = re.findall(r"^\[(\w+)\] (PASS|FAIL): (\d+) failure\(s\), (\d+) script error\(s\)", text, re.M)
        if not rows:
            return {}
        return {"passes": len(rows), "passes_ok": sum(r[1] == "PASS" for r in rows),
                "failures": sum(int(r[2]) for r in rows), "script_errors": sum(int(r[3]) for r in rows)}
    if name == "core":
        rows = re.findall(r"^\[(\w+)\] (PASS|FAIL)", text, re.M)
        return {"runs": len(rows), "failed": sum(r[1] == "FAIL" for r in rows)} if rows else {}
    if name == "mind":
        return ints(re.search(r"(?P<checks>\d+) checks, (?P<failed>\d+) failed", text))
    if name in ("ride", "probe_built"):
        return ints(re.search(r"^(?P<failures>\d+) failure\(s\)", text, re.M))
    if name == "ride_copy":
        return ints(re.search(r"compare_copy: (?P<strings>\d+) strings from (?P<records>\d+) page records", text))
    if name in ("records", "records_mail"):
        ok, bad = len(re.findall(r"^  ok   ", text, re.M)), len(re.findall(r"^  FAIL ", text, re.M))
        return {"checks": ok + bad, "failed": bad} if ok + bad else {}
    if name == "arrival":
        m = re.search(r"(\d+)/(\d+) checks passed", text)
        return {"checks": int(m.group(2)), "failed": int(m.group(2)) - int(m.group(1))} if m else {}
    if name == "layout":
        return ints(re.search(r"layout: (?P<measurements>\d+) measurements, (?P<findings>\d+) findings; .*?"
                              r"new (?P<new>\d+), worse (?P<worse>\d+), gone (?P<gone>\d+)", text))
    if name == "s8direct":
        return {"nights": len(re.findall(r"^\w+ mid ", text, re.M))}
    if name == "regress":
        return ints(re.search(r"regress: (?P<matched>\d+)/(?P<checks>\d+) checks match the manifest, "
                              r"(?P<assertions>\d+) assertions passed, wall (?P<wall_s>\d+) s", text))
    if name == "art":
        return ints(re.search(r"art: (?P<states>\d+) states, (?P<findings>\d+) findings; baseline \d+, matched \d+; "
                              r"new (?P<new>\d+), gone (?P<gone>\d+), not driven (?P<not_driven>\d+)", text))
    return {}


def entrance_verdict(text):
    """entrance/run_all.py always exits 0; judge it from its runner exit codes and results/summary.json."""
    probs = []
    m = re.search(r"runner exit codes: (\{.*\})", text)
    if not m:
        return ["no 'runner exit codes' line"], {}
    codes = eval(m.group(1), {})  # a printed dict of str -> int
    probs += [f"case {k} exit {v}" for k, v in codes.items() if v != 0]
    p = APP / "test" / "entrance" / "results" / "summary.json"
    try:
        s = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return probs + [f"cannot read {p.name}: {e}"], {"cases": len(codes)}
    for tag, c in s.get("cases", {}).items():
        if c.get("errors"):
            probs.append(f"{tag}: page errors {c['errors'][:2]}")
        for k, v in c.items():
            if v is False:
                probs.append(f"{tag}: {k} false")
            if k.startswith("text_rules") and v != "ok":
                probs.append(f"{tag}: {k} {v}")
            if k in ("overlaps", "foreign_visible_elements_over_s1") and v:
                probs.append(f"{tag}: {k} {v}")
    cp = s.get("copy", {})
    if not cp.get("ok"):
        probs.append(f"copy mismatches: {cp.get('mismatches')}")
    for f, v in s.get("colours", {}).items():
        if v.get("outside_tokens"):
            probs.append(f"{f}: colours outside tokens {v['outside_tokens']}")
    for f, v in s.get("retyped", {}).items():
        if v:
            probs.append(f"{f}: retyped Hangul in code")
    return probs, {"cases": len(s.get("cases", {})), "copy_strings": cp.get("strings_checked"), "problems": len(probs)}


rows = []
for line in tsv.read_text().splitlines():
    name, code, secs, cmd = line.split("\t", 3)
    code = int(code)
    log = logs / f"{name}.log"
    text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    status = "pass" if code == 0 else "fail"
    c = counts(name, text)
    problems = []
    if name == "entrance" and code == 0:
        problems, c = entrance_verdict(text)
        status = "pass" if not problems else "fail"
    if name == "s8direct" and re.search(r"errors \[(?!\])", text):
        status, problems = "fail", ["page errors printed"]
    if code in (124, 137):
        problems.append(f"timed out (exit {code})")
    r = {"name": name, "command": cmd, "status": status, "exit_code": code, "seconds": round(float(secs), 1),
         "counts": c, "log": str(log)}
    if status == "fail":
        lines = [l.rstrip() for l in text.splitlines() if l.strip()]
        first = []
        for i, l in enumerate(lines):  # a top-level exception line (end of a traceback) and what follows it
            if re.match(r"^[\w.]*(Error|Exception)\b.*:", l):
                first = lines[i:i + 3]
                break
        first += [l for l in lines if ERR.search(l) and l not in first and not l.startswith("  ")][:6 - len(first)]
        first = first or lines[-6:]
        r["first_error_lines"] = problems[:8] if problems else first
    rows.append(r)

failed = [r for r in rows if r["status"] != "pass"]
summary = {"mode": mode, "ok": not failed, "runners": rows, "failed": [r["name"] for r in failed],
           "logs": str(logs)}
out.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def fmt(c):
    return ", ".join(f"{k} {v}" for k, v in c.items()) or "-"


print()
print(f"{'runner':<14} {'status':<6} {'secs':>6}  counts")
print(f"{'-' * 14} {'-' * 6} {'-' * 6}  {'-' * 40}")
for r in rows:
    print(f"{r['name']:<14} {r['status'].upper():<6} {r['seconds']:>6.1f}  {fmt(r['counts'])}")
print()
for r in failed:
    print(f"FAIL {r['name']} ({r['log']}):")
    for l in r["first_error_lines"]:
        print("    " + l[:200])
print(f"{len(rows) - len(failed)}/{len(rows)} runners passed. Summary: {out}")
sys.exit(1 if failed else 0)
PY
