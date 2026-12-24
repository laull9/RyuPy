from enum import Flag
class Choice(Flag):
    RED=1
    def __lt__(self, other):
        return True
