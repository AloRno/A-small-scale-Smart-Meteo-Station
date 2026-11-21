# Pico W Wi-Fi (`CYW43`) & MicroPico Troubleshooting Guide

This guide documents common hardware/firmware pitfalls encountered when developing and testing the Raspberry Pi Pico W firmware with **MicroPython** and the **VS Code MicroPico (`pico-w-go`)** extension, along with their root causes and fixes.

---

## 1. `[CYW43] core not in reset` / `HT not ready` / `OSError: [Errno 1] EPERM`

### Symptoms
Right after plugging in the Pico W via USB (or reconnecting MicroPico), running the firmware fails with:
```text
[CYW43] core not in reset
[CYW43] HT not ready
[CYW43] Failed to start CYW43
OSError: [Errno 1] EPERM
```

### Root Cause
1. When `/main.py` is stored on the Pico's flash memory, MicroPython executes it immediately at boot (`0 ms`).
2. `wlan.active(True)` and `Pin("LED", Pin.OUT)` both initialize the onboard **Infineon CYW43439** wireless chip by streaming its firmware blob over the internal SPI bus.
3. ~200 ms after USB plug-in, the **MicroPico** VS Code extension detects the serial port (`/dev/ttyACM0`), opens a connection, and sends an interrupt (`Ctrl+C`) to attach the `vREPL`.
4. If that interrupt hits the RP2040 **while the CYW43 SPI firmware transfer is in progress**, the CYW43 chip is left in a corrupted, half-booted hardware state and rejects all subsequent commands with `EPERM`.

### Solution
1. **Add a 2-second boot delay before touching `network.WLAN` or `Pin("LED")`:**
   This gives MicroPico enough time to connect and interrupt `/main.py` *before* the CYW43 SPI initialization begins.
2. **Initialize `WLAN` before `Pin("LED")`:**
   On the Pico W, the onboard LED is wired to the CYW43 chip rather than an RP2040 GPIO pin. Always bring up the wireless driver first:
   ```python
   import time
   import network
   from machine import Pin

   # Allow MicroPico vREPL to attach on USB plug-in before CYW43 SPI init starts
   time.sleep(2)

   wlan = network.WLAN(network.STA_IF)
   wlan.active(True)
   time.sleep_ms(200)
   wlan.config(pm=0xA11140)  # Disable Wi-Fi power saving

   led = Pin("LED", mode=Pin.OUT)
   ```
3. **Recovery if the chip is already stuck:**
   A MicroPython Soft Reset (`Ctrl+D`) **does not** power-cycle the CYW43 hardware chip. You must **physically unplug and replug the USB cable** after uploading the updated `main.py`.

---

## 2. `[Errno 110] ETIMEDOUT` / "Zombie" Wi-Fi Connection on Re-runs

### Symptoms
- The first run after plugging in the Pico W connects to Wi-Fi normally.
- On subsequent runs from MicroPico (after pressing `Ctrl+C` or `Run current file on Pico`), the script skips `"Waiting for Wi-Fi..."`, prints a valid IP (`wlan.ifconfig()`), but every `requests.post()` fails with `[Errno 110] ETIMEDOUT` (or hangs forever if no `timeout` is set) and the Pico stops replying to `ping`.

### Root Cause
1. Neither `Ctrl+C` nor Soft Reset (`Ctrl+D`) resets the CYW43 Wi-Fi chip—so `wlan.isconnected()` is **already `True`** when re-running the script.
2. Calling `wlan.connect(SSID, PASS)` unconditionally while already connected triggers an **asynchronous** re-association that tears down the existing link.
3. Immediately checking `while not wlan.isconnected():` on the very next line evaluates `True` from the stale connection state *before* the teardown starts, exiting the wait loop in `0 ms` while the CYW43 chip is mid-reconnection in the background.

### Solution
1. **Only call `wlan.connect()` if not already connected:**
   ```python
   if not wlan.isconnected():
       wlan.connect(settings.WIFI_SSID, settings.WIFI_PASS)
       while not wlan.isconnected():
           print("Waiting for Wi-Fi...")
           time.sleep(1)
           led.toggle()
   ```
2. **Always set a `timeout` and close responses in `requests.post()`:**
   MicroPython's `requests.post()` has **no default timeout** (dropped TCP SYN packets will hang the board indefinitely), and unclosed responses leak sockets (`ENOMEM`):
   ```python
   response = requests.post(endpoint_data, json=json_data, timeout=5)
   response.close()
   ```
3. **Recovery:** If the Wi-Fi chip is already in a zombie state, **unplug and replug the Pico USB cable** (and toggle the phone/router hotspot off and on if its ARP table cached a stale entry).

---

## 3. Syncing Only `firmware/` and `.env` with MicroPico

### Symptoms
- Running `MicroPico: Upload project to Pico` uploads the entire repository (`backend/`, `Documentation/`, etc.) unless configured.
- Changes made to `.env` (such as updating `SERVER_HOST`) do not appear on the Pico after re-running `main.py`.

### Root Cause & Solution
1. **Restrict MicroPico uploads to `firmware/`:**
   In `.vscode/settings.json` (which is gitignored as local IDE config), set:
   ```json
   {
       "micropico.syncFolder": "firmware",
       "micropico.syncAllFileTypes": true
   }
   ```
2. **Ensure `.env` is uploaded to the Pico root (`/.env`):**
   - **Option A (Terminal / `Makefile`):** Disconnect MicroPico from the serial port in the VS Code status bar and run:
     ```bash
     make deploy
     ```
     which uses `mpremote` to copy `firmware/*.py` and the root `.env` to the Pico.
   - **Option B (Hardlink inside `firmware/`):** Link the root `.env` into `firmware/.env` (`ln .env firmware/.env`) so both files share the same disk inode while staying ignored by `.gitignore`.
3. **Always Soft Reset (`Ctrl+D`) after updating `.env`:**
   MicroPython caches imported modules in `sys.modules`. Re-running `main.py` without a Soft Reset (`Ctrl+D` in `vREPL` or `MicroPico: Soft reset`) reuses the old `settings` module already in RAM instead of re-reading `.env`.
