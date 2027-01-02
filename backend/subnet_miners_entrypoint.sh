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
AEROLOOP_MINER_SEED="${AEROLOOP_MINER_B_SEED:?set AEROLOOP_MINER_B_SEED}" \
AEROLOOP_MINER_STRATEGY="seeded-conservative" \
uvicorn aeroloop_subnet.miner:create_app --factory --host 0.0.0.0 --port 8919 &
pid_b=$!

pids="$pid_a $pid_b"
if [ -n "${AEROLOOP_MINER_C_HOTKEY:-}" ]; then
  AEROLOOP_MINER_HOTKEY="$AEROLOOP_MINER_C_HOTKEY" \
  AEROLOOP_MINER_STRATEGY="robust" \
  uvicorn aeroloop_subnet.miner:create_app --factory --host 0.0.0.0 --port 8920 &
  pid_c=$!
  pids="$pids $pid_c"
fi

shutdown() {
  # shellcheck disable=SC2086
  kill $pids 2>/dev/null || true
}
trap shutdown TERM INT

while :; do
  for pid in $pids; do
    if ! kill -0 "$pid" 2>/dev/null; then
      echo "one miner process exited; stopping the miner set" >&2
      shutdown
      exit 1
    fi
  done
  sleep 2
done
