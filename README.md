# AgroSentinel

AgroSentinel is an edge-to-cloud crop monitoring and irrigation advisory system for smallholder farms. Its web MVP stores sensor readings, combines soil moisture with a 48-hour rainfall forecast, and presents a plain-language irrigation recommendation. An ESP32 field node can send readings over a local Wi-Fi network.

## Architecture

- **Backend:** FastAPI REST API with Pydantic validation and SQLite telemetry storage.
- **Dashboard:** React and Vite interface for current conditions, irrigation advice, sample data, and manual sensor readings.
- **Weather:** Open-Meteo precipitation forecasts, with an offline fallback when the forecast is unavailable.
- **Firmware:** ESP32 Arduino sketch for capacitive soil moisture and DHT22 sensors. It posts telemetry to the API and retrieves the advisory.

```text
ESP32 sensors ──Wi-Fi──┐
                       ├──> FastAPI ──> SQLite
React dashboard ─HTTP──┘       │
                              └──> Open-Meteo
```

## Quick start (Windows)

1. Install Python 3.11 and Node.js 20 or newer, then clone this repository.
2. Create the backend environment and install dependencies:

   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   cd ..
   ```

3. Install frontend dependencies once:

   ```powershell
   cd frontend
   npm ci
   cd ..
   ```

4. Start both development servers from the repository root:

   ```powershell
   .\run-dev.ps1
   ```

   Open the dashboard at `http://127.0.0.1:5173/`. The launcher prints the computer's LAN address for other devices. It starts development servers on the local network; use a trusted private network only.

The backend can also be started separately from `backend/` with `..\.venv\Scripts\Activate.ps1` followed by `uvicorn app.main:app --reload --port 8000`. The frontend can be started separately from `frontend/` with `npm run dev`.

## ESP32 firmware setup

1. Follow the wiring guide in [`firmware/README.md`](firmware/README.md) and install PlatformIO Core or the PlatformIO IDE extension.
2. Copy `firmware/agrosentinel_node/secrets.h.example` to `firmware/agrosentinel_node/secrets.h`. Set `WIFI_SSID`, `WIFI_PASSWORD`, and `API_BASE_URL` to the LAN API address printed by `run-dev.ps1`. Keep the secrets file private; it is excluded by `.gitignore`.
3. From `firmware/agrosentinel_node/`, build and upload with:

   ```powershell
   pio run
   pio run --target upload
   pio device monitor
   ```

The ESP32 and development computer must be on the same trusted local network. Do not expose the development API directly to the public internet.

## CI

GitHub Actions runs the backend pytest suite with Python 3.11 and builds the frontend with Node 20 on pushes and pull requests targeting `main`.

## Project evidence

See the [Codex evidence log](docs/evidence/CODEX_EVIDENCE.md) for implementation and verification records.
