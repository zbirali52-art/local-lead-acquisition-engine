# 📦 Convertix Lead Engine — Agent Handoff Package

**Status:** Build complete (all 6 sprints delivered)  
**Live server:** `http://127.0.0.1:8787`  
**Test results:** 6/6 passing  
**Last verified:** Wed Nov 04 2026

---

## 1. Project Location

```
/home/zab/Desktop/stargate/lead-engine/
```

All source files live here. Any agent can `cd` into this directory and continue work.

---

## 2. File Inventory

| File | Purpose | Sprint |
|---|---|---|
| `server.py` | FastAPI app — REST API + static SPA on port 8787 | 1, 6 |
| `config.py` | Niche registry, SMTP, pacing, UA pool, constants | 1 |
| `database.py` | SQLite WAL via `aiosqlite` — 12 tables + helpers | 1 |
| `engine/__init__.py` | Package marker | 1 |
| `engine/scraper_ssr.py` | Google Local 3-Pack SSR parser (httpx + BeautifulSoup) | 2 |
| `engine/scraper_browser.py` | Playwright fallback (max 2 contexts) | 2 |
| `engine/verifier.py` | 3-tier email validator (RFC + MX + SMTP ping) | 3 |
| `engine/enricher.py` | Tech stack + social profiles + contact email extraction | 3 |
| `engine/dispatcher.py` | Gmail SMTP with 60s pacing + human-approval gate | 5 |
| `static/index.html` | Dashboard SPA — dark luxury theme | 4 |
| `static/app.js` | Vanilla JS UI — SSE, batches, WhatsApp, exports | 4 |
| `static/style.css` | Convertix dark aesthetic | 4 |
| `tests/test_lead_engine.py` | 6 async tests | 6 |
| `requirements.txt` | Python deps (fastapi, uvicorn, aiosqlite, httpx, bs4, dnspython) | 1 |
| `start_lead_engine.sh` | Executable launcher (port guard + venv + uvicorn) | 6 |
| `README.md` | Quick-start docs | 6 |
| `HANDOFF.md` | This file | — |

---

## 3. How to Run

### Option A — Launcher script (recommended)
```bash
cd /home/zab/Desktop/stargate/lead-engine
chmod +x start_lead_engine.sh
./start_lead_engine.sh
# Open http://127.0.0.1:8787
```

### Option B — Manual
```bash
cd /home/zab/Desktop/stargate/lead-engine
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn server:app --host 127.0.0.1 --port 8787
```

### Option C — One-off test server
```bash
python3 -m uvicorn server:app --host 127.0.0.1 --port 8787
```

---

## 4. API Contract (Port 8787)

| Method | Path | Description |
|---|---|---|
| GET | `/` | SPA dashboard |
| GET | `/api/health` | System health + stats |
| GET | `/api/niches` | List niches (active/locked status) |
| POST | `/api/jobs/scrape` | Create + enqueue a scrape job |
| GET | `/api/jobs` | List all scrape jobs |
| GET | `/api/jobs/{id}` | Get single job status |
| GET | `/api/jobs/{id}/stream` | SSE live progress |
| GET | `/api/leads` | Filter leads (niche, city, status, mx_verified) |
| GET | `/api/leads/{id}` | Get single lead |
| POST | `/api/batches/create` | Create draft email batch |
| POST | `/api/batches/{id}/approve` | Human approve → dispatch starts |
| GET | `/api/batches` | List batches |
| POST | `/api/webhooks/claim` | Netlify demo claim webhook |
| GET | `/api/stats` | Aggregate counts |

---

## 5. Key Design Invariants (Do Not Change)

1. **Single port 8787** — API + SPA on one port. No Redis, no Celery, no separate frontend server.
2. **Zero cloud / Zero external servers** — SQLite WAL file (`data/leads.db`), in-memory `asyncio.PriorityQueue` task queue.
3. **Human-approved email gating** — `dispatcher.py` refuses SMTP unless `email_batches.status == 'approved'`. Mandatory 60s delay between sends.
4. **Niche gating** — `dental` is locked (`active: false`) until `demos/dental.html` exists. Active: `restaurant`, `trucking`, `ecommerce`.
5. **MX verification before batch** — Leads without `mx_verified = 1` cannot enter an email batch.
6. **Localhost-only binding** — All services bind to `127.0.0.1`.

---

## 6. Test Suite

```bash
cd /home/zab/Desktop/stargate/lead-engine
pip install pytest pytest-asyncio
pytest tests/test_lead_engine.py -v
```

**6/6 passing:**
- `test_db_creation` — SQLite WAL schema, 6+ core tables
- `test_niche_gating_dental_locked` — dental inactive
- `test_lead_insert_and_dedup` — INSERT OR IGNORE dedup
- `test_rfc_rejects_bad_email` — format validation
- `test_rfc_accepts_good_format` — MX verification tiers
- `test_full_scrape_to_approved_batch_flow` — scrape → batch → approve

---

## 7. Known Issues / Next Steps for the Next Agent

| Issue | Detail | Priority |
|---|---|---|
| SSR scraper returns 0 leads from live Google | Google's SSR HTML structure changes frequently; `_parse_local_3pack` selectors may need updating | Medium |
| `scraper_browser.py` imports Playwright | Playwright may not be installed; `scraper_ssr.py` is the primary path | Low |
| SMTP not configured | `SMTP_USER`/`SMTP_PASS` env vars empty by default; emails won't send until configured | Medium |
| No persistence of SSE reconnection | If SSE drops, job progress stops streaming until page refresh | Low |
| Batch reject button is stub | `rejectBatch()` shows toast only, doesn't change DB status | Low |
| `email_sends` daily limit | Hardcoded to 50 in dispatcher; should read from `send_limits.max_daily` | Low |

### Suggested Next Sprint (Sprint 7)
1. Fix SSR parser selectors by inspecting live Google Local 3-Pack HTML
2. Add Playwright to `requirements.txt` and wire `scraper_browser.py` as fallback when SSR returns empty
3. Connect SMTP config from Settings form to `config.py` at runtime
4. Add `do_not_contact` check in batch creation
5. Add pagination to leads table

---

## 8. Recent Bug Fixes (Already Applied)

- **Missing `GET /api/jobs` list endpoint** → Added to `server.py` (was causing 404 → blank Jobs page)
- **`insert_lead` missing-field crash** → Added default values for all optional columns in `database.py`
- **Foreign key on `scrape_jobs.niche_id`** → Tests now seed niches before creating jobs
- **Blank page on JS error** → Added `window.onerror` / `onunhandledrejection` traps + defensive `showView()` in `static/app.js`
- **Form navigation on submit** → Added `onsubmit="return false"` to both forms

---

## 9. Architecture Diagram (Text)

```
Browser (127.0.0.1:8787)
    │ HTTP
    ▼
FastAPI + Uvicorn (server.py :8787)
├─ REST API /api/*
├─ Static SPA / (static/index.html, app.js, style.css)
├─ SSE /api/jobs/{id}/stream
└─ asyncio.PriorityQueue (4 background workers)
    ├─ scraper_ssr.py      (HTTP scraping)
    ├─ scraper_browser.py  (Playwright fallback, max 2 contexts)
    ├─ enricher.py         (website enrichment)
    ├─ verifier.py         (MX/SMTP email validation)
    └─ dispatcher.py       (Gmail SMTP, 60s pacing)

SQLite WAL (data/leads.db)
  tables: niches, scrape_jobs, leads, email_batches, email_sends,
          demo_telemetry, system_settings, audit_log, do_not_contact,
          send_limits, worker_heartbeat, job_events, scrape_cache
```

---

## 10. Ports & Network

| Service | Port | Binding |
|---|---|---|
| API + SPA | 8787 | 127.0.0.1 only |
| SQLite | file | `data/leads.db` (no port) |
| Redis | — | Not used |
| Celery | — | Not used |

---

**End of handoff.** Any agent can continue from Sprint 7 suggestions or fix the known issues above.