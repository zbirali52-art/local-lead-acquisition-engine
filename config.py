"""Convertix Lead Engine — Configuration (V2.0 Extended)

Locked invariants:
- Single port 8787 (API + static SPA)
- Zero Redis / Zero Celery (asyncio.Queue + SQLite WAL)
- 60s pacing delay between emails
- Human approval required before any email send
- Niche gating: dental locked until demo exists
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "leads.db"

PORT = int(os.getenv("LEAD_ENGINE_PORT", "8787"))
HOST = "127.0.0.1"

PACING_DELAY_SECONDS = int(os.getenv("PACING_DELAY_SECONDS", "60"))
MAX_PLAYWRIGHT_CONTEXTS = int(os.getenv("MAX_PLAYWRIGHT_CONTEXTS", "2"))

# SMTP (Gmail recommended; credentials live in config.json / env, never in DB)
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
SMTP_FROM = os.getenv("SMTP_FROM", "")

# Niche registry — source of truth for gating + demo mapping
# 100% Localhost hosting (Zero Netlify dependency / $0 cost)
NICHE_CONFIG = {
    "restaurant": {
        "label": "Restaurants & Cafes",
        "active": True,
        "demo": "http://127.0.0.1:8787/demos/restaurant.html",
        "demo_local": "demos/restaurant.html",
        "keywords": ["restaurant", "cafe", "dhaba", "cloud kitchen", "bakery"],
        "locked_reason": None,
    },
    "trucking": {
        "label": "Logistics & Trucking",
        "active": True,
        "demo": "http://127.0.0.1:8787/demos/trucking.html",
        "demo_local": "demos/trucking.html",
        "keywords": ["logistics", "freight", "transport", "packers movers", "courier"],
        "locked_reason": None,
    },
    "ecommerce": {
        "label": "Ecommerce & Retail",
        "active": True,
        "demo": "http://127.0.0.1:8787/demos/cafe.html",
        "demo_local": "demos/cafe.html",
        "keywords": ["boutique", "retail store", "shop", "fashion store", "d2c"],
        "locked_reason": None,
    },
    "dental": {
        "label": "Dental Clinics",
        "active": False,
        "demo": None,
        "demo_local": None,
        "keywords": ["dental clinic", "dentist", "polyclinic"],
        "locked_reason": "Build authentic demos/dental.html first",
    },
}

# Anti-bot / scraping constants
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (Linux; Android 13; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1",
]

REQUEST_DELAY_MIN = float(os.getenv("REQUEST_DELAY_MIN", "3"))
REQUEST_DELAY_MAX = float(os.getenv("REQUEST_DELAY_MAX", "8"))

# Daily send guardrails (protect sender reputation)
MAX_DAILY_EMAILS = int(os.getenv("MAX_DAILY_EMAILS", "50"))

# Paths
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
LOGS_DIR = BASE_DIR / "logs"
BACKUPS_DIR = BASE_DIR / "backups"

for _d in (DATA_DIR, TEMPLATES_DIR, LOGS_DIR, BACKUPS_DIR):
    _d.mkdir(parents=True, exist_ok=True)