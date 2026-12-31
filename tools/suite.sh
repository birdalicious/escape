#!/bin/bash
# tools/suite.sh LOGDIR [-j N] item...   run many tests, N at a time (default 4), one log each. item = name[:part][@map][+opt=v...]
# With no items: the whole suite. Read results with tools/show.sh LOGDIR or: grep -h "FAIL\|^==" LOGDIR/*.log
cd "$(dirname "$0")/.." || exit 1; . tools/env.sh
D=$1; shift; J=4; [ "$1" = "-j" ] && { J=$2; shift 2; }; mkdir -p "$D"; rm -f "$D/.done"
ALL="terrain terrain@gloopnarus move armor:small armor:auto armor:at guns:direct guns:missile guns:arty guns:air drive:speed drive:turn drive:hill drive:park
fly:heli fly:aero fly:fail fly:crew fly:plane fly:wind fly:broken damage:blast damage:parts damage:shot damage:fire damage:crash damage:chain damage:air+n=2
ai:move ai:fight ai:detect ai:aid ai:statics ai:sleep ai:ride ai:town ai:armor ai:insert ai:heli ai:duel ai:plane ai:plane2 ai:plane3 ai:guns ai:perf sandbox:park sandbox:spawn sandbox:battles sandbox:misc sandbox:click wheel
zeus zeus@gloopnarus+mode=escape escape:cell escape:out escape:maps escape:sites escape:heat escape:shells escape:lift escape:border escape:all garrison:wake garrison:all garrison:send airmap:heli airmap:plane import:little"
[ $# = 0 ] && set -- $ALL
one() { i=$1; L="$D/${1//\//_}.log"; o=(); while [[ $i == *+* ]]; do o+=("--${i##*+}"); i=${i%+*}; done; m=""; [[ $i == *@* ]] && { m=${i#*@}; i=${i%%@*}; }; n=${i%%:*}; p=""; [[ $i == *:* ]] && p=${i#*:}
  [ -f "tests/test_$n.gd" ] || { echo "  FAIL  there is no test $n" >"$L"; return; }
  s=$(date +%s); timeout "${TIMEOUT:-300}" "$GD" --headless --path . --fixed-fps 60 res://tests/run.tscn -- --test=$n --part=$p ${m:+--map=$m} "${o[@]}" >"$L" 2>&1; echo "exit $? after $(( $(date +%s) - s )) s" >>"$L"; }
export -f one; export D TIMEOUT; printf '%s\n' "$@" | xargs -P "$J" -I{} bash -c 'one "$1"' _ {}
echo done >"$D/.done"
