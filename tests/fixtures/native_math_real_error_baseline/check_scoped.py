"""Predeclared independent Real diagnostic acceptance; no prior scalar work."""
from pathlib import Path
import sys
import math

root = Path(sys.argv[1])
counts = {"core": 584, "methods": 15}
unary = ("sqrt", "sin", "log", "floor", "ceil", "fabs")
tags = ("badint", "badbool", "badnone", "badstr", "baduserresult", "derived",
        "alias", "longreceiver", "longresult")
target = {("observation", name + "-" + tag + "-" + route)
          for name in unary for tag in tags for route in ("direct", "saved")}
target.update({("observation", name + "-" + tag + "-" + route)
               for name in ("pow", "log") for tag in ("badleft", "badright")
               for route in ("direct", "saved")})
assert len(target) == 116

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
        check(key not in result and category in ("ok", "error", "events"), line)
        result[key] = (category, payload)
    check(len(result) == counts[group], (group, arm, len(result)))
    return result

cp39 = rows("core", "cp39")
cp312 = rows("core", "cp312")
check(cp39.keys() == cp312.keys(), "dual CP keys")
split = {key for key in cp39 if cp39[key] != cp312[key]}
expected = {("observation", name + "-complex-" + route)
            for name in unary for route in ("direct", "saved")}
check(split == expected, ("CP version differences", split))
for key in split:
    check(cp39[key] == ("error", "TypeError can't convert complex to float same False"), (key, cp39[key]))
    check(cp312[key] == ("error", "TypeError must be real number, not complex same False"), (key, cp312[key]))

for key in target:
    row = cp312[key]
    check(row[0] == "error" and row[1].startswith("TypeError ")
          and ".__float__ returned non-float (type " in row[1] and row[1].endswith(" same False"), (key, row))
check(cp312[("observation", "sqrt-longreceiver-direct")] ==
      ("error", "TypeError VeryLongReceiverTypeNameThatExceedsFiftyAsciiChara.__float__ returned non-float (type int) same False"), "long receiver oracle")
check(cp312[("observation", "sqrt-longresult-direct")] ==
      ("error", "TypeError BaseFloat.__float__ returned non-float (type VeryLongReturnedTypeNameThatExceedsFiftyAsciiChara) same False"), "long result oracle")

methods = raw("methods", "cp312")
check(len(methods) == 16 and methods == raw("methods", "cp39"), "CP methods oracle")
nested = raw("nested", "cp312")
check(len(nested) == 5 and nested == raw("nested", "cp39"), "CP-only held nested/renamed/Unicode oracle")
check(nested[0] == "nested Inner TypeError Inner.__float__ returned non-float (type int)", "nested oracle")
check(nested[1] == "local Local TypeError Local.__float__ returned non-float (type int)", "local oracle")
check(nested[2] == "renamed AfterRename TypeError AfterRename.__float__ returned non-float (type int)", "rename oracle")
check(nested[3] == "unicode-long 非常长的类名字非常长的类名字非常长的类名字非常长的类名字 TypeError 非常长的类名字非常长的类名字非常�.__float__ returned non-float (type int)", "Unicode oracle")

# Preserve the actual old, one-ULP big-int log result, not merely a tolerance.
held = {("observation", "log-hugeint-" + route): ("ok", "float 921.0340371976183")
        for route in ("direct", "saved")}
for key in held:
    check(cp312[key] == ("ok", "float 921.0340371976182"), ("CP bigint log oracle", key))
    check(abs(float(held[key][1].split()[1]) - float(cp312[key][1].split()[1])) ==
          math.ulp(float(cp312[key][1].split()[1])), "prior native bigint result differs by 1 ULP")

for arm in ("jit0", "jit1", "onefile"):
    got = rows("core", arm)
    check(got.keys() == cp312.keys(), (arm, "core keys"))
    fixed = old_exact = old_ulp = 0
    for key, cp in cp312.items():
        value = got[key]
        if key in target:
            check(value == cp, (arm, "target", key, cp, value))
            fixed += 1
        elif key in held:
            check(value == held[key], (arm, "unchanged old 1 ULP", key, held[key], value))
            old_ulp += 1
        else:
            check(value == cp, (arm, "unchanged core", key, cp, value))
            old_exact += 1
    check((fixed, old_exact, old_ulp) == (116, 466, 2), (arm, fixed, old_exact, old_ulp))
    check(raw("methods", arm) == methods, (arm, "methods raw exact"))
    print("SCOPE", arm, "116 corrected exact; core466 prior exact+2 unchanged 1ULP; methods15 raw exact")
print("SCOPED PASS: only existing Real diagnostic qualified; previous distinct scalar candidate remains held.")
