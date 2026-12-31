"""Predeclared scoped scientific scalar acceptance; raw files remain unchanged."""
import math
from pathlib import Path
import sys

root = Path(sys.argv[1])
counts = {"unary": 264, "binary": 79, "protocols": 325, "old": 199}
names = ("asin", "acos", "atan", "sinh", "cosh", "tanh", "asinh", "acosh",
         "atanh", "degrees", "radians", "atan2", "copysign")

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
        category, label, value = line.split(" ", 2)
        key = ("events" if category == "events" else "observation", label)
        check(key not in result and category in ("num", "error", "events"), (group, arm, line))
        result[key] = (category, value)
    check(len(result) == counts[group], (group, arm, len(result), counts[group]))
    return result

# Same frozen 4-ULP relation as compare.py, restricted here to finite nonzero
# outputs; all special values, signs, types, error strings, event rows exact.
def finite_close(label, a, b):
    if a[0] != "num" or b[0] != "num" or label.startswith("copysign-"):
        return False
    kind_a, value_a = a[1].split(" ", 1)
    kind_b, value_b = b[1].split(" ", 1)
    if kind_a != kind_b or kind_a != "float":
        return False
    x, y = float(value_a), float(value_b)
    if not math.isfinite(x) or not math.isfinite(y) or x == 0 or y == 0:
        return False
    return math.copysign(1.0, x) == math.copysign(1.0, y) and abs(x-y) <= 4 * max(math.ulp(x), math.ulp(y))

# Old native constant uses .NET double.NaN sign, not CPython math.nan's sign.
# Only observations explicitly taking that old raw constant as sign operand
# differ. Nested copysign-produced signs and every other sign case remain exact.
held_nan = {
    ("observation", "copysign-p1nan"): ("num", "float -1.0"),
    ("observation", "copysign-pinfnan"): ("num", "float -inf"),
    ("observation", "copysign-p1negnan"): ("num", "float 1.0"),
}

def binding_expected(name, label):
    if name in ("atan2", "copysign"):
        ordered = "'y' and 'x'" if name == "atan2" else "'x' and 'y'"
        if label.endswith("-empty"):
            return ("error", f"TypeError {name}() missing 2 required positional arguments: {ordered}")
        if label.endswith("-extra"):
            return ("error", f"TypeError {name}() takes 2 positional arguments but 3 were given")
        return ("error", f"TypeError {name}() got some positional-only arguments passed as keyword arguments: 'x', 'y'")
    if label.endswith("-empty"):
        return ("error", f"TypeError {name}() missing 1 required positional argument: 'x'")
    if label.endswith("-extra"):
        return ("error", f"TypeError {name}() takes 1 positional argument but 2 were given")
    return ("error", f"TypeError {name}() got some positional-only arguments passed as keyword arguments: 'x'")

for group in ("unary", "binary", "old"):
    check(raw(group, "cp39") == raw(group, "cp312"), (group, "dual CP raw oracle changed"))
cp39 = rows("protocols", "cp39")
cp312 = rows("protocols", "cp312")
check(cp39.keys() == cp312.keys(), "oracle protocol keys")
split = {key for key in cp39 if cp39[key] != cp312[key]}
expected_split = {("observation", name + ("-complexsecond" if name in ("atan2", "copysign") else "-complex")) for name in names}
check(split == expected_split, ("CP version differences", split))
for key in split:
    check(cp39[key] == ("error", "TypeError can't convert complex to float"), (key, cp39[key]))
    check(cp312[key] == ("error", "TypeError must be real number, not complex"), (key, cp312[key]))

# Exact 199 old native observations frozen from formal 8c3 official baseline.
old = ["num sin-zero float 0.0","events sin-zero []","num sin-negzero float -0.0","events sin-negzero []","num sin-sub float 5e-324","events sin-sub []","num sin-quarter float 0.24740395925452294","events sin-quarter []","num sin-negone float -0.8414709848078965","events sin-negone []","num sin-huge float 0.8268795405320025","events sin-huge []","error sin-inf ValueError math domain error","events sin-inf []","error sin-neginf ValueError math domain error","events sin-neginf []","num sin-nan float nan","events sin-nan []","num sin-int float 0.8414709848078965","events sin-int []","error sin-text TypeError must be real number, not str","events sin-text []","error sin-hugeint OverflowError int too large to convert to float","events sin-hugeint []","num sin-callback float 0.8414709848078965","events sin-callback ['float-old']","error sin-raise ValueError callback sentinel","events sin-raise ['raised']","error sin-bind-empty TypeError sin() missing 1 required positional argument: 'x'","error sin-bind-extra TypeError sin() takes 1 positional argument but 2 were given","error sin-bind-keyword TypeError sin() got some positional-only arguments passed as keyword arguments: 'x'","num cos-zero float 1.0","events cos-zero []","num cos-negzero float 1.0","events cos-negzero []","num cos-sub float 1.0","events cos-sub []","num cos-quarter float 0.9689124217106447","events cos-quarter []","num cos-negone float 0.5403023058681398","events cos-negone []","num cos-huge float 0.5623790762907029","events cos-huge []","error cos-inf ValueError math domain error","events cos-inf []","error cos-neginf ValueError math domain error","events cos-neginf []","num cos-nan float nan","events cos-nan []","num cos-int float 0.5403023058681398","events cos-int []","error cos-text TypeError must be real number, not str","events cos-text []","error cos-hugeint OverflowError int too large to convert to float","events cos-hugeint []","num cos-callback float 0.5403023058681398","events cos-callback ['float-old']","error cos-raise ValueError callback sentinel","events cos-raise ['raised']","error cos-bind-empty TypeError cos() missing 1 required positional argument: 'x'","error cos-bind-extra TypeError cos() takes 1 positional argument but 2 were given","error cos-bind-keyword TypeError cos() got some positional-only arguments passed as keyword arguments: 'x'","num tan-zero float 0.0","events tan-zero []","num tan-negzero float -0.0","events tan-negzero []","num tan-sub float 5e-324","events tan-sub []","num tan-quarter float 0.25534192122103627","events tan-quarter []","num tan-negone float -1.5574077246549023","events tan-negone []","num tan-huge float 1.4703241557027185","events tan-huge []","error tan-inf ValueError math domain error","events tan-inf []","error tan-neginf ValueError math domain error","events tan-neginf []","num tan-nan float nan","events tan-nan []","num tan-int float 1.5574077246549023","events tan-int []","error tan-text TypeError must be real number, not str","events tan-text []","error tan-hugeint OverflowError int too large to convert to float","events tan-hugeint []","num tan-callback float 1.5574077246549023","events tan-callback ['float-old']","error tan-raise ValueError callback sentinel","events tan-raise ['raised']","error tan-bind-empty TypeError tan() missing 1 required positional argument: 'x'","error tan-bind-extra TypeError tan() takes 1 positional argument but 2 were given","error tan-bind-keyword TypeError tan() got some positional-only arguments passed as keyword arguments: 'x'","num sqrt-zero float 0.0","events sqrt-zero []","num sqrt-negzero float -0.0","events sqrt-negzero []","num sqrt-sub float 2.2227587494850775e-162","events sqrt-sub []","num sqrt-quarter float 0.5","events sqrt-quarter []","error sqrt-negone ValueError math domain error","events sqrt-negone []","num sqrt-huge float 31.622776601683793","events sqrt-huge []","num sqrt-inf float inf","events sqrt-inf []","error sqrt-neginf ValueError math domain error","events sqrt-neginf []","num sqrt-nan float nan","events sqrt-nan []","num sqrt-int float 1.0","events sqrt-int []","error sqrt-text TypeError must be real number, not str","events sqrt-text []","error sqrt-hugeint OverflowError int too large to convert to float","events sqrt-hugeint []","num sqrt-callback float 1.0","events sqrt-callback ['float-old']","error sqrt-raise ValueError callback sentinel","events sqrt-raise ['raised']","error sqrt-bind-empty TypeError sqrt() missing 1 required positional argument: 'x'","error sqrt-bind-extra TypeError sqrt() takes 1 positional argument but 2 were given","error sqrt-bind-keyword TypeError sqrt() got some positional-only arguments passed as keyword arguments: 'x'","num fabs-zero float 0.0","events fabs-zero []","num fabs-negzero float 0.0","events fabs-negzero []","num fabs-sub float 5e-324","events fabs-sub []","num fabs-quarter float 0.25","events fabs-quarter []","num fabs-negone float 1.0","events fabs-negone []","num fabs-huge float 1000.0","events fabs-huge []","num fabs-inf float inf","events fabs-inf []","num fabs-neginf float inf","events fabs-neginf []","num fabs-nan float nan","events fabs-nan []","num fabs-int float 1.0","events fabs-int []","error fabs-text TypeError must be real number, not str","events fabs-text []","error fabs-hugeint OverflowError int too large to convert to float","events fabs-hugeint []","num fabs-callback float 1.0","events fabs-callback ['float-old']","error fabs-raise ValueError callback sentinel","events fabs-raise ['raised']","error fabs-bind-empty TypeError fabs() missing 1 required positional argument: 'x'","error fabs-bind-extra TypeError fabs() takes 1 positional argument but 2 were given","error fabs-bind-keyword TypeError fabs() got some positional-only arguments passed as keyword arguments: 'x'","num exp-zero float 1.0","events exp-zero []","num exp-negzero float 1.0","events exp-negzero []","num exp-sub float 1.0","events exp-sub []","num exp-quarter float 1.2840254166877414","events exp-quarter []","num exp-negone float 0.36787944117144233","events exp-negone []","error exp-huge OverflowError math range error","events exp-huge []","num exp-inf float inf","events exp-inf []","num exp-neginf float 0.0","events exp-neginf []","num exp-nan float nan","events exp-nan []","num exp-int float 2.718281828459045","events exp-int []","error exp-text TypeError must be real number, not str","events exp-text []","error exp-hugeint OverflowError int too large to convert to float","events exp-hugeint []","num exp-callback float 2.718281828459045","events exp-callback ['float-old']","error exp-raise ValueError callback sentinel","events exp-raise ['raised']","error exp-bind-empty TypeError exp() missing 1 required positional argument: 'x'","error exp-bind-extra TypeError exp() takes 1 positional argument but 2 were given","error exp-bind-keyword TypeError exp() got some positional-only arguments passed as keyword arguments: 'x'","num pow-normal float 8.0","events pow-normal []","error pow-domain ValueError math domain error","events pow-domain []","num pow-nan float 1.0","events pow-nan []","error pow-overflow OverflowError math range error","events pow-overflow []","num pow-callback float 8.0","events pow-callback ['float-left', 'index-right']","error pow-bind-empty TypeError pow() missing 2 required positional arguments: 'x' and 'y'","error pow-bind-extra TypeError pow() takes 2 positional arguments but 3 were given","error pow-bind-keyword TypeError pow() got some positional-only arguments passed as keyword arguments: 'x', 'y'","finished old"]
for arm in ("jit0", "jit1", "onefile"):
    check(raw("old", arm) == old, (arm, "old native controls changed"))
    for group in ("unary", "binary", "protocols"):
        cp = rows(group, "cp312")
        actual = rows(group, arm)
        check(cp.keys() == actual.keys(), (group, arm, "keys"))
        exact = close = held = 0
        for key, expected in cp.items():
            got = actual[key]
            label = key[1]
            if group == "binary" and key in held_nan:
                check(got == held_nan[key], (group, arm, key, held_nan[key], got))
                print("predeclared old nan sign difference", arm, key, expected, got)
                held += 1
            elif group == "protocols" and "-bind-" in label:
                correct = binding_expected(label.split("-", 1)[0], label)
                check(got == correct, (group, arm, key, correct, got))
                held += 1
            elif got == expected:
                exact += 1
            elif finite_close(label, expected, got):
                print("finite within 4 ULPs, not raw-exact", group, arm, key, expected, got)
                close += 1
            else:
                raise AssertionError((group, arm, key, expected, got))
        check(held == {"unary": 0, "binary": 3, "protocols": 39}[group], (group, arm, held))
        print("SCOPE", group, arm, "exact", exact, "finite-close", close, "held", held)
print("SCOPED PASS: old 199 rows unchanged; native scalar family with frozen held boundaries.")
