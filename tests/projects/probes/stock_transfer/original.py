import sys
import meters.serial
from meters.serial import process
assert sys.modules["meters.serial"] is meters.serial
assert process is meters.serial.process
assert meters.serial.__spec__.name == "meters.serial"
assert meters.serial.__dict__ is sys.modules["meters.serial"].__dict__
print(process(48))
