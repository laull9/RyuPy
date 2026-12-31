"""Review actual CP and native raw observations; no rewriting output."""
import math
from pathlib import Path
import sys

root = Path(sys.argv[1])
counts = {"unary": 264, "binary": 79, "protocols": 325, "old": 199}
new = ("asin", "acos", "atan", "atan2", "sinh", "cosh", "tanh",
       "asinh", "acosh", "atanh", "degrees", "radians", "copysign")

def raw(group, arm):
    stem = root / (group + "-" + arm)
    return int(stem.with_suffix(".rc").read_text()), stem.with_suffix(".out").read_bytes(), stem.with_suffix(".err").read_bytes()

def rows(group, arm):
    status, data, err = raw(group, arm)
    if status != 0 or err:
        return None
    lines = data.decode("utf-8").splitlines()
    assert lines[-1] == "finished " + group, (group, arm, lines[-1])
    output = {}
    for line in lines[:-1]:
        category, label, value = line.split(" ", 2)
        key = ("events" if category == "events" else "observation", label)
        assert key not in output and category in ("num", "error", "events"), (group, arm, line)
        output[key] = (category, value)
    assert len(output) == counts[group], (group, arm, len(output), counts[group])
    return output

def numeric(label, a, b):
    kind_a, value_a = a.split(" ", 1)
    kind_b, value_b = b.split(" ", 1)
    if kind_a != kind_b or kind_a != "float":
        return a == b
    x, y = float(value_a), float(value_b)
    if math.isnan(x) or math.isnan(y):
        return math.isnan(x) and math.isnan(y)
    if math.isinf(x) or math.isinf(y):
        return x == y
    if x == 0 or y == 0:
        return x == y and math.copysign(1.0, x) == math.copysign(1.0, y)
    if label.startswith("copysign-"):
        return x == y
    # Only finite nonzero same-sign values: <=4 binary64 ULPs, including subnormal.
    return math.copysign(1.0, x) == math.copysign(1.0, y) and abs(x-y) <= 4 * max(math.ulp(x), math.ulp(y))

def compare(group, left, right):
    a, b = rows(group, left), rows(group, right)
    if a is None or b is None:
        print("comparison unavailable", group, left, right, "actual exit/stderr above")
        return
    assert a.keys() == b.keys()
    exact = numeric_close = different = 0
    for key, row_a in a.items():
        row_b = b[key]
        if row_a == row_b:
            exact += 1
        elif row_a[0] == row_b[0] == "num" and numeric(key[1], row_a[1], row_b[1]):
            numeric_close += 1
            print("finite/nonfinite tolerance not raw-exact", group, right, key, row_a, row_b)
        else:
            different += 1
            print("actual difference", group, right, key, row_a, row_b)
    print("comparison counts", group, left, right, "raw-byte-exact", raw(group, left) == raw(group, right),
          "exact rows", exact, "tolerance rows", numeric_close, "different rows", different)

for group in counts:
    assert rows(group, "cp39") is not None and rows(group, "cp312") is not None, ("CP oracle unavailable", group)
    compare(group, "cp39", "cp312")
    for arm in ("jit0", "jit1", "onefile"):
        result = rows(group, arm)
        if result is None:
            print("native group unavailable", group, arm, "actual error above")
            continue
        if group != "old":
            absent = {}
            for (_, label), (category, payload) in result.items():
                name = label.split("-", 1)[0]
                if category == "error" and payload == "AttributeError module 'math' has no attribute '" + name + "'":
                    absent[name] = absent.get(name, 0) + 1
            print("actual absent rows", group, arm, absent)
        else:
            compare(group, "cp312", arm)
print("Test-only baseline. No implementation, whole-project, physical, standard or fixed20 claim.")
