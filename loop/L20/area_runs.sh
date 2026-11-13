#!/usr/bin/env bash
# Area runners from loop/L20/head (HEAD src + this worker's test/), one lock per runner.
L20="$(cd "$(dirname "$0")" && pwd)"; H="$L20/head"
cd "$H"
flock /tmp/gate0.lock python3 test/mind/run.py > "$L20/area_mind.txt" 2>&1; echo "exit $?" >> "$L20/area_mind.txt"
flock /tmp/gate0.lock python3 test/ride/run_ride.py > "$L20/area_ride.txt" 2>&1; echo "exit $?" >> "$L20/area_ride.txt"
flock /tmp/gate0.lock bash -c '
  python3 -m http.server 8765 > /dev/null 2>&1 & S=$!
  for i in $(seq 50); do curl -fsS -o /dev/null http://localhost:8765/test/arrival/index.html 2>/dev/null && break; sleep 0.2; done
  python3 test/arrival/run.py; c=$?; kill $S; wait $S 2>/dev/null; exit $c' > "$L20/area_arrival.txt" 2>&1; echo "exit $?" >> "$L20/area_arrival.txt"
flock /tmp/gate0.lock python3 test/entrance/run_all.py > "$L20/area_entrance.txt" 2>&1; echo "exit $?" >> "$L20/area_entrance.txt"
