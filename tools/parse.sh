#!/bin/bash
# Compile every script inside the running project (autoloads available) and print real errors only.
# Knock-on errors ("could not parse global class", "cannot infer") are counted, not printed, unless ALL=1.
cd "$(dirname "$0")/.." || exit 1; . tools/env.sh
python3 tools/lint.py | grep -v " 0 problems"
[ "$IMPORT" = 0 ] || "$GD" --headless --path . --import >/dev/null 2>&1
"$GD" --headless --path . res://tests/parse.tscn 2>&1 | grep -E "SCRIPT ERROR|at: GDScript|^BAD|^parsed" | sed -e 's/SCRIPT ERROR: //' -e 's/ *at: GDScript::reload//' | awk '/^ *\(/{print prev, $0; prev=""; next} {if(prev!="")print prev; prev=$0} END{print prev}' | awk '!s[$0]++' > /tmp/_parse_$$.txt
if [ -n "$ALL" ]; then head -${LIMIT:-50} /tmp/_parse_$$.txt; else
grep -vE "Could not parse global class|Could not resolve class|Failed to compile depended|Could not resolve external class member" /tmp/_parse_$$.txt | head -${LIMIT:-50}
echo "($(grep -cE "Could not parse global class|Could not resolve class|Failed to compile depended|Could not resolve external class member" /tmp/_parse_$$.txt) knock-on errors hidden)"; fi
rm -f /tmp/_parse_$$.txt
