from machine import ADC, Pin
import time

# QSD123 IR phototransistor:
#   long leg (collector) -> 3V3
#   short leg (emitter)  -> GPIO 27, plus a resistor from GPIO 27 to GND (1k here)
# More IR -> more current -> HIGHER reading.
# GPIO 27 is on ADC2, which works as long as Wi-Fi is off (it is here).
adc = ADC(Pin(27))
adc.atten(ADC.ATTN_11DB)  # full 0-3.3 V range
# The ESP32's own ~45k pull-down keeps the pin from floating if the sensor is
# unplugged. Set after ADC() so it sticks.
Pin(27, Pin.IN, Pin.PULL_DOWN)

# Mains-powered lamps flicker at 100 Hz (50 Hz mains) or 120 Hz (60 Hz mains).
# A quick burst of samples catches that flicker at a random point, which made the
# reading jump about +/-25 mV every second. Spreading the samples evenly over
# 200 ms covers a whole number of flicker cycles for both, so the flicker averages
# out exactly. Dropping the top and bottom 10% also removes ADC spikes.
WINDOW_MS = 200
SAMPLES = 200
PERIOD_MS = 1000  # one reading per second


def read_mv():
    step = WINDOW_MS * 1000 // SAMPLES
    vals = []
    t0 = time.ticks_us()
    for i in range(SAMPLES):
        while time.ticks_diff(time.ticks_us(), t0) < i * step:
            pass
        vals.append(adc.read_uv())
    vals.sort()
    k = SAMPLES // 10
    core = vals[k:SAMPLES - k]
    return sum(core) / len(core) / 1000


time.sleep(0.5)
start = read_mv()
print("Start IR_mV:", round(start))

next_t = time.ticks_add(time.ticks_ms(), PERIOD_MS)
while True:
    v = read_mv()
    print("IR_mV:", round(v), "Change_mV:", round(v - start))
    wait = time.ticks_diff(next_t, time.ticks_ms())
    if wait > 0:
        time.sleep_ms(wait)
    next_t = time.ticks_add(next_t, PERIOD_MS)
