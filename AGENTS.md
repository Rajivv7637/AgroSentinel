# AGENTS.md — AgroSentinel Project Guide

## Project Overview
AgroSentinel is an edge-to-cloud agritech monitoring and irrigation advisory system.
- **Phase 1 (Web MVP):** FastAPI backend + SQLite storage + React (Vite) dashboard + simulated sensor stream + Open-Meteo rainfall advisory integration.
- **Phase 2 (Hardware Node):** ESP32 firmware with capacitive soil moisture + DHT22 sensors and LittleFS offline ring-buffer sync.

## Architecture & Directory Layout
- `backend/` — Python FastAPI REST API, database models, telemetry ingestion, and advisory engine.
- `frontend/` — React + Vite dashboard displaying live sensor metrics, weather rain alerts, and plain-language irrigation advice.
- `firmware/` — ESP32 Arduino/C++ code (Phase 2).
- `docs/` — project architecture and evidence records.

## Setup & Run Commands
- **Backend setup:** `cd backend && python -m venv .venv && .\.venv\Scripts\Activate.ps1 && pip install -r requirements.txt`
- **Backend dev server:** `uvicorn app.main:app --reload --port 8000`
- **Frontend setup:** `cd frontend && npm install`
- **Frontend dev server:** `npm run dev`

## Engineering & Coding Standards
- Keep API endpoints typed with Pydantic schemas.
- Never hardcode API keys or secrets; use `.env` files excluded by `.gitignore`.
- Make small, atomic commits using Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`).
- Always verify backend endpoints and frontend builds before committing changes.

## Mandatory Workflow Rules

### Evidence Logging
After every completed task, append one row to `docs/evidence/CODEX_EVIDENCE.md` with these fields: Date, Lifecycle Stage, Prompt Summary, Reasoning Effort, Files Changed, Verification Result, and Screenshot Placeholder. Use the project's local date for the Date field and identify screenshots by a path under `docs/evidence/screenshots/`; when no screenshot is captured, write `Not captured`.

### Git Workflow
After updating `docs/evidence/CODEX_EVIDENCE.md`, stage all changes, create a Conventional Commit on `main`, and run `git push origin main`.
