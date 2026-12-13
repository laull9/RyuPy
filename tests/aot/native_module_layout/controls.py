"""旧编译器拒绝原生 module 直接子类；新通道仍拒绝未实现的布局、缓存和私名组合。"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile


BASE = "import types\nclass Direct(types.ModuleType):\n    pass\n"
GUARD = "NotImplementedError: runtime bases currently require an ordinary user class"
LAYOUT = "NotImplementedError: module subclass requires a direct native base"
CASES = {
    "disabled": (BASE, GUARD),
    "indirect": (BASE + "class Child(Direct):\n    pass\n", GUARD),
    "new": ("import types\nclass Bad(types.ModuleType):\n    def __new__(cls):\n        return None\n", LAYOUT),
    "slots": ("import types\nclass Custom(types.ModuleType):\n    __slots__ = ('token',)\n", LAYOUT),
    "late": (BASE + "def callback(self):\n    return 'x'\na = Direct('a')\nDirect.__repr__ = callback\n", LAYOUT),
    "reassign": (BASE + "class Other(types.ModuleType):\n    pass\na = Direct('a')\na.__class__ = Other\n",
                 "NotImplementedError: module subclass layout reassignment"),
    "registered": (BASE + "import sys\nsys.modules['sys'] = Direct('x')\n",
                   "NotImplementedError: sys.modules aliases: registered module names"),
    "nested": ("class Code:\n    def callback(self):\n        def __hidden():\n            return 4\n",
               "[E0100] Error: 私名功能暂不接收私有局部函数或隐式导入绑定"),
}


def case(name, cli, destination):
    prefix, reason = CASES[name]
    source = prefix + 'print("unreachable")\n'
    with tempfile.TemporaryDirectory() as tmp:
        entry = Path(tmp) / (name + ".py")
        entry.write_text(source)
        env = os.environ.copy()
        env.pop("RYUPY_RUNTIME_DIR", None)
        events = Path(tmp) / "events.jsonl"
        env["RYUPY_TEST_CIL_ENTRIES"] = str(events)
        proc = subprocess.run([cli, "--native", "run", entry], cwd=tmp, env=env,
                              capture_output=True, timeout=180)
        if events.exists():
            raise RuntimeError("unexpected CIL instrumentation in refusal controls")
    (destination / (name + ".stderr")).write_bytes(proc.stderr)
    if proc.returncode != 1 or proc.stdout or reason not in proc.stderr.decode():
        raise RuntimeError((name, proc.returncode, proc.stdout, proc.stderr[-500:]))
    return dict(reason=reason, source_sha256=sha256(source.encode()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--disabled", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    options = parser.parse_args()
    options.evidence.mkdir(parents=True)
    checks = {name: case(name, (options.disabled if name == "disabled" else options.cli).resolve(),
                         options.evidence) for name in CASES}
    (options.evidence / "controls.json").write_text(json.dumps(checks, indent=2))
    print("JIT refusals:", sorted(checks))
