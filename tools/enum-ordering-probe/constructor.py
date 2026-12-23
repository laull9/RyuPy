from enum import Enum
class Choice(Enum):
    RED=1
    def __new__(cls, value):
        return cls
