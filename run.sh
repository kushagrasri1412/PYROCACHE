#!/bin/bash
# PyroCache — Start both the cache server and web dashboard

cd "$(dirname "$0")"

# Load .env if it exists
if [ -f .env ]; then
    export $(grep -v '^#' .env | xargs)
    echo "[env] Loaded .env"
fi

echo ""
echo "==================================="
echo "  PyroCache Web Intelligence"
echo "==================================="

if [ -n "$APIFY_API_TOKEN" ]; then
    echo "  Mode: LIVE (Apify connected)"
else
    echo "  Mode: DEMO (no Apify token)"
fi
echo ""

# Kill anything already on our ports
kill $(lsof -t -i :6380) 2>/dev/null
kill $(lsof -t -i :8000) 2>/dev/null
sleep 0.5

# Start PyroCache server in background
echo "[1/2] Starting PyroCache server on port 6380..."
python3 server.py &
PYROCACHE_PID=$!
sleep 1

# Check if PyroCache started
if ! kill -0 $PYROCACHE_PID 2>/dev/null; then
    echo "ERROR: PyroCache server failed to start"
    exit 1
fi
echo "      PyroCache running (PID: $PYROCACHE_PID)"

# Start web dashboard
echo "[2/2] Starting Web Dashboard..."
echo ""
echo "  ================================================"
echo "  Dashboard:  http://localhost:8000"
echo "  API docs:   http://localhost:8000/docs"
echo "  Redis CLI:  redis-cli -p 6380"
echo "  ================================================"
echo ""
echo "  Press Ctrl+C to stop both services"
echo ""

# Trap Ctrl+C to kill both
trap "echo ''; echo 'Shutting down...'; kill $PYROCACHE_PID 2>/dev/null; exit 0" INT TERM

uvicorn webapp.app:app --host 127.0.0.1 --port 8000 --reload

# Cleanup
kill $PYROCACHE_PID 2>/dev/null
