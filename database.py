"""Convertix Lead Engine — SQLite WAL database layer (aiosqlite).

Tables: niches, scrape_jobs, leads, email_batches, email_sends, demo_telemetry,
        system_settings, audit_log, do_not_contact, send_limits, worker_heartbeat,
        job_events, scrape_cache
"""

import aiosqlite
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import DB_PATH


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.conn: Optional[aiosqlite.Connection] = None

    async def connect(self) -> None:
        self.conn = await aiosqlite.connect(str(self.db_path))
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA journal_mode=WAL")
        await self.conn.execute("PRAGMA synchronous=NORMAL")
        await self.conn.execute("PRAGMA foreign_keys=ON")
        await self.conn.execute("PRAGMA busy_timeout=5000")
        await self.conn.execute("PRAGMA cache_size=-64000")

    async def close(self) -> None:
        if self.conn:
            await self.conn.close()

    async def init_schema(self) -> None:
        assert self.conn is not None
        c = self.conn

        # --- Niches (gating config) ---
        await c.execute("""
        CREATE TABLE IF NOT EXISTS niches (
            id          TEXT PRIMARY KEY,
            label       TEXT NOT NULL,
            demo_url    TEXT,
            demo_local  TEXT,
            active      INTEGER DEFAULT 1,
            locked_msg  TEXT,
            keywords    TEXT DEFAULT '[]',
            created_at  TEXT DEFAULT (datetime('now'))
        );
        """)

        # --- Scrape jobs ---
        await c.execute("""
        CREATE TABLE IF NOT EXISTS scrape_jobs (
            id           TEXT PRIMARY KEY,
            niche_id     TEXT REFERENCES niches(id),
            city         TEXT NOT NULL,
            keyword      TEXT NOT NULL,
            status       TEXT DEFAULT 'pending',
            worker_type  TEXT,
            leads_found  INTEGER DEFAULT 0,
            created_at   TEXT DEFAULT (datetime('now')),
            completed_at TEXT
        );
        """)

        # --- Leads (core) ---
        await c.execute("""
        CREATE TABLE IF NOT EXISTS leads (
            id               TEXT PRIMARY KEY,
            job_id           TEXT REFERENCES scrape_jobs(id),
            niche_id         TEXT REFERENCES niches(id),
            business_name    TEXT NOT NULL,
            owner_name       TEXT,
            city             TEXT,
            phone            TEXT,
            whatsapp         TEXT,
            email            TEXT,
            website_url      TEXT,
            website_status   TEXT,
            google_rating    REAL,
            review_count     INTEGER,
            maps_url         TEXT,
            demo_url         TEXT,
            wa_deep_link     TEXT,
            trojan_link      TEXT,
            tech_stack       TEXT DEFAULT '[]',
            social_profiles  TEXT DEFAULT '{}',
            enriched         INTEGER DEFAULT 0,
            outreach_status  TEXT DEFAULT 'new',
            mx_verified      INTEGER DEFAULT 0,
            notes            TEXT,
            created_at       TEXT DEFAULT (datetime('now')),
            updated_at       TEXT DEFAULT (datetime('now'))
        );
        """)

        # --- Email batches (approval gate) ---
        await c.execute("""
        CREATE TABLE IF NOT EXISTS email_batches (
            id             TEXT PRIMARY KEY,
            status         TEXT DEFAULT 'draft',
            lead_ids       TEXT NOT NULL,
            subject_tpl    TEXT NOT NULL,
            body_tpl       TEXT NOT NULL,
            total_count    INTEGER,
            sent_count     INTEGER DEFAULT 0,
            approved_by    TEXT,
            approved_at    TEXT,
            created_at     TEXT DEFAULT (datetime('now'))
        );
        """)

        # --- Email sends (per-lead delivery record) ---
        await c.execute("""
        CREATE TABLE IF NOT EXISTS email_sends (
            id          TEXT PRIMARY KEY,
            batch_id    TEXT REFERENCES email_batches(id),
            lead_id     TEXT REFERENCES leads(id),
            email_to    TEXT NOT NULL,
            subject     TEXT NOT NULL,
            status      TEXT DEFAULT 'queued',
            sent_at     TEXT,
            error_msg   TEXT
        );
        """)

        # --- Demo telemetry (Netlify claim bar webhook) ---
        await c.execute("""
        CREATE TABLE IF NOT EXISTS demo_telemetry (
            id          TEXT PRIMARY KEY,
            niche_id    TEXT,
            business_id TEXT,
            event_type  TEXT,          -- 'claim_click', 'demo_view', 'pricing_click'
            payload     TEXT DEFAULT '{}',
            received_at TEXT DEFAULT (datetime('now'))
        );
        """)

        # --- Operational tables ---
        await c.execute("""
        CREATE TABLE IF NOT EXISTS system_settings (
            key         TEXT PRIMARY KEY,
            value       TEXT NOT NULL,
            updated_at  TEXT DEFAULT (datetime('now'))
        );
        """)

        await c.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            actor       TEXT NOT NULL,
            action      TEXT NOT NULL,
            target_type TEXT,
            target_id   TEXT,
            payload     TEXT DEFAULT '{}',
            created_at  TEXT DEFAULT (datetime('now'))
        );
        """)

        await c.execute("""
        CREATE TABLE IF NOT EXISTS do_not_contact (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            email   TEXT UNIQUE,
            phone   TEXT UNIQUE,
            reason  TEXT,
            added_at TEXT DEFAULT (datetime('now'))
        );
        """)

        await c.execute("""
        CREATE TABLE IF NOT EXISTS send_limits (
            date        TEXT PRIMARY KEY,
            emails_sent INTEGER DEFAULT 0,
            wa_sent     INTEGER DEFAULT 0,
            max_daily   INTEGER DEFAULT 50
        );
        """)

        await c.execute("""
        CREATE TABLE IF NOT EXISTS worker_heartbeat (
            worker_id   TEXT PRIMARY KEY,
            worker_type TEXT,
            last_seen   TEXT DEFAULT (datetime('now')),
            status      TEXT DEFAULT 'idle',
            current_job TEXT
        );
        """)

        await c.execute("""
        CREATE TABLE IF NOT EXISTS job_events (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id      TEXT REFERENCES scrape_jobs(id),
            event_type  TEXT,
            message     TEXT,
            created_at  TEXT DEFAULT (datetime('now'))
        );
        """)

        await c.execute("""
        CREATE TABLE IF NOT EXISTS scrape_cache (
            url         TEXT PRIMARY KEY,
            html_hash   TEXT,
            scraped_at  TEXT DEFAULT (datetime('now')),
            ttl_hours   INTEGER DEFAULT 72
        );
        """)

        # Indexes
        await c.execute("CREATE INDEX IF NOT EXISTS idx_leads_niche ON leads(niche_id);")
        await c.execute("CREATE INDEX IF NOT EXISTS idx_leads_city ON leads(city);")
        await c.execute("CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(outreach_status);")
        await c.execute("CREATE INDEX IF NOT EXISTS idx_leads_email ON leads(email) WHERE email IS NOT NULL;")
        await c.execute("CREATE INDEX IF NOT EXISTS idx_leads_mx ON leads(mx_verified);")
        await c.execute("CREATE INDEX IF NOT EXISTS idx_jobs_niche ON scrape_jobs(niche_id);")
        await c.execute("CREATE INDEX IF NOT EXISTS idx_jobs_status ON scrape_jobs(status);")
        await c.execute("CREATE INDEX IF NOT EXISTS idx_batches_status ON email_batches(status);")
        await c.execute("CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at);")
        await c.execute("CREATE INDEX IF NOT EXISTS idx_job_events_job ON job_events(job_id);")

        await c.commit()

    # ---------------- Niches ----------------

    async def upsert_niche(self, niche: Dict[str, Any]) -> None:
        await self.conn.execute(
            """INSERT INTO niches (id, label, demo_url, demo_local, active, locked_msg, keywords)
               VALUES (:id, :label, :demo_url, :demo_local, :active, :locked_msg, :keywords)
               ON CONFLICT(id) DO UPDATE SET
                 label=excluded.label,
                 demo_url=excluded.demo_url,
                 demo_local=excluded.demo_local,
                 active=excluded.active,
                 locked_msg=excluded.locked_msg,
                 keywords=excluded.keywords""",
            {
                "id": niche["id"],
                "label": niche["label"],
                "demo_url": niche.get("demo"),
                "demo_local": niche.get("demo_local"),
                "active": 1 if niche.get("active") else 0,
                "locked_msg": niche.get("locked_reason"),
                "keywords": json.dumps(niche.get("keywords", [])),
            },
        )
        await self.conn.commit()

    async def list_niches(self) -> List[Dict[str, Any]]:
        cur = await self.conn.execute(
            "SELECT id, label, demo_url, demo_local, active, locked_msg, keywords FROM niches ORDER BY id"
        )
        rows = await cur.fetchall()
        return [dict(r) for r in rows]

    async def get_niche(self, niche_id: str) -> Optional[Dict[str, Any]]:
        cur = await self.conn.execute(
            "SELECT * FROM niches WHERE id = ?", (niche_id,)
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    # ---------------- Scrape jobs ----------------

    async def create_job(self, job_id: str, niche_id: str, city: str, keyword: str, worker_type: str) -> None:
        await self.conn.execute(
            """INSERT INTO scrape_jobs (id, niche_id, city, keyword, worker_type, status, leads_found, created_at)
               VALUES (?, ?, ?, ?, ?, 'pending', 0, ?)""",
            (job_id, niche_id, city, keyword, worker_type, _now()),
        )
        await self.conn.commit()

    async def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        cur = await self.conn.execute("SELECT * FROM scrape_jobs WHERE id = ?", (job_id,))
        row = await cur.fetchone()
        return dict(row) if row else None

    async def update_job_status(self, job_id: str, status: str, leads_found: Optional[int] = None, completed_at: Optional[str] = None) -> None:
        if leads_found is not None and completed_at is not None:
            await self.conn.execute(
                "UPDATE scrape_jobs SET status=?, leads_found=?, completed_at=? WHERE id=?",
                (status, leads_found, completed_at, job_id),
            )
        elif leads_found is not None:
            await self.conn.execute(
                "UPDATE scrape_jobs SET status=?, leads_found=? WHERE id=?",
                (status, leads_found, job_id),
            )
        else:
            await self.conn.execute(
                "UPDATE scrape_jobs SET status=? WHERE id=?", (status, job_id)
            )
        await self.conn.commit()

    async def list_jobs(self, limit: int = 50) -> List[Dict[str, Any]]:
        cur = await self.conn.execute(
            "SELECT * FROM scrape_jobs ORDER BY created_at DESC LIMIT ?", (limit,)
        )
        return [dict(r) for r in await cur.fetchall()]

    # ---------------- Leads ----------------

    async def insert_lead(self, lead: Dict[str, Any]) -> None:
        defaults = {
            "id": None, "job_id": None, "niche_id": None, "business_name": "",
            "owner_name": None, "city": None, "phone": None, "whatsapp": None,
            "email": None, "website_url": None, "website_status": None,
            "google_rating": None, "review_count": None, "maps_url": None,
            "demo_url": None, "wa_deep_link": None, "trojan_link": None,
            "tech_stack": "[]", "social_profiles": "{}", "enriched": 0,
            "outreach_status": "new", "mx_verified": 0, "notes": None,
            "created_at": _now(), "updated_at": _now(),
        }
        params = {**defaults, **lead}
        await self.conn.execute(
            """INSERT OR IGNORE INTO leads
               (id, job_id, niche_id, business_name, owner_name, city, phone, whatsapp,
                email, website_url, website_status, google_rating, review_count, maps_url,
                demo_url, wa_deep_link, trojan_link, tech_stack, social_profiles, enriched,
                outreach_status, mx_verified, notes, created_at, updated_at)
               VALUES (:id, :job_id, :niche_id, :business_name, :owner_name, :city, :phone, :whatsapp,
                       :email, :website_url, :website_status, :google_rating, :review_count, :maps_url,
                       :demo_url, :wa_deep_link, :trojan_link, :tech_stack, :social_profiles, :enriched,
                       :outreach_status, :mx_verified, :notes, :created_at, :updated_at)""",
            params,
        )
        await self.conn.commit()

    async def get_leads(
        self,
        niche_id: Optional[str] = None,
        city: Optional[str] = None,
        status: Optional[str] = None,
        mx_verified: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM leads WHERE 1=1"
        params: List[Any] = []
        if niche_id:
            query += " AND niche_id = ?"
            params.append(niche_id)
        if city:
            query += " AND city = ?"
            params.append(city)
        if status:
            query += " AND outreach_status = ?"
            params.append(status)
        if mx_verified is not None:
            query += " AND mx_verified = ?"
            params.append(1 if mx_verified else 0)
        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        cur = await self.conn.execute(query, params)
        return [dict(r) for r in await cur.fetchall()]

    async def get_lead(self, lead_id: str) -> Optional[Dict[str, Any]]:
        cur = await self.conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,))
        row = await cur.fetchone()
        return dict(row) if row else None

    async def update_lead(self, lead_id: str, updates: Dict[str, Any]) -> None:
        if not updates:
            return
        sets = ", ".join(f"{k} = :{k}" for k in updates)
        updates["id"] = lead_id
        updates["updated_at"] = _now()
        await self.conn.execute(
            f"UPDATE leads SET {sets}, updated_at = :updated_at WHERE id = :id", updates
        )
        await self.conn.commit()

    # ---------------- Email batches ----------------

    async def create_batch(self, batch: Dict[str, Any]) -> None:
        await self.conn.execute(
            """INSERT INTO email_batches
               (id, status, lead_ids, subject_tpl, body_tpl, total_count, sent_count, created_at)
               VALUES (:id, :status, :lead_ids, :subject_tpl, :body_tpl, :total_count, :sent_count, :created_at)""",
            batch,
        )
        await self.conn.commit()

    async def get_batch(self, batch_id: str) -> Optional[Dict[str, Any]]:
        cur = await self.conn.execute("SELECT * FROM email_batches WHERE id = ?", (batch_id,))
        row = await cur.fetchone()
        return dict(row) if row else None

    async def approve_batch(self, batch_id: str, approved_by: str) -> None:
        await self.conn.execute(
            """UPDATE email_batches
               SET status='approved', approved_by=?, approved_at=?
               WHERE id=? AND status='draft'""",
            (approved_by, _now(), batch_id),
        )
        await self.conn.commit()

    async def list_batches(self, limit: int = 50) -> List[Dict[str, Any]]:
        cur = await self.conn.execute(
            "SELECT * FROM email_batches ORDER BY created_at DESC LIMIT ?", (limit,)
        )
        return [dict(r) for r in await cur.fetchall()]

    # ---------------- Email sends ----------------

    async def record_send(self, send: Dict[str, Any]) -> None:
        await self.conn.execute(
            """INSERT INTO email_sends
               (id, batch_id, lead_id, email_to, subject, status, sent_at, error_msg)
               VALUES (:id, :batch_id, :lead_id, :email_to, :subject, :status, :sent_at, :error_msg)""",
            send,
        )
        await self.conn.commit()

    async def update_send_status(self, send_id: str, status: str, error_msg: Optional[str] = None) -> None:
        await self.conn.execute(
            "UPDATE email_sends SET status=?, sent_at=?, error_msg=? WHERE id=?",
            (status, _now() if status == "sent" else None, error_msg, send_id),
        )
        await self.conn.commit()

    # ---------------- Audit ----------------

    async def audit(self, actor: str, action: str, target_type: Optional[str] = None,
                    target_id: Optional[str] = None, payload: Optional[Dict[str, Any]] = None) -> None:
        await self.conn.execute(
            "INSERT INTO audit_log (actor, action, target_type, target_id, payload) VALUES (?, ?, ?, ?, ?)",
            (actor, action, target_type, target_id, json.dumps(payload or {})),
        )
        await self.conn.commit()

    async def list_audit(self, limit: int = 50) -> List[Dict[str, Any]]:
        cur = await self.conn.execute("SELECT * FROM audit_log ORDER BY created_at DESC LIMIT ?", (limit,))
        return [dict(r) for r in await cur.fetchall()]

    # ---------------- Demo telemetry ----------------

    async def record_telemetry(self, event: Dict[str, Any]) -> None:
        await self.conn.execute(
            """INSERT INTO demo_telemetry (id, niche_id, business_id, event_type, payload, received_at)
               VALUES (:id, :niche_id, :business_id, :event_type, :payload, :received_at)""",
            event,
        )
        await self.conn.commit()

    async def get_stats(self) -> Dict[str, Any]:
        stats: Dict[str, Any] = {}
        for table in ("leads", "scrape_jobs", "email_batches", "email_sends", "demo_telemetry"):
            cur = await self.conn.execute(f"SELECT COUNT(*) FROM {table}")
            stats[table] = (await cur.fetchone())[0]
        cur = await self.conn.execute("SELECT status, COUNT(*) FROM email_batches GROUP BY status")
        stats["batch_status"] = {r[0]: r[1] for r in await cur.fetchall()}
        cur = await self.conn.execute("SELECT outreach_status, COUNT(*) FROM leads GROUP BY outreach_status")
        stats["lead_status"] = {r[0]: r[1] for r in await cur.fetchall()}
        return stats
