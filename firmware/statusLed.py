from machine import Pin, Timer

'''
    This class is necessary to manage the LED state.

    In such there is no need to interrupt the main.py operations to
    manage the LED. Moreover the LED keeps working also during the request.post (that is a bocking instruction).
'''
class StatusLed:
    def __init__(self):
        self.pin = Pin("LED", mode=Pin.OUT)
        self.timer = Timer(-1) # It creates a virtual Timer
        self.state = None # Current state of the LED

    '''
        The Server's ACK brings a LED configuration.
        If the configuration sent by the server the same of the one currently
        running than the function immediatly returns, it is more efficient.
    '''
    def set(self, state):
        if state == self.state:
            return 

        self.state = state
        # If the state changes the timer is stopped (necessary to set the correct blinking interval)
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

    def stop(self): # Necessary to stop the timer and turn OFF the led when the main.py gets interrupted
        self.timer.deinit()
        self.pin.low()