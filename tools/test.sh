#!/bin/bash
# Run headless tests in parallel: tools/test.sh terrain move drive:hill ...   (extra args after --)
# name:part passes --part=part. Q=1 prints only failures, notes and the summary line.
cd "$(dirname "$0")/.." || exit 1; . tools/env.sh
T=(); X=(); s=0; for a in "$@"; do [ "$a" = "--" ] && { s=1; continue; }; [ $s = 0 ] && T+=("$a") || X+=("$a"); done
L=$(mktemp -d "${TMPDIR:-/tmp}/aat.XXXX")
for t in "${T[@]}"; do ( timeout "${TIMEOUT:-170}" "$GD" --headless --path . --fixed-fps 60 res://tests/run.tscn -- --test=${t%%:*} --part=$([[ $t == *:* ]] && echo "${t#*:}") "${X[@]}" >"$L/$t" 2>&1; echo "exit $?" >>"$L/$t" ) & done; wait
for t in "${T[@]}"; do
  awk -v q="${Q:-0}" '/^WARNING/{w=1;next} /resources still in use|ObjectDB instances leaked/{w=1;next} /^(SCRIPT ERROR|ERROR)/{w=0; if(!s[$0]++){print; e=6} else e=0; next} /^ +(at:|GDScript backtrace|\[[0-9]+\])/{if(!w&&e>0){print; e--} next} /^$/{next} /Godot Engine|^Vulkan/{next} /^  PASS/{w=0;e=0;if(q=="1")next} /^exit 0/{next} {w=0;e=0;print}' "$L/$t" | head -${LIMIT:-70}
done; rm -rf "$L"
