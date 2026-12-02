#!/usr/bin/env bash
# Run one scripted SITL flight: physics backend + ArduCopter + fly.py, then clean up.
#   [INSTANCE=n] [EXTRA_PARM=file] ./sitl.sh <run_dir> [backend --set overrides...]
# Needs ARDUPILOT (checkout with build/sitl/bin/arducopter) and PYTHON (with pymavlink).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ARDUPILOT="${ARDUPILOT:-$HOME/workspace/ardupilot}"
PYTHON="${PYTHON:-$HOME/workspace/ardupilot-venv/bin/python}"
RUN="$1"; shift
SETS=()
for s in "$@"; do SETS+=(--set "$s"); done
PARMS="$ARDUPILOT/Tools/autotest/default_params/copter.parm,$HERE/bicopter.parm${EXTRA_PARM:+,$EXTRA_PARM}"

# each instance N uses MAVLink TCP 5760+10N and JSON UDP 9002+10N
INSTANCE="${INSTANCE:-0}"
MAV_PORT=$((5760 + 10 * INSTANCE))
JSON_PORT=$((9002 + 10 * INSTANCE))
mkdir -p "$RUN"
cd "$RUN"
"$PYTHON" "$HERE/backend.py" "$HERE/bicopter.json" --port "$JSON_PORT" "${SETS[@]}" > backend.log 2>&1 &
BACKEND=$!
"$ARDUPILOT/build/sitl/bin/arducopter" --model JSON:127.0.0.1 -I"$INSTANCE" --speedup "${SPEEDUP:-1}" \
    --home -35.363261,149.165230,584,0 --defaults "$PARMS" > sitl.log 2>&1 &
SITL=$!
trap 'kill -9 $SITL $BACKEND 2>/dev/null || true' EXIT  # SITL ignores SIGTERM
"$PYTHON" "$HERE/fly.py" --connect "tcp:127.0.0.1:$MAV_PORT" --out "$RUN/flight.csv" ${FLY_ARGS:-}
