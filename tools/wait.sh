#!/bin/bash
# tools/wait.sh LOGDIR [seconds]: waits until tools/suite.sh has finished in LOGDIR (at most that long), then prints failures and totals.
D=$1; T=${2:-60}; for ((i = 0; i < T; i++)); do [ -f "$D/.done" ] && break; sleep 1; done; [ -f "$D/.done" ] || echo "(still running)"
grep -h "${G:-FAIL\|SCRIPT ERR\|Parse Err\|^== .*:}" "$D"/*.log | cut -c1-${W:-240} | head -${N:-60}
