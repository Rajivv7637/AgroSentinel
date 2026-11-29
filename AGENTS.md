# AGENTS.md — AgroSentinel Project Guide

## Project Overview
AgroSentinel is an edge-to-cloud agritech monitoring and irrigation advisory system.
- **Phase 1 (Web MVP):** FastAPI backend + SQLite/PostgreSQL storage + React (Vite) dashboard + simulated sensor stream + Open-Meteo weather forecast integration.
- **Phase 2 (Hardware Node):** ESP32 firmware with capacitive soil moisture + DHT22 sensors and LittleFS offline ring-buffer sync.

## Architecture & Directory Layout
- ackend/ — Python FastAPI REST API, database models, telemetry ingestion, and advisory engine.
- rontend/ — React + Vite dashboard displaying live sensor metrics, weather rain alerts, and plain-language irrigation advice.
- irmware/ — ESP32 Arduino/C++ code (Phase 2).

## Setup & Run Commands
- **Backend setup:** cd backend && python -m venv .venv && .\.venv\Scripts\Activate.ps1 && pip install -r requirements.txt
- **Backend dev server:** uvicorn app.main:app --reload --port 8000
- **Frontend setup:** cd frontend && npm install
- **Frontend dev server:** 
pm run dev

## Engineering & Coding Standards
- Keep API endpoints typed with Pydantic schemas.
- Never hardcode API keys or secrets; use .env files excluded by .gitignore.
- Make small, atomic commits using Conventional Commits (eat:, ix:, docs:, chore:).
- Always verify backend endpoints and frontend builds before committing changes.
