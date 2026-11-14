"""Convertix Lead Engine — Playwright fallback scraper (max 2 concurrent contexts).

Only invoked when the SSR scraper returns empty/blocked results.
Uses stealth flags, random viewports, and UA rotation.
"""

import asyncio
import json
import random
from typing import Any, Dict, List, Optional

from config import MAX_PLAYWRIGHT_CONTEXTS, USER_AGENTS
from database import Database

_semaphore: Optional[asyncio.Semaphore] = None


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(MAX_PLAYWRIGHT_CONTEXTS)
    return _semaphore


async def run_browser_scrape(payload: dict, db: Database) -> None:
    """Fallback scrape using Playwright headless Chromium."""
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        await db.audit("system", "browser_scrape_unavailable", "job", payload.get("job_id", ""))
        return

    job_id = payload.get("job_id", "")
    url = payload.get("url", "")

    async with _get_semaphore():
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            context = await browser.new_context(
                user_agent=random.choice(USER_AGENTS),
                viewport={"width": random.randint(375, 1920), "height": random.randint(600, 1080)},
            )
            page = await context.new_page()
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                content = await page.content()
                # Minimal extraction — delegate parsing to caller
                await db.audit("system", "browser_scrape_done", "job", job_id, {"url": url, "len": len(content)})
            except Exception as exc:  # noqa: BLE001
                await db.audit("system", "browser_scrape_error", "job", job_id, {"error": str(exc)})
            finally:
                await context.close()
                await browser.close()
