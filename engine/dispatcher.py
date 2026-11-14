"""Convertix Lead Engine — Human-Approved Email Dispatcher.

Invariants:
- Physically refuses to send unless email_batches.status == 'approved'
- Mandatory 60-second delay between outgoing emails
- MX-verified leads only (enforced at batch creation)
- Daily send limit enforced
"""

import asyncio
import json
import smtplib
import ssl
import uuid
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timezone
from typing import Any, Dict, List

from config import PACING_DELAY_SECONDS, SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, SMTP_FROM
from database import Database


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _send_smtp(email_to: str, subject: str, body: str) -> bool:
    """Send one email via Gmail SMTP TLS. Returns True on success."""
    if not SMTP_USER or not SMTP_PASS:
        return False

    msg = MIMEMultipart("alternative")
    msg["From"] = SMTP_FROM or SMTP_USER
    msg["To"] = email_to
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    context = ssl.create_default_context()
    try:
        def _blocking_send():
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as server:
                server.starttls(context=context)
                server.login(SMTP_USER, SMTP_PASS)
                server.sendmail(SMTP_FROM or SMTP_USER, email_to, msg.as_string())
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, _blocking_send)
        return True
    except Exception:
        return False


async def dispatch_batch(payload: dict, db: Database) -> None:
    """
    Worker entry point. Sends emails in an approved batch at 60s pacing.
    Strictly enforces approval gate before ANY SMTP activity.
    """
    batch_id = payload["batch_id"]
    batch = await db.get_batch(batch_id)
    if not batch:
        await db.audit("system", "dispatch_missing_batch", "batch", batch_id)
        return

    # ===== STRICT APPROVAL GATE =====
    if batch["status"] != "approved":
        await db.audit("system", "dispatch_blocked_not_approved", "batch", batch_id, {"status": batch["status"]})
        return

    lead_ids = json.loads(batch["lead_ids"])
    subject_tpl = batch["subject_tpl"]
    body_tpl = batch["body_tpl"]

    today = datetime.now(timezone.utc).date().isoformat()
    cur = await db.conn.execute("SELECT emails_sent FROM send_limits WHERE date = ?", (today,))
    row = await cur.fetchone()
    sent_today = row[0] if row else 0

    for i, lead_id in enumerate(lead_ids):
        # Re-check approval before EVERY email (kill-switch mid-batch)
        current = await db.get_batch(batch_id)
        if current["status"] not in ("approved", "sending"):
            await db.audit("system", "dispatch_halted_mid_batch", "batch", batch_id, {"index": i})
            return

        lead = await db.get_lead(lead_id)
        if not lead:
            continue
        if not lead.get("email"):
            continue
        if not lead.get("mx_verified"):
            continue

        # Daily limit guard
        if sent_today >= 50:  # MAX_DAILY_EMAILS
            await db.audit("system", "dispatch_daily_limit", "batch", batch_id)
            return

        # Personalise templates
        subject = subject_tpl.replace("{business_name}", lead["business_name"] or "").replace("{city}", lead["city"] or "")
        body = body_tpl.replace("{business_name}", lead["business_name"] or "").replace("{city}", lead["city"] or "")
        body = body.replace("{demo_url}", lead["demo_url"] or "").replace("{wa_link}", lead["wa_deep_link"] or "")

        send_id = f"send_{uuid.uuid4().hex[:12]}"
        await db.record_send({
            "id": send_id,
            "batch_id": batch_id,
            "lead_id": lead_id,
            "email_to": lead["email"],
            "subject": subject,
            "status": "queued",
        })

        ok = await _send_smtp(lead["email"], subject, body)

        if ok:
            await db.update_send_status(send_id, "sent")
            await db.update_lead(lead_id, {"outreach_status": "email_sent"})
            sent_today += 1
            await db.conn.execute(
                """INSERT INTO send_limits (date, emails_sent) VALUES (?, 1)
                   ON CONFLICT(date) DO UPDATE SET emails_sent = emails_sent + 1""",
                (today,),
            )
            await db.conn.commit()
        else:
            await db.update_send_status(send_id, "failed", error_msg="SMTP send failed")
            await db.update_lead(lead_id, {"outreach_status": "failed"})

        # Pacing: 60s delay between sends (not after the last one)
        if i < len(lead_ids) - 1:
            await db.update_send_status(send_id, "sent")  # already set
            await asyncio.sleep(PACING_DELAY_SECONDS)

    await db.conn.execute("UPDATE email_batches SET status='sent', sent_count=? WHERE id=?", (sent_today, batch_id))
    await db.conn.commit()
    await db.audit("operator", "dispatch_complete", "batch", batch_id, {"sent": sent_today})
