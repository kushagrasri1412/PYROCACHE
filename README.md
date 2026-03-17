# PyroCache

**AI-Augmented In-Memory Cache Engine** — built from scratch in Python.

A Redis-wire-protocol-compatible cache server that speaks RESP over raw TCP sockets,
with an AI-powered key prefetcher and a full-stack Web Intelligence Dashboard.

## Features

**Cache Server**
- Redis-compatible — connect with `redis-cli -p 6380`
- Custom RESP protocol parser and serializer (no Redis libraries)
- asyncio single-threaded event loop — 50K+ ops/sec
- LRU eviction with configurable capacity (OrderedDict)
- Min-heap TTL scheduler (lazy + active expiry)
- Append-only file (AOF) persistence — survives restarts
- Pub/Sub with asyncio Queue per subscriber
- AUTH password protection (constant-time comparison)
- AI-powered key prefetcher (Vertex AI / Anthropic Claude)

**Web Dashboard**
- Real-time cache stats with Chart.js graphs
- Web scraping via Apify — results cached in PyroCache
- Rate limiting per IP — built on PyroCache
- Session management — search history per user
- API key protection, CORS, request tracing
- Responsive design (mobile + desktop)

## Quickstart

```bash
# Install dependencies
pip install -r requirements.txt

# Start everything (cache server + web dashboard)
./run.sh
```

Open **http://localhost:8000** in your browser.

Or start services separately:

```bash
# Terminal 1: Cache server
python server.py

# Terminal 2: Web dashboard
uvicorn webapp.app:app --host 127.0.0.1 --port 8000
```

## Connect with redis-cli

```bash
redis-cli -p 6380
127.0.0.1:6380> SET name pyrocache
OK
127.0.0.1:6380> GET name
"pyrocache"
127.0.0.1:6380> SET session abc EX 60
OK
127.0.0.1:6380> TTL session
(integer) 59
127.0.0.1:6380> INFO
```

## Configuration

Copy `.env.example` to `.env` and configure:

```bash
cp .env.example .env
```

### API Keys (Where to Put Them)

| Key | Purpose | Where to Get | What It Enables |
|-----|---------|--------------|-----------------|
| `APIFY_API_TOKEN` | Web scraping | [apify.com](https://apify.com) (free tier) | Live search results instead of demo data |
| `ANTHROPIC_API_KEY` | AI predictions | [anthropic.com](https://console.anthropic.com) | AI key prefetcher (predicts hot keys) |
| `VERTEX_AI_KEY` | AI predictions (alt) | [Google Cloud Console](https://console.cloud.google.com) | Alternative AI backend |

Set them in `.env`:
```bash
APIFY_API_TOKEN=apify_api_your_token_here
ANTHROPIC_API_KEY=sk-ant-your_key_here
```

Or as environment variables:
```bash
export APIFY_API_TOKEN=apify_api_your_token_here
./run.sh
```

**Without any API keys, everything works in demo mode** — the cache server is fully functional, the dashboard works with mock search results, and all tests pass.

## Docker

```bash
# Cache server only
docker build -t pyrocache .
docker run -p 6380:6380 -v $(pwd)/data:/app/data pyrocache

# Full stack (cache + dashboard)
docker-compose up -d
# → Cache server on port 6380
# → Dashboard on port 8000
```

## Deploy to Cloud

See **[DEPLOY.md](DEPLOY.md)** for step-by-step guides:
- **Railway** — one-click deploy (free tier)
- **Docker Compose on VPS** — DigitalOcean, Linode, etc.
- **AWS EC2** — full control

## Benchmark

```bash
python benchmark.py
```

```
ops/sec:       52,400
p50 latency:   0.18ms
p95 latency:   0.41ms
p99 latency:   0.73ms
cache miss rate (before AI): 51.2%
cache miss rate (after AI):  33.8%
improvement:                 34.0%
```

## Tests

```bash
# Unit tests (91 tests — no server needed)
pytest tests/ -v

# Integration tests (requires running server)
python server.py &
pytest tests/test_webapp.py -v
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Web dashboard |
| `/api/search?q=query` | GET | Search web (cached) |
| `/api/trending` | GET | Trending tech news |
| `/api/topic/{topic}` | GET | Topic intelligence |
| `/api/stats` | GET | Cache performance stats |
| `/api/stats/history` | GET | Stats time series (for charts) |
| `/api/recent-searches` | GET | Recent search history |
| `/api/health` | GET | Health check |
| `/api/config` | GET | Configuration status |
| `/docs` | GET | Interactive API docs (Swagger) |

## Architecture

```
Browser → FastAPI Dashboard (:8000)
          ├── /api/search     → Apify RAG Web Browser → PyroCache
          ├── /api/trending   → cached trending topics
          ├── /api/stats      → live cache statistics + Chart.js graphs
          ├── middleware.py    → CORS, API key auth, request ID, error handling
          ├── rate_limiter.py  → per-IP throttling via PyroCache
          └── scraper.py       → Apify integration + cache layer

redis-cli → PyroCache Server (:6380)
            ├── protocol.py     RESP parser/serializer
            ├── commands.py     18 Redis commands
            ├── store.py        in-memory dict
            ├── expiry.py       min-heap TTL scheduler
            ├── eviction.py     LRU OrderedDict
            ├── persistence.py  AOF log + replay
            ├── pubsub.py       channel → Queue fanout
            ├── auth.py         password enforcement
            ├── config.py       centralized env config
            ├── logger.py       structured logging
            └── prefetcher.py   AI background task
                └── predictor.py  Vertex AI / Anthropic API
```

## Project Structure

```
pyrocache/
├── pyrocache/           # Cache server (Phase 1-4)
│   ├── server.py        # asyncio TCP server
│   ├── protocol.py      # RESP parser + serializer
│   ├── store.py         # In-memory dict
│   ├── commands.py      # Command dispatcher (18 commands)
│   ├── expiry.py        # Min-heap TTL scheduler
│   ├── eviction.py      # LRU eviction
│   ├── persistence.py   # AOF log + replay
│   ├── pubsub.py        # Pub/Sub
│   ├── auth.py          # AUTH password
│   ├── predictor.py     # AI key prediction
│   ├── prefetcher.py    # Background pre-warm
│   ├── config.py        # Environment config
│   └── logger.py        # Structured logging
├── webapp/              # Web dashboard
│   ├── app.py           # FastAPI app + routes
│   ├── cache_client.py  # PyroCache TCP client
│   ├── scraper.py       # Apify web scraper
│   ├── rate_limiter.py  # Rate limiter + sessions
│   ├── middleware.py     # CORS, auth, errors
│   └── templates/
│       └── dashboard.html
├── tests/               # 91+ tests
├── benchmark.py         # Performance benchmark
├── Dockerfile           # Cache server container
├── Dockerfile.webapp    # Dashboard container
├── docker-compose.yml   # Full stack deploy
├── .env.example         # Configuration template
├── .github/workflows/   # CI pipeline
├── DEPLOY.md            # Cloud deployment guide
└── README.md
```
