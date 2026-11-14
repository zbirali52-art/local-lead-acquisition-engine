"""Convertix Lead Engine — FastAPI application (Single Port 8787).

Serves:
- REST API under /api/*
- Static SPA dashboard at /
- SSE job progress at /api/jobs/{id}/stream

Zero Redis / Zero Celery: background work runs on asyncio.PriorityQueue + aiosqlite.
"""

import asyncio
import json
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from config import (
    BASE_DIR,
    DB_PATH,
    HOST,
    MAX_DAILY_EMAILS,
    MAX_PLAYWRIGHT_CONTEXTS,
    NICHE_CONFIG,
    PACING_DELAY_SECONDS,
    PORT,
    SMTP_HOST,
    SMTP_PASS,
    SMTP_PORT,
    SMTP_USER,
    STATIC_DIR,
    USER_AGENTS,
)
from database import Database

db: Optional[Database] = None

# Task queue — asyncio.PriorityQueue (lower number = higher priority)
task_queue: "asyncio.PriorityQueue[tuple[int, str, dict]]" = asyncio.PriorityQueue()

# SSE subscribers per job
sse_subscribers: Dict[str, List[asyncio.Queue]] = {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def sse_publish(job_id: str, event_type: str, message: str) -> None:
    """Push an SSE event to all subscribers of a job."""
    payload = {"event": event_type, "message": message, "ts": _now()}
    dead: List[asyncio.Queue] = []
    for q in sse_subscribers.get(job_id, []):
        try:
            q.put_nowait(payload)
        except Exception:
            dead.append(q)
    for q in dead:
        try:
            sse_subscribers[job_id].remove(q)
        except ValueError:
            pass


async def task_worker(worker_id: str) -> None:
    """Background worker loop pulling from asyncio.PriorityQueue."""
    while True:
        _priority, task_type, payload = await task_queue.get()
        try:
            if task_type == "scrape":
                from engine.scraper_ssr import run_scrape_job
                await run_scrape_job(payload, db)
            elif task_type == "enrich":
                from engine.enricher import enrich_lead
                await enrich_lead(payload, db)
            elif task_type == "dispatch":
                from engine.dispatcher import dispatch_batch
                await dispatch_batch(payload, db)
            elif task_type == "verify_email":
                from engine.verifier import verify_email_address
                await verify_email_address(payload, db)
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            if task_type == "scrape" and payload and "job_id" in payload:
                try:
                    await db.update_job_status(payload["job_id"], "failed")
                    await sse_publish(payload["job_id"], "error", f"Task error: {exc}")
                except Exception:
                    pass
            await db.audit("system", f"task_error:{task_type}", payload={**(payload or {}), "error": str(exc)})
        finally:
            task_queue.task_done()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global db
    db = Database(DB_PATH)
    await db.connect()
    await db.init_schema()

    # Seed niches
    for nid, nconf in NICHE_CONFIG.items():
        await db.upsert_niche({"id": nid, **nconf})

    # Start background workers
    workers = [asyncio.create_task(task_worker(f"worker-{i}")) for i in range(4)]

    yield

    for w in workers:
        w.cancel()
    await db.close()


app = FastAPI(title="Convertix Lead Engine", version="2.0.0", lifespan=lifespan)

# Static SPA (served at /)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Mount local demo suites (Zero Netlify dependency)
DEMOS_DIR = Path(__file__).resolve().parent.parent / "agency-website" / "demos"
IMAGES_DIR = Path(__file__).resolve().parent.parent / "agency-website" / "images"
FONTS_DIR = Path(__file__).resolve().parent.parent / "agency-website" / "fonts"

if DEMOS_DIR.exists():
    app.mount("/demos", StaticFiles(directory=str(DEMOS_DIR)), name="demos")
if IMAGES_DIR.exists():
    app.mount("/images", StaticFiles(directory=str(IMAGES_DIR)), name="images")
if FONTS_DIR.exists():
    app.mount("/fonts", StaticFiles(directory=str(FONTS_DIR)), name="fonts")


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class ScrapeRequest(BaseModel):
    niche_id: str
    city: str
    keyword: Optional[str] = None


class BatchCreateRequest(BaseModel):
    lead_ids: List[str] = Field(..., min_length=1)
    subject_tpl: str
    body_tpl: str


class BatchApproveRequest(BaseModel):
    approved_by: str = "operator"


class TelemetryRequest(BaseModel):
    niche_id: Optional[str] = None
    business_id: Optional[str] = None
    event_type: str
    payload: Dict[str, Any] = {}


# ---------------------------------------------------------------------------
# Root / SPA
# ---------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
async def spa_index():
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        return HTMLResponse("<h1>Convertix Lead Engine</h1><p>Dashboard not built yet.</p>")
    return FileResponse(index_path)


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
@app.get("/api/health")
async def health():
    db_stats = await db.get_stats()
    return {
        "status": "ok",
        "port": PORT,
        "database": "sqlite_wal",
        "db_path": str(DB_PATH),
        "queue_size": task_queue.qsize(),
        "workers": 4,
        "stats": db_stats,
        "timestamp": _now(),
    }


# ---------------------------------------------------------------------------
# Niches
# ---------------------------------------------------------------------------
@app.get("/api/niches")
async def list_niches():
    rows = await db.list_niches()
    out = []
    for r in rows:
        out.append({
            "id": r["id"],
            "label": r["label"],
            "demo_url": r["demo_url"],
            "demo_local": r["demo_local"],
            "active": bool(r["active"]),
            "locked_msg": r["locked_msg"],
            "keywords": json.loads(r["keywords"] or "[]"),
        })
    return {"niches": out}


# ---------------------------------------------------------------------------
# Scrape jobs
# ---------------------------------------------------------------------------
@app.post("/api/jobs/scrape")
async def create_scrape_job(req: ScrapeRequest, request: Request):
    niche = await db.get_niche(req.niche_id)
    if not niche:
        raise HTTPException(status_code=404, detail="Niche not found")
    if not niche["active"]:
        raise HTTPException(status_code=403, detail=niche.get("locked_msg", "Niche locked"))

    raw_kw = niche.get("keywords")
    if isinstance(raw_kw, str):
        try:
            kw_list = json.loads(raw_kw)
        except Exception:
            kw_list = [raw_kw]
    else:
        kw_list = raw_kw or []
    default_kw = kw_list[0] if (kw_list and len(kw_list) > 0) else req.niche_id
    keyword = req.keyword.strip() if (req.keyword and req.keyword.strip()) else default_kw
    job_id = f"job_{uuid.uuid4().hex[:12]}"

    await db.create_job(job_id, req.niche_id, req.city, keyword, "http")
    await db.audit("operator", "scrape_start", "job", job_id, {"niche": req.niche_id, "city": req.city})

    # Enqueue scrape task (priority 10 = normal)
    await task_queue.put((10, "scrape", {"job_id": job_id, "niche_id": req.niche_id, "city": req.city, "keyword": keyword}))

    return {"job_id": job_id, "status": "queued", "niche": req.niche_id, "city": req.city}


@app.get("/api/jobs")
async def list_jobs(limit: int = 50):
    return {"jobs": await db.list_jobs(limit)}


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str):
    job = await db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.get("/api/jobs/{job_id}/stream")
async def stream_job(job_id: str):
    """SSE stream for live scrape progress."""
    job = await db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    q: asyncio.Queue = asyncio.Queue()
    sse_subscribers.setdefault(job_id, []).append(q)

    async def event_generator():
        # Send initial status
        yield f"data: {json.dumps({'event': 'job_status', 'message': job['status'], 'ts': _now()})}\n\n"
        try:
            while True:
                payload = await q.get()
                yield f"data: {json.dumps(payload)}\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            try:
                sse_subscribers[job_id].remove(q)
            except (ValueError, KeyError):
                pass

    return StreamingResponse(event_generator(), media_type="text/event-stream")


# ---------------------------------------------------------------------------
# Leads
# ---------------------------------------------------------------------------
@app.get("/api/leads")
async def get_leads(
    niche_id: Optional[str] = None,
    city: Optional[str] = None,
    status: Optional[str] = None,
    mx_verified: Optional[bool] = None,
    limit: int = 100,
    offset: int = 0,
):
    rows = await db.get_leads(niche_id, city, status, mx_verified, limit, offset)
    return {"leads": rows, "count": len(rows), "limit": limit, "offset": offset}


@app.get("/api/leads/{lead_id}")
async def get_lead(lead_id: str):
    lead = await db.get_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead


# ---------------------------------------------------------------------------
# Email batches
# ---------------------------------------------------------------------------
@app.post("/api/batches/create")
async def create_batch(req: BatchCreateRequest):
    # Validate leads exist
    for lid in req.lead_ids:
        lead = await db.get_lead(lid)
        if not lead:
            raise HTTPException(status_code=404, detail=f"Lead {lid} not found")
        if lead.get("email") is None:
            raise HTTPException(status_code=400, detail=f"Lead {lid} has no email")
        if not lead.get("mx_verified"):
            raise HTTPException(status_code=400, detail=f"Lead {lid} email not MX-verified")

    batch_id = f"batch_{uuid.uuid4().hex[:12]}"
    batch = {
        "id": batch_id,
        "status": "draft",
        "lead_ids": json.dumps(req.lead_ids),
        "subject_tpl": req.subject_tpl,
        "body_tpl": req.body_tpl,
        "total_count": len(req.lead_ids),
        "sent_count": 0,
        "created_at": _now(),
    }
    await db.create_batch(batch)
    await db.audit("operator", "batch_create", "batch", batch_id, {"lead_count": len(req.lead_ids)})
    return {"batch_id": batch_id, "status": "draft", "total_count": len(req.lead_ids)}


@app.post("/api/batches/{batch_id}/approve")
async def approve_batch(batch_id: str, req: BatchApproveRequest):
    batch = await db.get_batch(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    if batch["status"] != "draft":
        raise HTTPException(status_code=400, detail=f"Batch already {batch['status']}")

    # Daily limit check
    today = datetime.now(timezone.utc).date().isoformat()
    cur = await db.conn.execute("SELECT emails_sent FROM send_limits WHERE date = ?", (today,))
    row = await cur.fetchone()
    sent_today = row[0] if row else 0
    if sent_today + batch["total_count"] > MAX_DAILY_EMAILS:
        raise HTTPException(status_code=403, detail="Daily email limit would be exceeded")

    await db.approve_batch(batch_id, req.approved_by)
    await db.audit("operator", "batch_approve", "batch", batch_id, {"by": req.approved_by})

    # Enqueue dispatch task
    await task_queue.put((5, "dispatch", {"batch_id": batch_id}))
    return {"batch_id": batch_id, "status": "approved", "dispatched": True}


@app.get("/api/batches")
async def list_batches(limit: int = 50):
    return {"batches": await db.list_batches(limit)}


@app.get("/api/batches/{batch_id}")
async def get_batch_by_id(batch_id: str):
    batch = await db.get_batch(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return batch


@app.get("/api/audit")
async def get_audit_log(limit: int = 50):
    return {"audit": await db.list_audit(limit)}


# ---------------------------------------------------------------------------
# Webhook: Netlify demo claim bar
# ---------------------------------------------------------------------------
@app.post("/api/webhooks/claim")
async def webhook_claim(req: TelemetryRequest, request: Request):
    event_id = f"tel_{uuid.uuid4().hex[:12]}"
    event = {
        "id": event_id,
        "niche_id": req.niche_id,
        "business_id": req.business_id,
        "event_type": req.event_type,
        "payload": json.dumps(req.payload),
        "received_at": _now(),
    }
    await db.record_telemetry(event)
    await db.audit("system", "webhook_claim", "demo_telemetry", event_id, {"event_type": req.event_type})

    # Trigger desktop notification if available
    try:
        import subprocess
        subprocess.Popen(
            ["notify-send", "Convertix Lead", f"Demo claim: {req.event_type}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass  # notify-send may not be available

    return {"received": True, "event_id": event_id}


# ---------------------------------------------------------------------------
# Stats
# ---------------------------------------------------------------------------
@app.get("/api/stats")
async def stats():
    return await db.get_stats()
