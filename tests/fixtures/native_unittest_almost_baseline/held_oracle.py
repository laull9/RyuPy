"""CP-only held contracts: custom round, safe repr, longMessage, Decimal/nonfinite complex."""
import math
import unittest
from decimal import Decimal

case = unittest.TestCase()
events = []

class RoundValue:
    def __round__(self, places):
        events.append(("round", places))
        return 0
    def __repr__(self):
        return "round-value"

class Diff:
    def __abs__(self):
        events.append("abs")
        return RoundValue()

class Operand:
    def __eq__(self, other):
        events.append("eq")
        return False
    def __sub__(self, other):
        events.append("sub")
        return Diff()

class BadRepr:
    def __eq__(self, other):
        return False
    def __sub__(self, other):
        return 1
    def __repr__(self):
        raise ValueError("repr error")

class FormatCase(unittest.TestCase):
    def _formatMessage(self, msg, standard):
        return "custom-format: " + str(msg)

def show(label, callback):
    try:
        value = callback()
        print("ok", label, type(value).__name__, repr(value))
    except Exception as exc:
        print("error", label, type(exc).__name__, str(exc))

show("custom-round-almost", lambda: case.assertAlmostEqual(Operand(), 1))
print("events custom-round-almost", repr(events))
events.clear()
show("custom-round-not-almost", lambda: case.assertNotAlmostEqual(Operand(), 1))
print("events custom-round-not-almost", repr(events))
show("custom-round-direct", lambda: round(RoundValue(), 3))
case.longMessage = False
show("long-false", lambda: case.assertAlmostEqual(1, 2, msg="oops"))
show("long-false-empty", lambda: case.assertAlmostEqual(1, 2, msg=""))
show("long-false-not", lambda: case.assertNotAlmostEqual(1, 1, msg="oops"))
case.longMessage = True
show("long-true", lambda: case.assertAlmostEqual(1, 2, msg="oops"))
show("custom-format", lambda: FormatCase().assertAlmostEqual(1, 2, msg="oops"))
# Raw default object address is nondeterministic; preserve it, then observe only fallback shape.
try:
    case.assertAlmostEqual(BadRepr(), 0)
except Exception as exc:
    print("error safe-repr-raw", type(exc).__name__, str(exc))
    print("control safe-repr-fallback", isinstance(exc, AssertionError) and "BadRepr object at" in str(exc))
show("decimal-delta", lambda: case.assertAlmostEqual(Decimal("1.01"), Decimal("1.00"), delta=Decimal("0.02")))
show("decimal-places", lambda: case.assertNotAlmostEqual(Decimal("1.01"), Decimal("1.00"), places=2))
show("decimal-equal-conflict", lambda: case.assertAlmostEqual(Decimal("1"), Decimal("1"), places=2, delta=Decimal("0")))
show("nonfinite-complex", lambda: case.assertAlmostEqual(complex(math.inf, math.nan), 0, delta=math.inf))
print("finished held CP oracle")
