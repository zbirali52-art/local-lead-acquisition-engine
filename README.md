# local-lead-acquisition-engine

Local Healthcare & Dental Lead Acquisition Engine — Automated pipeline to score, extract, and draft personalized outreach for high-value...

![CI](https://github.com/zbirali52-art/local-lead-acquisition-engine/actions/workflows/ci.yml/badge.svg) ![License](https://img.shields.io/badge/License-MIT-yellow.svg) ![Stack](https://img.shields.io/badge/Stack-Python-blue)

## Problem & Use Case

Local Healthcare & Dental Lead Acquisition Engine — Automated pipeline to score, extract, and draft personalized outreach for high-value... Built and maintained by `zbirali52-art` as a focused, production-oriented tool — see the architecture and original notes below for the exact workflow it serves.

## Architecture & Features

- `.env.example`
- `.github`
- `.gitignore`
- `HANDOFF.md`
- `LICENSE`
- `README.md`
- `config.py`

```mermaid
flowchart LR
    User[User / Operator]
    envexample[.env.example]
    github[.github]
    gitignore[.gitignore]
    HANDOFFmd[HANDOFF.md]
    LICENSE[LICENSE]
    READMEmd[README.md]
    configpy[config.py]
    User --> envexample
    envexample --> github
    github --> gitignore
    gitignore --> HANDOFFmd
    HANDOFFmd --> LICENSE
    LICENSE --> READMEmd
    READMEmd --> configpy
```

## Tech Stack & Project Structure

- **Primary stack:** Python
- **License:** MIT

```
.github/
  workflows/
    ci.yml
data/
  leads.db
  leads.db-shm
  leads.db-wal
engine/
  __init__.py
  dispatcher.py
  enricher.py
  scraper_browser.py
  scraper_ssr.py
  verifier.py
static/
  app.js
  index.html
  style.css
tests/
  test_lead_engine.py
  test_structure.py
.env.example
.gitignore
config.py
database.py
HANDOFF.md
LICENSE
README.md
requirements.txt
server.py
start_lead_engine.sh
```

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # fill in your values; never commit .env
python config.py
python -m pytest tests -q   # run the test suite
```

## Configuration

All configuration is via environment variables. Copy `.env.example` to `.env` and fill in values — real secrets are never committed.

## Roadmap / Security Notes

- Keep dependencies pinned and environment-variable driven; rotate any credential that was ever committed.
- Run the test suite and CI on every change; keep entrypoints (`index.html`, `manifest.json`, deployment configs) intact.


## Original Project Documentation

# local-lead-acquisition-engine

Local Healthcare & Dental Lead Acquisition Engine — Automated pipeline to score, extract, and draft personalized outreach for high-value...

![CI](https://github.com/zbirali52-art/local-lead-acquisition-engine/actions/workflows/ci.yml/badge.svg) ![License](https://img.shields.io/badge/License-MIT-yellow.svg) ![Stack](https://img.shields.io/badge/Stack-Python-blue)

## Problem & Use Case

Local Healthcare & Dental Lead Acquisition Engine — Automated pipeline to score, extract, and draft personalized outreach for high-value... Built and maintained by `zbirali52-art` as a focused, production-oriented tool — see the architecture and original notes below for the exact workflow it serves.

## Architecture & Features

- `.env.example`
- `.github`
- `.gitignore`
- `HANDOFF.md`
- `LICENSE`
- `README.md`
- `config.py`

```mermaid
flowchart LR
    User[User / Operator]
    envexample[.env.example]
    github[.github]
    gitignore[.gitignore]
    HANDOFFmd[HANDOFF.md]
    LICENSE[LICENSE]
    READMEmd[README.md]
    configpy[config.py]
    User --> envexample
    envexample --> github
    github --> gitignore
    gitignore --> HANDOFFmd
    HANDOFFmd --> LICENSE
    LICENSE --> READMEmd
    READMEmd --> configpy
```

## Tech Stack & Project Structure

- **Primary stack:** Python
- **License:** MIT

```
.github/
  workflows/
    ci.yml
data/
  leads.db
  leads.db-shm
  leads.db-wal
engine/
  __init__.py
  dispatcher.py
  enricher.py
  scraper_browser.py
  scraper_ssr.py
  verifier.py
static/
  app.js
  index.html
  style.css
tests/
  test_lead_engine.py
  test_structure.py
.env.example
.gitignore
config.py
database.py
HANDOFF.md
LICENSE
README.md
requirements.txt
server.py
start_lead_engine.sh
```

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # fill in your values; never commit .env
python config.py
python -m pytest tests -q   # run the test suite
```

## Configuration

All configuration is via environment variables. Copy `.env.example` to `.env` and fill in values — real secrets are never committed.

## Roadmap / Security Notes

- Keep dependencies pinned and environment-variable driven; rotate any credential that was ever committed.
- Run the test suite and CI on every change; keep entrypoints (`index.html`, `manifest.json`, deployment configs) intact.


## Original Project Documentation

# local-lead-acquisition-engine

Local Healthcare & Dental Lead Acquisition Engine — Automated pipeline to score, extract, and draft personalized outreach for high-value clinic prospects.

![CI](https://github.com/zbirali52-art/local-lead-acquisition-engine/actions/workflows/ci.yml/badge.svg) ![License](https://img.shields.io/badge/License-MIT-yellow.svg) ![Stack](https://img.shields.io/badge/Stack-Python-blue)

## Problem & Use Case

Local Healthcare & Dental Lead Acquisition Engine — Automated pipeline to score, extract, and draft personalized outreach for high-value clinic prospects. Built and maintained by `zbirali52-art` as a focused, production-oriented tool — see the architecture and original notes below for the exact workflow it serves.

## Architecture & Features

- `.env.example`
- `.github`
- `.gitignore`
- `HANDOFF.md`
- `LICENSE`
- `README.md`
- `config.py`

```mermaid
flowchart LR
    User[User / Operator]
    envexample[.env.example]
    github[.github]
    gitignore[.gitignore]
    HANDOFFmd[HANDOFF.md]
    LICENSE[LICENSE]
    READMEmd[README.md]
    configpy[config.py]
    User --> envexample
    envexample --> github
    github --> gitignore
    gitignore --> HANDOFFmd
    HANDOFFmd --> LICENSE
    LICENSE --> READMEmd
    READMEmd --> configpy
```

## Tech Stack & Project Structure

- **Primary stack:** Python
- **License:** MIT

```
.github/
  workflows/
    ci.yml
data/
  leads.db
  leads.db-shm
  leads.db-wal
engine/
  __init__.py
  dispatcher.py
  enricher.py
  scraper_browser.py
  scraper_ssr.py
  verifier.py
static/
  app.js
  index.html
  style.css
tests/
  test_lead_engine.py
.env.example
.gitignore
config.py
database.py
HANDOFF.md
LICENSE
README.md
requirements.txt
server.py
start_lead_engine.sh
```

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # fill in your values; never commit .env
python config.py
python -m pytest tests -q   # run the test suite
```

## Configuration

All configuration is via environment variables. Copy `.env.example` to `.env` and fill in values — real secrets are never committed.

## Roadmap / Security Notes

- Keep dependencies pinned and environment-variable driven; rotate any credential that was ever committed.
- Run the test suite and CI on every change; keep entrypoints (`index.html`, `manifest.json`, deployment configs) intact.


## Original Project Documentation

# Convertix Lead Engine (v2.0)

Localhost-hosted B

<!-- truncated in generated header pass -->
