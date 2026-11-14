"""Convertix Lead Engine — Enrichment (tech stack, social profiles, contact email).

Visits a business website and extracts:
- Tech stack from <script src>, meta generator, Wappalyzer-style patterns
- Social profile links (LinkedIn, Instagram, Facebook, Twitter)
- Contact email from mailto: links
"""

import asyncio
import json
import random
import re
from typing import Any, Dict, Optional
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from config import REQUEST_DELAY_MAX, REQUEST_DELAY_MIN, USER_AGENTS
from database import Database
import random


SOCIAL_PATTERNS = {
    "linkedin": r"linkedin\.com/(?:company|in)/[A-Za-z0-9-]+",
    "instagram": r"instagram\.com/[A-Za-z0-9._]+",
    "facebook": r"facebook\.com/[A-Za-z0-9.]+",
    "twitter": r"(?:twitter|x)\.com/[A-Za-z0-9_]+",
}

TECH_HINTS = {
    "WordPress": [r"wp-content", r"wp-includes", r"wordpress"],
    "Shopify": [r"shopify", r"myshopify"],
    "Wix": [r"wix\.com", r"wixsite"],
    "Squarespace": [r"squarespace"],
    "Webflow": [r"webflow"],
    "React": [r"react"],
    "Google Analytics": [r"google-analytics", r"googletagmanager"],
    "Facebook Pixel": [r"facebook\.com/tr", r"fbevents"],
}


async def _fetch(url: str) -> Optional[str]:
    if not url:
        return None
    headers = {"User-Agent": random.choice(USER_AGENTS), "Accept-Language": "en-US,en;q=0.9"}
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=15.0) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code == 200:
                return resp.text
    except Exception:
        pass
    return None


async def enrich_lead(payload: dict, db: Database) -> None:
    lead_id = payload.get("lead_id")
    if not lead_id:
        return

    lead = await db.get_lead(lead_id)
    if not lead:
        return

    website = lead.get("website_url")
    if not website:
        await db.update_lead(lead_id, {"enriched": 1})
        await db.audit("system", "enrich_skip_no_site", "lead", lead_id)
        return

    await asyncio.sleep(random.uniform(REQUEST_DELAY_MIN, REQUEST_DELAY_MAX))
    html = await _fetch(website)
    if not html:
        await db.update_lead(lead_id, {"enriched": 1})
        await db.audit("system", "enrich_fetch_failed", "lead", lead_id, {"url": website})
        return

    soup = BeautifulSoup(html, "html.parser")

    # --- Tech stack ---
    tech = set()
    for script in soup.find_all("script", src=True):
        src = script["src"]
        for tech_name, patterns in TECH_HINTS.items():
            for pat in patterns:
                if re.search(pat, src, re.IGNORECASE):
                    tech.add(tech_name)

    # Meta generator
    gen = soup.find("meta", attrs={"name": re.compile("generator", re.I)})
    if gen and gen.get("content"):
        tech.add(gen["content"].split()[0])

    # --- Social profiles ---
    social: Dict[str, str] = {}
    html_text = html
    for platform, pat in SOCIAL_PATTERNS.items():
        m = re.search(pat, html_text)
        if m:
            social[platform] = m.group(0)

    # --- Contact email ---
    email = None
    mailto = soup.find("a", href=re.compile(r"^mailto:", re.I))
    if mailto:
        email = mailto["href"].replace("mailto:", "").split("?")[0].strip()

    updates = {
        "tech_stack": json.dumps(sorted(tech)),
        "social_profiles": json.dumps(social),
        "enriched": 1,
    }
    if email and not lead.get("email"):
        updates["email"] = email

    await db.update_lead(lead_id, updates)
    await db.audit("system", "enrich_complete", "lead", lead_id, {"tech": list(tech), "social": list(social.keys())})
