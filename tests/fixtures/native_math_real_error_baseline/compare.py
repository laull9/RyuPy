"""Read-only raw differential classification for existing math APIs."""
from pathlib import Path
import math
import sys

root = Path(sys.argv[1])
counts = {"core": 584, "methods": 15}

def raw(group, arm):
    stem = root / (group + "-" + arm)
    status = int(stem.with_suffix(".rc").read_text())
    data = stem.with_suffix(".out").read_bytes()
    err = stem.with_suffix(".err").read_bytes()
    return status, data, err

def rows(group, arm):
    status, data, err = raw(group, arm)
    if status or err:
        return None
    lines = data.decode("utf-8").splitlines()
    assert lines[-1] == "finished " + group, (group, arm)
    result = {}
    for line in lines[:-1]:
        status, label, payload = line.split(" ", 2)
        key = ("events" if status == "events" else "observation", label)
        assert key not in result and status in ("ok", "error", "events"), line
        result[key] = (status, payload)
    assert len(result) == counts[group], (group, arm, len(result))
    return result

def close(a, b):
    if a[0] != "ok" or b[0] != "ok":
        return False
    kind_a, x = a[1].split(" ", 1)
    kind_b, y = b[1].split(" ", 1)
    if kind_a != kind_b or kind_a != "float":
        return False
    x, y = float(x), float(y)
    if not math.isfinite(x) or not math.isfinite(y) or x == 0 or y == 0:
        return False
    return math.copysign(1.0, x) == math.copysign(1.0, y) and abs(x-y) <= 4*max(math.ulp(x), math.ulp(y))

def compare(group, left, right):
    a, b = rows(group, left), rows(group, right)
    if a is None or b is None:
        print("comparison unavailable", group, left, right, "actual exit/stderr above")
        return
    assert a.keys() == b.keys()
    exact = toleranced = different = 0
    for key, x in a.items():
        y = b[key]
        if x == y:
            exact += 1
        elif close(x, y):
            toleranced += 1
            print("finite 4-ULP tolerance not raw-exact", group, right, key, x, y)
        else:
            different += 1
            print("actual difference", group, right, key, x, y)
    print("comparison", group, left, right, "raw byte exact", raw(group, left) == raw(group, right),
          "exact", exact, "tolerance", toleranced, "different", different)

for group in counts:
    assert rows(group, "cp39") is not None and rows(group, "cp312") is not None
    compare(group, "cp39", "cp312")
    for arm in ("jit0", "jit1", "onefile"):
        compare(group, "cp312", arm)
nested39 = raw("nested", "cp39")
nested312 = raw("nested", "cp312")
assert nested39[0] == nested312[0] == 0 and nested39[2] == nested312[2] == b""
assert nested39[1].decode("utf-8").splitlines()[-1] == nested312[1].decode("utf-8").splitlines()[-1] == "finished nested oracle"
print("CP-only nested/renamed/Unicode oracle raw byte exact", nested39 == nested312,
      "; native held; no source rewrite")
print("Baseline diagnostic only; no product, no prior math gate changes, no standard/physical claims.")
