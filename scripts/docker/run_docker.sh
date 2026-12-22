#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
IMAGE="${IMAGE:-ghcr.io/cooked-labs/sync-spotify-to-ytmusic:latest}"
CHROME_DEBUG_HOST="${CHROME_DEBUG_HOST:-host.docker.internal}"
CHROME_DEBUG_PORT="${CHROME_DEBUG_PORT:-9222}"
LOG_DIR="${LOG_DIR:-$REPO_ROOT/log}"

mkdir -p "$LOG_DIR"

ensure_host_chrome() {
  if [ "${START_CHROME:-1}" != "1" ]; then
    return 0
  fi

  case "$CHROME_DEBUG_HOST" in
    host.docker.internal|127.0.0.1|localhost) ;;
    *)
      return 0
      ;;
  esac

  local cdp_check_url="http://127.0.0.1:${CHROME_DEBUG_PORT}/json/version"
  if command -v curl >/dev/null 2>&1 && curl -sf --max-time 2 "$cdp_check_url" >/dev/null 2>&1; then
    echo "==> Reusing existing Chrome debug session on port ${CHROME_DEBUG_PORT}."
    return 0
  fi

  local user_data_dir="$REPO_ROOT/chrome_debug"
  mkdir -p "$user_data_dir"

  if command -v tasklist.exe >/dev/null 2>&1; then
    if ! tasklist.exe /FI "IMAGENAME eq chrome.exe" 2>/dev/null | grep -qi "chrome.exe"; then
      rm -f "$user_data_dir"/Singleton*
    fi
  elif ! pgrep -f "chrome" >/dev/null 2>&1; then
    rm -f "$user_data_dir"/Singleton*
  fi

  local chrome_bin=""
  for candidate in \
    "/c/Program Files/Google/Chrome/Application/chrome.exe" \
    "/c/Program Files (x86)/Google/Chrome/Application/chrome.exe" \
    "${LOCALAPPDATA:-}/Google/Chrome/Application/chrome.exe" \
    "/mnt/c/Program Files/Google/Chrome/Application/chrome.exe" \
    "/mnt/c/Program Files (x86)/Google/Chrome/Application/chrome.exe" \
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
    "$(command -v google-chrome 2>/dev/null || true)" \
    "$(command -v chromium 2>/dev/null || true)" \
    "$(command -v chromium-browser 2>/dev/null || true)"; do
    if [ -n "$candidate" ] && [ -x "$candidate" ]; then
      chrome_bin="$candidate"
      break
    fi
  done

  if [ -z "$chrome_bin" ]; then
    echo "WARNING: Could not find Chrome automatically."
    echo "Start Chrome manually with --remote-debugging-port=${CHROME_DEBUG_PORT} --user-data-dir=\"${user_data_dir}\""
    return 0
  fi

  local launch_user_data_dir="$user_data_dir"
  if command -v cygpath >/dev/null 2>&1 && [[ "$chrome_bin" == *.exe ]]; then
    launch_user_data_dir="$(cygpath -w "$user_data_dir")"
  elif command -v wslpath >/dev/null 2>&1 && [[ "$chrome_bin" == *.exe ]]; then
    launch_user_data_dir="$(wslpath -w "$user_data_dir")"
  fi

  echo "==> Starting Chrome on host with remote debugging on port ${CHROME_DEBUG_PORT}..."
  nohup "$chrome_bin" \
    --remote-debugging-port="${CHROME_DEBUG_PORT}" \
    --user-data-dir="${launch_user_data_dir}" \
    --no-first-run \
    --no-default-browser-check \
    >/dev/null 2>&1 &

  if command -v curl >/dev/null 2>&1; then
    for _ in $(seq 1 40); do
      if curl -sf --max-time 1 "$cdp_check_url" >/dev/null 2>&1; then
        echo "==> Chrome remote debugging port is ready."
        return 0
      fi
      sleep 0.5
    done
    echo "WARNING: Chrome launched, but ${cdp_check_url} did not respond in time."
  else
    sleep 3
  fi
}

ensure_host_chrome

if [ "${PULL:-1}" = "1" ]; then
  docker pull "$IMAGE"
fi

if [ "$#" -eq 0 ]; then
  set -- python3 -u scripts/local/run_sync_with_retry.py
fi
CMD_STR=""
for arg in "$@"; do
  CMD_STR="$CMD_STR $(printf '%q' "$arg")"
done
DOCKER_TTY_FLAGS=("-it")
CONTAINER_NAME="${CONTAINER_NAME:-sync-spotify-ytmusic}"

DOCKER_ARGS=(
  run
  "${DOCKER_TTY_FLAGS[@]}"
  --rm
  --init
  --ipc=host
  --name "${CONTAINER_NAME}"
  -v "${LOG_DIR}:/app/log"
  -e "PYTHONUNBUFFERED=1"
  -e "CHROME_DEBUG_HOST=127.0.0.1"
  -e "CHROME_DEBUG_PORT=${CHROME_DEBUG_PORT}"
  -e "CDP_URL=http://127.0.0.1:${CHROME_DEBUG_PORT}"
  -e "RELAY_TARGET_HOST=${CHROME_DEBUG_HOST}"
  -e "CMD_STR=${CMD_STR}"
  -e "RELAY_B64=aW1wb3J0IG9zLCBzb2NrZXQsIHN5cywgdGhyZWFkaW5nCgpsaXN0ZW5faG9zdCA9ICIxMjcuMC4wLjEiCnBvcnQgPSBpbnQob3MuZW52aXJvbi5nZXQoIkNIUk9NRV9ERUJVR19QT1JUIiwgIjkyMjIiKSkKcmF3X3RhcmdldCA9IG9zLmVudmlyb24uZ2V0KCJSRUxBWV9UQVJHRVRfSE9TVCIsICIxOTIuMTY4LjY1LjI1NCIpCnRhcmdldF9ob3N0ID0gIjE5Mi4xNjguNjUuMjU0IiBpZiByYXdfdGFyZ2V0IGluICgiaG9zdC5kb2NrZXIuaW50ZXJuYWwiLCAibG9jYWxob3N0IiwgIjEyNy4wLjAuMSIpIGVsc2UgcmF3X3RhcmdldAoKZGVmIHBpcGUoc3JjLCBkc3QpOgogICAgdHJ5OgogICAgICAgIHdoaWxlIFRydWU6CiAgICAgICAgICAgIGRhdGEgPSBzcmMucmVjdig2NTUzNikKICAgICAgICAgICAgaWYgbm90IGRhdGE6CiAgICAgICAgICAgICAgICBicmVhawogICAgICAgICAgICBkc3Quc2VuZGFsbChkYXRhKQogICAgZXhjZXB0IEV4Y2VwdGlvbjoKICAgICAgICBwYXNzCiAgICBmaW5hbGx5OgogICAgICAgIGZvciBzIGluIChzcmMsIGRzdCk6CiAgICAgICAgICAgIHRyeToKICAgICAgICAgICAgICAgIHMuY2xvc2UoKQogICAgICAgICAgICBleGNlcHQgRXhjZXB0aW9uOgogICAgICAgICAgICAgICAgcGFzcwoKZGVmIHJld3JpdGVfaG9zdF9oZWFkZXIoYnVmOiBieXRlcywgZXhwZWN0ZWRfaG9zdDogc3RyKSAtPiBieXRlczoKICAgIGhlYWRlcl9lbmQgPSBidWYuZmluZChiIlxyXG5cclxuIikKICAgIGlmIGhlYWRlcl9lbmQgPT0gLTE6CiAgICAgICAgcmV0dXJuIGJ1ZgogICAgaGVhZCA9IGJ1Zls6aGVhZGVyX2VuZF0uZGVjb2RlKCJsYXRpbi0xIiwgZXJyb3JzPSJyZXBsYWNlIikKICAgIHRhaWwgPSBidWZbaGVhZGVyX2VuZDpdCiAgICBsaW5lcyA9IGhlYWQuc3BsaXQoIlxyXG4iKQogICAgb3V0ID0gW10KICAgIHJlcGxhY2VkID0gRmFsc2UKICAgIGZvciBsaW5lIGluIGxpbmVzOgogICAgICAgIGlmIGxpbmUubG93ZXIoKS5zdGFydHN3aXRoKCJob3N0OiIpOgogICAgICAgICAgICBvdXQuYXBwZW5kKGYiSG9zdDoge2V4cGVjdGVkX2hvc3R9IikKICAgICAgICAgICAgcmVwbGFjZWQgPSBUcnVlCiAgICAgICAgZWxzZToKICAgICAgICAgICAgb3V0LmFwcGVuZChsaW5lKQogICAgaWYgbm90IHJlcGxhY2VkOgogICAgICAgIG91dC5hcHBlbmQoZiJIb3N0OiB7ZXhwZWN0ZWRfaG9zdH0iKQogICAgcmV0dXJuICgiXHJcbiIuam9pbihvdXQpKS5lbmNvZGUoImxhdGluLTEiKSArIHRhaWwKCmRlZiBoYW5kbGUoY2xpZW50KToKICAgIHRyeToKICAgICAgICB1cHN0cmVhbSA9IHNvY2tldC5jcmVhdGVfY29ubmVjdGlvbigodGFyZ2V0X2hvc3QsIHBvcnQpLCB0aW1lb3V0PTUpCiAgICBleGNlcHQgRXhjZXB0aW9uIGFzIGV4YzoKICAgICAgICBwcmludChmIltyZWxheV0gdXBzdHJlYW0gY29ubmVjdCBmYWlsZWQgKHt0YXJnZXRfaG9zdH06e3BvcnR9KToge2V4Y30iLCBmaWxlPXN5cy5zdGRlcnIsIGZsdXNoPVRydWUpCiAgICAgICAgY2xpZW50LmNsb3NlKCkKICAgICAgICByZXR1cm4KCiAgICB0cnk6CiAgICAgICAgY2xpZW50LnNldHRpbWVvdXQoMi4wKQogICAgICAgIGZpcnN0ID0gY2xpZW50LnJlY3YoNjU1MzYpCiAgICAgICAgY2xpZW50LnNldHRpbWVvdXQoTm9uZSkKICAgICAgICBpZiBmaXJzdDoKICAgICAgICAgICAgcmV3cml0dGVuID0gcmV3cml0ZV9ob3N0X2hlYWRlcihmaXJzdCwgZiJsb2NhbGhvc3Q6e3BvcnR9IikKICAgICAgICAgICAgdXBzdHJlYW0uc2VuZGFsbChyZXdyaXR0ZW4pCiAgICBleGNlcHQgRXhjZXB0aW9uIGFzIGV4YzoKICAgICAgICBwcmludChmIltyZWxheV0gaW5pdGlhbCB3cml0ZSBmYWlsZWQ6IHtleGN9IiwgZmlsZT1zeXMuc3RkZXJyLCBmbHVzaD1UcnVlKQogICAgICAgIGZvciBzIGluIChjbGllbnQsIHVwc3RyZWFtKToKICAgICAgICAgICAgdHJ5OgogICAgICAgICAgICAgICAgcy5jbG9zZSgpCiAgICAgICAgICAgIGV4Y2VwdCBFeGNlcHRpb246CiAgICAgICAgICAgICAgICBwYXNzCiAgICAgICAgcmV0dXJuCgogICAgdGhyZWFkaW5nLlRocmVhZCh0YXJnZXQ9cGlwZSwgYXJncz0oY2xpZW50LCB1cHN0cmVhbSksIGRhZW1vbj1UcnVlKS5zdGFydCgpCiAgICB0aHJlYWRpbmcuVGhyZWFkKHRhcmdldD1waXBlLCBhcmdzPSh1cHN0cmVhbSwgY2xpZW50KSwgZGFlbW9uPVRydWUpLnN0YXJ0KCkKCnNydiA9IHNvY2tldC5zb2NrZXQoc29ja2V0LkFGX0lORVQsIHNvY2tldC5TT0NLX1NUUkVBTSkKc3J2LnNldHNvY2tvcHQoc29ja2V0LkFGX1NPQ0tFVCBpZiBGYWxzZSBlbHNlIHNvY2tldC5TT0xfU09DS0VULCBzb2NrZXQuU09fUkVVU0VBRERSLCAxKQpzcnYuYmluZCgobGlzdGVuX2hvc3QsIHBvcnQpKQpzcnYubGlzdGVuKDY0KQpwcmludChmIltyZWxheV0gbGlzdGVuaW5nIG9uIHtsaXN0ZW5faG9zdH06e3BvcnR9IC0+IHt0YXJnZXRfaG9zdH06e3BvcnR9IChIb3N0OiBsb2NhbGhvc3Q6e3BvcnR9KSIsIGZpbGU9c3lzLnN0ZGVyciwgZmx1c2g9VHJ1ZSkKd2hpbGUgVHJ1ZToKICAgIGMsIF8gPSBzcnYuYWNjZXB0KCkKICAgIHRocmVhZGluZy5UaHJlYWQodGFyZ2V0PWhhbmRsZSwgYXJncz0oYywpLCBkYWVtb249VHJ1ZSkuc3RhcnQoKQo="
  --add-host=host.docker.internal:host-gateway
  "${IMAGE}"
  sh
  -c
  "sh -c \"\$(echo c2V0IC1lCnB5dGhvbjMgLWMgJ2ltcG9ydCBiYXNlNjQsIG9zLCBwYXRobGliOyBwYXRobGliLlBhdGgoIi90bXAvY2RwX3JlbGF5LnB5Iikud3JpdGVfYnl0ZXMoYmFzZTY0LmI2NGRlY29kZShvcy5lbnZpcm9uWyJSRUxBWV9CNjQiXSkpJwpweXRob24zIC11IC90bXAvY2RwX3JlbGF5LnB5ICYKUkVMQVlfUElEPSQhCnRyYXAgJ2tpbGwgIiRSRUxBWV9QSUQiID4vZGV2L251bGwgMj4mMSB8fCB0cnVlOyB3YWl0ICIkUkVMQVlfUElEIiA+L2Rldi9udWxsIDI+JjEgfHwgdHJ1ZScgRVhJVCBJTlQgVEVSTQpSRUFEWT0wCmZvciBfIGluICQoc2VxIDEgNDApOyBkbwogIGlmIHB5dGhvbjMgLWMgJ2ltcG9ydCBvcywgc29ja2V0OyBzPXNvY2tldC5jcmVhdGVfY29ubmVjdGlvbigoIjEyNy4wLjAuMSIsIGludChvcy5lbnZpcm9uWyJDSFJPTUVfREVCVUdfUE9SVCJdKSksIHRpbWVvdXQ9MC41KTsgcy5jbG9zZSgpJyA+L2Rldi9udWxsIDI+JjE7IHRoZW4KICAgIFJFQURZPTEKICAgIGJyZWFrCiAgZmkKICBzbGVlcCAwLjEKZG9uZQppZiBbICIkUkVBRFkiIC1uZSAxIF07IHRoZW4KICBlY2hvICJFUlJPUjogQ0RQIHJlbGF5IGRpZCBub3Qgc3RhcnQgb24gMTI3LjAuMC4xOiRDSFJPTUVfREVCVUdfUE9SVCIgPiYyCiAgZXhpdCAxCmZpCmVjaG8gIltyZWxheV0gc3RhcnRpbmc6ICRDTURfU1RSIiA+JjIKZXZhbCAiJENNRF9TVFIiCg== | base64 -d)\""
)

MSYS_NO_PATHCONV=1 exec docker "${DOCKER_ARGS[@]}"
