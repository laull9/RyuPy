"""Linux x64: relocate a real framework-dependent JIT apphost, not dotnet <dll> or AOT."""
import argparse
import json
import os
from pathlib import Path
import resource
import shutil
import sys
import tempfile
import traceback

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
from gate import EXPECTED, arm, check, digest, run, verify_rows
from application_layout import application_layout, unique_object
from benchlib.artifact import verified_managed
from native_evidence import snapshot

# Source SHA, number of direct calls in the emitted entry PE (not runtime invocations).
CASES = {
    "factory_bare_cell": ("406cc78914ca775574310b92b4e29811dfb3d04f9a894c523e4e6d5eec23cd3d", 3, 0),
    "factory_cell": ("ac46330a1f746e04899b8a86e98a16ddcf1d88ea9587f227303a212670fe45bf", 6, 0),
    "factory_entry": ("af2ee20b8279dd3aa9487de9559011e7e09b7bdf5b0c8bf7bf7f950fd71443f9", 2, 2),
    "factory_inherit": ("97da4b12766ec0ff8d7466616d6b53a70270a2354324d5a4df4cb2af5e81c5e2", 3, 2),
    "factory_controls_loop": ("a6fe5e8fe00406c95a834acb5e5e084ef7b5a33a6014844ccce8463df7705a94", 3, 0),
    "factory_local": ("db383368fd77f4e0870ded5f75f72d67efd1fa5145b8d7cf3a6bf9909132322c", 2, 0),
}
DENY = (b"libpython", b"ryupy.cpython", b"ryupy-cpython", b"cpython-provider")


def oracle(stem, reference, case):
    src = HERE / (stem + ".py")
    left, right = [reference / stem / ("cp" + v + ".stdout") for v in ("3.9.25", "3.12.13")]
    check(digest(src) == case["script"] == CASES[stem][0], stem)
    check(digest(left) == digest(right) == case["stdout"] == EXPECTED[stem][0], stem)
    for label in ("off", "pic0", "pic1"):
        check(case[label]["status"] == "passed", (stem, label))
    return src.read_bytes(), left.read_bytes()


def audit_pe(pe, stem, cwd, env):
    decoder = HERE.parents[1] / "validation/source_provenance/ci/read_pe_decoder.py"
    result = run([sys.executable, "-IBS", decoder, pe, "new", stem], cwd, env)
    check(result.returncode == 0 and not result.stderr, result.stderr[-800:])
    data = json.loads(result.stdout)
    check(data["sha256"] == digest(pe), pe)
    calls = [i["target"] for m in data["methods"] if m["body"]
             for i in m["body"]["instructions"] if i["opcode"] == "0x28"]
    _, prepare, capture = CASES[stem]
    counts = {}
    for name, sig, n in [("PrepareOwned", "00041c0e1d1c1d1c0a", prepare),
                         ("CaptureOwnedTypeCall", "00021c1c0a", capture)]:
        real = [v for v in calls if v["name"] == name]
        check(real == [dict(owner="RyuPy.Runtime.PyLexicalClassFactory", name=name,
                            signature_hex=sig)] * n, (name, n, real))
        counts[name] = len(real)
    if stem in {"factory_cell", "factory_bare_cell"}:
        # 只有原始定义拥有 cell，重建和继承方法不能重新生成或填充。
        cells, reads = (2, 4) if stem == "factory_cell" else (1, 1)
        for owner, name, sig, n in [("PyOps", "CellNew", "00001c", cells),
                                    ("PyOps", "CellSet", "0002011c1c", cells),
                                    ("PyOps", "CellGetFree", "00031c1c0a0e", reads),
                                    ("PyModuleInstances", "ClassCellGuard", "0001011c", cells)]:
            real = [v for v in calls if v["name"] == name]
            check(real == [dict(owner="RyuPy.Runtime." + owner, name=name,
                                signature_hex=sig)] * n, (name, n, real))
            counts[name] = n
    return counts


def check_plan(path, entry):
    # source_probe::save writes metadata using serde_json::to_vec_pretty. No
    # "kind" in this schema. Paths name the *former* input even after the move.
    expected = {
        "schema_version": 1, "catalog_version": "cpython-3.12.13-catalog-2",
        "python_reference": "3.12.13", "complete_stdlib": False,
        "policy": "catalog-only", "search_roots": [str(entry.parent)],
        "analysis": "AST 全分支保守闭包；无 Python 执行、无宿主 site-packages、无解释器回退",
        "compiler_verified": False, "static_closure_complete": True,
        "dynamic_status": "no_recognized_dynamic_import", "dynamic_analysis_complete": False,
        "limitations": ["任意间接调用、反射、导入钩子无法用有限静态扫描穷尽",
                        "源码已选仍须通过正常语义编译与 API 验收",
                        "runtime_registered 仅确认模块注册，属性覆盖按 API 独立验收"],
        "modules": {"__main__": {
            "provider": "user_source", "status": "source_selected", "source": str(entry),
            "version": None, "catalog": None, "provenance_authorized": False,
            "reason": "入口目录及 -I 顺序决定的真实用户源码", "registration": "active",
            "syntax_diagnostics": [], "dependencies": [], "imports": {},
            "dependency_closure": "closed", "missing_dependencies": [],
        }},
        "uncertainties": [],
    }
    check(path.stat().st_size <= 4096, "oversized source report")
    raw = path.read_bytes()
    actual = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    # A strict typed comparison (False != 0) and no noncanonical trailing data.
    check(json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)
          and json.dumps(actual, ensure_ascii=False, indent=2).encode() == raw,
          "unexpected source report for " + entry.name)


def layout(root, stem, runtime, entry):
    app = application_layout(root, require_canonical=True)
    app.check_public_root(root / stem)
    check(app.entry_kind == "apphost", app)
    pe = verified_managed(root, stem)
    files, _ = snapshot(root)
    required = {stem + ".dll", stem + ".runtimeconfig.json", ".ryupy-layout.json",
                "RyuPy.Runtime.dll", "RuntimeDependencies.props", "ThirdPartyNotices.sqlite3.txt",
                "libe_sqlite3.so", "Microsoft.Data.Sqlite.dll", "SQLitePCLRaw.core.dll",
                "SQLitePCLRaw.batteries_v2.dll", "SQLitePCLRaw.provider.e_sqlite3.dll"}
    plan = stem + ".source-plan.json"
    required.add(plan)
    allowed = {stem} | {"internal/" + name for name in required}
    check(set(files) == allowed, set(files) ^ allowed)
    check(files["internal/RyuPy.Runtime.dll"] == runtime, "different embedded runtime")
    check_plan(app.dependencies / plan, entry)
    return files, pe


def execute(stem, src, truth, target, cwd, evidence, files, case, record):
    for pic in ("0", "1"):
        label = "pic" + pic
        with arm(record, evidence, label) as receipt:
            path = evidence / label
            path.mkdir()
            events = path / "entries.jsonl"
            env = dict(HOME=str(cwd), TMPDIR=str(cwd), PATH="", LC_ALL="C.UTF-8",
                       DOTNET_ROOT=os.environ["DOTNET_ROOT"], DOTNET_MULTILEVEL_LOOKUP="0",
                       RYUPY_PIC=pic, RYUPY_TEST_CIL_ENTRIES=str(events),
                       LD_DEBUG="libs,files", LD_DEBUG_OUTPUT=str(path / "loader"))
            got = run([target / stem], cwd, env)
            (path / "stdout").write_bytes(got.stdout)
            (path / "stderr").write_bytes(got.stderr)
            check(not got.returncode and got.stdout == truth and not got.stderr, got)
            logs = list(path.glob("loader.*"))
            check(len(logs) == 1, logs)
            trace = logs[0].read_bytes().lower()
            check(b"transferring control:" in trace and b"libcoreclr.so" in trace
                  and not any(tag in trace for tag in DENY), "unexpected loader trace")
            rows = [json.loads(line) for line in events.read_bytes().splitlines()]
            verify_rows(stem, Path(stem + ".py"), src, rows, receipt)
            receipt.update(events=digest(events), stdout=digest(path / "stdout"), loader=digest(logs[0]))
            check(receipt["events"] == case[label]["events"], "changed event stream after move")
            check(snapshot(target)[0] == files, "application mutated")

    # This copy alone must fail before entry with its actual local runtime removed.
    broken = target.with_name("缺 Runtime")
    shutil.copytree(target, broken)
    dll = "internal/RyuPy.Runtime.dll"
    (broken / dll).unlink()
    check(snapshot(broken)[0] == {k: v for k, v in files.items() if k != dll}, broken)
    missing = evidence / "missing.jsonl"
    env = dict(HOME=str(cwd), TMPDIR=str(cwd), PATH="", LC_ALL="C.UTF-8",
               DOTNET_ROOT=os.environ["DOTNET_ROOT"], DOTNET_MULTILEVEL_LOOKUP="0",
               RYUPY_TEST_CIL_ENTRIES=str(missing))
    got = run([broken / stem], cwd, env)
    (evidence / "missing.stderr").write_bytes(got.stderr)
    check(got.returncode and not got.stdout and b"RyuPy.Runtime" in got.stderr and not missing.exists(), got)
    record["missing_runtime_exit"] = got.returncode
    check(all(record["pic" + p]["status"] == "passed" for p in "01"), stem)


def qualify(stem, args, root, evidence, prior, record):
    case = prior["cases"][stem]
    src, truth = oracle(stem, args.reference, case)
    stage = root / "build"
    stage.mkdir()
    entry = stage / (stem + ".py")
    entry.write_bytes(src)
    product = stage / "bundle"
    env = {k: os.environ[k] for k in ("HOME", "TMPDIR", "PATH", "DOTNET_ROOT")}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1")
    for label, cli in [("off", args.disabled), ("on", args.cli)]:
        result = run([cli, "--native", "build", entry, "-o", product], stage, env)
        (evidence / (label + ".stderr")).write_bytes(result.stderr)
        check(entry.read_bytes() == src, "source mutated")
        if label == "off":
            check(result.returncode == 1 and b"[E0100]" in result.stderr
                  and case["off"]["expected_refusal"] in result.stderr.decode()
                  and not product.exists() and not list(stage.rglob("*.dll")), result)
        else:
            check(not result.returncode, result)
        record[label + "_exit"] = result.returncode
    files, pe = layout(product, stem, prior["runtime"], entry)
    record.update(source=digest(entry), files=files, calls=audit_pe(pe, stem, stage, env))
    target = root / "独立 移位"
    product.rename(target)
    shutil.rmtree(stage)
    check(not stage.exists() and layout(target, stem, prior["runtime"], entry)[0] == files, "move failed")
    cwd = root / "blank"
    cwd.mkdir()
    execute(stem, src, truth, target, cwd, evidence, files, case, record)


def main():
    parser = argparse.ArgumentParser()
    for key in ("cli", "disabled", "runtime", "reference", "evidence"):
        parser.add_argument("--" + key, type=lambda p: Path(p).resolve(), required=True)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    args.evidence.mkdir()
    proof = args.reference / "proof.json"
    prior = json.loads(proof.read_bytes())
    check(prior["scope"] == "jit-only" and prior["all_attempted"] and not prior["failures"], proof)
    check(all(digest(getattr(args, k)) == prior[k] for k in ("cli", "disabled", "runtime")), proof)
    failures = []
    for stem in CASES:
        evidence = args.evidence / stem
        evidence.mkdir()
        record = dict(scope="linux-x64-jit-apphost", reference=digest(proof), promotion=False)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                qualify(stem, args, Path(tmp), evidence, prior, record)
            record["status"] = "passed"
        except Exception as error:
            failures.append(stem)
            record.update(status="failed", error=repr(error))
            traceback.print_exc()
        (evidence / "moved.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        print("apphost", stem, record["status"], flush=True)
    check(not failures, failures)


if __name__ == "__main__":
    main()
