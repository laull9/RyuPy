"""非文件规格独立 JIT 门。产品参考 3.12.13；3.9.25 只比较交集、锁定已知差异。"""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
CASES = ("smoke", "active", "contrast", "file_boundary", "protocol", "retry")
V39 = b"None ['filename']\n'pinned' ['filename']\n'' ['filename']\n"
V312 = b"'in-memory' ['origin']\n'pinned' []\n'' ['filename']\n"
LOAD = "import runpy,sys;sys.path.insert(0,'.');runpy.run_path(sys.argv[1],run_name='__main__')"
DENY = ("libpython", "ryupy.cpython", "ryupy-cpython", "cpython-provider")


def require(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def execute(cmd, cwd, proof, stage, env=None):
    result = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=120)
    (proof / (stage + ".exit")).write_text(str(result.returncode))
    (proof / (stage + ".stdout")).write_bytes(result.stdout)
    (proof / (stage + ".stderr")).write_bytes(result.stderr)
    require(result.returncode == 0 and result.stdout and not result.stderr,
            (stage, result.returncode, result.stderr[-600:]))
    return result.stdout


def oracle(case, entry, proof, cp39):
    def run(py, tag):
        cmd = [py, "-IBS", "-c", LOAD, str(entry)]
        return execute(cmd, entry.parent, proof, tag)

    left = run(cp39, "cp39")
    right = run(sys.executable, "cp312")
    if case == "contrast":
        require((left, right) == (V39, V312), "版本差异被隐藏")
    elif case == "protocol":
        require(left != right and b"origin-failure ImportError origin" in right
                and b"origin-failure True True" in left, "没有保留 _ORIGIN 差异")
    else:
        require(left == right, "两版共有行为不符")
    if case == "file_boundary":
        require(right == b"file ['check', 'check', 'check', 'locate']\n", "CP 没有进入文件协议")
        return b"refusal ['check']\n", None

    # 只有两个共同源入口做函数归属。其它用例只做公开行为差分，不以匿名帧推算覆盖率。
    if case not in ("smoke", "active"):
        return right, None
    trace = proof / "cp-profile.json"
    sample = execute([sys.executable, "-IBS", HERE / "profile_calls.py", entry, trace],
                     entry.parent, proof, "profile")
    require(sample == right, "监测改变基准输出")
    rows = []
    tree = ast.parse(entry.read_bytes())
    for name, first, count in json.loads(trace.read_text()):
        func, = [f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)
                 and min([f.lineno] + [d.lineno for d in f.decorator_list]) == first]
        require(func.name == name.rsplit(".", 1)[-1], name)
        rows.append(dict(module="__main__", file=entry.name, qualname=name, first_line=first,
                         definition=func.lineno, end=func.end_lineno, calls=count))
    counts = {row["qualname"]: row["calls"] for row in rows}
    target = ({"Memory.is_package": 2} if case == "smoke" else
              {"Memory.get_filename": 3, "Memory.is_package": 6, "Memory.identify": 2, "seen": 14})
    require(counts == target, counts)
    return right, dict(cp_modules=["__main__"], cp_witnesses=rows)


def product(case, entry, root, proof, expected, reference, args, identity):
    sys.path.insert(0, str(HERE.parents[1]))
    from benchlib.artifact import verified_managed
    from native_evidence import snapshot

    work = entry.parent
    stem = entry.stem
    # 只有 retry 读取子模块正在初始化的真实 globals 字典，显式选择既有实例模式，
    # 不改变其源码或自动回退；其余入口均为普通 --native。
    options = ["--native"]
    if case == "retry":
        options += ["--instance-module", "pkg.child", "--instance-direct-globals"]
    identity["cli_options"] = options
    actual = execute([args.cli, *options, "run", entry], work, proof, "jit")
    require(identity["sources"] == {rel: sha(work / rel) for rel in identity["sources"]}, "构建改写输入")
    require(actual == expected, "原地 JIT 输出不符")
    bundle = work / "__pycache__" / stem
    marker = bundle / "internal/.ryupy-layout.json"
    require(marker.is_file(), "不是规范 JIT 布局")
    pe = verified_managed(bundle, stem)
    files, _ = snapshot(bundle)
    require(not any(Path(name).name.lower().startswith(DENY) or name.lower().endswith((".py", ".pyc"))
                    for name in files), "发现 CPython 或源码载荷")
    runtime = pe.with_name("RyuPy.Runtime.dll")
    require(sha(runtime) == sha(args.runtime), "不是同一编译器内嵌 Runtime")
    identity.update(runtime=sha(runtime), cli=sha(args.cli), pe=sha(pe), layout=sha(marker), files=files)
    target = root / "移 位"
    shutil.move(bundle, target)
    shutil.rmtree(work)
    require(not work.exists() and snapshot(target)[0] == files, "搬迁或源码移除失败")
    require(sha(verified_managed(target, stem)) == identity["pe"], "搬迁 PE 改变")
    events = proof / "entries.jsonl"
    env = dict(HOME=str(root), TMPDIR=str(root), PATH="", LC_ALL="C.UTF-8",
               DOTNET_ROOT=os.environ["DOTNET_ROOT"], DOTNET_MULTILEVEL_LOOKUP="0",
               RYUPY_TEST_CIL_ENTRIES=str(events), LD_DEBUG="libs,files",
               LD_DEBUG_OUTPUT=str(proof / "loader"))
    got = execute([target / stem], root, proof, "moved", env)
    require(got == expected and snapshot(target)[0] == files, "搬迁执行不一致")
    logs = b"".join(p.read_bytes() for p in sorted(proof.glob("loader.*")))
    require(b"transferring control:" in logs and b"libcoreclr.so" in logs and
            not any(t.encode() in logs.lower() for t in DENY), "缺少 CLR 或意外解释器加载")
    require(events.exists() == args.probe, "运行时插桩状态不符")
    if args.probe and reference is not None:
        receipts = runpy.run_path(str(HERE.parent / "ordinary_mi/view_gate.py"))["receipts"]
        measured = receipts(events, stem, reference)
        require(not measured["cil_unknown"] and len(events.read_text().splitlines())
                == 1 + measured["cil_witness_entries"], measured)
        identity.update(reference=reference, measured=measured)
    identity.update(moved=True, loader_sha256=hashlib.sha256(logs).hexdigest(), probe=args.probe)


def check(case, args):
    proof = args.evidence / case
    proof.mkdir()
    with tempfile.TemporaryDirectory() as base:
        root = Path(base)
        work = root / "source"
        work.mkdir()
        sources = [Path(case + ".py")] if case != "retry" else [
            Path("entry.py"), Path("pkg/__init__.py"), Path("pkg/child.py")]
        for rel in sources:
            (work / rel).parent.mkdir(exist_ok=True)
            shutil.copyfile((HERE / case if case == "retry" else HERE) / rel, work / rel)
        before = {str(rel): sha(work / rel) for rel in sources}
        entry = work / sources[0]
        expected, reference = oracle(case, entry, proof, args.cp39)
        identity = dict(sources=before, cp39=sha(proof / "cp39.stdout"), cp312=sha(proof / "cp312.stdout"),
                        file_refusal=case == "file_boundary", reference=reference, moved=False)
        require(before == {str(rel): sha(work / rel) for rel in sources}, "输入改变")
        try:
            if args.cli:
                product(case, entry, root, proof, expected, reference, args, identity)
            print("通过", case, "原生 JIT 搬迁" if args.cli else "仅 CP", flush=True)
        finally:
            (proof / "receipt.json").write_text(json.dumps(identity, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--cp39", type=Path, required=True)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--runtime", type=Path)
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()
    require(args.evidence.is_absolute() and args.cp39.is_absolute(), "需绝对路径")
    require(bool(args.runtime) == bool(args.cli) and (not args.probe or args.cli), "缺少 CLI 或 Runtime")
    require(not any(k.startswith("RYUPY_") for k in os.environ), "运行环境必须无本地覆盖")
    args.evidence.mkdir()
    for py, version in [(sys.executable, "3.12.13"), (args.cp39, "3.9.25")]:
        raw = subprocess.check_output([py, "-IBS", "-c",
            "import sys; print(sys.implementation.name,*sys.version_info[:3],sep='.')"])
        require(raw.decode().strip() == "cpython." + version, version)
    failures = {}
    for case in CASES:
        try:
            check(case, args)
        except Exception as exc:
            failures[case] = repr(exc)
    require(not failures, failures)


if __name__ == "__main__":
    main()
