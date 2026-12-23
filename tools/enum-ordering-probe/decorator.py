from enum import Enum
class Choice(Enum):
    RED=1
    @staticmethod
    def __lt__(other):
        return True
