"""Private static-module factory gate. CP-only runs are not native evidence."""
import argparse
import ast
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import traceback

HERE = Path(__file__).resolve().parent
DIAGNOSTIC = "factory_controls"
LOOP = "factory_controls_loop"
ORIGINAL = "5c0e3f5c3f98e079b73323f4fbe9cf58ff8d1a73ec6340b3e17c08a8bcfbe5be"
EXPECTED = {
    "factory_bare_cell": ("909780ac231fa2ae8935ec1f2830cbfa0b96270715641a43d66dcdab13c814a3",
                          {"Owner.owner": 3}),
    "factory_cell": ("cafb25fc068f3fdf47d3658bb11f2dff4efed6ddfa1ae37c7191012966d697d8",
                     {"observe": 1, "rebuild": 1, "Root.token": 2, "Base.owner": 4, "Base.lexical": 2,
                      "Base.named": 2, "Product.owner": 7, "Product.lexical": 3, "Product.named": 3}),
    "factory_entry": ("46e2509af20ac981ab2ea66153f79524d19d39b65600831870279685057219f1",
                     {"Memo.__init__": 2, "Memo.__call__": 3, "Token.__init__": 3}),
    LOOP: ("f2d344490f4413ac3158078d7903d77234a70f9da46d41966e148b0904b71601",
                         {"Watch.__init__": 4}),
    "factory_inherit": ("10852fa44a585d260f25fa43303032315fbed8136326160a492ccf1da8c1e319",
                        {"replace": 1, "Instrument.__call__": 2, "Base.__init__": 2, "Base.__call__": 1}),
    "factory_local": ("230915952ae53c1c44ca8f7e61ddc1ef14c4a28b98223e62a95cf0660f182d90", {"Audit.__init__": 1}),
}
EXPECTED[DIAGNOSTIC] = EXPECTED[LOOP]
ROOT = "class M(type):\n    pass\n"
REBOUND = "class X(metaclass=M):\n    __slots__=()\n    print('body')\nprint(X.__name__)\n"
MISMATCH = "native type factory does not support metaclass declaration identity mismatch"
CELL_UNBOUND = "词法 cell 装饰器缺失同域直接函数身份或实际绑定"
DECORATOR = ROOT + ("def direct(cls):\n    print('first')\n"
                    "    return M(cls.__name__, cls.__bases__, cls.__dict__.copy())\n")
SECOND = ("    print('second')\n"
          "    return M(cls.__name__, cls.__bases__, cls.__dict__.copy())\n")
DECORATED = ("@direct\nclass X:\n    __slots__ = ()\n"
             "    def owner(self): return __class__\nprint(X().owner() is X)\n")
FAIL = {
    # Python 允许重新绑定；本期没有唯一直接函数凭据时在执行前拒绝。
    "cell_rebound": (DECORATOR + "def other(cls):\n" + SECOND + "direct = other\n" + DECORATED, CELL_UNBOUND),
    "cell_redefined": (DECORATOR + "def direct(cls):\n" + SECOND + DECORATED, CELL_UNBOUND),
    # 两版 CP 均执行真实钩子。候选在首次副作用之前明确拒绝，
    # 不把拒绝当作对相应协议的支持。
    "cell_hook": ("class M(type):\n    def __init__(cls, name, bases, ns): print('hook')\n"
                  "class X(metaclass=M):\n    __slots__=()\n    print('body')\n"
                  "    def owner(self): return __class__\nprint(X.__name__)\n",
                  "native type factory rejects class-cell creation hooks"),
    "cell_custom_new": ("class M(type):\n    def __new__(cls, n, b, ns):\n"
                        "        print('hook')\n        return type.__new__(cls,n,b,ns)\n"
                        "class X(metaclass=M):\n    __slots__=()\n    def owner(self): return __class__\n"
                        "print(X.__name__)\n", "未知基类 "+chr(96)+"type"+chr(96)),
    "cell_set_name": (ROOT + "class D(metaclass=M):\n    __slots__=()\n"
                      "    def __set_name__(self, cls, name): print('hook')\n"
                      "class X(metaclass=M):\n    __slots__=()\n    item=D()\n"
                      "    def owner(self): return __class__\nprint(X.__name__)\n", "不支持类关键字"),
    "cell_subclass": (ROOT + "class Parent(metaclass=M):\n    __slots__=()\n"
                      "    def __init_subclass__(cls): print('hook')\n"
                      "class X(Parent):\n    __slots__=()\n    def owner(self): return __class__\n"
                      "print(X.__name__)\n", "不支持类关键字"),
    "rebound": (ROOT + "class N(type):\n    pass\nM = N\n" + REBOUND, MISMATCH),
    "callable": (ROOT + "def other(name, bases, ns):\n    return type(name, bases, ns)\nM = other\n" + REBOUND, MISMATCH),
    "slots": (ROOT + "class X(metaclass=M):\n    __slots__=('a',)\nprint(X.__name__)\n",
              "不支持类关键字"),
    "new": (ROOT + "class X(metaclass=M):\n    __slots__=()\n    def __new__(cls): return None\nprint(X.__name__)\n",
            "不支持类关键字"),
    "domain": ("from issuer import M\nX=M('X', (), {'__module__': 'issuer', '__slots__':()})\nprint(X.__name__)\n",
               "native type factory does not support unpublished or foreign class"),
}


def check(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(command, cwd, env):
    return subprocess.run(command, cwd=cwd, env=env, capture_output=True, timeout=180)


@contextmanager
def arm(record, output, label):
    # Persist each completed attempt even if another arm later fails or times out.
    receipt = record[label] = {"status": "running"}
    try:
        yield receipt
    except Exception as error:
        receipt.update(status="failed", error=repr(error))
        traceback.print_exc()
    else:
        receipt["status"] = "observed" if output.name == DIAGNOSTIC else "passed"
    finally:
        (output / (label + ".json")).write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        print(output.name, label, receipt["status"], flush=True)


def verify_rows(stem, entry, src, rows, receipt):
    tree = ast.parse(src)
    if stem == DIAGNOSTIC:
        # This exact source and sequence are a locked observation, NOT attribution.
        # Even here no unknown may replace, precede or duplicate any named entry.
        check(sha256(src).hexdigest() == ORIGINAL, "controls diagnostic changed")
        check([n.lineno for n in ast.walk(tree) if isinstance(n, ast.ListComp)] == [47], stem)
        module = {"module": "__main__", "file": entry.name}
        start = dict(module, kind="module", qualname="<module>", first_line=0, statement=1)
        watch = dict(module, kind="function", qualname="Watch.__init__", first_line=7, statement=8)
        unknown = dict(module, kind="unknown", qualname=None, first_line=0, statement=47)
        check(rows == [start, watch, watch, watch, watch, unknown], rows)
        receipt.update(unattributed=rows[-1:], promotion=False)
        rows = rows[:-1]
    wanted = EXPECTED[stem][1]
    check(rows and all(row["kind"] in {"function", "module"} and row["module"] == "__main__"
                       and Path(row["file"]).name == entry.name for row in rows), rows)
    locations = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            locations[node.name] = node.lineno
        if isinstance(node, ast.ClassDef):
            for fn in node.body:
                if isinstance(fn, ast.FunctionDef):
                    locations[node.name + "." + fn.name] = fn.lineno
    hits = Counter()
    for row in rows:
        if row["kind"] == "function" and row["qualname"] in wanted:
            check(row["first_line"] == locations[row["qualname"]], row)
            hits[row["qualname"]] += 1
    check(hits == wanted and sum(r["kind"] == "module" for r in rows) == 1, rows)
    receipt["counts"] = dict(hits)


def proof(prog, stem, src, marker, temp, env, output, record):
    path = temp / (stem + ".py")
    path.write_bytes(src)
    if stem == "domain":
        (temp / "issuer.py").write_text(ROOT, encoding="utf-8")
    record["script"] = digest(path)
    if stem == LOOP:
        original = (HERE / (DIAGNOSTIC + ".py")).read_bytes()
        check(sha256(original).hexdigest() == ORIGINAL, "original controls changed")
        check(src.splitlines(True)[:46] == original.splitlines(True)[:46], "different controls")
    output.mkdir()
    truth = []
    for cp, version in [(prog.cp39, "3.9.25"), (Path(sys.executable), "3.12.13")]:
        v = run([cp, "--version"], temp, env)
        check(v.returncode == 0 and v.stdout.strip() == ("Python " + version).encode(), v)
        cp_args = [cp, "-IBS", path]
        if stem == "domain":
            cp_args = [cp, "-IBS", "-c",
                       "import runpy,sys;sys.path.insert(0,'.');runpy.run_path('domain.py', run_name='__main__')"]
        oracle = run(cp_args, temp, env)
        check(not oracle.returncode and oracle.stdout and not oracle.stderr, oracle)
        truth.append(oracle.stdout)
        (output / ("cp" + version + ".stdout")).write_bytes(oracle.stdout)
    check(truth[0] == truth[1], truth)
    record["stdout"] = sha256(truth[0]).hexdigest()
    if marker is None:
        check(record["stdout"] == EXPECTED[stem][0], (stem, record))
    else:
        controls = {"cell_rebound": b"second\nFalse\n", "cell_redefined": b"second\nFalse\n",
                    "cell_hook": b"body\nhook\nX\n", "cell_custom_new": b"hook\nX\n",
                    "cell_set_name": b"hook\nX\n", "cell_subclass": b"hook\nX\n"}
        check(truth[0] == controls.get(stem, b"body\nX\n" if marker == MISMATCH else b"X\n"), truth[0])
    if prog.oracle_only:
        return record
    for label, cli, pic in [("off", prog.disabled, "0"), ("pic0", prog.cli, "0"), ("pic1", prog.cli, "1")]:
        if label == "off" and marker is not None:
            continue
        with arm(record, output, label) as receipt:
            work = temp / label
            work.mkdir()
            entry = work / path.name
            entry.write_bytes(src)
            if stem == "domain":
                (work / "issuer.py").write_text(ROOT, encoding="utf-8")
            events = output / (label + ".jsonl")
            args = [cli, "--native", "run"] + (["-I", work] if stem == "domain" else []) + [entry]
            proc = run(args, work, dict(env, RYUPY_PIC=pic, RYUPY_TEST_CIL_ENTRIES=str(events)))
            (output / (label + ".stdout")).write_bytes(proc.stdout)
            (output / (label + ".stderr")).write_bytes(proc.stderr)
            receipt.update(exit=proc.returncode, stdout=sha256(proc.stdout).hexdigest(),
                           stderr=sha256(proc.stderr).hexdigest())
            check(entry.read_bytes() == src, "source changed")
            detail = (stem, label, proc.returncode, proc.stderr[-800:], proc.stdout)
            if label == "off" or marker is not None:
                message = "未知基类 " + chr(96) + "type" + chr(96) if label == "off" else marker
                check(proc.returncode == 1 and not proc.stdout and message in proc.stderr.decode(), detail)
                if label == "off" or stem in {"slots", "new", "cell_custom_new", "cell_set_name", "cell_subclass"}:
                    check(b"[E0100]" in proc.stderr, detail)
                receipt["expected_refusal"] = message
                continue
            check(not proc.returncode and proc.stdout == truth[0] and not proc.stderr, detail)
            from benchlib.artifact import verified_managed
            dll = verified_managed(work / "__pycache__" / stem, stem)
            receipt.update(pe=digest(dll), runtime=digest(dll.parent / "RyuPy.Runtime.dll"))
            check(receipt["runtime"] == digest(prog.runtime), "wrong runtime")
            rows = [json.loads(line) for line in events.read_text(encoding="utf-8").splitlines()]
            receipt["events"] = digest(events)
            verify_rows(stem, entry, src, rows, receipt)
    return record


def main():
    args = argparse.ArgumentParser()
    for key in ("cp39", "evidence", "cli", "disabled", "runtime"):
        args.add_argument("--" + key, type=lambda p: Path(p).resolve(), required=key in ("cp39", "evidence"))
    args.add_argument("--oracle-only", action="store_true")
    prog = args.parse_args()
    env = {k: os.environ[k] for k in ("PATH", "HOME", "DOTNET_ROOT", "TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1")
    report = {"scope": "oracle-only" if prog.oracle_only else "jit-only", "cases": {}, "diagnostics": {}}
    if not prog.oracle_only:
        if not prog.cli or not prog.disabled or not prog.runtime:
            args.error("JIT requires --cli, --disabled and --runtime DLL")
        sys.path.insert(0, str(HERE.parents[1]))
        report.update(cli=digest(prog.cli), disabled=digest(prog.disabled), runtime=digest(prog.runtime))
        check(report["cli"] != report["disabled"], "baseline and candidate are identical")
    prog.evidence.mkdir(parents=True)
    failures = []
    for name in list(EXPECTED) + list(FAIL):
        table = "diagnostics" if name == DIAGNOSTIC else "cases"
        record = report[table][name] = {}
        if table == "diagnostics":
            record["promotion"] = False
        try:
            src, refusal = ((HERE / (name + ".py")).read_bytes(), None) if name in EXPECTED else (
                FAIL[name][0].encode(), FAIL[name][1])
            with tempfile.TemporaryDirectory() as tmp:
                proof(prog, name, src, refusal, Path(tmp), env, prog.evidence / name, record)
            if not prog.oracle_only:
                labels = ("pic0", "pic1") if refusal else ("off", "pic0", "pic1")
                expected = "observed" if name == DIAGNOSTIC else "passed"
                for label in labels:
                    if record.get(label, {}).get("status") != expected:
                        failures.append((name, label))
        except Exception as error:
            record["error"] = repr(error)
            failures.append((name, "case"))
            traceback.print_exc()
        report["all_attempted"] = len(report["cases"]) + len(report["diagnostics"]) == len(EXPECTED) + len(FAIL)
        report["failures"] = failures
        (prog.evidence / "proof.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    check(not failures, failures)
    print(report["scope"], sorted(report["cases"]), "diagnostics only:", sorted(report["diagnostics"]))


if __name__ == "__main__":
    main()
