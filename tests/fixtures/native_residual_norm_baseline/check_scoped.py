"""Frozen scoped residual/norm acceptance. Raw outputs are never rewritten."""
import math
from pathlib import Path
import sys

root = Path(sys.argv[1])
counts = {"residuals": 130, "norms": 43, "protocols": 122, "controls": 74}

def check(condition, detail):
    if not condition:
        raise AssertionError(detail)

def raw(group, arm):
    stem = root / (group + "-" + arm)
    check(stem.with_suffix(".rc").read_text() == "0\n", (group, arm, "exit"))
    check(stem.with_suffix(".err").read_bytes() == b"", (group, arm, "stderr"))
    return stem.with_suffix(".out").read_text().splitlines()

def rows(group, arm):
    data = raw(group, arm)
    check(data[-1] == "finished " + group, (group, arm, "finish"))
    result = {}
    for line in data[:-1]:
        category, label, payload = line.split(" ", 2)
        key = ("events" if category == "events" else "observation", label)
        check(key not in result and category in ("num", "error", "events"), line)
        result[key] = category, payload
    check(len(result) == counts[group], (group, arm, len(result)))
    return result

# Exact same finite nonzero relation as frozen compare.py, only for hypot.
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

for group in ("residuals", "controls"):
    check(raw(group, "cp39") == raw(group, "cp312"), (group, "CP exact oracle"))
norm39, norm312 = rows("norms", "cp39"), rows("norms", "cp312")
check(norm39.keys() == norm312.keys(), "CP norm keys")
split_norm = {key for key in norm39 if norm39[key] != norm312[key]}
check(split_norm == {("observation", "hypot-nontrivial3"), ("observation", "hypot-seventeen")}, ("CP norm split", split_norm))
for key in split_norm:
    check(norm_close(key, norm39[key], norm312[key]), ("CP norm tolerance", key))
cp39, cp312 = rows("protocols", "cp39"), rows("protocols", "cp312")
check(cp39.keys() == cp312.keys(), "CP protocol keys")
split = {key for key in cp39 if cp39[key] != cp312[key]}
check(split == {("observation", name + "-complex") for name in ("remainder", "fmod", "hypot")}, ("CP complex split", split))
for key in split:
    check(cp39[key] == ("error", "TypeError can't convert complex to float same False"), (key, cp39[key]))
    check(cp312[key] == ("error", "TypeError must be real number, not complex same False"), (key, cp312[key]))

# Existing Binary positional-only binder follows existing native error wording.
# All callback event rows and hypot's own established raw-varpos keyword rejection stay exact.
held = {}
for name in ("remainder", "fmod"):
    messages = {
        "empty": f"{name}() missing 2 required positional arguments: 'x' and 'y'",
        "one": f"{name}() missing 1 required positional argument: 'y'",
        "extra": f"{name}() takes 2 positional arguments but 3 were given",
        "keyword": f"{name}() got some positional-only arguments passed as keyword arguments: 'x', 'y'",
        "keyword-before-callback": f"{name}() got some positional-only arguments passed as keyword arguments: 'y'",
        "tuple": f"{name}() missing 1 required positional argument: 'y'",
    }
    for suffix, message in messages.items():
        held[("observation", name + "-bind-" + suffix)] = ("error", "TypeError " + message + " same False")
assert len(held) == 12
controls = raw("controls", "cp312")
check("error sqrt-badfloat TypeError FloatValue.__float__ returned non-float (type int) same False" in controls, "independent corrected Real oracle")

for arm in ("jit0", "jit1", "onefile"):
    check(raw("residuals", arm) == raw("residuals", "cp312"), (arm, "all 130 exact residuals"))
    actual_norms = rows("norms", arm)
    check(actual_norms.keys() == norm312.keys(), (arm, "norm keys"))
    exact = tolerance = 0
    for key, expected in norm312.items():
        got = actual_norms[key]
        check(got == norm39[key] or norm_close(key, got, norm39[key]), (arm, key, norm39[key], got))
        if got == expected:
            exact += 1
        elif norm_close(key, got, expected):
            tolerance += 1
            print("norm within 2 ULP, not raw-exact", arm, key, expected, got)
        else:
            raise AssertionError((arm, "norm", key, expected, got))
    check(exact + tolerance == 43, (arm, "norm count"))
    actual = rows("protocols", arm)
    check(actual.keys() == cp312.keys(), (arm, "protocol keys"))
    matched = wording = 0
    for key, expected in cp312.items():
        if key in held:
            check(actual[key] == held[key], (arm, "old binder wording", key, held[key], actual[key]))
            wording += 1
        else:
            check(actual[key] == expected, (arm, "protocol", key, expected, actual[key]))
            matched += 1
    check((matched, wording) == (110, 12), (arm, matched, wording))
    check(raw("controls", arm) == controls, (arm, "74 old controls exact after independent Real correction"))
    print("SCOPE", arm, "residual130 exact; norm", exact, "exact", tolerance, "within 2ULP; protocols110 exact/12 held binder; controls74 exact")
print("SCOPED PASS: residual/norm APIs only; no package, formal, physical or standard claim.")
