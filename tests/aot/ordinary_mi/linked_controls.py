# 与上游独立的协议负例。CP 接受的一些动态重绑在此有限域应明确拒绝，而非偷偷回退。
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = """class Record:
    def signature(self):
        return "root"
"""
ARM = """from source_root import Record as Base
class Row(Base):
    def signature(self):
        return "row:" + super().signature()
"""
JOIN = """from source_a import Row as First
from source_b import Column as Second
class Sheet(Second, First):
    def signature(self):
        return "sheet:" + super().signature()
"""
ENTRY = """from source_join import Sheet
from source_root import Record
from source_a import Row
from source_b import Column
print(Sheet().signature())
print(Sheet.__mro__ == (Sheet, Column, Row, Record, object), Sheet.__bases__ == (Column, Row))
"""
RETRY = """import state
try:
    import source_root
except ValueError as err:
    print("failed", str(err))
import source_root
print(state.saved is not source_root.Record)
"""
FAIL_FIRST = "import state\n" + ROOT + """if state.fail:
    state.fail = False
    state.saved = Record
    raise ValueError("retry")
"""
GRAPH = {"source_root": ROOT, "source_a": ARM, "source_b": ARM.replace("Row", "Column").replace("row", "col"),
         "source_join": JOIN, "entry": ENTRY}
STATIC = {
    "duplicate": {"source_join": JOIN.replace("from source_b import Column", "from source_a import Row")},
    "same-name": {"source_b": ARM, "source_join": JOIN.replace("Column", "Row"),
                  "entry": "from source_join import Sheet\n"},
    "split-root": {"source_b": GRAPH["source_b"].replace("source_root", "other"), "other": ROOT},
    "decorated": {"source_a": ARM.replace("class Row", "def wrap(c): return c\n@wrap\nclass Row")},
    "alias-rebound": {"source_a": ARM.replace("class Row", "Base = Base\nclass Row")},
    "global-write": {"source_a": ARM + "def reset(v):\n    global Base\n    Base = v\n"},
}
REFUSAL = "linked diamond requires exact committed classes"


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def one(name, files, cli, evidence, expected="", static=False):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for key, value in files.items():
            (root / (key + ".py")).write_text(value)
        prefix = [cli, "--native"]
        args = ["build", "entry.py", "--aot", "-o", "rejected"] if static else ["run", "entry.py"]
        result = subprocess.run(prefix + args, cwd=root, capture_output=True, timeout=240)
        streams = (result.stdout, result.stderr)
        folder = evidence / name
        folder.mkdir(parents=True)
        for key, data in zip(("stdout", "stderr"), streams):
            (folder / key).write_bytes(data)
        (folder / "sources.json").write_text(json.dumps(files, indent=2))
        if static:
            check(result.returncode != 0 and b"E0100" in result.stderr
                  and "多继承C3" in result.stderr.decode() and not list(root.rglob("*.dll")), (name, streams))
        elif expected:
            check(result.returncode != 0 and expected.encode() in result.stderr, (name, streams))
        else:
            cp = subprocess.run([sys.executable, "-IBS", "-c", "import sys,runpy;sys.path.insert(0,'.');runpy.run_path('entry.py',run_name='__main__')"], cwd=root, capture_output=True, timeout=30)
            check(result.returncode == cp.returncode == 0 and streams == (cp.stdout, cp.stderr), (name, streams))
            if name == "retry":
                check(cp.stdout.startswith(b"failed retry\nTrue\n"), "fresh execution not exercised")
        print(name, result.returncode, sha256(result.stdout).hexdigest(), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--disabled-cli", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    cli, disabled, evidence = args.cli.resolve(), args.disabled_cli.resolve(), args.evidence
    evidence.mkdir(parents=True)
    one("positive", GRAPH, cli, evidence)
    # 普通方法的隐式字典布局已由默认 AOT 单独证明；需执行工厂函数的类体字段保留显式实验对照。
    wider = GRAPH | {"source_a": ARM.replace("class Row(Base):", "def make_marker(): return 1\nclass Row(Base):\n    marker = make_marker()")}
    one("feature-only-class-field", wider, cli, evidence)
    one("flag-off-unproved-class-field", wider, disabled, evidence, static=True)
    for name, changes in STATIC.items():
        one(name, GRAPH | changes, cli, evidence, static=True)
    one("rebind", GRAPH | {"decoy": "class Row: pass\n",
        "entry": "import source_a\nimport decoy\nsource_a.Row = decoy.Row\n" + ENTRY}, cli, evidence, REFUSAL)
    one("rebind-root", GRAPH | {"decoy": "class Record: pass\n",
        "entry": "import source_a, source_b, source_root, decoy\nsource_root.Record = decoy.Record\n" + ENTRY},
        cli, evidence)
    # 保存的普通基引用不随导出槽变化；在 from 之前替换的不同对象仍由上面的 rebind 拒绝。
    for case, public, binding in (("captured-arm", "source_a.Row", "First"),
                                  ("captured-ancestor", "source_root.Record", "Original")):
        prefix, definition = JOIN.split("class Sheet", 1)
        captured = (prefix + "from source_root import Record as Original\n"
                    + "import source_a, source_root, decoy\n"
                    + f"saved = {binding}\n{public} = decoy.Row\n"
                    + f"print({binding} is saved, {public} is saved)\n"
                    + "class Sheet" + definition
                    + "print(Sheet.__mro__ == (Sheet, Second, First, Original, object))\n")
        one(case, GRAPH | {"decoy": "class Row: pass\n", "source_join": captured,
                           "entry": "from source_join import Sheet\nprint(Sheet().signature())\n"},
            cli, evidence)
    retry = GRAPH | {"state": "fail = True\nsaved = None\n", "source_root": FAIL_FIRST}
    one("retry", retry | {"entry": RETRY + ENTRY}, cli, evidence)
    one("stale", retry | {"entry": RETRY + "source_root.Record = state.saved\n" + ENTRY}, cli, evidence, REFUSAL)
    one("hint", {"entry": (HERE / "sequence_hint.py").read_text()}, cli, evidence)
    for name, code, expected in (
        ("duplicate-slot", "class Base:\n    __slots__ = ('x', 'x')", "unsupported declared slot"),
        ("private-slot", "class Base:\n    __slots__ = ('__x',)", "unsupported declared slot"),
        ("dynamic-slot", "key = ('a',)\nclass Base:\n    __slots__ = key", "nonempty user __slots__"),
        ("shadow-slot", "class Base:\n    __slots__ = ('a',)\nclass Child(Base):\n    __slots__ = ('a',)",
         "shadowing inherited storage"),
    ):
        one(name, {"entry": code + "\n"}, cli, evidence, expected)
