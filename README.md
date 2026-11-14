# Convertix Lead Engine (v2.0)

Localhost-hosted B2B lead generation and outreach pipeline. Single port, zero Redis, zero Celery.

## Ports
| Service | Port |
|---|---|
| API + SPA Dashboard | `127.0.0.1:8787` |

## Quick Start

```bash
cd /home/zab/Desktop/stargate/lead-engine
chmod +x start_lead_engine.sh
./start_lead_engine.sh
```

Open **http://127.0.0.1:8787** in your browser.

## Architecture

- **FastAPI** on port 8787 — serves both REST API (`/api/*`) and the static SPA (`/`)
- **SQLite WAL** (`aiosqlite`) — `data/leads.db`, no database server
- **asyncio.PriorityQueue** — in-memory background task queue (no Redis/Celery)
- **Playwright** — headless fallback (max 2 concurrent contexts)
- **Gmail SMTP** — optional, configured via `config.json` / env, 60s pacing

## Niche Gating

| Niche | Active | Demo |
|---|---|---|
| restaurant | ✅ | `demos/restaurant.html` |
| trucking | ✅ | `demos/trucking.html` |
| ecommerce | ✅ | `modules/store.html` |
| dental | ❌ | Locked until `demos/dental.html` exists |

## Human Approval Gate

Emails are **never** sent unless:
1. A batch is created (`POST /api/batches/create`) → status `draft`
2. Operator approves (`POST /api/batches/{id}/approve`) → status `approved`
3. Dispatcher sends at 60-second intervals via Gmail SMTP

MX records are verified before any lead can enter a batch.

## Tests

```bash
source .venv/bin/activate
pip install pytest pytest-asyncio
pytest tests/test_lead_engine.py
```

## File Layout

```
lead-engine/
├── server.py               # FastAPI app (port 8787)
├── config.py               # Niche registry, SMTP, pacing
├── database.py             # SQLite WAL schema + helpers
├── engine/
│   ├── scraper_ssr.py      # Google Local 3-Pack SSR parser
│   ├── scraper_browser.py  # Playwright fallback
│   ├── verifier.py         # MX + SMTP ping validator
│   ├── enricher.py         # Tech stack + social extraction
│   └── dispatcher.py       # Gmail SMTP, 60s pacing
├── static/
│   ├── index.html          # Dashboard SPA
│   ├── app.js              # Vanilla JS UI
│   └── style.css           # Dark luxury theme
├── data/leads.db           # SQLite (WAL)
├── tests/test_lead_engine.py
├── requirements.txt
├── start_lead_engine.sh
└── README.md
```