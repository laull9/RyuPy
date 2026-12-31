"""Raw observations; residuals exact, norm finite nonzero <=2 ULP only."""
import math
from pathlib import Path
import sys

root = Path(sys.argv[1])
counts = {"residuals": 130, "norms": 43, "protocols": 122, "controls": 74}

def raw(group, arm):
    stem = root / (group + "-" + arm)
    return int(stem.with_suffix(".rc").read_text()), stem.with_suffix(".out").read_bytes(), stem.with_suffix(".err").read_bytes()

def rows(group, arm):
    status, data, err = raw(group, arm)
    if status or err:
        return None
    lines = data.decode("utf-8").splitlines()
    assert lines[-1] == "finished " + group, (group, arm)
    result = {}
    for line in lines[:-1]:
        category, label, payload = line.split(" ", 2)
        key = ("events" if category == "events" else "observation", label)
        assert key not in result and category in ("num", "error", "events"), (group, arm, line)
        result[key] = category, payload
    assert len(result) == counts[group], (group, arm, len(result), counts[group])
    return result

def norm_close(key, a, b):
    if not key[1].startswith("hypot-") or a[0] != "num" or b[0] != "num":
        return False
    kind_a, value_a = a[1].split(" ", 1)
    kind_b, value_b = b[1].split(" ", 1)
    if kind_a != "float" or kind_b != "float":
        return False
    x, y = float(value_a), float(value_b)
    if not math.isfinite(x) or not math.isfinite(y) or x == 0 or y == 0:
        return False
    return math.copysign(1.0, x) == math.copysign(1.0, y) and abs(x-y) <= 2 * max(math.ulp(x), math.ulp(y))

def compare(group, a_arm, b_arm):
    a, b = rows(group, a_arm), rows(group, b_arm)
    if a is None or b is None:
        print("comparison unavailable", group, a_arm, b_arm, "actual process exit/stderr above")
        return
    assert a.keys() == b.keys()
    exact = close = different = 0
    for key, x in a.items():
        y = b[key]
        if x == y:
            exact += 1
        elif norm_close(key, x, y):
            close += 1
            print("norm <=2 ULP not raw-exact", group, b_arm, key, x, y)
        else:
            different += 1
            print("actual difference", group, b_arm, key, x, y)
    print("comparison", group, a_arm, b_arm, "raw byte exact", raw(group, a_arm) == raw(group, b_arm),
          "exact", exact, "norm tolerance", close, "different", different)

for group in counts:
    assert rows(group, "cp39") is not None and rows(group, "cp312") is not None
    compare(group, "cp39", "cp312")
    for arm in ("jit0", "jit1", "onefile"):
        data = rows(group, arm)
        if data is None:
            print("native group unavailable", group, arm, "actual exit/stderr above")
            continue
        if group == "controls":
            compare(group, "cp312", arm)
        else:
            absent = {}
            for (_, label), (category, payload) in data.items():
                name = label.split("-", 1)[0]
                if category == "error" and payload == "AttributeError module 'math' has no attribute '" + name + "' same False":
                    absent[name] = absent.get(name, 0) + 1
            print("actual missing APIs", group, arm, absent)
print("Test-only baseline; no package, product, fsum, generic binder, standard or physical claim.")
