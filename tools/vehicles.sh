#!/bin/bash
# tools/vehicles.sh [id...] : puts every vehicle (or the named ones) through tests/test_vehicles.gd and writes docs/VEHICLE_CHECKS.md
cd "$(dirname "$0")/.." || exit 1; . tools/env.sh; D=${LOGS:-$(mktemp -d)}; mkdir -p "$D/json"
IDS="$*"; [ -z "$IDS" ] && IDS=$(grep -o "^IDS.*" <(timeout 90 "$GD" --headless --path . -s res://tests/ids.gd 2>/dev/null) | cut -c5-)
I=(); for i in $IDS; do I+=("vehicles:player+id=$i+out=$D/json"); case $i in jet*|plane*) ;; *) I+=("vehicles:crew+id=$i+out=$D/json");; esac; done
TIMEOUT=400 tools/suite.sh "$D/logs" "${I[@]}"; grep -h "FAIL\|SCRIPT" "$D"/logs/*.log; python3 tools/vehicle_report.py "$D/json" docs/VEHICLE_CHECKS.md
