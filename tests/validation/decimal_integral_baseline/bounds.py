# Native-only compact exponents: no positive expansion beyond the result bound is allowed.
from decimal import Decimal
import math

operations = ("int", "math.trunc", "math.floor", "math.ceil",
              "__int__", "__trunc__", "__floor__", "__ceil__")

def probe(text, op, value):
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
        else:
            result = value.__ceil__()
        print("B", text, op, "OK", type(result).__name__, repr(result), sep="|")
    except Exception as exc:
        print("B", text, op, "ERR", type(exc).__name__, str(exc), sep="|")

for text in ("1E+1000000", "-11E+999999", "0E+1000000000", "-0E+1000000000"):
    value = Decimal(text)
    for op in operations:
        probe(text, op, value)
