# 独立视图族实验。验证完整原文件，不把单模块导入算作 NetworkX 整包兼容。
import argparse
import ast
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
CORE_SHA = "42eea4ba93955415ca3941419173a1fb861012e3cbe9de953f22446990b96de1"


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def stage(root, archive):
    name, = [line.split("\t") for line in (HERE.parents[1] / "projects/lock.tsv").read_text().splitlines()
             if line.startswith("networkx\t")]
    require(sha256(archive.read_bytes()).hexdigest() == name[3], "sdist mismatch")
    with tarfile.open(archive) as source:
        raw = source.extractfile("networkx-3.3/networkx/classes/coreviews.py").read()
    require(sha256(raw).hexdigest() == CORE_SHA, "coreviews mismatch")
    (root / "coreviews.py").write_bytes(raw)
    for entry in ["coreviews_entry.py", "views.py"]:
        shutil.copyfile(HERE / entry, root / entry)


def run(command, cwd, env=None, timeout=120):
    result = subprocess.run(command, cwd=cwd, env=env, timeout=timeout, capture_output=True)
    require(result.returncode == 0, (command[0], result.returncode, result.stderr[-2000:]))
    return result.stdout, result.stderr


def oracle(entry):
    # 将真实 CP 方法帧与 CIL 的不可变词法签名分开记录，类体不冒充方法。
    source = """
import json, sys, runpy
from collections import Counter
from pathlib import Path
calls = Counter()
core = Path(sys.argv[1]).stem == "coreviews_entry"
filename = str(Path.cwd() / ("coreviews.py" if core else "views.py"))
targets = ({"AtlasView.__init__"} | {f"{name}.__getitem__" for name in (
    "AtlasView", "AdjacencyView", "MultiAdjacencyView", "UnionAtlas", "UnionAdjacency",
    "UnionMultiInner", "UnionMultiAdjacency", "FilterAtlas", "FilterAdjacency",
    "FilterMultiInner", "FilterMultiAdjacency"
)}) if core else {"Rows.__init__", "Keys.__init__"}
def trace(frame, event, arg):
    if event == "call" and frame.f_code.co_filename == filename:
        code = frame.f_code
        if code.co_qualname in targets:
            calls[(code.co_qualname, code.co_firstlineno)] += 1
sys.path.insert(0, str(Path.cwd()))
sys.setprofile(trace)
runpy.run_path(sys.argv[1], run_name="__main__")
sys.setprofile(None)
Path('oracle.json').write_text(json.dumps([[*key,value] for key,value in calls.items()]))
"""
    command = [sys.executable, "-IBS", "-c"]
    clean = run(command + ["import sys,runpy;sys.path.insert(0,'.');runpy.run_path(sys.argv[1],run_name='__main__')", entry], entry.parent)
    traced = run(command + [source, entry], entry.parent)
    require(clean == traced, "profile changed output")
    calls = json.loads((entry.parent / "oracle.json").read_text())
    require(len(calls) == (12 if entry.stem == "coreviews_entry" else 2), calls)
    module = "coreviews" if entry.stem == "coreviews_entry" else "__main__"
    filename = entry.with_name("coreviews.py") if module == "coreviews" else entry
    tree = ast.parse(filename.read_bytes())
    witnesses = []
    for name, line, count in calls:
        owner, method = name.split(".")
        cls, = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == owner]
        fn, = [node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == method]
        require(fn.lineno == line and count > 0, name)
        witnesses.append(dict(module=module, file=filename.name, qualname=name, first_line=line,
                              definition=fn.lineno, end=fn.end_lineno, calls=count))
    return clean, dict(cp_witnesses=witnesses, cp_modules=sorted({module, "__main__"}))


def receipts(path, stem, reference):
    # 与真实整包共用编译方法证据；必须有入口、来源区间、每个限定名的 CP 实际调用次数。
    compare = runpy.run_path(str(HERE.parents[1] / "projects/compiled_class_graph.py"))["compare"]
    events = [json.loads(line) for line in path.read_text().splitlines()]
    result = compare(reference, events)
    require(not result["cp_modules_without_cil_statement"], result)
    for module in reference["cp_modules"]:
        name = stem if module == "__main__" else module.rsplit(".", 1)[-1]
        rows = [e for e in events if e["kind"] == "module" and e["module"] == module]
        require(len(rows) == 1 and Path(rows[0]["file"]).name == name + ".py", rows)
    return result


def audit_pe(path, stem, root):
    # 从本次独占根内读取实际编译入口的 IL 调用点，而非仅检查成员引用或编译日志。
    require(path.name == stem + ".dll" and path.is_file() and not path.is_symlink()
            and path.resolve().is_relative_to(root.resolve()), path)
    decoder = HERE.parents[1] / "validation/source_provenance/ci/read_pe_decoder.py"
    raw, _ = run([sys.executable, "-IBS", decoder, path, "new", stem], root)
    data = json.loads(raw)
    require(data["sha256"] == sha256(path.read_bytes()).hexdigest(), "PE mismatch")
    calls = [i["target"] for method in data["methods"] if method["body"]
             for i in method["body"]["instructions"] if "target" in i]
    expected = {"owner": "RyuPy.Runtime.PyOps", "name": "PrepareNativeViewClass",
                "signature_hex": "00031c0e1d1c0e"}
    count = 11 if stem == "coreviews_entry" else 4
    actual = [call for call in calls if call["name"] == expected["name"]]
    require(actual == [expected] * count, ("class ABI mismatch", actual))
    require(not any(call["name"] == "PrepareOrdinaryMiClass" for call in calls), "unverified C3")
    return dict(managed_sha256=data["sha256"], view_calls=count)


def verify_clean_loader(target, expected, standalone=False):
    # glibc 诊断子运行：与计入差分的原进程隔离。空 PATH，独立工作目录，不继承 PYTHON*/LD_*。
    # 仅验证这次加载器观察，不是对隐藏解释执行、静态链接或其他平台的通用断言。
    with tempfile.TemporaryDirectory() as blank:
        root = Path(blank)
        moved = root / "仅独立产物"
        if standalone:
            shutil.copytree(target.parent, moved)
            moved = moved / target.name
        else:
            shutil.copy2(target, moved)
            require(list(root.iterdir()) == [moved], "source material present")
        env = {"HOME": blank, "TMPDIR": blank, "PATH": "", "LC_ALL": "C.UTF-8",
               "LD_DEBUG": "libs,files", "LD_DEBUG_OUTPUT": str(root / "loader")}
        require(run([moved], root, env) == expected, "loader observation changed result")
        logs = list(root.glob("loader.*"))
        require(logs, "missing loader evidence")
        trace = b"".join(path.read_bytes() for path in logs)
        require(b"transferring control:" in trace and b"libc.so" in trace, "incomplete loader evidence")
        require(not any(token in trace.lower() for token in (b"libpython", b"ryupy.cpython", b"cpython-provider")),
                "unexpected Python loader entry")
        return trace


def save_evidence(destination, stem, expected, reference, evidence, events, managed, loader):
    if destination is None:
        return
    directory = destination / stem
    directory.mkdir(parents=True)
    (directory / "reference.json").write_text(json.dumps(reference, indent=2))
    (directory / "verified.stdout").write_bytes(expected[0])
    (directory / "verified.stderr").write_bytes(expected[1])
    (directory / "evidence.json").write_text(json.dumps(evidence, indent=2))
    if managed is not None:
        (directory / (stem + ".dll")).write_bytes(managed)
    if events is not None:
        shutil.copyfile(events, directory / "entries.jsonl")
    if loader is not None:
        (directory / "loader.log").write_bytes(loader)


def off_control(cli, entry):
    # 默认 AOT 已单独证明有限字面值布局，不再把这两个正例当作关闭功能的负例。
    # 此处改用来源稳定、类体有一般字段赋值的 ABC，仍应在发射前拒绝。
    guard = entry.parent / "not_a_static_layout.py"
    guard.write_text("from collections.abc import Mapping\nclass Unknown(Mapping):\n    marker = 1\n")

    rejected = entry.parent / "rejected"
    proc = subprocess.run([cli, "--native", "build", guard, "--aot", "-o", rejected],
                          cwd=entry.parent, capture_output=True, timeout=240)
    require(proc.returncode != 0 and "E0100" in proc.stderr.decode()
            and "多继承C3" in proc.stderr.decode() and not list(rejected.rglob("*.dll")),
            ("flag-off C3 guard", proc.returncode, proc.stderr[-500:]))
    return sha256(cli.read_bytes()).hexdigest()


def case(mode, cli, archive, stem, destination=None, check_loader=False, disabled=None, *,
         stage=stage, oracle=oracle, audit_pe=audit_pe, receipts=receipts, record_calls=True):
    def collect(path):
        # 未插桩的同树编译器也收到显式记录请求；生成记录即混用了证据构建。
        if not record_calls:
            require(not path.exists(), "unexpected CIL instrumentation")
            return {"cil_entry_probe": False}, None
        data = receipts(path, stem, reference)
        data["entries_sha256"] = sha256(path.read_bytes()).hexdigest()
        return data, path

    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        root = base / "input"
        root.mkdir()
        stage(root, archive)
        entry = root / (stem + ".py")
        expected, reference = oracle(entry)
        evidence = dict(archive_sha256=sha256(archive.read_bytes()).hexdigest(), source_sha256=reference.get("source_sha256", CORE_SHA),
                        entry_sha256=sha256(entry.read_bytes()).hexdigest(), mode=mode)
        managed = loader = events = None
        if disabled:
            evidence["disabled_sha256"] = off_control(disabled, entry)
        if mode != "cp":
            events = base / "entries.jsonl"
            evidence["cli_sha256"] = sha256(cli.read_bytes()).hexdigest()
            if mode == "jit":
                output = run([cli, "--native", "run", entry], root,
                             dict(os.environ, RYUPY_TEST_CIL_ENTRIES=str(events)))
                managed = root / "__pycache__" / stem / "internal" / (stem + ".dll")
                evidence.update(audit_pe(managed, stem, root))
            else:
                sys.path.insert(0, str(HERE.parents[1]))
                from benchlib.artifact import verified_native
                build = root / "build"
                _, stderr = run([cli, "--native", "build", entry, "--onefile", "-o", build], root,
                                timeout=3600)
                binary = verified_native(build, SimpleNamespace(name=stem), stderr, mode="onefile")
                managed, = [Path(line.split("：", 1)[1]) for line in stderr.decode().splitlines()
                            if line.startswith("CIL 中间产物：")]
                evidence.update(audit_pe(managed, stem, build))
                dist = build / (stem + ".dist")
                require(dist.is_dir() and not any(
                    p.name.lower().startswith(("libpython", "cpython-provider", "ryupy.cpython"))
                    or p.suffix.lower() in (".py", ".pyc") for p in dist.rglob("*")),
                    "missing dist, source material or Python provider")
                moved = base / ("目录 " + stem)
                shutil.copytree(dist, moved)
                target = base / ("搬迁 " + stem)
                shutil.copy2(binary, target)
                evidence["onefile_sha256"] = sha256(target.read_bytes()).hexdigest()
                evidence["runtime_sha256"] = sha256((managed.parent / "RyuPy.Runtime.dll").read_bytes()).hexdigest()
                managed = managed.read_bytes()
                shutil.rmtree(root)
                require(not root.exists(), "input still present")
                env = {"PATH": "", "HOME": temp, "TMPDIR": temp, "LC_ALL": "C.UTF-8"}
                directory_events = base / "directory.jsonl"
                application = moved / stem
                directory_result = run([application], moved, dict(env, RYUPY_TEST_CIL_ENTRIES=str(directory_events)))
                require(directory_result == expected, ("standalone", directory_result, expected))
                directory_evidence, directory_events = collect(directory_events)
                directory_evidence["binary_sha256"] = sha256(application.read_bytes()).hexdigest()
                evidence["standalone"] = directory_evidence
                directory_loader = verify_clean_loader(application, expected, True) if check_loader else None
                save_evidence(destination, stem + "-standalone", expected, reference, directory_evidence,
                              directory_events, None, directory_loader)
                shutil.rmtree(moved)
                output = run([target], base, dict(env, RYUPY_TEST_CIL_ENTRIES=str(events)))
                if check_loader:
                    loader = verify_clean_loader(target, expected)
            require(output == expected, (output, expected))
            if mode == "jit":
                evidence["runtime_sha256"] = sha256((managed.parent / "RyuPy.Runtime.dll").read_bytes()).hexdigest()
                managed = managed.read_bytes()
            details, events = collect(events)
            evidence.update(details)
        save_evidence(destination, stem, expected, reference, evidence, events, managed, loader)
        print(mode, stem, sha256(expected[0]).hexdigest(), len(reference["cp_witnesses"]), evidence, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--disabled-cli", type=Path, help="ordinary CLI without the experimental feature")
    parser.add_argument("--mode", choices=("cp", "jit", "onefile"), default="cp")
    parser.add_argument("--evidence", type=Path, help="fresh output directory")
    parser.add_argument("--check-loader", action="store_true", help="additional glibc OneFile loader control")
    args = parser.parse_args()
    require(not args.check_loader or (sys.platform == "linux" and args.mode == "onefile"),
            "--check-loader requires glibc OneFile")
    require(not args.evidence or not args.evidence.exists(), "evidence directory already exists")
    require(sys.version_info[:3] == (3, 12, 13) and sys.flags.isolated and sys.flags.no_site
            and sys.flags.dont_write_bytecode, "use CPython 3.12.13 -IBS")
    if args.mode != "cp":
        require(args.cli, "requires CLI built with native-abc-views and CilEntryProbe=true")
    for fixture in ("coreviews_entry", "views"):
        case(args.mode, args.cli.resolve() if args.cli else None, args.archive, fixture, args.evidence,
             args.check_loader, args.disabled_cli.resolve() if args.disabled_cli else None)
