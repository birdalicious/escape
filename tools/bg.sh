#!/bin/bash
# Start tests in the background, one log each: tools/bg.sh LOGDIR name:part ... -- extra args. Read them with tools/show.sh LOGDIR.
cd "$(dirname "$0")/.." || exit 1; . tools/env.sh
D=$1; shift; mkdir -p "$D"; T=(); X=(); s=0; for a in "$@"; do [ "$a" = "--" ] && { s=1; continue; }; [ $s = 0 ] && T+=("$a") || X+=("$a"); done
for t in "${T[@]}"; do ( rm -f "$D/$t.log"; timeout "${TIMEOUT:-300}" "$GD" --headless --path . --fixed-fps 60 res://tests/run.tscn -- --test=${t%%:*} --part=$([[ $t == *:* ]] && echo "${t#*:}") "${X[@]}" >"$D/$t.log" 2>&1; echo "exit $?" >>"$D/$t.log" ) & done; wait
