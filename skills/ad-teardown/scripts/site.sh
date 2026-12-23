#!/usr/bin/env bash
# site.sh - launch, stop or check the research site of an ad-teardown folder.
#
#   site.sh start  [ANALYSIS_DIR] [--port 8765] [--host 127.0.0.1] [--no-build]
#   site.sh stop   [--port 8765]
#   site.sh status [--port 8765]
#
# start   stops whatever site server holds the port, rebuilds site/ (build_site.py, a few seconds), then runs
#         serve.py on ANALYSIS_DIR (default: the current folder) in a tmux session named site-<port>.
#         Prints the URL and the SSH-tunnel command for opening it from another machine.
# stop    stops the site server on the port, whichever way it was started (tmux, nohup, by hand).
# status  shows what is serving the port.
#
# It only ever stops a site server (serve.py or python -m http.server). Anything else on the port is left
# alone; pick another port with --port.
# --host 0.0.0.0 serves on the LAN instead of this machine only.
# Each analysis folder also gets a ./site.sh shortcut from build_site.py: `./site.sh` = start, `./site.sh stop`.
set -euo pipefail

HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
cmd="${1:-}"
[ $# -gt 0 ] && shift
dir=""; port=8765; host=127.0.0.1; build=1
while [ $# -gt 0 ]; do
  case "$1" in
    --port) port="$2"; shift 2 ;;
    --host) host="$2"; shift 2 ;;
    --no-build) build=0; shift ;;
    -h|--help) sed -n '2,19p' "$0"; exit 0 ;;
    -*) echo "unknown option: $1" >&2; exit 2 ;;
    *) dir="$1"; shift ;;
  esac
done

pids_on_port() {
  if command -v ss >/dev/null; then
    ss -ltnpH "sport = :$port" 2>/dev/null | { grep -o 'pid=[0-9]*' || true; } | cut -d= -f2 | sort -u
  else  # macOS
    { lsof -nP -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true; } | sort -u
  fi
}
cmdline() { ps -ww -p "$1" -o command= 2>/dev/null || true; }

stop() {
  tmux kill-session -t "site-$port" 2>/dev/null || true
  local p
  for p in $(pids_on_port); do
    case "$(cmdline "$p")" in
      *serve.py*|*http.server*) kill "$p" 2>/dev/null || true ;;
      *) echo "port $port is used by something else (pid $p: $(cmdline "$p")); not touching it. Use --port." >&2
         return 1 ;;
    esac
  done
  for _ in $(seq 40); do [ -z "$(pids_on_port)" ] && break; sleep 0.25; done
  if [ -n "$(pids_on_port)" ]; then
    echo "port $port is still in use by pid(s): $(pids_on_port | tr '\n' ' ')" >&2
    return 1
  fi
}

status() {
  local p pids
  pids="$(pids_on_port)"
  if [ -z "$pids" ]; then echo "not running (nothing on port $port)"; return 1; fi
  for p in $pids; do echo "running on port $port: pid $p  $(cmdline "$p")"; done
}

start() {
  if [ -z "$dir" ]; then dir="."; fi
  dir="$(cd "$dir" && pwd)"
  if [ ! -f "$dir/site_config.json" ]; then
    echo "$dir has no site_config.json; pass the analysis folder (analysis/<slug>)" >&2
    exit 2
  fi
  stop
  if [ "$build" = 1 ]; then python3 -I "$HERE/build_site.py" "$dir"; fi
  mkdir -p "$dir/site"
  local log="$dir/site/serve.log"
  tmux new-session -d -s "site-$port" \
    "exec python3 -I '$HERE/serve.py' '$dir' --host '$host' --port '$port' >'$log' 2>&1"
  local url="http://127.0.0.1:$port/site/"
  for _ in $(seq 40); do curl -fs -o /dev/null "$url" && break; sleep 0.25; done
  if ! curl -fs -o /dev/null "$url"; then
    echo "the server didn't come up. Log ($log):" >&2
    tail -20 "$log" >&2 || true
    exit 1
  fi
  local ip
  ip="$( (hostname -I 2>/dev/null || ipconfig getifaddr en0 2>/dev/null || echo '<this-machine-ip>') | awk '{print $1}')"
  echo "serving $dir"
  echo "  on this machine:  $url"
  if [ "$host" = "0.0.0.0" ]; then
    echo "  on your LAN:      http://$ip:$port/site/"
  else
    echo "  from your laptop: ssh -L $port:localhost:$port $USER@$ip   then open http://localhost:$port/site/"
  fi
  echo "  stop it:          $0 stop --port $port"
}

case "$cmd" in
  start) start ;;
  restart) start ;;
  stop) stop && echo "stopped (nothing serving on port $port)" ;;
  status) status ;;
  *) sed -n '2,19p' "$0"; exit 2 ;;
esac
