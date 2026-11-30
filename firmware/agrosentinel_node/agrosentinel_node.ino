#include <Arduino.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include <HTTPClient.h>
#include <WiFi.h>

#if __has_include("secrets.h")
#include "secrets.h"
#endif

#ifndef WIFI_SSID
#define WIFI_SSID ""
#endif

#ifndef WIFI_PASSWORD
#define WIFI_PASSWORD ""
#endif

// Use the computer's LAN IPv4 address here, never 127.0.0.1.
#ifndef API_BASE_URL
#define API_BASE_URL "http://192.168.1.10:8000"
#endif

#ifndef CROP_TYPE
#define CROP_TYPE "rice"
#endif

// Calibrate these from the raw ADC values for dry and thoroughly wet soil.
#ifndef DRY_VALUE
#define DRY_VALUE 3200
#endif

#ifndef WET_VALUE
#define WET_VALUE 1400
#endif

constexpr uint8_t SOIL_MOISTURE_PIN = 34;
constexpr uint8_t DHT_PIN = 4;
constexpr uint8_t DHT_TYPE = DHT22;
constexpr unsigned long SEND_INTERVAL_MS = 30000;
constexpr unsigned long WIFI_TIMEOUT_MS = 20000;
constexpr uint8_t SOIL_SAMPLE_COUNT = 12;

DHT dht(DHT_PIN, DHT_TYPE);
unsigned long lastSendAt = 0;

String buildApiUrl(const char *path) {
  String base = API_BASE_URL;
  while (base.endsWith("/")) {
    base.remove(base.length() - 1);
  }
  return base + path;
}

int readSoilRaw() {
  uint32_t total = 0;
  for (uint8_t sample = 0; sample < SOIL_SAMPLE_COUNT; ++sample) {
    total += analogRead(SOIL_MOISTURE_PIN);
    delay(8);
  }
  return static_cast<int>(total / SOIL_SAMPLE_COUNT);
}

float soilPercentFromRaw(int rawValue) {
  const float percent =
      (static_cast<float>(rawValue - DRY_VALUE) * 100.0f) /
      static_cast<float>(WET_VALUE - DRY_VALUE);
  return constrain(percent, 0.0f, 100.0f);
}

bool connectToWifi() {
  if (strlen(WIFI_SSID) == 0) {
    Serial.println("Wi-Fi SSID is empty. Set WIFI_SSID in secrets.h.");
    return false;
  }
  if (WiFi.status() == WL_CONNECTED) {
    return true;
  }

  Serial.printf("Connecting to Wi-Fi: %s\n", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  const unsigned long startedAt = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - startedAt < WIFI_TIMEOUT_MS) {
    delay(300);
    Serial.print('.');
  }
  Serial.println();

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Wi-Fi connection timed out; will retry on the next interval.");
    return false;
  }

  Serial.print("Wi-Fi connected. Node IP: ");
  Serial.println(WiFi.localIP());
  Serial.printf("Telemetry API: %s\n", buildApiUrl("/api/telemetry").c_str());
  return true;
}

bool postTelemetry(float soilMoisture, float temperatureC, float humidity) {
  StaticJsonDocument<192> payload;
  payload["soil_moisture"] = soilMoisture;
  payload["temperature_c"] = temperatureC;
  payload["humidity"] = humidity;
  payload["crop_type"] = CROP_TYPE;

  String requestBody;
  serializeJson(payload, requestBody);

  HTTPClient http;
  const String url = buildApiUrl("/api/telemetry");
  if (!http.begin(url)) {
    Serial.println("Could not initialize telemetry HTTP request.");
    return false;
  }
  http.addHeader("Content-Type", "application/json");
  const int statusCode = http.POST(requestBody);
  if (statusCode > 0) {
    Serial.printf("Telemetry POST returned HTTP %d\n", statusCode);
  } else {
    Serial.printf("Telemetry POST failed: %s\n", http.errorToString(statusCode).c_str());
  }
  http.end();
  return statusCode >= 200 && statusCode < 300;
}

void fetchAndPrintAdvisory() {
  HTTPClient http;
  const String url = buildApiUrl("/api/advisory");
  if (!http.begin(url)) {
    Serial.println("Could not initialize advisory HTTP request.");
    return;
  }

  const int statusCode = http.GET();
  if (statusCode < 200 || statusCode >= 300) {
    Serial.printf("Advisory GET failed with HTTP %d\n", statusCode);
    http.end();
    return;
  }

  StaticJsonDocument<1024> response;
  const DeserializationError error = deserializeJson(response, http.getString());
  if (error) {
    Serial.printf("Could not parse advisory response: %s\n", error.c_str());
    http.end();
    return;
  }

  Serial.printf("Irrigation decision: %s\n", response["advice"] | "Unknown");
  if (response["precipitation_48h_mm"].is<float>() ||
      response["precipitation_48h_mm"].is<double>()) {
    Serial.printf("Forecast rain (48 h): %.1f mm\n",
                  response["precipitation_48h_mm"].as<float>());
  } else {
    Serial.println("Forecast rain (48 h): unavailable");
  }

  JsonArrayConst reasons = response["reasoning"].as<JsonArrayConst>();
  for (JsonVariantConst reason : reasons) {
    Serial.printf("  - %s\n", reason.as<const char *>());
  }
  http.end();
}

void sampleAndSend() {
  if (!connectToWifi()) {
    return;
  }

  const int rawSoil = readSoilRaw();
  const float soilMoisture = soilPercentFromRaw(rawSoil);
  const float temperatureC = dht.readTemperature();
  const float humidity = dht.readHumidity();

  Serial.printf("\nRaw soil ADC: %d | Soil moisture: %.1f%%\n", rawSoil, soilMoisture);
  if (isnan(temperatureC) || isnan(humidity)) {
    Serial.println("DHT22 reading failed; telemetry was not sent.");
    fetchAndPrintAdvisory();
    return;
  }

  Serial.printf("Temperature: %.1f C | Humidity: %.1f%% | Crop: %s\n",
                temperatureC, humidity, CROP_TYPE);
  postTelemetry(soilMoisture, temperatureC, humidity);
  fetchAndPrintAdvisory();
}

void setup() {
  Serial.begin(115200);
  delay(250);
  analogReadResolution(12);
  dht.begin();

  Serial.println("\nAgroSentinel ESP32 field node starting.");
  Serial.printf("Soil calibration: dry=%d, wet=%d\n", DRY_VALUE, WET_VALUE);
  if (DRY_VALUE == WET_VALUE) {
    Serial.println("ERROR: DRY_VALUE and WET_VALUE must be different.");
    return;
  }
  connectToWifi();
  lastSendAt = millis() - SEND_INTERVAL_MS;
}

void loop() {
  if (DRY_VALUE == WET_VALUE) {
    delay(1000);
    return;
  }

  const unsigned long now = millis();
  if (now - lastSendAt >= SEND_INTERVAL_MS) {
    lastSendAt = now;
    sampleAndSend();
  }
  delay(25);
}
