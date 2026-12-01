"""AgroSentinel API for telemetry storage and rainfall-aware irrigation advice."""

from __future__ import annotations

import asyncio
import logging
import math
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Generator

import httpx
from fastapi import Depends, FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator
from sqlalchemy import DateTime, Float, Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


DATABASE_URL = f"sqlite:///{Path(__file__).resolve().parents[1] / 'agrosentinel.db'}"
SOIL_MOISTURE_THRESHOLD = 30.0
RAINFALL_THRESHOLD_MM = 5.0
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
OPENWEATHER_URL = "https://api.openweathermap.org/data/2.5/forecast"
FORECAST_CACHE_TTL_SECONDS = 600
FORECAST_CACHE: dict[tuple[float, float], tuple[float, float, str]] = {}
logger = logging.getLogger(__name__)
_default_cors_origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
_vercel_frontend = (
    os.getenv("VERCEL_FRONTEND_DOMAIN")
    or os.getenv("VERCEL_FRONTEND_URL")
    or os.getenv("VERCEL_URL")
)
if _vercel_frontend and _vercel_frontend.strip():
    _vercel_origin = _vercel_frontend.strip().rstrip("/")
    if not _vercel_origin.startswith(("http://", "https://")):
        _vercel_origin = f"https://{_vercel_origin}"
    _default_cors_origins.append(_vercel_origin)

_configured_cors_origins = os.getenv("ALLOWED_ORIGINS", "").split(",")
CORS_ORIGINS = list(
    dict.fromkeys(
        origin.strip().rstrip("/")
        for origin in [*_default_cors_origins, *_configured_cors_origins]
        if origin.strip()
    )
)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Telemetry(Base):
    __tablename__ = "telemetry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    soil_moisture: Mapped[float] = mapped_column(Float, nullable=False)
    temperature_c: Mapped[float] = mapped_column(Float, nullable=False)
    humidity: Mapped[float] = mapped_column(Float, nullable=False)
    crop_type: Mapped[str] = mapped_column(String(80), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )


class TelemetryCreate(BaseModel):
    soil_moisture: float = Field(ge=0, le=100)
    temperature_c: float = Field(ge=-50, le=80)
    humidity: float = Field(ge=0, le=100)
    crop_type: str = Field(min_length=1, max_length=80)

    @field_validator("crop_type")
    @classmethod
    def crop_type_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("crop_type must not be blank")
        return value


class TelemetryRead(TelemetryCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    timestamp: datetime

    @field_serializer("timestamp")
    def serialize_timestamp(self, value: datetime) -> datetime:
        return as_utc(value)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="AgroSentinel API",
    description="Sensor telemetry and rainfall-aware irrigation advice.",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def healthcheck() -> dict[str, str]:
    return {"status": "ok", "service": "AgroSentinel API"}


def as_utc(value: datetime) -> datetime:
    """Normalize SQLite's naive datetimes and aware datetimes to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def save_telemetry(db: Session, payload: TelemetryCreate, timestamp: datetime) -> Telemetry:
    reading = Telemetry(
        **payload.model_dump(),
        timestamp=timestamp,
    )
    db.add(reading)
    db.commit()
    db.refresh(reading)
    return reading


@app.post("/api/telemetry", response_model=TelemetryRead, status_code=201)
def create_telemetry(
    payload: TelemetryCreate, db: Session = Depends(get_db)
) -> Telemetry:
    return save_telemetry(db, payload, datetime.now(timezone.utc))


@app.get("/api/telemetry/latest")
def get_latest_telemetry(db: Session = Depends(get_db)) -> dict[str, object]:
    rows = list(
        db.scalars(
            select(Telemetry)
            .order_by(Telemetry.timestamp.desc(), Telemetry.id.desc())
            .limit(20)
        )
    )
    latest = rows[0] if rows else None
    return {
        "latest": TelemetryRead.model_validate(latest) if latest else None,
        "readings": [TelemetryRead.model_validate(row) for row in rows],
    }


@app.post("/api/telemetry/simulate")
def simulate_telemetry(db: Session = Depends(get_db)) -> dict[str, object]:
    """Seed a realistic 20-sample history for dashboard development and demos."""
    now = datetime.now(timezone.utc)
    samples = [
        (42.0, 25.1, 61.0),
        (41.4, 25.3, 60.7),
        (40.8, 25.6, 60.2),
        (40.2, 25.9, 59.8),
        (39.6, 26.1, 59.5),
        (39.0, 26.4, 59.0),
        (38.4, 26.6, 58.7),
        (37.8, 26.8, 58.2),
        (37.2, 27.0, 57.9),
        (36.6, 27.2, 57.5),
        (36.0, 27.4, 57.0),
        (35.4, 27.5, 56.8),
        (34.8, 27.7, 56.4),
        (34.2, 27.8, 56.1),
        (33.6, 28.0, 55.7),
        (33.0, 28.1, 55.4),
        (32.4, 28.2, 55.0),
        (31.8, 28.3, 54.8),
        (31.2, 28.4, 54.5),
        (30.6, 28.5, 54.2),
    ]
    for index, (soil_moisture, temperature_c, humidity) in enumerate(samples):
        save_telemetry(
            db,
            TelemetryCreate(
                soil_moisture=soil_moisture,
                temperature_c=temperature_c,
                humidity=humidity,
                crop_type="rice",
            ),
            now - timedelta(minutes=(len(samples) - index - 1) * 15),
        )
    latest = db.scalar(
        select(Telemetry).order_by(Telemetry.timestamp.desc(), Telemetry.id.desc())
    )
    return {"seeded": len(samples), "latest": TelemetryRead.model_validate(latest)}


def _weather_error_reason(exc: Exception) -> str:
    status_code = getattr(getattr(exc, "response", None), "status_code", None)
    if status_code:
        return f"HTTP {status_code}"
    return f"{type(exc).__name__}: {exc}"[:180]


async def _fetch_json_with_retries(url: str, params: dict[str, object]) -> dict[str, object]:
    async with httpx.AsyncClient(
        timeout=15.0, headers={"User-Agent": "AgroSentinel/1.0"}
    ) as client:
        for attempt in range(3):
            try:
                response = await client.get(url, params=params)
                status_code = getattr(response, "status_code", 200)
                if status_code == 429 or status_code >= 500:
                    if attempt < 2:
                        await asyncio.sleep(0.25 * (attempt + 1))
                        continue
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise ValueError("Weather provider response was not an object")
                return payload
            except httpx.TransportError:
                if attempt >= 2:
                    raise
                await asyncio.sleep(0.25 * (attempt + 1))
    raise RuntimeError("Weather provider retries exhausted")


def _sum_openweather_48h(payload: dict[str, object]) -> float:
    forecast_slots = payload.get("list")
    if not isinstance(forecast_slots, list):
        raise ValueError("OpenWeatherMap response did not contain forecast slots")
    total = 0.0
    for slot in forecast_slots[:16]:
        if not isinstance(slot, dict):
            raise ValueError("OpenWeatherMap forecast slot was invalid")
        rain = slot.get("rain") or {}
        if not isinstance(rain, dict):
            raise ValueError("OpenWeatherMap rain data was invalid")
        amount = float(rain.get("3h", 0.0) or 0.0)
        if not math.isfinite(amount) or amount < 0:
            raise ValueError("OpenWeatherMap response contained invalid precipitation data")
        total += amount
    return round(total, 2)


def _sum_openmeteo_48h(payload: dict[str, object]) -> float:
    hourly = payload.get("hourly", {})
    if not isinstance(hourly, dict):
        raise ValueError("Open-Meteo response did not contain hourly forecast data")
    times = hourly.get("time")
    precipitation = hourly.get("precipitation")
    if (
        not isinstance(times, list)
        or not isinstance(precipitation, list)
        or not times
        or len(times) != len(precipitation)
    ):
        raise ValueError("Open-Meteo response did not contain matching hourly forecast data")

    now = datetime.now(timezone.utc)
    end = now + timedelta(hours=48)
    total = 0.0
    for forecast_time, amount in zip(times, precipitation):
        parsed_time = datetime.fromisoformat(str(forecast_time).replace("Z", "+00:00"))
        parsed_time = as_utc(parsed_time)
        if now <= parsed_time <= end:
            value = float(amount or 0)
            if not math.isfinite(value) or value < 0:
                raise ValueError("Open-Meteo response contained invalid precipitation data")
            total += value
    return round(total, 2)


async def fetch_forecast_48h(latitude: float, longitude: float) -> tuple[float, str]:
    """Fetch the next 48 hours, preferring OpenWeatherMap when configured."""
    cache_key = (round(latitude, 2), round(longitude, 2))
    now_monotonic = time.monotonic()
    for key, (stored_at, _, _) in list(FORECAST_CACHE.items()):
        if now_monotonic - stored_at >= FORECAST_CACHE_TTL_SECONDS:
            FORECAST_CACHE.pop(key, None)
    cached = FORECAST_CACHE.get(cache_key)
    if cached and now_monotonic - cached[0] < FORECAST_CACHE_TTL_SECONDS:
        return cached[1], cached[2]

    openweather_key = (
        os.getenv("OPENWEATHER_API_KEY", "").strip()
        or os.getenv("WEATHER_API_KEY", "").strip()
    )
    openweather_error: Exception | None = None
    if openweather_key:
        try:
            payload = await _fetch_json_with_retries(
                OPENWEATHER_URL,
                {
                    "lat": latitude,
                    "lon": longitude,
                    "appid": openweather_key,
                    "units": "metric",
                },
            )
            result = _sum_openweather_48h(payload)
            FORECAST_CACHE[cache_key] = (time.monotonic(), result, "openweathermap")
            return result, "openweathermap"
        except Exception as exc:
            openweather_error = exc
            logger.warning("OpenWeatherMap failed; trying Open-Meteo (%s)", _weather_error_reason(exc))

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": "precipitation",
        "forecast_days": 3,
        "timezone": "UTC",
    }
    try:
        payload = await _fetch_json_with_retries(OPEN_METEO_URL, params)
        result = _sum_openmeteo_48h(payload)
    except Exception as exc:
        if openweather_error:
            raise RuntimeError(
                f"OpenWeatherMap {_weather_error_reason(openweather_error)}; "
                f"Open-Meteo {_weather_error_reason(exc)}"
            ) from exc
        raise
    FORECAST_CACHE[cache_key] = (time.monotonic(), result, "open-meteo")
    return result, "open-meteo"


async def fetch_precipitation_48h(latitude: float, longitude: float) -> float:
    """Compatibility wrapper returning only the forecast precipitation total."""
    precipitation, _ = await fetch_forecast_48h(latitude, longitude)
    return precipitation


@app.get("/api/advisory")
async def get_advisory(
    lat: float = Query(default=26.68, ge=-90, le=90),
    lon: float = Query(default=91.28, ge=-180, le=180),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    latest = db.scalar(
        select(Telemetry).order_by(Telemetry.timestamp.desc(), Telemetry.id.desc())
    )
    try:
        precipitation_mm, forecast_source = await fetch_forecast_48h(lat, lon)
        forecast_available = True
    except Exception as exc:
        precipitation_mm = None
        forecast_source = "offline-fallback"
        forecast_available = False
        fallback_reason = _weather_error_reason(exc)
        logger.warning("Open-Meteo fallback: %s", fallback_reason)

    soil_moisture = latest.soil_moisture if latest else None
    reasons: list[str] = []
    if soil_moisture is None:
        reasons.append("No soil reading is available; the decision uses rainfall context only.")
    elif soil_moisture >= SOIL_MOISTURE_THRESHOLD:
        reasons.append(
            f"Soil moisture is {soil_moisture:.1f}%, at or above the {SOIL_MOISTURE_THRESHOLD:.0f}% threshold."
        )
    else:
        reasons.append(
            f"Soil moisture is {soil_moisture:.1f}%, below the {SOIL_MOISTURE_THRESHOLD:.0f}% threshold."
        )

    if forecast_available:
        reasons.append(
            f"The 48-hour forecast predicts {precipitation_mm:.1f} mm of precipitation; {RAINFALL_THRESHOLD_MM:.0f} mm or more is treated as meaningful rain."
        )
    else:
        reasons.append("The weather forecast is unavailable; rainfall is treated as unknown.")

    should_delay = (
        soil_moisture is None and not forecast_available
    ) or (
        soil_moisture is not None and soil_moisture >= SOIL_MOISTURE_THRESHOLD
    ) or (
        forecast_available
        and precipitation_mm is not None
        and precipitation_mm >= RAINFALL_THRESHOLD_MM
    )
    if should_delay:
        advice = "Delay Irrigation"
        if soil_moisture is None and not forecast_available:
            reasons.append(
                "Delay watering until soil telemetry or a rainfall forecast is available."
            )
        else:
            reasons.append(
                "Delay watering because the soil is moist enough or meaningful rain is expected."
            )
    elif forecast_available:
        advice = "Irrigate Now"
        reasons.append("The soil is below its moisture threshold and meaningful rain is not forecast.")
    else:
        advice = "Irrigate Now"
        reasons.append(
            "With no usable forecast, this is a provisional recommendation based on the current soil reading; check local conditions."
        )

    return {
        "advice": advice,
        "reasoning": reasons,
        "thresholds": {
            "soil_moisture_percent": SOIL_MOISTURE_THRESHOLD,
            "precipitation_48h_mm": RAINFALL_THRESHOLD_MM,
        },
        "soil_moisture": soil_moisture,
        "precipitation_48h_mm": precipitation_mm,
        "forecast_available": forecast_available,
        "forecast_source": forecast_source,
        "fallback_reason": fallback_reason if not forecast_available else None,
        "location": {"lat": lat, "lon": lon},
    }
