#!/bin/bash

set -euo pipefail

# Local development server for Ironshore Portfolio Monitor.
# Usage: ./watch.sh [--prod] [--kill] [--status]

# Always run from this script's directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

LOG_FILE="/tmp/ironshore-app-watch.log"
PID_FILE="/tmp/ironshore-app-watch.pid"

show_help() {
  cat << EOF
Ironshore Portfolio Monitor - Development Server

Usage: ./watch.sh [OPTIONS]

OPTIONS:
    --help        Show this help message
    --prod        Run in production mode (builds frontend, serves via FastAPI)
    --kill        Stop all running development servers
    --status      Show status of development servers

LOGS:
    View logs: tail -f $LOG_FILE
EOF
}

get_children() {
  local ppid=$1
  ps -ax -o pid,ppid | awk -v ppid="$ppid" '$2 == ppid {print $1}'
}

kill_tree() {
  local pid=$1
  local children=$(get_children $pid)
  for child in $children; do
    kill_tree $child
  done
  if kill -0 $pid 2>/dev/null; then
    kill -TERM $pid 2>/dev/null || true
    sleep 0.1
    kill -0 $pid 2>/dev/null && kill -KILL $pid 2>/dev/null || true
  fi
}

check_port() {
  local port=$1
  lsof -ti:$port >/dev/null 2>&1
}

kill_port() {
  local port=$1
  local pids=$(lsof -ti:$port 2>/dev/null)
  if [ -n "$pids" ]; then
    echo "Killing processes on port $port: $pids"
    echo "$pids" | xargs kill -9 2>/dev/null || true
    sleep 1
  fi
}

check_health() {
  local backend_ok=false
  local frontend_ok=false
  if curl -s http://localhost:8000/health >/dev/null 2>&1; then
    backend_ok=true
  fi
  if [ "$1" != "prod" ] && curl -s http://localhost:5173 >/dev/null 2>&1; then
    frontend_ok=true
  elif [ "$1" = "prod" ]; then
    frontend_ok=true
  fi
  if [ "$backend_ok" = true ] && [ "$frontend_ok" = true ]; then
    return 0
  else
    return 1
  fi
}

# Parse arguments
ACTION=""
PROD_MODE=false
for arg in "$@"; do
  case $arg in
    --help|-h) show_help; exit 0 ;;
    --prod) PROD_MODE=true ;;
    --kill) ACTION="kill" ;;
    --status) ACTION="status" ;;
  esac
done

# Handle status
if [ "$ACTION" = "status" ]; then
  echo "Checking server status..."
  if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if kill -0 $PID 2>/dev/null; then
      echo "Watch script running (PID: $PID)"
      if check_health $([ "$PROD_MODE" = true ] && echo "prod"); then
        echo "Servers are healthy"
        [ "$PROD_MODE" != true ] && echo "   Frontend: http://localhost:5173"
        echo "   Backend: http://localhost:8000"
        echo "   API Docs: http://localhost:8000/docs"
      else
        echo "Servers may be starting or unhealthy"
      fi
    else
      echo "Watch script not running (stale PID file)"
      rm -f "$PID_FILE"
    fi
  else
    echo "No servers running"
  fi
  exit 0
fi

# Handle kill
if [ "$ACTION" = "kill" ]; then
  echo "Stopping Ironshore Portfolio Monitor servers..."
  if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if kill -0 $PID 2>/dev/null; then
      echo "Stopping watch script (PID: $PID)"
      kill_tree $PID
    fi
    rm -f "$PID_FILE"
  fi
  kill_port 5173
  kill_port 8000
  pkill -f "uvicorn server\.app:app" 2>/dev/null || true
  pkill -f "vite.*5173" 2>/dev/null || true
  echo "All servers stopped"
  exit 0
fi

# Check if already running
if [ -f "$PID_FILE" ]; then
  OLD_PID=$(cat "$PID_FILE")
  if kill -0 $OLD_PID 2>/dev/null; then
    echo "Servers already running (PID: $OLD_PID)"
    echo "   Run './watch.sh --kill' to stop them first"
    exit 1
  else
    rm -f "$PID_FILE"
  fi
fi

# Check ports
PORT_ERROR=false
check_port 5173 && echo "Port 5173 is already in use" && PORT_ERROR=true
check_port 8000 && echo "Port 8000 is already in use" && PORT_ERROR=true
if [ "$PORT_ERROR" = true ]; then
  echo "Try running: ./watch.sh --kill"
  exit 1
fi

echo "Starting Ironshore Portfolio Monitor servers..." | tee "$LOG_FILE"
echo "$(date): Starting servers" | tee -a "$LOG_FILE"
echo $$ > "$PID_FILE"

# Load environment
[ -f ".env" ] && { set -a; source .env; set +a; }
[ -f ".env.local" ] && { set -a; source .env.local; set +a; }

cleanup() {
  echo "" | tee -a "$LOG_FILE"
  echo "$(date): Stopping servers..." | tee -a "$LOG_FILE"
  jobs -p | xargs -r kill -TERM 2>/dev/null || true
  sleep 1
  jobs -p | xargs -r kill -KILL 2>/dev/null || true
  kill_port 5173
  kill_port 8000
  rm -f "$PID_FILE"
  echo "$(date): Cleanup complete" | tee -a "$LOG_FILE"
  exit 0
}
trap cleanup SIGINT SIGTERM EXIT

# Start servers
if [ "$PROD_MODE" = true ]; then
  echo "Cleaning previous production build..." | tee -a "$LOG_FILE"
  rm -rf client/build

  echo "Rebuilding frontend for production..." | tee -a "$LOG_FILE"
  (cd client && bun run build) 2>&1 | tee -a "$LOG_FILE"

  if [ ! -f "client/build/index.html" ]; then
    echo "Production build failed: client/build/index.html not found" | tee -a "$LOG_FILE"
    exit 1
  fi

  echo "Starting backend (production mode)..." | tee -a "$LOG_FILE"
  uvicorn server.app:app --reload --reload-dir server --host 0.0.0.0 --port 8000 >> "$LOG_FILE" 2>&1 &
  BACKEND_PID=$!
else
  echo "Starting frontend..." | tee -a "$LOG_FILE"
  (cd client && BROWSER=none bun run dev) >> "$LOG_FILE" 2>&1 &
  FRONTEND_PID=$!

  echo "Starting backend..." | tee -a "$LOG_FILE"
  uvicorn server.app:app --reload --reload-dir server --host 0.0.0.0 --port 8000 >> "$LOG_FILE" 2>&1 &
  BACKEND_PID=$!
fi

# Wait for servers to start
echo "Waiting for servers to start..." | tee -a "$LOG_FILE"
sleep 5

MAX_ATTEMPTS=10
ATTEMPT=0
while [ $ATTEMPT -lt $MAX_ATTEMPTS ]; do
  if check_health $([ "$PROD_MODE" = true ] && echo "prod"); then
    echo "" | tee -a "$LOG_FILE"
    echo "All servers started successfully!" | tee -a "$LOG_FILE"
    echo "" | tee -a "$LOG_FILE"
    if [ "$PROD_MODE" = true ]; then
      echo "App: http://localhost:8000" | tee -a "$LOG_FILE"
    else
      echo "Frontend: http://localhost:5173" | tee -a "$LOG_FILE"
      echo "Backend: http://localhost:8000" | tee -a "$LOG_FILE"
    fi
    echo "API Docs: http://localhost:8000/docs" | tee -a "$LOG_FILE"
    echo "Logs: tail -f $LOG_FILE" | tee -a "$LOG_FILE"
    echo "Stop: ./watch.sh --kill" | tee -a "$LOG_FILE"
    break
  else
    ATTEMPT=$((ATTEMPT + 1))
    if [ $ATTEMPT -lt $MAX_ATTEMPTS ]; then
      echo "Still waiting... ($ATTEMPT/$MAX_ATTEMPTS)" | tee -a "$LOG_FILE"
      sleep 2
    else
      echo "Servers failed to start properly" | tee -a "$LOG_FILE"
      echo "   Check logs: tail -f $LOG_FILE" | tee -a "$LOG_FILE"
    fi
  fi
done

wait
