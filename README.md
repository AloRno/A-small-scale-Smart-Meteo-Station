# A Small-Scale Smart Meteo Station

**Course:** Internet of Things (`521043S-3007`) — Group 6  
**Authors:** Jonas Herbert, Vinayaka Kirani Srinatha, Carlo Ravelli, Angelo Rubino, Héctor Miranda G.

A small-scale smart weather station built with a **Raspberry Pi Pico W** (`MicroPython`) and a **BMP280** sensor, paired with a containerized **Flask + SQLite** backend and a live **Web Dashboard**.

> 📄 **Full Technical Report:** : Coming Soon.

---

## 1. Architecture at a Glance

![Overall System Architecture](Documentation/Diagrams/Block_Diagram.png)

* **Edge Node (Pico W + BMP280):** Samples temperature and pressure over `I2C0` (`SDA: GP0`, `SCL: GP1`), filters noise via block averaging, normalizes pressure to sea level, drives a non-blocking 4-state diagnostic LED (`OFF`, `WIFI`, `CONNECTED`, `WORKING`), and sends compact JSON packets over Wi-Fi (`POST /api/readings`).
* **Backend (Flask + Gunicorn + SQLite):** Validates and stores readings (capped at 100k rows), computes 3-hour barometric **Zambretti weather forecasts** and temperature-based **clothing hints**, and piggybacks runtime settings + LED commands inside every HTTP `200 OK` ACK.
* **Web Dashboard (Jinja2 + Tailwind + Leaflet):** Server-rendered dashboard at `/` with live JSON polling (`/api/forecast`), clothing & weather cards, user-location map, expandable readings history, and remote configuration of sampling interval and altitude.

---

## 2. Quick Start

### 1. Configure Environment
Copy the template and set your Wi-Fi credentials and your host machine's LAN IP (`SERVER_HOST`):
```bash
cp .env.example .env
```

### 2. Start Backend & Web Dashboard (Docker)
```bash
make up          # builds and starts Flask/Gunicorn on port 5001
```
Open **`http://localhost:5001`** in your browser (`make logs` to follow logs, `make down` to stop).

### 3. Deploy & Run Firmware on Pico W
Wire the BMP280 to the Pico W (`VCC -> 3V3`, `GND -> GND`, `SDA -> GP0`, `SCL -> GP1`), then upload `.py` files + `.env` (via [`Makefile`](Makefile) with `mpremote`, or using the VS Code **MicroPico** extension):
```bash
make deploy
make run
```

### 4. API Overrides & Tests
All four station parameters (`sample_interval`, `buffer_size`, `height_asl`, `led_state`) can also be updated directly via REST API:
```bash
curl -X PUT http://localhost:5001/api/settings \
  -H "Content-Type: application/json" \
  -d '{"sample_interval": 0.5, "buffer_size": 10, "height_asl": 15, "led_state": "WORKING"}'
```
Run the automated backend test suite with:
```bash
uv run pytest    # or: .venv/bin/pytest
```

---

## 3. Repository Structure

```text
├── firmware/            # MicroPython code for Raspberry Pi Pico W (main.py, bmp280.py, statusLed.py, settings.py)
├── backend/
│   ├── app/             # Flask factory, REST/UI blueprints (device.py, api.py, ui.py), Zambretti logic (usecases.py) & SQLite (repo.py)
│   ├── templates/       # Server-rendered Jinja2 dashboard templates & UI components
│   ├── static/app.js    # Live polling, settings form, DOM animations & Leaflet geolocation map
│   ├── tests/           # Automated pytest API, forecasting & retention tests
│   ├── Dockerfile       # Python 3.12 + uv + multi-threaded Gunicorn image
│   └── docker-compose.yml
├── Documentation/
│   ├── Diagrams/        # System architecture, sequence diagrams & evaluation plots
│   └── Latex_Sources/   # Project Design Document & Final_Documentation.pdf (.tex)
├── Guides/              # Pico W CYW43 Wi-Fi & MicroPico troubleshooting guide
└── Makefile             # Shortcuts for Docker backend and Pico W deployment
```
