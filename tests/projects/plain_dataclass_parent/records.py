from dataclasses import dataclass

@dataclass
class Measurement:
    sensor: str
    ticks: int = 1

from dataclasses import field

events = []
should_fail = False


def first():
    events.append("first")
    if should_fail:
        raise ValueError("factory")
    return {}


def last():
    events.append("last")
    return []


@dataclass
class Settings:
    tags: dict = field(default_factory=first)
    samples: list = field(default_factory=last)
