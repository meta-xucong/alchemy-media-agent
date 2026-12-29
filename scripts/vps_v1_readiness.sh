#!/usr/bin/env bash
# Shared by the installer and both guarded activation and rollback.
# V1 performs synchronous restart recovery before it can serve /healthz.
wait_for_v1_ready() {
  local url="$1" started=$SECONDS deadline=$((SECONDS + 300)) remaining probe code
  while [ "$SECONDS" -lt "$deadline" ]; do
    remaining=$((deadline - SECONDS))
    [ "$remaining" -gt 0 ] || break
    probe=$((remaining < 3 ? remaining : 3))
    if code="$(curl --noproxy '*' -sS --connect-timeout 1 --max-time "$probe" \
        -o /dev/null -w '%{http_code}' "$url" 2>/dev/null)" && [ "$code" = 200 ]; then
      printf 'ALCHEMY_V1_READY_SECONDS=%s\n' "$((SECONDS - started))"
      return 0
    fi
    remaining=$((deadline - SECONDS))
    [ "$remaining" -gt 0 ] || break
    sleep "$((remaining < 2 ? remaining : 2))"
  done
  echo ALCHEMY_V1_READY_TIMEOUT=300 >&2
  return 1
}
