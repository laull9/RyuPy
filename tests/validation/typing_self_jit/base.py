from typing import Self
try:
    class Bad(Self):
        pass
except TypeError as e:
    print(type(e).__name__,str(e))
