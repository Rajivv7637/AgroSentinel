# AgroSentinel ESP32 Firmware

The ESP32 node samples a capacitive soil-moisture sensor and DHT22, posts readings to the FastAPI service, then retrieves the current irrigation advisory. It sends one sample every 30 seconds over the local Wi-Fi network.

## Wiring

Use a 3.3 V supply for the sensors. The ESP32 GPIO pins are not 5 V tolerant.

| Device pin | ESP32 pin | Notes |
|---|---:|---|
| Capacitive sensor VCC | 3V3 | Power the sensor at 3.3 V where supported. |
| Capacitive sensor GND | GND | Share ground with the ESP32. |
| Capacitive sensor analog output | GPIO 34 | ADC1 input-only pin; connect analog output, not a digital threshold pin. |
| DHT22 VCC | 3V3 | A bare DHT22 typically uses 3.3 V. |
| DHT22 DATA | GPIO 4 | Add a 4.7–10 kΩ pull-up from DATA to 3V3 for a bare sensor. Many modules include this resistor. |
| DHT22 GND | GND | Share ground with the ESP32. |

## Configure and upload

1. Install PlatformIO Core or the PlatformIO IDE extension.
2. Copy `agrosentinel_node/secrets.h.example` to `agrosentinel_node/secrets.h`. Set the Wi-Fi SSID and password, and set `API_BASE_URL` to the computer's LAN address printed by `run-dev.ps1` (for example, `http://192.168.1.42:8000`). Do not use `localhost` or `127.0.0.1` in the ESP32 configuration.
3. Connect the board over USB and run these commands from `firmware/agrosentinel_node/`:

   ```powershell
   pio run
   pio run --target upload
   pio device monitor
   ```

The project is also an Arduino sketch. Open `agrosentinel_node/agrosentinel_node.ino` in Arduino IDE, select an ESP32 board, install the Adafruit DHT sensor library and ArduinoJson, and create `secrets.h` beside the sketch before uploading.

## Calibrate soil moisture

The ESP32 ADC uses 12-bit readings (0–4095). The firmware averages 12 samples and maps the configured dry and wet raw values to a percentage:

```text
soil moisture % = (raw ADC - DRY_VALUE) / (WET_VALUE - DRY_VALUE) × 100
```

1. Upload the sketch with the probe connected and open Serial Monitor at **115200 baud**.
2. Record `Raw soil ADC` with the probe in representative dry soil. Use that value for `DRY_VALUE`.
3. Record the raw value with the probe in thoroughly wet soil after excess water has drained. Use that value for `WET_VALUE`.
4. Update the constants near the top of `agrosentinel_node.ino`, or define them in `platformio.ini` under `build_flags`, then rebuild and upload.
5. Check that dry soil reports close to 0% and wet soil close to 100%. Recalibrate for the probe and soil type used in the field.

The defaults (`DRY_VALUE=3200`, `WET_VALUE=1400`) are examples only. Replace them with measured values from the actual sensor.

## Local network setup

Run `./run-dev.ps1` from the repository root. It starts FastAPI on all network interfaces at port 8000 and Vite at port 5173. The script detects a LAN IPv4 address and passes `http://<LAN-IP>:8000` to Vite and prints it for the ESP32 configuration. If Windows Firewall prompts, allow access on the private network. Keep development services on a trusted local network; do not expose them directly to the public internet.

The telemetry POST uses `soil_moisture`, `temperature_c`, `humidity`, and `crop_type`. After each POST, the node calls `GET /api/advisory` and prints the decision and reasoning.

## Sample Serial Monitor output

```text
AgroSentinel ESP32 field node starting.
Soil calibration: dry=3200, wet=1400
Connecting to Wi-Fi: FieldNetwork
.
Wi-Fi connected. Node IP: 192.168.1.87
Telemetry API: http://192.168.1.42:8000/api/telemetry

Raw soil ADC: 2860 | Soil moisture: 18.9%
Temperature: 28.4 C | Humidity: 64.2% | Crop: rice
Telemetry POST returned HTTP 201
Irrigation decision: Delay Irrigation
Forecast rain (48 h): 6.5 mm
  - Soil moisture is 18.9%, below the 30% threshold.
  - The 48-hour forecast predicts 6.5 mm of precipitation; 5 mm or more is treated as meaningful rain.
  - Delay watering because the soil is moist enough or meaningful rain is expected.
```
