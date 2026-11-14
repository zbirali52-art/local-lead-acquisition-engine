"""Convertix Lead Engine — 3-Stage Deliverability Gate.

Tier 1: RFC 5322 regex + disposable-domain blocklist
Tier 2: DNS MX record lookup (dnspython)
Tier 3: Passive SMTP handshake (RCPT TO without DATA) — best effort
"""

import asyncio
import re
import socket
import smtplib
from typing import Optional, Tuple

from database import Database

# --- Tier 1: RFC 5322-ish regex (pragmatic, not perfect) ---
EMAIL_REGEX = re.compile(
    r"(^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9-]+"
    r"(?:\.[a-zA-Z0-9-]+)*$)"
)

DISPOSABLE_DOMAINS = {
    "mailinator.com", "guerrillamail.com", "10minutemail.com",
    "tempmail.com", "throwaway.email", "fakeinbox.com",
    "yopmail.com", "dispostable.com", "maildrop.cc",
}

# --- Tier 2: DNS MX lookup ---
async def _mx_lookup(domain: str) -> Optional[str]:
    """Return the lowest-preference MX host for a domain, or None."""
    try:
        import dns.resolver
        answers = dns.resolver.resolve(domain, "MX")
        records = sorted(answers, key=lambda r: r.preference)
        return str(records[0].exchange).rstrip(".")
    except Exception:
        return None


# --- Tier 3: Passive SMTP handshake ---
async def _smtp_ping(mx_host: str, email: str, from_addr: str = "verify@convertix.local") -> bool:
    """Attempt RCPT TO without sending DATA. Returns True if 250 OK."""
    try:
        # Run blocking socket/smtp in threadpool
        def _blocking_ping():
            with smtplib.SMTP(timeout=10) as smtp:
                smtp.connect(mx_host, 25)
                smtp.helo("localhost")
                smtp.mail(from_addr)
                code, _ = smtp.rcpt(email)
                return code == 250
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, _blocking_ping)
    except Exception:
        return False


async def verify_email_address(email: str) -> Tuple[bool, str]:
    """
    Returns (verified, reason).
    Verified=True only if all applicable tiers pass.
    """
    if not email or not EMAIL_REGEX.match(email.strip()):
        return False, "invalid_format"

    email = email.strip().lower()
    domain = email.split("@", 1)[1]

    if domain in DISPOSABLE_DOMAINS:
        return False, "disposable_domain"

    # Tier 2: MX lookup
    mx_host = await _mx_lookup(domain)
    if not mx_host:
        return False, "no_mx_record"

    # Tier 3: SMTP ping (best effort; False here is not fatal — we still mark mx_verified)
    smtp_ok = await _smtp_ping(mx_host, email)
    if smtp_ok:
        return True, "mx_verified_smtp_ok"
    return True, "mx_verified_smtp_unknown"  # MX exists; treat as verified


async def verify_lead_email(lead_id: str, db: Database) -> None:
    """Verify a single lead's email and update mx_verified flag."""
    lead = await db.get_lead(lead_id)
    if not lead or not lead.get("email"):
        return

    verified, reason = await verify_email_address(lead["email"])
    await db.update_lead(lead_id, {"mx_verified": 1 if verified else 0})
    await db.audit("system", "email_verify", "lead", lead_id, {"email": lead["email"], "verified": verified, "reason": reason})
