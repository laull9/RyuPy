"""Compiler feature boundary and runtime replacement/refusal checks. No source stubbing."""
from pathlib import Path
import argparse
import json
import subprocess
import tempfile


BASE = """from dataclasses import dataclass
@dataclass(init=False,eq=False,slots=True,kw_only=True,match_args=False)
class Record:
    def __init_subclass__(cls, closed=True):
        cls.closed = closed
    def __new__(cls, **kwargs):
        typ = dataclass(kw_only=True,eq=False,slots=True,match_args=False)(cls)
        obj = object.__new__(typ)
        obj.__init__(**kwargs)
        return obj
"""
GOOD = """class Child(Record,closed=True):
    count:int
print(Child(count=7).count)
"""


def check(root, cli, name, source, expected):
    entry = root / (name + ".py")
    entry.write_text(source)
    task = subprocess.run([cli, "--native", "run", entry], cwd=root, capture_output=True, timeout=180)
    message = task.stderr.decode(errors="replace")
    if (not task.returncode or task.stdout or not all(fragment in message for fragment in expected)):
        raise RuntimeError((name, task.returncode, expected, task.stdout, message[-900:]))
    return dict(name=name, code=task.returncode, markers=expected)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cli", required=True, type=Path)
    p.add_argument("--disabled", required=True, type=Path)
    p.add_argument("--evidence", required=True, type=Path)
    args = p.parse_args()
    enabled = args.cli.resolve()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        cases = [
            ("disabled", args.disabled.resolve(), BASE + GOOD.replace(",closed=True", ""), ["E0100", "dataclass"]),
            ("fields", enabled, BASE.replace("class Record:", "class Record:\n    x:int")
             + GOOD.replace(",closed=True", ""), ["E0100", "dataclass"]),
            ("keyword", enabled, BASE + GOOD.replace("closed=True", "closed=bool(1)"), ["E0100", "metaclass"]),
            ("metaclass", enabled, BASE + GOOD.replace("closed=True", "metaclass=True"), ["E0100", "metaclass"]),
            ("dynamic_namespace", enabled, BASE + 'type("Other",(Record,),{"x":7})\n',
             ["NotImplementedError", "dynamic namespace"]),
            ("slot_conflict", enabled, BASE + GOOD.replace("    count:int", "    __slots__=()\n    count:int"),
             ["NotImplementedError", "decoration"]),
        ]
        results = []
        for name, cli, source, expected in cases:
            result = check(root, cli, name, source, expected)
            results.append(result)
            print(name, "rejected", flush=True)
        args.evidence.write_text(json.dumps(results, indent=2))
