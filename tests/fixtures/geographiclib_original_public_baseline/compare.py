"""Compare complete caller output; numeric tolerance is not raw equality."""
import math
import sys
from pathlib import Path

reference = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
actual = Path(sys.argv[2]).read_text(encoding="utf-8").splitlines()
assert len(reference) == len(actual), (len(reference), len(actual))
numeric = 0
exact = 0
for expected, observed in zip(reference, actual):
    if expected.startswith("N "):
        left = expected.split()
        right = observed.split()
        assert len(left) == 5 and len(right) == 5, (left, right)
        assert left[:3] == right[:3] and left[4] == right[4], (left, right)
        oracle, value, tolerance = float(left[3]), float(right[3]), float(left[4])
        assert math.isfinite(oracle) and math.isfinite(value), (left, right)
        assert abs(oracle - value) <= tolerance, (left, right)
        numeric += 1
    else:
        assert expected == observed, (expected, observed)
        exact += 1
print("tolerance-match numeric rows", numeric, "exact control rows", exact)
