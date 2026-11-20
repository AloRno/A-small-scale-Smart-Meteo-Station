# Smart Meteo Station firmware — Raspberry Pi Pico W + BMP280
# Samples temp/pressure, averages N readings, POSTs to the Flask backend.
# The server's ACK returns config (sample_interval, buffer_size, height_asl, led)
# which is applied on the fly.

from machine import Pin, I2C
from bmp280 import BMP280
from time import sleep_ms
import time
import network
import requests

import settings

# --- Runtime config (from .env, updated by server ACK) ---
sample_interval = settings.SAMPLE_INTERVAL      # seconds between samples
buffer_size = settings.SAMPLE_BUFFER_SIZE       # N samples per average
height_asl = settings.HEIGHT_ASL                # meters above sea level

seq = 0
buffer = []
bus = I2C(0, sda=Pin(0), scl=Pin(1))
bmp = BMP280(bus)
led = Pin("LED", mode=Pin.OUT)


def normalize_pressure(pa):
    """Pa -> hPa, then sea-level normalization per station height."""
    hpa = pa / 100
    return hpa + (height_asl / 8.3)


def connect_wifi(timeout_s=30):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    wlan.config(pm=0xA11140)  # disable power saving
    wlan.connect(settings.WIFI_SSID, settings.WIFI_PASS)
    t0 = time.ticks_ms()
    while not wlan.isconnected():
        if time.ticks_diff(time.ticks_ms(), t0) > timeout_s * 1000:
            raise OSError("wifi connect timeout, status %d" % wlan.status())
        sleep_ms(500)
    led.high()
    return wlan


def apply_ack(ack):
    """Apply server piggyback config from the /api/reading ACK."""
    global sample_interval, buffer_size, height_asl
    if "sample_interval" in ack:
        sample_interval = float(ack["sample_interval"])
    if "buffer_size" in ack:
        buffer_size = int(ack["buffer_size"])
    if "height_asl" in ack:
        height_asl = float(ack["height_asl"])
    if "led" in ack:
        if int(ack["led"]):
            led.high()
        else:
            led.low()
    # buffer can only shrink safely; clear it when the size changed
    # so a half-filled buffer never waits for a stale count
    if len(buffer) > buffer_size:
        buffer.clear()
    print("ack applied:", "interval", sample_interval, "buffer", buffer_size,
          "height", height_asl, "led", ack.get("led"))


def send_packet():
    global seq
    avg_temp = sum(t for t, p in buffer) / len(buffer)
    avg_pa = sum(p for t, p in buffer) / len(buffer)
    packet = {
        "seq": seq,
        "temperature": round(avg_temp, 2),
        "pressure": round(normalize_pressure(avg_pa), 2),
    }
    buffer.clear()
    response = None
    try:
        response = requests.post(
            "http://%s:%s/api/reading" % (settings.SERVER_HOST, settings.SERVER_PORT),
            json=packet,
        )
        print("POST", packet, "->", response.status_code)
        if response.status_code == 200:
            apply_ack(response.json())
            seq += 1
        response.close()
    except OSError as e:
        print("POST failed:", e)
    finally:
        if response:
            response.close()


# --- Main loop ---
led.high()  # on while booting
try:
    connect_wifi()
    print("wifi ok:", network.WLAN(network.STA_IF).ifconfig())
    while True:
        buffer.append((bmp.temperature, bmp.pressure))
        if len(buffer) >= buffer_size:
            send_packet()
        sleep_ms(int(sample_interval * 1000))
except KeyboardInterrupt:
    print("exit")
finally:
    led.low()
