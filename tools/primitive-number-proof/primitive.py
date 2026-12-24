from decimal import Decimal
from collections import deque
from datetime import date
def report(x):
    print(type(x).__name__, isinstance(x, bool), isinstance(x, int), isinstance(x, float), isinstance(x, complex), issubclass(type(x), int), issubclass(type(x), float), issubclass(type(x), complex))
report(True)
report(9)
report(int("1000000000000000000000000000000000000000000000000000000"))
report(1.25)
report(complex(2, -3))
report(Decimal("0.25"))
report(deque([1]))
report(date(2025, 1, 2))
print("same", type(True) is bool, type(3) is int, type(int("10000000000000000000000000000000000000000000000000")) is int, type(1.25) is float, type(complex(1)) is complex)
