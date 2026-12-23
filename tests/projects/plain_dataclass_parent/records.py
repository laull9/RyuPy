from dataclasses import dataclass

@dataclass
class Measurement:
    sensor: str
    ticks: int = 1
