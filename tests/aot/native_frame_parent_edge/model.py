from dataclasses import dataclass
import sys

@dataclass
class Observed:
    value: int
    def __post_init__(self):
        frame=sys._getframe()
        print("post parent",frame.f_code.co_name,frame.f_back.f_code.co_name,frame.f_back.f_back.f_code.co_name)

@dataclass
class Failed:
    value: int
    def __post_init__(self):
        raise ValueError("actual post-init")
