"""Raw baseline classification; no normalization or assertion implementation."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
counts = {"assertions": 94, "callbacks": 52, "round": 25, "controls": 13}

def raw(group, arm):
    stem = root / (group + "-" + arm)
    return int(stem.with_suffix(".rc").read_text()), stem.with_suffix(".out").read_bytes(), stem.with_suffix(".err").read_bytes()

def rows(group, arm):
    status, data, err = raw(group, arm)
    if status or err:
        return None
    lines = data.decode("utf-8").splitlines()
    assert lines[-1] == "finished " + group, (group, arm, lines[-1])
    result = {}
    for line in lines[:-1]:
        category, label, payload = line.split(" ", 2)
        key = ("events" if category == "events" else "observation", label)
        assert key not in result and category in ("ok", "error", "events"), (group, arm, line)
        result[key] = category, payload
    assert len(result) == counts[group], (group, arm, len(result), counts[group])
    return result

def compare(group, left, right, only_controls=False):
    a, b = rows(group, left), rows(group, right)
    if a is None or b is None:
        print("comparison unavailable", group, left, right, "actual process exit/stderr above")
        return
    assert a.keys() == b.keys()
    exact = different = 0
    for key, x in a.items():
        if only_controls and not key[1].startswith("control-"):
            continue
        y = b[key]
        if x == y:
            exact += 1
        else:
            different += 1
            print("actual difference", group, right, key, x, y)
    print("comparison", group, left, right, "controls only", only_controls,
          "raw byte exact", raw(group, left) == raw(group, right),
          "exact", exact, "different", different)

for group in counts:
    assert rows(group, "cp39") is not None and rows(group, "cp312") is not None
    compare(group, "cp39", "cp312")
    for arm in ("jit0", "jit1", "onefile"):
        actual = rows(group, arm)
        if actual is None:
            print("native group unavailable", group, arm, "actual exit/stderr above")
            continue
        if group in ("assertions", "callbacks"):
            absent = {}
            for (_, label), (category, payload) in actual.items():
                name = label.split("-", 1)[0]
                if name in ("assertAlmostEqual", "assertNotAlmostEqual") and category == "error" and payload.startswith("AttributeError ") and name in payload:
                    absent[name] = absent.get(name, 0) + 1
            print("actual target absence", group, arm, absent)
            if group == "callbacks":
                compare(group, "cp312", arm, only_controls=True)
        else:
            compare(group, "cp312", arm)
for arm in ("cp39", "cp312"):
    status, out, err = raw("held", arm)
    assert status == 0 and err == b"" and out.decode("utf-8").splitlines()[-1] == "finished held CP oracle"
    assert "control safe-repr-fallback True" in out.decode("utf-8").splitlines()
print("Held CP-only oracle raw output shown above (safe_repr includes process-specific object address); no native custom round/Decimal/longMessage/nonfinite complex execution.")
print("Test-only independent baseline; no unittest product, GIS runner, CLI, standard, physical or fixed20 claim.")
