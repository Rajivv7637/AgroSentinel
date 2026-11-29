# AgroSentinel Architecture

AgroSentinel is an edge-to-cloud monitoring and irrigation advisory system. Its delivery is split into a web MVP (Phase 1) and a field hardware node (Phase 2).

## Phase 1: Web MVP

The MVP connects a FastAPI service, SQLite persistence, an Open-Meteo rainfall advisory, and a React dashboard built with Vite.

### Components and responsibilities

- **React + Vite dashboard:** Presents field and sensor readings, rainfall context, alerts, and plain-language irrigation advice. It calls the backend API for application data.
- **FastAPI backend:** Exposes typed REST endpoints, validates incoming data with Pydantic schemas, coordinates telemetry and advisory logic, and serves dashboard data.
- **SQLite database:** Provides lightweight local persistence for the MVP, including sensor observations and related application records. The storage boundary can be adapted if a later deployment needs a server database.
- **Simulated sensor stream:** Supplies telemetry for development and demonstration before physical nodes are deployed.
- **Open-Meteo integration:** Retrieves forecast precipitation information used by the advisory logic. Rainfall context informs whether irrigation should be recommended or deferred; it complements rather than replaces soil observations.

### Typical data flow

1. Simulated sensor measurements enter the FastAPI service and are validated.
2. The service stores measurements in SQLite and makes current readings available through its API.
3. The advisory logic combines soil telemetry with forecast rainfall from Open-Meteo to produce irrigation guidance.
4. The React dashboard fetches readings and advice from the API and displays them to the user.

## Phase 2: ESP32 Edge Telemetry

Phase 2 adds ESP32 field nodes with capacitive soil-moisture and DHT22 temperature/humidity sensors. Firmware samples the sensors, buffers readings in a LittleFS-backed offline ring buffer when connectivity is unavailable, and synchronizes queued telemetry with the backend when a connection returns. The backend can then process hardware readings through the same telemetry and advisory flow used by the MVP.

The edge node is responsible for sensing, temporary offline storage, and delivery. Durable application storage, forecast integration, and user-facing irrigation advice remain cloud-side responsibilities.

## System boundary

```text
Phase 1
Simulated sensors ──┐
                    ├──> FastAPI ──> SQLite
Open-Meteo forecast ┘       │
                            └──> Rainfall-aware irrigation advice ──> React + Vite dashboard

Phase 2
Capacitive soil sensor + DHT22 ──> ESP32 / LittleFS offline queue ──> FastAPI telemetry API
```
