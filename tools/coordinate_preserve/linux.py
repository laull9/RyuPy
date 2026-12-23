"""不改原打分：核对全套 TRX、冻结二十项原始流、编译拒绝及部署的运行时身份。"""
from collections import Counter
import os
import re
from pathlib import Path
import shutil
import sys
import xml.etree.ElementTree as ET

if not __debug__:
    raise SystemExit("本门要求启用断言")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tests/aot")]
from instance_class.contract import parse, pe_timestamp_equivalence, sha
from project_gate_contract import file_state, load_inputs, validate_result
from run_projects_gate import write_json

# 拒绝不是通过。旧合同只保护 11 项；要求 A/B 均保留其余 3 项以及这 6 个已知首错。
BLOCKED = {"six", "pyparsing", "attrs", "networkx", "python-dateutil"}
CLICK = ("NotImplementedError: runtime bases currently require an ordinary user class; "
         "special classes and metaclass protocols are not supported")
SKIPS = {"PinnedRecordsDevPublicAbiProvesNinePreexistingAdditions",
         "ProducedAssemblyPreservesEveryBaselinePublicSignature", "FreshProcessContract"}
DLL = "RyuPy.Runtime.dll"


def read(path):
    return parse(path.read_bytes())


def suite(path):
    rows = ET.parse(path).findall(".//{*}UnitTestResult")
    assert len(rows) > 3500
    names, skips = [], []
    for row in rows:
        key = row.attrib["testName"]
        result = row.attrib["outcome"]
        if result == "NotExecuted":
            skips.append(key.rsplit(".", 1)[-1])
        else:
            assert result == "Passed", key
        names.append((key, result))
    assert sorted(skips) == sorted(SKIPS), skips
    for check in ("EncodedCodePointsAreDecodedBeforeProjection", "SplitSurrogateMetadataIsNeverCollapsedIntoAScalar",
                  "EqualUtf16DoesNotCollapseSeparateSurrogateCodePoints", "ProducedAssemblyHasOnlyApprovedV1BridgesAndNoCoreInitializers"):
        assert any(check in k and v == "Passed" for k, v in names), check
    return Counter(names)


def arm_data(e, arm, projects):
    root = e / arm
    run, rows, summary = (read(root / (name + ".json")) for name in ("run", "matrix", "summary"))
    assert run["completed"] and run["candidate"]["head"] == os.environ["GITHUB_SHA"] and not run["candidate"]["status"]
    assert run["run_id"] == summary["run_id"] and summary["valid"] and summary["preserve_pass"]
    assert summary["cp_passed"] == summary["denominator"] == len(rows) == 20
    assert summary["counts"] == {"native": 14, "unsupported": 5, "failed": 1}
    build = e.parent / ("runtime-" + arm) / "bin"
    dll = build / "RyuPy.Runtime/release" / DLL
    tests = build / "RyuPy.Runtime.Tests/release" / DLL
    assert run["tools"][str(dll.resolve())] == file_state(dll)
    assert dll.read_bytes() == tests.read_bytes() == (e / (arm + ".dll")).read_bytes()
    assert [r["id"] for r in rows] == [p["id"] for p in projects]
    return run, rows, dll.read_bytes()


def refusal(d, project, row):
    # cpython_jit.rs::retain_reports 只给本进程的首次失败写 build-<pid>-1/attempt；
    # current 在验收前搬到 A 或 B。仅接受该臂唯一实际目录的完整包装行，保留原始字节。
    pid = project["id"]
    build, = d.glob("jit-product.build-*")
    assert re.fullmatch(r"jit-product\.build-[1-9][0-9]*-1", build.name)
    attempt = build / "attempt"
    plan = attempt / (Path(project["entry"]).stem + ".source-plan.json")
    assert build.is_dir() and attempt.is_dir() and plan.is_file() and plan.read_bytes()
    assert all(not p.is_symlink() for p in (build, attempt, plan))
    recorded, = [key for key in row["evidence"] if key.endswith(".source-plan.json")]
    assert recorded == f"{pid}/native/{pid}/{build.name}/attempt/{plan.name}"
    original = Path(os.environ["RUNNER_TEMP"]) / "current" / pid / "native" / pid
    prefix = f"JIT失败诊断目录：{original}/".encode()
    suffix = "/attempt: 编译失败，存在错误".encode()
    assert (d / "compile.error.txt").read_bytes() == prefix + build.name.encode() + suffix
    return prefix + b"jit-product.build-<pid>-1" + suffix


def pair(e, project, both):
    pid = project["id"]
    values = {}
    for arm, (run, row, runtime) in zip("AB", both, strict=True):
        case = e / arm / pid
        d = case / "native" / pid
        assert row["id"] == pid and not row.get("gate_error")
        assert read(case / "cp.json")["exit"] == read(case / "runner.json")["exit"] == 0
        cp = {"entry": str(ROOT / "tests/projects" / project["entry"]), "exit": 0,
              "stdout": (case / "cp.stdout").read_bytes(), "stderr": (case / "cp.stderr").read_bytes()}
        validate_result(row, project, run["run_id"], d, cp, runtime)
        raw = {key: (d / key).read_bytes() for key in ("cpython.stdout", "cpython.stderr", "compile.diagnostics.txt")}
        assert raw["cpython.stdout"] == cp["stdout"] and raw["cpython.stderr"] == cp["stderr"]
        pe = None
        if pid in BLOCKED:
            assert row["status"] == "unsupported" and row["detail"].startswith("[E0100] Error:")
            raw["compile.error.txt"] = refusal(d, project, row)
            assert row["detail"].encode() == raw["compile.diagnostics.txt"].splitlines()[0]
        else:
            raw.update({key: (d / key).read_bytes() for key in ("jit.stdout", "jit.stderr")})
            if pid == "click":
                assert row["status"] == "failed" and row["detail"] == CLICK and row["run_exit"] == 1
                assert re.search(rb'File "(?:[^"]*/)?_compat\.py", line 52, in ', raw["jit.stderr"])
                assert raw["jit.stderr"].rstrip().splitlines()[-1] == CLICK.encode()
            else:
                assert row["status"] == "native"
            app = d / "jit-product"
            assert not any(f.name.startswith(("cpython-provider", "ryupy-cpython", "libpython", "RyuPy.CPython"))
                           for f in app.rglob("*"))
            pe = app / "internal" / (Path(project["entry"]).stem + ".dll")
        values[arm] = raw, row["detail"], pe
    a, b = values["A"], values["B"]
    assert a[:2] == b[:2], (pid, "原始流或首错发生变化")
    proof = None
    if a[2] is not None:
        proof = pe_timestamp_equivalence(a[2].read_bytes(), b[2].read_bytes())
        for arm, (_, _, pe) in values.items():
            shutil.copyfile(pe, e / "pe" / (pid + "-" + arm + ".dll"))
    return dict(id=pid, status=both[0][1]["status"], detail=a[1], pe=proof)


def main(e):
    assert ROOT == Path.cwd() and sys.version_info[:3] == (3, 12, 13)
    assert not any(k.startswith("RYUPY_") or k.lower() == "experimentaltextcoordinates" for k in os.environ)
    names = suite(e / "A.trx")
    assert names == suite(e / "B.trx")
    _, projects = load_inputs(ROOT)
    arms = [arm_data(e, k, projects) for k in "AB"]
    x, y = [v[0] for v in arms]
    assert x["run_id"] != y["run_id"] and x["candidate"] == y["candidate"]
    assert read(e / "A/sources.json") == read(e / "B/sources.json")
    assert arms[0][2] != arms[1][2]
    (e / "pe").mkdir()
    results = []
    for i, project in enumerate(projects):
        results.append(pair(e, project, [(r, data[i], rt) for r, data, rt in arms]))
    info = dict(checked=True, promotion=False, timing=False, head=x["candidate"]["head"], sdk="10.0.403",
                mode="JIT", only_change="B: ExperimentalTextCoordinates=true", total_per_arm=names.total(),
                skipped_per_arm=sorted(SKIPS), runtime={k: sha(e / (k + ".dll")) for k in "AB"},
                denominator=20, native=14, results=results)
    write_json(e / "checked.json", info)
    print("双臂原始结果一致；14/20，未晋升。", info["total_per_arm"], info["runtime"])


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
