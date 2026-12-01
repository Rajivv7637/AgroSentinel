import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import Base, FORECAST_CACHE, app, fetch_precipitation_48h, get_db

_real_async_client = httpx.AsyncClient


@pytest.fixture(autouse=True)
def isolate_forecast_cache():
    FORECAST_CACHE.clear()
    yield
    FORECAST_CACHE.clear()


class SyncASGITestClient:
    """Sync test helper using ASGITransport without TestClient's portal thread."""

    def request(self, method, path, **kwargs):
        async def send_request():
            transport = httpx.ASGITransport(app=app)
            async with _real_async_client(
                transport=transport, base_url="http://testserver"
            ) as async_client:
                return await async_client.request(method, path, **kwargs)

        return asyncio.run(send_request())

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)


@pytest.fixture
def client():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, expire_on_commit=False
    )
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield SyncASGITestClient()
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


def test_create_telemetry_and_latest_returns_reading(client):
    response = client.post(
        "/api/telemetry",
        json={
            "soil_moisture": 24.5,
            "temperature_c": 28.2,
            "humidity": 67,
            "crop_type": "rice",
        },
    )

    assert response.status_code == 201
    created = response.json()
    assert created["soil_moisture"] == 24.5
    assert created["crop_type"] == "rice"
    assert datetime.fromisoformat(created["timestamp"].replace("Z", "+00:00")).tzinfo

    latest = client.get("/api/telemetry/latest")
    assert latest.status_code == 200
    assert latest.json()["latest"]["id"] == created["id"]
    assert len(latest.json()["readings"]) == 1


def test_telemetry_validates_percentage_range(client):
    response = client.post(
        "/api/telemetry",
        json={
            "soil_moisture": 120,
            "temperature_c": 25,
            "humidity": 50,
            "crop_type": "rice",
        },
    )

    assert response.status_code == 422


def test_latest_limits_history_to_twenty(client):
    for value in range(25):
        response = client.post(
            "/api/telemetry",
            json={
                "soil_moisture": value,
                "temperature_c": 25,
                "humidity": 50,
                "crop_type": "rice",
            },
        )
        assert response.status_code == 201

    result = client.get("/api/telemetry/latest").json()
    assert len(result["readings"]) == 20
    assert result["latest"]["soil_moisture"] == 24


def test_simulate_seeds_dashboard_readings(client):
    response = client.post("/api/telemetry/simulate")

    assert response.status_code == 200
    assert response.json()["seeded"] == 20
    assert response.json()["latest"]["crop_type"] == "rice"
    assert len(client.get("/api/telemetry/latest").json()["readings"]) == 20


@pytest.mark.parametrize(
    ("soil_moisture", "rainfall", "expected"),
    [(20, 0.0, "Irrigate Now"), (45, 0.0, "Delay Irrigation"), (20, 8.0, "Delay Irrigation")],
)
def test_advisory_uses_soil_and_48h_rain_thresholds(
    client, monkeypatch, soil_moisture, rainfall, expected
):
    client.post(
        "/api/telemetry",
        json={
            "soil_moisture": soil_moisture,
            "temperature_c": 28,
            "humidity": 60,
            "crop_type": "rice",
        },
    )

    async def fake_forecast(lat, lon):
        assert lat == pytest.approx(26.68)
        assert lon == pytest.approx(91.28)
        return rainfall, "open-meteo"

    monkeypatch.setattr("app.main.fetch_precipitation_48h", fake_forecast)
    response = client.get("/api/advisory")

    assert response.status_code == 200
    body = response.json()
    assert body["advice"] == expected
    assert body["precipitation_48h_mm"] == rainfall
    assert body["forecast_available"] is True
    assert body["reasoning"]


def test_advisory_has_clean_offline_fallback(client, monkeypatch):
    async def unavailable_forecast(lat, lon):
        raise httpx.ConnectError(
            "offline", request=httpx.Request("GET", "https://api.open-meteo.com/v1/forecast")
        )

    monkeypatch.setattr("app.main.fetch_precipitation_48h", unavailable_forecast)
    response = client.get("/api/advisory")

    assert response.status_code == 200
    body = response.json()
    assert body["forecast_available"] is False
    assert body["forecast_source"] == "offline-fallback"
    assert body["fallback_reason"].startswith("ConnectError")
    assert body["precipitation_48h_mm"] is None
    assert body["advice"] == "Delay Irrigation"
    assert any("forecast is unavailable" in reason for reason in body["reasoning"])


def test_cors_allows_dashboard_origin(client):
    response = client.get("/api/telemetry/latest", headers={"Origin": "http://localhost:5173"})

    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_rejects_unconfigured_origin(client):
    response = client.get("/api/telemetry/latest", headers={"Origin": "https://example.com"})

    assert "access-control-allow-origin" not in response.headers


def test_advisory_uses_requested_location(client, monkeypatch):
    requested = {}

    async def fake_forecast(lat, lon):
        requested.update(lat=lat, lon=lon)
        return 0.0, "open-meteo"

    monkeypatch.setattr("app.main.fetch_precipitation_48h", fake_forecast)
    response = client.get("/api/advisory?lat=27.0&lon=92.0")

    assert response.status_code == 200
    assert requested == {"lat": 27.0, "lon": 92.0}
    assert response.json()["location"] == {"lat": 27.0, "lon": 92.0}


def test_open_meteo_forecast_sums_only_next_48_hours(monkeypatch):
    monkeypatch.delenv("OPENWEATHER_API_KEY", raising=False)
    monkeypatch.delenv("WEATHER_API_KEY", raising=False)
    now = datetime.now(timezone.utc)
    start = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
    times = [(start + timedelta(hours=hour)).isoformat() for hour in range(50)]
    requested = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "hourly": {
                    "time": times,
                    "precipitation": [1.0] * len(times),
                }
            }

    class FakeAsyncClient:
        def __init__(self, timeout, headers):
            requested.update(timeout=timeout, headers=headers)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get(self, url, params):
            requested.update(url=url, params=params)
            return FakeResponse()

    monkeypatch.setattr("app.main.httpx.AsyncClient", FakeAsyncClient)
    total, source = asyncio.run(fetch_precipitation_48h(26.68, 91.28))

    assert total == 48.0
    assert source == "open-meteo"
    assert requested["timeout"] == 15.0
    assert requested["headers"]["User-Agent"] == "AgroSentinel/1.0"
    assert requested["params"]["forecast_days"] == 3
    assert requested["params"]["hourly"] == "precipitation"


def test_open_meteo_forecast_cache_uses_rounded_coordinates(monkeypatch):
    monkeypatch.delenv("OPENWEATHER_API_KEY", raising=False)
    monkeypatch.delenv("WEATHER_API_KEY", raising=False)
    FORECAST_CACHE.clear()
    calls = 0

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            now = datetime.now(timezone.utc) + timedelta(hours=1)
            return {"hourly": {"time": [now.isoformat()], "precipitation": [2.5]}}

    class FakeAsyncClient:
        def __init__(self, timeout, headers):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get(self, url, params):
            nonlocal calls
            if url != "https://api.open-meteo.com/v1/forecast":
                pytest.fail(f"Unexpected weather request URL: {url}")
            calls += 1
            return FakeResponse()

    monkeypatch.setattr("app.main.httpx.AsyncClient", FakeAsyncClient)
    assert asyncio.run(fetch_precipitation_48h(26.681, 91.281)) == (2.5, "open-meteo")
    assert asyncio.run(fetch_precipitation_48h(26.684, 91.284)) == (2.5, "open-meteo")
    assert calls == 1
    FORECAST_CACHE.clear()


def test_openweathermap_sums_first_16_forecast_slots(monkeypatch):
    FORECAST_CACHE.clear()
    monkeypatch.setenv("OPENWEATHER_API_KEY", "  test-key \n")
    monkeypatch.delenv("WEATHER_API_KEY", raising=False)
    requested = {}
    slots = [{"rain": {"3h": 1.25}} for _ in range(16)] + [{"rain": {"3h": 99}}]

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"list": slots}

    class FakeAsyncClient:
        def __init__(self, timeout, headers):
            requested.update(timeout=timeout, headers=headers)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get(self, url, params):
            requested.update(url=url, params=params)
            return FakeResponse()

    monkeypatch.setattr("app.main.httpx.AsyncClient", FakeAsyncClient)
    assert asyncio.run(fetch_precipitation_48h(26.68, 91.28)) == (20.0, "openweathermap")
    assert requested["url"] == "https://api.openweathermap.org/data/2.5/forecast"
    assert requested["params"] == {
        "lat": 26.68,
        "lon": 91.28,
        "appid": "test-key",
        "units": "metric",
    }
    assert requested["timeout"] == 15.0
    FORECAST_CACHE.clear()


def test_weather_api_key_alias_and_openmeteo_fallback(monkeypatch):
    FORECAST_CACHE.clear()
    monkeypatch.delenv("OPENWEATHER_API_KEY", raising=False)
    monkeypatch.delenv("WEATHER_API_KEY", raising=False)
    monkeypatch.setenv("WEATHER_API_KEY", " alias-key ")
    requested = []

    class FakeResponse:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError(
                    "provider error",
                    request=httpx.Request("GET", "https://weather.test"),
                    response=httpx.Response(self.status_code),
                )

        def json(self):
            return self._payload

    class FakeAsyncClient:
        def __init__(self, timeout, headers):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get(self, url, params):
            requested.append((url, params))
            if url == "https://api.openweathermap.org/data/2.5/forecast":
                return FakeResponse(401, {"message": "bad key"})
            if url != "https://api.open-meteo.com/v1/forecast":
                pytest.fail(f"Unexpected weather request URL: {url}")
            return FakeResponse(200, {
                "hourly": {
                    "time": [(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()],
                    "precipitation": [3.0],
                }
            })

    monkeypatch.setattr("app.main.httpx.AsyncClient", FakeAsyncClient)
    rainfall, source = asyncio.run(fetch_precipitation_48h(26.68, 91.28))
    assert rainfall == 3.0
    assert source == "open-meteo"
    assert requested[0][1]["appid"] == "alias-key"
    assert requested[1][0] == "https://api.open-meteo.com/v1/forecast"
    FORECAST_CACHE.clear()


def test_openweathermap_defaults_missing_rain_to_zero(monkeypatch):
    FORECAST_CACHE.clear()
    monkeypatch.setenv("OPENWEATHER_API_KEY", "test-key")

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"list": [{}, {"rain": None}]}

    class FakeAsyncClient:
        def __init__(self, timeout, headers):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get(self, url, params):
            return FakeResponse()

    monkeypatch.setattr("app.main.httpx.AsyncClient", FakeAsyncClient)
    assert asyncio.run(fetch_precipitation_48h(26.68, 91.28)) == (0.0, "openweathermap")
    FORECAST_CACHE.clear()
