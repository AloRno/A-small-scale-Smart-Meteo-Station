# Smart Meteo Station

A small weather station built with a Raspberry Pi Pico W and a BMP280 sensor. The
board measures temperature and pressure, averages the samples, and posts the result
as JSON over Wi-Fi to a Flask backend that runs in Docker. The server stores every
reading in SQLite, computes a short-term pressure trend and a clothing hint, and
uses each reply to send configuration and an LED command back to the board. A live
dashboard shows the data in the browser.

This repo is the course project for the IoT course. The design doc lives in
`Documentation/` (LaTeX plus diagrams).

## Layout

```
├── firmware/            MicroPython code for the Pico W
│   ├── main.py          sampling loop, averaging, HTTP client, ACK handling
│   ├── bmp280.py        sensor driver (from dafvid/micropython-bmp280)
│   └── settings.py      reads .env on the device
├── backend/             Flask app (Docker)
│   ├── app/             routes (device.py, api.py), logic (usecases.py), data (repo.py)
│   ├── templates/       dashboard pages and components
│   ├── static/          dashboard JavaScript
│   ├── tests/           pytest suite
│   ├── Dockerfile
│   └── docker-compose.yml
├── .env / .env.example  one shared config file for firmware + backend
├── Makefile             make targets for everything below
└── planning/            local planning notes (not committed)
```

## What you need

- macOS (or Linux) with [uv](https://docs.astral.sh/uv/) 0.13+ and Docker
- A Raspberry Pi Pico W with a BMP280 wired to I2C bus 0 (SDA on GP0, SCL on GP1)
- A 2.4 GHz Wi-Fi network that the board can reach
- `make` (built into macOS)

## 1. Install

```sh
git clone https://github.com/AloRno/A-small-scale-Smart-Meteo-Station.git
cd A-small-scale-Smart-Meteo-Station
uv sync
```

`uv sync` creates the project `.venv` from `pyproject.toml` and `uv.lock`. It also
installs `mpremote`, the tool that talks to the board. Run it through uv, for example
`uv run mpremote --help`.

## 2. Configure

```sh
cp .env.example .env
```

Fill in your values:

| Key | Meaning |
|---|---|
| `WIFI_SSID`, `WIFI_PASS` | the network the board connects to |
| `SERVER_HOST` | the backend host as seen from the board. On a Mac use the LAN IP: `ipconfig getifaddr en0` |
| `SERVER_PORT` | use `5001` on a Mac, because macOS AirPlay Receiver holds port 5000 |
| `API_KEY` | device authentication key (used in the security phase) |
| `FLASK_SECRET_KEY` | Flask session key |
| `SAMPLE_BUFFER_SIZE`, `SAMPLE_INTERVAL`, `HEIGHT_ASL` | starting values for the board; the server can override them later |

Keep comments in `.env` on their own lines. The same file feeds both the backend
(Docker loads it) and the firmware (`make deploy` copies it to the board).

## 3. Run the backend

```sh
make up        # build and start, detached
make logs      # follow the logs
make down      # stop
```

Then check:

- Health: `curl http://localhost:5001/api/health`
- Dashboard: open `http://localhost:5001/` in a browser
- Tests: `uv run pytest`

To run without Docker, from the `backend/` folder:

```sh
METEO_DB_PATH=data/meteo.db uv run gunicorn --bind 0.0.0.0:5001 --threads 8 "app:create_app()"
```

### Endpoints

| Method and path | Purpose |
|---|---|
| `POST /api/reading` | the board posts `{"seq", "temperature", "pressure"}`, gets back an ACK with `sample_interval`, `buffer_size`, `height_asl`, `led` |
| `GET /api/history?limit=50` | stored readings, newest last |
| `GET /api/forecast` | readings plus trend, hint, latest and average temperature |
| `GET/PUT /api/settings` | view and change config keys |
| `GET /api/health` | health check |
| `GET /` | the dashboard page |

## 4. Flash the board (one time)

1. Download the MicroPython firmware for the Pico W from
   <https://micropython.org/download/RPI_PICO_W/> (use a stable release, not preview)
   and place the `.uf2` file in the repo root. For example:
   `curl -LO https://micropython.org/download/RPI_PICO_W/RPI_PICO_W-20260824-v1.29.0.uf2`
2. Unplug the board, hold **BOOTSEL**, plug it back in. It appears as `/Volumes/RPI-RP2`.
3. `make flash`

`make flash` copies the UF2 and ejects the drive. The copy error "Device not
configured" is normal: the board disconnects itself the moment the write completes.

## 5. Deploy your code to the board

```sh
make deploy DEVICE=/dev/tty.usbmodem1101
uv run mpremote connect /dev/tty.usbmodem1101 reset
```

Find the device path with `uv run mpremote connect list`. Files copied to the board:
`main.py`, `bmp280.py`, `settings.py`, `.env`. After the reset the board boots
`main.py` by itself, so it keeps running when unplugged.

More shortcuts:

```sh
make run      # run firmware/main.py from the repo without deploying
make repl     # interactive MicroPython console
```

Quick probes over the REPL:

```sh
uv run mpremote connect /dev/tty.usbmodem1101 exec "print('alive')"
uv run mpremote connect /dev/tty.usbmodem1101 exec "from machine import I2C, Pin; print(I2C(0, sda=Pin(0), scl=Pin(1)).scan())"
```

The scan should print `[118]` (the BMP280 at 0x76). The onboard LED cannot be read
back reliably on the Pico W, so check LED behavior in the serial output of the device.

## 6. Verify end to end

```sh
make up
uv run mpremote connect /dev/tty.usbmodem1101 reset
sleep 15
curl http://localhost:5001/api/history?limit=3
```

You should see readings arriving roughly every 5 seconds (10 samples at the 0.5s
interval). To see the live config channel, change a setting and watch the next
packet gap:

```sh
curl -X PUT http://localhost:5001/api/settings -H 'Content-Type: application/json' -d '{"sample_interval": 1.0}'
curl -X PUT http://localhost:5001/api/settings -H 'Content-Type: application/json' -d '{"sample_interval": 0.5}'
```

The dashboard at `http://localhost:5001/` updates itself every 5 seconds, or on
whatever interval you pick in the dropdown. The dot next to the title turns amber
when the data goes stale.

## Troubleshooting

| Problem | Fix |
|---|---|
| `ports are not available: 5000` | macOS AirPlay Receiver owns 5000. The compose file maps host 5001, so this only bites if you run the server manually on 5000 |
| `mpremote: failed to access any` | the `any` alias fails on some setups. Use the explicit path from `uv run mpremote connect list`, for example `/dev/tty.usbmodem1101` |
| Wi-Fi `status=-2` (AP not found) | the SSID may contain a special character (our hotspot is `Yo’s` with a curly apostrophe). Read the exact name from a device scan. Phone hotspots stop broadcasting when their screen sleeps; enable Maximize Compatibility |
| Python 3.9 system Python errors | uv manages its own Python (3.12) for the project, so use `uv run` instead of plain `python3` |

## Security status

The device and server currently talk plain HTTP on a local network. The planned
next step (Phase 3 in `planning/next-steps.md`) is HTTPS with a pinned self-signed
certificate, with HMAC packet signing as a fallback.

## Work in progress

Active work happens on the `feature/backend-firmware` branch (draft PR #1). Phases
done: repo scaffold, Dockerized backend, firmware loop, live dashboard. Remaining:
transport security, evaluation scenarios for the report. See `planning/next-steps.md`
for details.
