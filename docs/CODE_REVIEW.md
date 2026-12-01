# Backend, dashboard, and firmware review

**Scope:** `backend/app/main.py`, `frontend/src/App.jsx`, and `firmware/agrosentinel_node/agrosentinel_node.ino`  
**Review areas:** input validation, Open-Meteo error handling, CORS/LAN safety, and secrets hygiene.

## Findings and changes

- **Input validation:** Telemetry fields have numeric bounds and the dashboard repeats them with native form constraints. Crop names now reject whitespace-only values and are trimmed by the API. Advisory latitude and longitude are constrained to valid geographic ranges.
- **Open-Meteo:** HTTP failures and malformed forecast structures already fall back to an unavailable forecast. Forecast precipitation now also rejects negative and non-finite values, triggering the same fallback instead of producing a misleading advisory.
- **CORS and LAN:** Replaced wildcard origins with an explicit configurable allowlist (`ALLOWED_ORIGINS`, as a comma-separated list). By default, the API allows the local Vite URLs and adds a configured Vercel frontend domain from `VERCEL_FRONTEND_DOMAIN` (also accepting `VERCEL_FRONTEND_URL` or `VERCEL_URL`). The development launcher supplies loopback origins plus the detected LAN dashboard origin. The launcher binds development services to all interfaces; keep them on a trusted private LAN. CORS does not authenticate API callers, and this development API has no authentication, so it must not be exposed to an untrusted network or the public internet.
- **Secrets:** Firmware credentials are loaded from `secrets.h`, which `.gitignore` excludes; the tracked example contains placeholders. No keys or passwords are hardcoded in the reviewed files. Firmware telemetry uses HTTP without transport encryption, so keep it on a trusted private LAN.

## Review result

Minor fixes applied in `backend/app/main.py` and `run-dev.ps1`. No change was needed in the dashboard or firmware. PlatformIO firmware compilation was not performed as part of this review.

## Verification

`python -m compileall -q app` and PowerShell parsing of `run-dev.ps1` passed. `git diff --check` passed. The pytest run did not produce output and was stopped after waiting; the Vite build could not resolve `frontend/src/main.jsx` because Windows returned `EPERM` from `realpath`.
