#!/bin/bash
# Print test logs without engine chatter: tools/show.sh LOGDIR [name ...]; Q=1 only failures and summaries; N=lines per log.
D=$1; shift; [ $# = 0 ] && set -- $(ls "$D" | sed 's/\.log$//')
for t in "$@"; do
  awk -v q="${Q:-0}" '/^WARNING/{w=1;next} /resources still in use|ObjectDB instances leaked/{w=1;next} /^(SCRIPT ERROR|ERROR)/{w=0; if(!s[$0]++){print; e=6} else e=0; next} /^ +(at:|GDScript backtrace|\[[0-9]+\])/{if(!w&&e>0){print; e--} next} /^$/{next} /Godot Engine|^Vulkan/{next} /^  PASS/{w=0;e=0;if(q=="1")next} /^exit 0/{next} {w=0;e=0;print}' "$D/$t.log" | cut -c1-${W:-230} | tail -${N:-60}
done
