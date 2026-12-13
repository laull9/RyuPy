"""冻结产品；用相同源码区分查找时序差异、编译诊断与运行错误。"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd().resolve()
sys.path.insert(0, str(ROOT / "tests"))
import run_projects_onefile as gate

REBIND = "old 0|old 1|old 2|arg|old 3|next 4|next 5"
PROP = "case 0|get|arg|old|case 1|get|arg|ValueError|case 2|get|KeyError"
EXPECTED = {
    "plain": REBIND,
    "shadow": REBIND,
    "missing": "AttributeError",
    "getattr": "look f|arg|old",
    "getattribute": "look f|arg|old",
    "descriptor": PROP,
    "module_target": "case 0|arg|old|case 1|AttributeError|case 2|arg|ValueError|case 3|arg|TypeError",
    "text": PROP,
    "containers": "arg|old|next|arg|old|next|arg|42|arg|True",
}
LATE = {
    "plain": REBIND.replace("old 3", "next 3"),
    "shadow": REBIND.replace("old 3", "next 3"),
    "missing": "arg|ValueError",
    "getattr": "arg|look f|old",
    "descriptor": "case 0|arg|get|next|case 1|arg|ValueError|case 2|arg|ValueError",
}
HIR = "[E0100] Error: 暂不支持自定义 __getattribute__"


def classify(result, streams, cp, name):
    out, err = streams
    if result["failure"] or result["exit"] is None or result["exit"] < 0:
        return "process-error"
    if result["exit"] != 0:
        return "runtime-error"
    if err or not out:
        return "bad-stream"
    if streams == cp:
        return "match"
    if name in LATE and out == (LATE[name].replace("|", "\n") + "\n").encode():
        return "late-lookup"
    return "unexpected-events"


def rejection(stderr):
    return "hir-getattribute" if gate.DIAGNOSTIC.findall(stderr) == [HIR.encode()] else "other-diagnostic"


def probe(cli, entry, env, evidence, workspace, digest, cp, runtime):
    # 先记录 JIT 是否进入执行阶段。无执行缓存时不能从空输出推断时序。
    jit = gate.run_process([cli, "--native", "run", entry], workspace, env,
                           evidence / "jit", 120, evidence, check=False)
    streams = gate.streams(evidence, "jit")
    cache = workspace / "__pycache__" / entry.stem
    dlls = list(cache.rglob("RyuPy.Runtime.dll"))
    status, detail = gate.build_status(jit, streams[1])
    if status == "unsupported" and not streams[0] and not dlls:
        jit_kind = rejection(streams[1])
    elif not dlls or any(gate.sha256(dll) != runtime for dll in dlls):
        jit_kind = "jit-unverified"
    else:
        jit_kind = classify(jit, streams, cp, entry.stem)
    row = {"jit": jit_kind, "jit_diagnostic": detail, "jit_cache_dlls": len(dlls)}
    if gate.sha256(entry) != digest:
        raise ValueError("JIT changed input")
    # 不复用 JIT 输入目录或缓存。OneFile 构建拒绝与部署执行分列。
    aot = workspace / "aot-src"
    aot.mkdir()
    source = aot / entry.name
    source.write_bytes(entry.read_bytes())
    if gate.sha256(source) != digest:
        raise ValueError("copy mismatch")
    build, binary = gate.build(cli, source, [], workspace / "artifacts", evidence, env)
    row["build"] = build
    if gate.sha256(source) != digest or gate.sha256(entry) != digest:
        raise ValueError("build changed input")
    if binary is None:
        row["onefile"] = (rejection(gate.streams(evidence, "build")[1]) if build["status"] == "unsupported"
                          and not gate.streams(evidence, "build")[0] else "build-error")
    else:
        row["binary"] = gate.sha256(binary)
        result, streams = gate.relocate(binary, workspace, evidence)
        if gate.sha256(evidence.parent / "搬迁 product" / binary.name) != row["binary"]:
            raise ValueError("deployed product changed")
        row["onefile"] = classify(result, streams, cp, entry.stem)
    return row


def check(name, expected, args, env, commands, cli, runtime):
    case = args.out / name
    evidence = case / "evidence"
    evidence.mkdir(parents=True)
    src = HERE / (name + ".py")
    digest = gate.sha256(src)
    with tempfile.TemporaryDirectory(dir=case) as tmp:
        workspace = Path(tmp)
        entry = workspace / src.name
        entry.write_bytes(src.read_bytes())
        cp = ((expected.replace("|", "\n") + "\n").encode(), b"")
        for arm, python in zip(("cp39", "cp312"), commands, strict=True):
            gate.run_process([python, "-EBS", entry], workspace, env, evidence / arm, 30, evidence)
            if gate.streams(evidence, arm) != cp or gate.sha256(entry) != digest:
                raise ValueError(f"{arm} oracle or input mismatch")
        row = {"source": digest, "expected": expected}
        if not args.oracle_only:
            row.update(probe(cli, entry, env, evidence, workspace, digest, cp, runtime))
        if gate.sha256(src) != digest:
            raise ValueError("fixture changed")
    gate.write_json(evidence / "summary.json", row)
    return row


def acceptable(name, outcome):
    # 仅诊断完成门：探针的差异必须显式计数，不等价于语义已修复。
    if name == "getattribute":
        return outcome == "hir-getattribute"
    if name not in LATE:
        return outcome == "match"
    return outcome in {"match", "late-lookup"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cp39", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--oracle-only", action="store_true")
    args = parser.parse_args()
    args.out = args.out.resolve()
    if gate.ROOT != ROOT or args.out.is_relative_to(ROOT) or gate.host_rid() != "linux-x64":
        raise ValueError("expected frozen Linux x64 checkout and fresh external output")
    args.out.mkdir()
    env = {k: os.environ[k] for k in ("HOME", "PATH", "DOTNET_ROOT") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
    commands = (args.cp39.resolve(), Path(sys.executable).resolve())
    for exe, version in zip(commands, ("3.9.25", "3.12.13"), strict=True):
        value = subprocess.check_output([exe, "-IS", "-c",
                                         "import platform as p;print(p.python_implementation(),p.python_version())"],
                                        env=env)
        if value != f"CPython {version}\n".encode():
            raise ValueError("oracle version")
    cli = ROOT / "target/release/ryupy"
    runtime = None
    report = {"oracle_only": args.oracle_only, "driver": gate.sha256(Path(__file__)),
              "python": [gate.sha256(p) for p in commands], "cases": {}}
    if not args.oracle_only:
        dll, = ROOT.glob("target/release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll")
        runtime = gate.sha256(dll)
        report.update(cli=gate.sha256(cli), runtime=runtime, base=os.environ["BASE"], trial=os.environ["GITHUB_SHA"])
    failed = []
    differences = []
    for name, expected in EXPECTED.items():
        try:
            row = check(name, expected, args, env, commands, cli, runtime)
            if not args.oracle_only:
                for mode in ("jit", "onefile"):
                    if not acceptable(name, row[mode]):
                        failed.append((name, mode, row[mode]))
                    if row[mode] in ("late-lookup", "unexpected-events"):
                        differences.append((name, mode))
        except Exception as error:
            failed.append((name, "exception", str(error)[:500]))
            row = {"error": str(error)[:500]}
        report["cases"][name] = row
        print(name, row, flush=True)
        gate.write_json(args.out / "report.json", dict(report, failed=failed, event_differences=differences))
    print("event differences (NOT parity):", differences, flush=True)
    if failed:
        raise SystemExit(failed)


if __name__ == "__main__":
    main()
