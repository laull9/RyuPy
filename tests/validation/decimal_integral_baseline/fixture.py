# Ordinary finite Decimal integral projection observation; no context arithmetic.
from decimal import Decimal
import math

vectors = [
    "0", "-0.00", "0E+50", "-0E-1000000000",
    "0.0001", "-0.0001", "0.5", "-0.5", "0.999", "-0.999",
    "1.000", "-1.000", "1.001", "-1.001", "1.9", "-1.9",
    "9007199254740993.999", "-9007199254740993.0001",
    "123456789012345678901234567890.123456789",
    "-123456789012345678901234567890.123456789",
    "123456789012345678901234567890.00000",
    "-123456789012345678901234567890.00000",
    "1234E+128", "-1234E+128", "1E-1000000000", "-1E-1000000000",
]
ops = ("int", "math.trunc", "math.floor", "math.ceil",
       "__int__", "__trunc__", "__floor__", "__ceil__")
bad_ops = ("__int__.extra", "__int__.kw", "__trunc__.extra", "__trunc__.kw",
           "__floor__.extra", "__floor__.kw", "__ceil__.extra", "__ceil__.kw")

def observe(label, op, value):
    try:
        if op == "int":
            result = int(value)
        elif op == "math.trunc":
            result = math.trunc(value)
        elif op == "math.floor":
            result = math.floor(value)
        elif op == "math.ceil":
            result = math.ceil(value)
        elif op == "__int__":
            result = value.__int__()
        elif op == "__trunc__":
            result = value.__trunc__()
        elif op == "__floor__":
            result = value.__floor__()
        elif op == "__ceil__":
            result = value.__ceil__()
        elif op == "__int__.extra":
            result = value.__int__(1)
        elif op == "__int__.kw":
            result = value.__int__(other=1)
        elif op == "__trunc__.extra":
            result = value.__trunc__(1)
        elif op == "__trunc__.kw":
            result = value.__trunc__(other=1)
        elif op == "__floor__.extra":
            result = value.__floor__(1)
        elif op == "__floor__.kw":
            result = value.__floor__(other=1)
        elif op == "__ceil__.extra":
            result = value.__ceil__(1)
        elif op == "__ceil__.kw":
            result = value.__ceil__(other=1)
        elif op == "held.format":
            result = format(value, ".1f")
        else:
            result = value.__add__(1)
        print("R", label, op, "OK", type(result).__name__, repr(result), sep="|")
    except Exception as exc:
        print("R", label, op, "ERR", type(exc).__name__, str(exc), sep="|")

for text in vectors:
    value = Decimal(text)
    for op in ops:
        observe(text, op, value)
value = Decimal("-1.25")
for op in bad_ops:
    observe("arity", op, value)
# Existing held controls are recorded separately, not part of integral projection.
observe("hold", "held.format", value)
observe("hold", "held.add", value)
for text in ("-0.00", "1.00", "123456789012345678901234567890.123456789", "-1E-1000000000"):
    value = Decimal(text)
    print("C", text, str(value), repr(value), type(value) is Decimal,
          Decimal(value) is value, bool(value), hash(value), sep="|")
left = Decimal("1.00")
right = Decimal("1")
print("C", "eqhash", left == right, left == 1, 1 == left, hash(left) == hash(1),
      left <= 1, 1 >= left, len({left, 1, True}), sep="|")
print("C", "integer", str(Decimal(123456789012345678901234567890)), str(Decimal(True)), sep="|")
