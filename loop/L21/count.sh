#!/bin/sh
# Counts hide/return lifecycle listeners (visibilitychange/pagehide/pageshow/freeze/resume/focus) in the three screens.
# Matches addEventListener(...) calls and the screens' own listen()/on() wrappers and subs tables.
cd "$(dirname "$0")/../.."
DIR=${1:-src/screens}
for f in s4.js s7.js s9.js; do
  n=$(grep -cE '("|\x27)(visibilitychange|pagehide|pageshow|freeze|resume|focus)("|\x27)' "$DIR/$f")
  d=$(grep -c 'dispatchEvent(new Event("focus"))' "$DIR/$f")
  echo "$f lifecycle-listener-lines=$n fake-focus=$d lines=$(wc -l < "$DIR/$f")"
done
