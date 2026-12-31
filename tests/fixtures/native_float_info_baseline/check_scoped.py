"""Frozen scoped gate; compare actual observations without normalizing raw files."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])

def check(condition, detail):
    if not condition:
        raise AssertionError(detail)

def raw(group, arm):
    stem = root / (group + "-" + arm)
    check(stem.with_suffix(".rc").read_text() == "0\n", str(stem) + " exit")
    check(stem.with_suffix(".err").read_bytes() == b"", str(stem) + " stderr")
    return stem.with_suffix(".out").read_text().splitlines()

def rows(group, arm):
    data = raw(group, arm)
    end = "finished " + ("float-info" if group == "float_info" else group)
    check(data[-1] == end, (group, arm, data[-1]))
    result = {}
    for line in data[:-1]:
        state, label, payload = line.split(" ", 2)
        check(state in ("ok", "error") and label not in result, (group, arm, line))
        result[label] = state + " " + payload
    return result

target39 = rows("float_info", "cp39")
target312 = rows("float_info", "cp312")
check(target39 == target312 and len(target312) == 57, "dual CP actual target rows")
check(sum(v.startswith("ok ") for v in target312.values()) == 51, "CP target positive count")
mutations39 = rows("mutations", "cp39")
mutations312 = rows("mutations", "cp312")
check(len(mutations39) == len(mutations312) == 7, "CP mutation count")
check(mutations39["set-type"] == "error TypeError can't set attributes of built-in/extension type 'sys.float_info'", "CP39 class mutation")
check(mutations312["set-type"] == "error TypeError cannot set 'extra' attribute of immutable type 'sys.float_info'", "CP312 class mutation")
check({k:v for k,v in mutations39.items() if k != "set-type"} == {k:v for k,v in mutations312.items() if k != "set-type"}, "CP mutations excluding class wording")
for arm in ("cp39", "cp312"):
    check(len(rows("controls", arm)) == 18, "CP control row count")

# Class descriptors/constructor and CP absolute hash explicitly outside the narrow product.
# The remaining two target differences are already dictated by the unchanged native
# generic type and comparison error format (short type names). No normalization.
held_target = {
    "missing-type-attribute": "error AttributeError type object 'float_info' has no attribute 'not_a_field'",
    "order-wrong-type": "error TypeError '<' not supported between instances of 'float_info' and 'list'",
    "type-field-descriptor": "error AttributeError type object 'float_info' has no attribute 'max'",
    "type-field-binding": "error AttributeError type object 'float_info' has no attribute 'max'",
    "construct-type": "error NotImplementedError construction of sys.float_info is not supported",
}
held_mutations = {
    "set-item": "error TypeError 'float_info' object does not support item assignment",
    "del-item": "error TypeError 'float_info' object does not support item deletion",
    "set-type": "error AttributeError 'type' object has no attribute 'extra'",
}
# Exact prior native controls observed on formal8c3, not pretend CP match.
controls = ["ok version-identity True","ok version-fields (3, 12, 13, 'final', 0)","ok version-tuple (3, 12, 13, 'final', 0)","ok version-index-slice (0, (12, 13))","ok version-type ('version_info', 'sys', True, True)","error version-base AttributeError type object 'version_info' has no attribute '__base__'","ok version-metadata (5, 5, 0)","ok version-repr \"sys.version_info(major=3, minor=12, micro=13, releaselevel='final', serial=0)\"","ok version-hash-eq (True, True)","error version-missing AttributeError 'version_info' object has no attribute 'not_a_field'","error version-immutable AttributeError 'version_info' object has no attribute 'major'","error int-identity ImportError cannot import name 'int_info' from 'sys'","error int-fields AttributeError module 'sys' has no attribute 'int_info'","error int-tuple AttributeError module 'sys' has no attribute 'int_info'","error int-type AttributeError module 'sys' has no attribute 'int_info'","ok ordinary-tuple ('tuple', 3, 3, (2, 3), (1, 2, 3))","ok ordinary-tuple-hash (-4063132164843523672, True)","ok ordinary-tuple-compare (True, True)","finished controls"]
hashes = []
for arm in ("jit0", "jit1", "onefile"):
    actual = rows("float_info", arm)
    check(actual.keys() == target312.keys(), (arm, "target keys"))
    for label, cp in target312.items():
        if label == "hash":
            check(re.fullmatch(r"ok -?[0-9]+", actual[label]), (arm, label, actual[label]))
            hashes.append(actual[label])
        else:
            expected = held_target.get(label, cp)
            check(actual[label] == expected, (arm, label, expected, actual[label]))
    check(actual["hash-equal-tuple"] == "ok True", (arm, "hash relation"))
    muts = rows("mutations", arm)
    check(muts.keys() == mutations312.keys(), (arm, "mutation keys"))
    for label, cp in mutations312.items():
        expected = held_mutations.get(label, cp)
        check(muts[label] == expected, (arm, label, expected, muts[label]))
    check(raw("controls", arm) == controls, (arm, "original native control rows changed"))
    print(arm, "target exact 51 rows, held 5 rows + numeric hash; mutations exact 4, held 3; native controls exact 18 rows")
check(len(set(hashes)) == 1, ("native tuple-derived hashes differ across execution modes", hashes))
print("SCOPE PASS native actual hash", hashes[0], "CP actual", target312["hash"])
print("No whole struct-sequence, package, relocation, physical, standard or fixed20 qualification.")
