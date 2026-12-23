"""双版本 CPython 为独立预言；原生 JIT 对齐 CPython 3.12，根布局和派生完整门分别记录。"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
CASES = {
    "common": "1f04db078f3a8522adaf686e1f24fc5f0440df6f2caf08b7bce45acba351ad4a",
    "effects": "5529a5a9a11b3458fea2c30fce8a4f77ffd942993ed97df46410a5ff65c7c0b2",
    "subclass": "31df863c848e396b081794a517e993e63cc2f37e405412881e6c359681c87851",
    "version": "4959734bda108598bbd36b7c318453da85887e8b24958d3544e290429b17c566",
    "m3_7_integer_roots": "aeec375f11afc7eae1cb24b2c2af00ef8d80347f15567daa82033de4af289d53",
}
MISSING = b"TypeError from_bytes() missing required argument 'byteorder' (pos 2)\n"
V39 = MISSING * 2 + b"TypeError from_bytes() takes exactly 2 positional arguments (3 given)\n" + MISSING
V312 = (b"255\n-1\nTypeError from_bytes() takes at most 2 positional arguments (3 given)\n"
        b"TypeError 'bad' is an invalid keyword argument for from_bytes()\n")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def execute(command, cwd, env, evidence, tag):
    result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, timeout=180)
    (evidence / (tag + ".stdout")).write_bytes(result.stdout)
    (evidence / (tag + ".stderr")).write_bytes(result.stderr)
    (evidence / (tag + ".exit")).write_text(str(result.returncode))
    if result.returncode or not result.stdout or result.stderr:
        raise ValueError((evidence.name, tag, result.returncode, result.stderr[:512]))
    return result.stdout


def check_managed(pe, expected_runtime):
    dependencies = pe.parent
    if (pe.is_symlink() or sha((dependencies / "RyuPy.Runtime.dll").read_bytes()) != expected_runtime
            or any(p.name in {"RyuPy.CPython.dll", "cpython-provider.json"}
                   or p.name.startswith("libpython") for p in dependencies.rglob("*"))):
        raise ValueError((pe.name, "runtime mismatch or forbidden CPython bridge"))
    return sha(pe.read_bytes())


def onefile(cli, env, evidence, name, data, expected, dll):
    import runpy
    import run_projects_onefile as gate
    loader = runpy.run_path(str(HERE.parent / "ordinary_mi/view_gate.py"))["verify_clean_loader"]
    # 独立构建根，绝不复用 JIT 的源码目录或其他用例的搬迁目录。
    proof = evidence / "onefile"
    proof.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        entry = root / name
        entry.write_bytes(data)
        build = root / "build"
        row, binary = gate.build(cli, entry, [], build, proof, env)
        if binary is None or entry.read_bytes() != data:
            raise ValueError((name, "build failed or source changed", row))
        stderr = gate.streams(proof, "build")[1].decode()
        pe, = [Path(line.split("：", 1)[1]) for line in stderr.splitlines()
               if line.startswith("CIL 中间产物：")]
        if pe.name != entry.stem + ".dll" or not pe.resolve().is_relative_to(build.resolve()):
            raise ValueError(pe)
        record = {"pe": check_managed(pe, dll), "elf": gate.sha256(binary), "runtime": dll}
        # 复用冻结矩阵的独占交付协议：移除临时源码、构建目录及私有发布树，再清环境运行。
        result, streams = gate.relocate(binary, root, proof)
        moved = evidence / "搬迁 product" / binary.name
        if (result["failure"] or result["exit"] != 0 or streams != (expected, b"")
                or root.exists() or gate.sha256(moved) != record["elf"]):
            raise ValueError((name, result))
        (proof / "loader.log").write_bytes(loader(moved, streams))
        (proof / "identity.json").write_text(json.dumps(record, indent=2))
        print(name, "OneFile", record, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cp39", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--oracle-only", action="store_true")
    modes.add_argument("--cli", type=Path)
    parser.add_argument("--runtime", type=Path)
    parser.add_argument("--roots-only", action="store_true")
    parser.add_argument("--onefile", action="store_true")
    parser.add_argument("--developer-overlay", action="store_true")
    opts = parser.parse_args()
    if opts.onefile and (not opts.cli or opts.developer_overlay):
        parser.error("OneFile requires the CLI and its embedded Runtime")
    if opts.developer_overlay and not opts.cli:
        parser.error("an overlay requires a real CLI")
    if "RYUPY_RUNTIME_DIR" in os.environ:
        parser.error("unset RYUPY_RUNTIME_DIR; developer overlays must be explicit")
    if opts.roots_only and not opts.cli:
        parser.error("--roots-only requires a real CLI and Runtime")
    if bool(opts.cli) != bool(opts.runtime):
        parser.error("--cli and --runtime must appear together")
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
            and sys.version_info[:3] == (3, 12, 13) and sys.implementation.name == "cpython"):
        parser.error("run this script with CPython 3.12.13 -IBS")
    opts.evidence = opts.evidence.resolve()
    opts.evidence.mkdir(parents=True)
    env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "DOTNET_ROOT", "NUGET_PACKAGES") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1")
    cp39 = opts.cp39.resolve(strict=True)
    probe = "import sys; print(sys.implementation.name, *sys.version_info[:3])"
    version = execute([cp39, "-IBS", "-c", probe], HERE, env, opts.evidence, "version39")
    if version != b"cpython 3 9 25\n":
        raise ValueError(version)
    if opts.cli:
        sys.path.insert(0, str(HERE.parents[1]))
        from benchlib.artifact import verified_managed
        cli = opts.cli.resolve(strict=True)
        runtime = opts.runtime.resolve(strict=True)
        dll = sha((runtime / "RyuPy.Runtime.dll").read_bytes())
        if opts.developer_overlay:
            print("local developer overlay; not an embedded Runtime test", flush=True)
        print("JIT roots only" if opts.roots_only else "JIT including subclass", sha(cli.read_bytes()), "Runtime", dll, flush=True)
    else:
        print("oracle-only: JIT and AOT not run", flush=True)
    for label, digest in CASES.items():
        evidence = opts.evidence / label
        evidence.mkdir()
        with tempfile.TemporaryDirectory() as td:
            cwd = Path(td)
            entry = cwd / (label + ".py")
            source = HERE.parents[1] / "e2e/phase3" if label == "m3_7_integer_roots" else HERE
            data = (source / entry.name).read_bytes()
            entry.write_bytes(data)
            older = execute([cp39, "-IBS", entry], cwd, env, evidence, "cp39")
            expected = execute([sys.executable, "-IBS", entry], cwd, env, evidence, "cp312")
            if sha(expected) != digest:
                raise ValueError((label, "incomplete reference"))
            if label == "version":
                if (older, expected) != (V39, V312):
                    raise ValueError((older, expected))
            elif older != expected:
                raise ValueError((label, "CPython versions differ"))
            if opts.cli and opts.roots_only and label == "subclass":
                print("subclass: oracle only; not tested on roots-only Runtime", flush=True)
                continue
            if opts.cli:
                run_env = dict(env, RYUPY_RUNTIME_DIR=str(runtime)) if opts.developer_overlay else env
                jit = execute([cli, "--native", "run", entry], cwd, run_env, evidence, "jit")
                pe = verified_managed(cwd / "__pycache__" / label, label)
                identity = {"source": sha(data), "cli": sha(cli.read_bytes()), "runtime": dll,
                            "pe": check_managed(pe, dll), "developer_overlay": opts.developer_overlay}
                (evidence / "identity.json").write_text(json.dumps(identity, indent=2))
                if jit != expected:
                    raise ValueError((label, "JIT output mismatch"))
            if entry.read_bytes() != data:
                raise ValueError((label, "source changed"))
            print(label, "source", sha(data), "cp39", sha(older), "cp312", sha(expected), flush=True)
        if opts.onefile and label in ({"common", "effects"} if opts.roots_only else {"subclass"}):
            onefile(cli, env, evidence, entry.name, data, expected, dll)


if __name__ == "__main__":
    main()
