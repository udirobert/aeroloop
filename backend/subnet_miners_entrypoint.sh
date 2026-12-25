#!/bin/sh
set -eu

: "${AEROLOOP_MINER_A_HOTKEY:?set AEROLOOP_MINER_A_HOTKEY}"
: "${AEROLOOP_MINER_B_HOTKEY:?set AEROLOOP_MINER_B_HOTKEY}"
: "${AEROLOOP_TRUSTED_VALIDATORS:?set AEROLOOP_TRUSTED_VALIDATORS}"

export AEROLOOP_SUBNET_AUTH="${AEROLOOP_SUBNET_AUTH:-1}"

AEROLOOP_MINER_HOTKEY="$AEROLOOP_MINER_A_HOTKEY" \
AEROLOOP_MINER_STRATEGY="heuristic" \
uvicorn aeroloop_subnet.miner:create_app --factory --host 0.0.0.0 --port 8918 &
pid_a=$!

AEROLOOP_MINER_HOTKEY="$AEROLOOP_MINER_B_HOTKEY" \
AEROLOOP_MINER_STRATEGY="conservative" \
uvicorn aeroloop_subnet.miner:create_app --factory --host 0.0.0.0 --port 8919 &
pid_b=$!

shutdown() {
  kill "$pid_a" "$pid_b" 2>/dev/null || true
}
trap shutdown TERM INT

while kill -0 "$pid_a" 2>/dev/null && kill -0 "$pid_b" 2>/dev/null; do
  sleep 2
done

echo "one miner process exited; stopping the pair" >&2
shutdown
wait "$pid_a" 2>/dev/null || true
wait "$pid_b" 2>/dev/null || true
exit 1
