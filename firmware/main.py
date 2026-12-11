from machine import Pin, I2C
import machine
import time
from bmp280 import BMP280
import network
import requests
import settings
import ubinascii
from statusLed import StatusLed

'''
PIN Connections:
- VCC on `i5`
- GND on `b3`
- SCL on `b2`
- SDA on `b1`
'''

# Sensor Initialization
bus = I2C(0, sda=Pin(0), scl=Pin(1))
bmp = BMP280(bus)

buffer = []

# Runtime Configuration
# Read from .env
# Gets periodically updated by server ACK
buffer_size = settings.SAMPLE_BUFFER_SIZE                    # Number of samples to consider in the average
sample_intervall = settings.SAMPLE_INTERVAL                  # Time interval between samples
height_asl = settings.HEIGHT_ASL                             # meters above sea level 
DEVICE_ID = ubinascii.hexlify(machine.unique_id()).decode()  # Device ID (N.B: It is not the MAC)

# Server Settings
# SERVER_HOST and SERVER_PORT must be defined in .env
endpoint_data = 'http://' + str(settings.SERVER_HOST) + ':' + str(settings.SERVER_PORT) + '/api/readings'

'''
Converts Pressure in hPa
'''
def convertPressure(rawPressure) :
    return rawPressure / 100


'''
Normalize pressure already converted in hPa wrt
the one measured at level of the sea
'''
def normalizePressure(hPaPressure) :
    return hPaPressure + (height_asl /8.3)


'''
Computes averages for pressure and temperature in order to
reduce noise
'''
def computeAverages(buffer):
    tempSum = 0
    pressureSum = 0
    
    for item in buffer:
        tempSum += item[0]
        pressureSum += item[1]
    
    return [tempSum/buffer_size, pressureSum/buffer_size]

'''
Logic to update the sequence number.
Sequence number is a number in [0,255]
this limitation keeps the memory allocation to a
single Byte.
'''
def updateSeq(seq):
    seq += 1
    return seq % 256

"""
Apply the configuration received from the Server
"""
def applyConfiguration(ack):
    global sample_intervall, buffer_size, height_asl
    if "sample_interval" in ack:
        sample_intervall = float(ack["sample_interval"])
    if "buffer_size" in ack:
        buffer_size = int(ack["buffer_size"])
    if "led" in ack:
        led.set(str(ack["led"]))
    if "height_asl" in ack:
        height_asl = float(ack["height_asl"])

'''
Logic to connect the controller to the Wi-Fi
credentials must be defined in .env
'''
def attemptConnection():
    led.set("WIFI")
    # Re-issue connect every ~10 s until associated.
    while not wlan.isconnected():
        wlan.connect(settings.WIFI_SSID, settings.WIFI_PASS)
        for _ in range(10):
            if wlan.isconnected():
                break
            time.sleep(1)
    led.set("CONNECTED")

# The main
# Wait 2s on boot so MicroPico vREPL can connect without interrupting CYW43 SPI init
time.sleep(2)

# --- Counter for the sequence number implementation ---
seq = 0

# Connect to Wi-Fi (init CYW43 before Pin("LED"), which lives on the CYW43 chip)
wlan = network.WLAN(network.STA_IF)
wlan.active(True)
time.sleep_ms(200)
wlan.config(pm=0xa11140) # Disable power saving 

# --- The PIN will be the output on the board ---
# led = Pin("LED", mode=Pin.OUT)
led = StatusLed()

while True:
    try:
        if wlan.isconnected() == False:
            attemptConnection()
        buffer.append([bmp.temperature, bmp.pressure])
        if(len(buffer) == buffer_size):
            data = computeAverages(buffer)
            buffer.clear()
            data[1] = normalizePressure(convertPressure(data[1]))

            json_data = {
                "device_id": DEVICE_ID,
                "seq": seq,
                "temperature": data[0],
                "pressure": data[1]
            }
            seq = updateSeq(seq)

            response = None # Otherwise response will not be defined in case the Controller try to reach the server before the server is active
            try:
                response = requests.post(endpoint_data, json=json_data, timeout = 5)
                if response.status_code in (200, 400):
                    applyConfiguration(response.json())
            except (OSError, ValueError) as e:
                led.set("CONNECTED")
            finally:
                if response is not None:
                    response.close()

        time.sleep(sample_intervall)
    except KeyboardInterrupt as e:
        led.stop()
        print("Interrupt via keyboard")
        break


