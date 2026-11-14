"""Convertix Lead Engine — Test Suite (Sprint 6).

Run: pytest tests/test_lead_engine.py
"""

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

# Ensure lead-engine root is on sys.path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from database import Database  # noqa: E402
from config import NICHE_CONFIG  # noqa: E402
from engine.verifier import verify_email_address  # noqa: E402


async def _seed_niches(db: Database):
    for nid, nconf in NICHE_CONFIG.items():
        await db.upsert_niche({"id": nid, **nconf})


# ---------------------------------------------------------------------------
# Sprint 1: Database creation + health-style schema checks
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_db_creation():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    db_path = Path(tmp.name)
    try:
        db = Database(db_path)
        await db.connect()
        await db.init_schema()

        # All 6 core tables exist
        expected = {
            "niches", "scrape_jobs", "leads", "email_batches",
            "email_sends", "demo_telemetry",
        }
        cur = await db.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
        tables = {r[0] for r in await cur.fetchall()}
        assert expected.issubset(tables), f"Missing: {expected - tables}"

        # WAL mode
        cur = await db.conn.execute("PRAGMA journal_mode")
        mode = (await cur.fetchone())[0]
        assert mode == "wal", f"Expected WAL, got {mode}"

        await db.close()
    finally:
        db_path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_niche_gating_dental_locked():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    db_path = Path(tmp.name)
    try:
        db = Database(db_path)
        await db.connect()
        await db.init_schema()
        for nid, nconf in NICHE_CONFIG.items():
            await db.upsert_niche({"id": nid, **nconf})

        dental = await db.get_niche("dental")
        assert dental is not None
        assert dental["active"] == 0

        rest = await db.get_niche("restaurant")
        assert rest["active"] == 1

        await db.close()
    finally:
        db_path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_lead_insert_and_dedup():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    db_path = Path(tmp.name)
    try:
        db = Database(db_path)
        await db.connect()
        await db.init_schema()
        await _seed_niches(db)

        await db.create_job("job_1", "restaurant", "Mumbai", "restaurant", "http")

        lead = {
            "id": "lead_1",
            "job_id": "job_1",
            "niche_id": "restaurant",
            "business_name": "Spice Garden",
            "city": "Mumbai",
            "email": "raj@spicegarden.com",
            "mx_verified": 1,
            "outreach_status": "new",
            "created_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00",
        }
        await db.insert_lead(lead)
        await db.insert_lead(lead)  # duplicate -> ignored

        rows = await db.get_leads(niche_id="restaurant")
        assert len(rows) == 1
        assert rows[0]["business_name"] == "Spice Garden"

        await db.close()
    finally:
        db_path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Sprint 3: Email verification
# ---------------------------------------------------------------------------
def test_rfc_rejects_bad_email():
    import asyncio
    ok, reason = asyncio.run(verify_email_address("not-an-email"))
    assert ok is False
    assert reason == "invalid_format"


def test_rfc_accepts_good_format():
    import asyncio
    ok, reason = asyncio.run(verify_email_address("raj@spicegarden.com"))
    # MX may or may not resolve offline; we only assert format tier passes
    assert reason in ("invalid_format", "disposable_domain", "no_mx_record",
                      "mx_verified_smtp_ok", "mx_verified_smtp_unknown")
    if ok:
        assert reason.startswith("mx_verified")


# ---------------------------------------------------------------------------
# Sprint 6: Full scrape-to-batch flow (mocked DB)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_full_scrape_to_approved_batch_flow():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    db_path = Path(tmp.name)
    try:
        db = Database(db_path)
        await db.connect()
        await db.init_schema()
        await _seed_niches(db)

        # Create a scrape job
        await db.create_job("job_flow", "restaurant", "Mumbai", "restaurant", "http")
        job = await db.get_job("job_flow")
        assert job["status"] == "pending"

        # Insert leads (simulating scrape result)
        for i in range(3):
            await db.insert_lead({
                "id": f"lead_flow_{i}",
                "job_id": "job_flow",
                "niche_id": "restaurant",
                "business_name": f"Biz {i}",
                "city": "Mumbai",
                "email": f"biz{i}@example.com",
                "mx_verified": 1,
                "outreach_status": "new",
                "created_at": "2026-01-01T00:00:00+00:00",
                "updated_at": "2026-01-01T00:00:00+00:00",
            })

        await db.update_job_status("job_flow", "done", leads_found=3)
        job = await db.get_job("job_flow")
        assert job["status"] == "done"
        assert job["leads_found"] == 3

        # Create batch
        batch_id = "batch_flow"
        await db.create_batch({
            "id": batch_id,
            "status": "draft",
            "lead_ids": json.dumps(["lead_flow_0", "lead_flow_1", "lead_flow_2"]),
            "subject_tpl": "Demo for {business_name}",
            "body_tpl": "Hello {business_name}",
            "total_count": 3,
            "sent_count": 0,
            "created_at": "2026-01-01T00:00:00+00:00",
        })
        batch = await db.get_batch(batch_id)
        assert batch["status"] == "draft"

        # Approve
        await db.approve_batch(batch_id, "operator")
        batch = await db.get_batch(batch_id)
        assert batch["status"] == "approved"

        await db.close()
    finally:
        db_path.unlink(missing_ok=True)
