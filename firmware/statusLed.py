from machine import Pin, Timer


class StatusLed:
    def __init__(self):
        self.pin = Pin("LED", mode=Pin.OUT)
        self.timer = Timer(-1)
        self.state = None

    def set(self, state):
        if state == self.state:
            return

        self.state = state
        # Stops previous blinking
        self.timer.deinit()

        if state == "OFF": # LED OFF
            self.pin.low()
        elif state == "CONNECTED": # Connected to the network, server is not alive
            self.pin.high()
        elif state == "WIFI": # Searching for Wi-Fi
            # Blinks every 150 ms
            self.timer.init(period=150, mode=Timer.PERIODIC, callback=self._toggle)
        elif state == "WORKING": # The Server is alive
            # Blink every 1000 ms
            self.timer.init(period=1000, mode=Timer.PERIODIC, callback=self._toggle)

    def _toggle(self, _t):
        self.pin.toggle()

    def stop(self):
        self.timer.deinit()
        self.pin.low()