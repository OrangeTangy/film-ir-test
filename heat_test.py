from machine import I2C, Pin
import time, struct

i2c = I2C(0, scl=Pin(32), sda=Pin(33), freq=100000)
found = [a for a in i2c.scan() if a in (0x76, 0x77)]
if not found:
    print("Sensor not found - check SDA=33, SCL=32, VCC=3.3V, GND")
    raise SystemExit
addr = found[0]

T1, T2, T3 = struct.unpack('<Hhh', i2c.readfrom_mem(addr, 0x88, 6))
i2c.writeto_mem(addr, 0xF5, b'\x08')
i2c.writeto_mem(addr, 0xF4, b'\xA7')
time.sleep(0.5)

def read_temp():
    d = i2c.readfrom_mem(addr, 0xFA, 3)
    adc = (d[0] << 12) | (d[1] << 4) | (d[2] >> 4)
    var1 = (adc / 16384.0 - T1 / 1024.0) * T2
    var2 = ((adc / 131072.0 - T1 / 8192.0) ** 2) * T3
    return (var1 + var2) / 5120.0

start = read_temp()
print("Start temp:", round(start, 2))

while True:
    t = read_temp()
    print("Temp_C:", round(t, 2), "Rise_C:", round(t - start, 2))
    time.sleep(1)
