# A Small-Scale Smart Meteo Station

**Course:** Internet of Things (`521043S-3007`) — Group 6  
**Authors:** Jonas Herbert, Vinayaka Kirani Srinatha, Carlo Ravelli, Angelo Rubino

A small-scale smart meteorological station built with a **Raspberry Pi Pico W** and a **BMP280** environmental sensor. The microcontroller collects raw temperature and barometric pressure readings, filters out high-frequency noise at the edge, normalizes pressure to sea level, and transmits compact JSON telemetry packets over Wi-Fi/HTTP to a **Flask backend server**. The server generates short-term weather forecasts and clothing suggestions for the client application while using each HTTP acknowledgement (ACK) to piggyback runtime configuration updates and LED state commands back to the microcontroller.

---

## 1. System Architecture & End-to-End Flow

The system is organized as a three-tier pipeline (**Edge Node $\rightarrow$ Flask Backend $\rightarrow$ Client App**):

![Overall System Architecture](Documentation/Diagrams/Block_Diagram.png)

### Runtime Sequence Diagram

![System Sequence Diagram](Documentation/Diagrams/Sequence_Diagram_Weather_Station.png)

*(Detailed layer diagrams for the **Sensor Layer** and **Networking Layer** are available in [`Documentation/Diagrams/`](Documentation/Diagrams/) and described in [`Final_Documentation.tex`](Documentation/Latex_Sources/Final_Documentation.tex)).*

---

## 2. Implemented Functionalities

### Mandatory Functionalities
1. **Sensor Data Collection:**  
   The Pico W periodically reads raw temperature ($^\circ\text{C}$) and pressure ($\text{Pa}$) pairs from the BMP280 sensor over `I2C0` (`SDA: GP0`, `SCL: GP1`) every `sample_interval` seconds and stores them in a local buffer of size `buffer_size`.
2. **Edge Data Processing:**  
   Once the buffer reaches `buffer_size` ($N$) samples, the controller:
   - Computes the arithmetic mean of temperature and pressure (`computeAverages`) to filter out sensor noise.
   - Converts pressure from Pascals to Hectopascals ($P_{\text{hPa}} = P_{\text{Pa}} / 100$).
   - Normalizes pressure to sea level using the station's altitude (`height_asl`): $P_0 = P_{\text{hPa}} + (\text{height\_asl} / 8.3)$.
3. **Output Control (`StatusLed`):**  
   A hardware-timer-driven state machine ([`firmware/statusLed.py`](firmware/statusLed.py)) controls the onboard LED to indicate the real-time status of the system:
   - **`OFF`**: LED off (device unpowered or stopped).
   - **`WIFI`**: Fast blink (**150 ms** period) — searching for / connecting to the Wi-Fi network.
   - **`CONNECTED`**: Solid ON — connected to Wi-Fi, but the Flask server is unreachable or not responding.
   - **`WORKING`**: Slow blink (**1000 ms** period) — normal operation, receiving valid `HTTP 200 OK` ACKs from the server.

### Additional Functionalities
4. **Wireless Connectivity & Crash Resilience:**  
   - The controller sends telemetry via `HTTP POST /readings` with a $5\text{ s}$ timeout.
   - **Piggybacked Configuration:** Every `HTTP 200 OK` response from the server carries updated parameters (`sample_interval`, `buffer_size`, `height_asl`, and `led`), eliminating the need to run an HTTP server on the microcontroller.
   - **Fault Tolerance:** If the server crashes or goes offline (`OSError`), the controller catches the exception without crashing, switches the LED back to `CONNECTED`, closes the socket in the `finally` block to prevent memory leaks, and continues sampling—automatically resuming communication as soon as the server comes back online.
5. **Client Application / User Interface:**  
   *(Work in progress)* Visualizes short-term weather forecasts ($\Delta P$), clothing hints, and historical trends, and allows remote configuration of controller parameters.

---

## 3. Controller $\leftrightarrow$ Server JSON Contract (`POST /readings`)

### 1. Uplink Telemetry Packet (Controller $\rightarrow$ Server)
```json
{
  "device_id": "e6614103e74f2a2e",
  "seq": 42,
  "temperature": 21.35,
  "pressure": 1014.81
}
```

| Field | Type | Unit / Range | Description |
|---|---|---|---|
| `device_id` | `string` | Hex string | Unique board ID from `machine.unique_id()` (**not** the MAC address). |
| `seq` | `int` | `[0, 255]` (1 B) | Monotonic sequence number `(seq + 1) % 256` used to track packet loss. |
| `temperature` | `float` | `°C` | Arithmetic mean of `buffer_size` raw temperature samples. |
| `pressure` | `float` | `hPa` | Arithmetic mean of `buffer_size` pressure samples, normalized to sea level. |

### 2. Downlink Piggybacked ACK (Server $\rightarrow$ Controller, `HTTP 200 OK`)
```json
{
  "sample_interval": 0.5,
  "buffer_size": 10,
  "height_asl": 15.0,
  "led": "WORKING"
}
```

| Field | Type | Unit / Values | Description |
|---|---|---|---|
| `sample_interval` | `float` | `s` | Time interval between consecutive sensor reads on the controller. |
| `buffer_size` | `int` | samples | Number of samples buffered before averaging and transmitting. |
| `height_asl` | `float` | `m` | Station altitude above sea level used for pressure normalization. |
| `led` | `string` | `OFF`, `WIFI`, `CONNECTED`, `WORKING` | Target state applied to the `StatusLed` state machine. |

---

## 4. Repository Layout

```text
├── firmware/
│   ├── main.py          # Sensing loop, edge processing, HTTP client & crash resilience
│   ├── statusLed.py     # Hardware-timer-driven onboard LED state machine
│   ├── bmp280.py        # I2C driver for the BMP280 sensor
│   └── settings.py      # Reads Wi-Fi, server, and initial sampling config from .env
├── backend/
│   └── server/
│       └── server.py    # Flask server endpoint (/readings) & piggybacked ACK response
├── Documentation/
│   ├── Diagrams/        # PlantUML sources (.puml) and rendered PNG diagrams
│   └── Latex_Sources/   # Design document & Final_Documentation.tex
└── Guides/
    └── pico-w-wifi-and-micropico-troubleshooting.md  # CYW43 & MicroPico hardware fixes
```
