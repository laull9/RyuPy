"""Legacy-class private bindings. Native module support must not affect this gate."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def run(cli, name, src, evidence, failure=None):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        entry = root / (name + ".py")
        entry.write_bytes(src)
        events = root / "events.jsonl"
        env = os.environ.copy()
        env.pop("RYUPY_RUNTIME_DIR", None)
        env["RYUPY_TEST_CIL_ENTRIES"] = str(events)
        proc = subprocess.run([cli, "--native", "run", entry], cwd=root, env=env, timeout=180, capture_output=True)
        (evidence / (name + ".stderr")).write_bytes(proc.stderr)
        (evidence / (name + ".stdout")).write_bytes(proc.stdout)
        if events.exists():
            raise RuntimeError("private-axis CLI unexpectedly instrumented")
        if failure:
            if proc.returncode != 1 or proc.stdout or failure not in proc.stderr.decode():
                raise RuntimeError((name, proc.returncode, proc.stdout, proc.stderr[-400:]))
        elif proc.returncode or proc.stderr:
            raise RuntimeError((name, proc.returncode, proc.stderr[-400:]))
    return proc.stdout


def refusals(cli, evidence):
    # CP compiles and executes the captures; the current HIR has no match statement.
    rows = {}
    for name, pattern, value, stdout in (
        ("single", "[x] as __single", "[5]", b"[5]\n"),
        ("star", "[1, *__star]", "[1, 2, 3]", b"[2, 3]\n"),
        ("rest", "{'x': 0, **__rest}", "{'x': 0, 'z': 1}", b"{'z': 1}\n"),
    ):
        source = (f"class Probe:\n    def read(self, data):\n        match data:\n"
                  f"            case {pattern}:\n                return _Probe__{name}\n"
                  f"print(Probe().read({value}))\n")
        rows[name] = (source, stdout, "[E0100] Error: 私名功能暂不接收模式捕获")
    for name, statement in (("module", "import __impl as alias"),
                            ("source", "from __source import obj as alias"),
                            ("member", "from math import __entry as alias")):
        # No module lookup: compare CP's static binding even for a never-called method.
        source = (f"class Probe:\n    def read(self):\n        {statement}\n"
                  f"print(Probe.read.__code__.co_names)\n")
        expected = {"module": b"('_Probe__impl',)\n", "source": b"('_Probe__source', 'obj')\n",
                    "member": b"('math', '_Probe__entry')\n"}
        rows[name] = (source, expected[name], "[E0100] Error: 私名功能暂不接收私有导入来源")
    rows["typevar"] = ("class Probe:\n    def read[__T](self): return __T.__name__\nprint(Probe().read())\n",
                       b"__T\n", "[E0002] Error: Cannot use type parameter lists on Python 3.11")
    results = {}
    for name, (source, expected, refusal) in rows.items():
        cp = subprocess.run([sys.executable, "-IBS", "-c", source], check=True, timeout=30, capture_output=True)
        if cp.stdout != expected or cp.stderr:
            raise RuntimeError((name, cp.stdout, cp.stderr))
        run(cli, name, source.encode(), evidence, failure=refusal)
        results[name] = {"refusal": refusal, "source_sha256": sha256(source.encode()).hexdigest(),
                         "cp_stdout_sha256": sha256(cp.stdout).hexdigest()}
    return results


def check(cli, active, evidence):
    evidence.mkdir(parents=True)
    if sys.version_info[:3] != (3, 12, 13):
        raise RuntimeError(sys.version)
    report = {"private": active, "cli_sha256": sha256(cli.read_bytes()).hexdigest()}
    for name in (("axis", "lexical", "alias", "nfkc") if active else ("axis",)):
        source = HERE / (name + ".py")
        oracle = subprocess.run([sys.executable, "-IBS", source], check=True, timeout=60, capture_output=True)
        if oracle.stderr:
            raise RuntimeError(oracle.stderr)
        expected = oracle.stdout if active else b"7 False True False True\n"
        actual = run(cli, name, source.read_bytes(), evidence)
        if actual != expected:
            raise RuntimeError((name, expected, actual))
        report[name] = {"expected": "CP" if active else "legacy (not compatibility)",
                        "source_sha256": sha256(source.read_bytes()).hexdigest(),
                        "output_sha256": sha256(actual).hexdigest()}
    if active:
        report["refusals"] = refusals(cli, evidence)
        run(cli, "nested", b"class C:\n    def f(self):\n        def __hidden():\n            return 4\n",
            evidence, "[E0100] Error: 私名功能暂不接收私有局部函数或隐式导入绑定")
    (evidence / "summary.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--active", action="store_true")
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    check(args.cli.resolve(), args.active, args.evidence.resolve())
