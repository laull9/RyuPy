"""整数单基布局独立门：原始包只记录其余拒绝，不改变固定二十项目分母。"""
import argparse
import collections
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
TESTS = HERE.parents[1]
sys.path.insert(0, str(TESTS))
import fetch_projects as fetch
import run_projects_onefile as gate
from benchlib.artifact import verified_managed

PROBE = TESTS / "projects/probes/strict_int"
UNKNOWN = "未知基类 `int`"
ENTRY = TESTS / "projects/entries/attrs_sample.py"
ORIGINAL = [
    ("类体内暂不支持：类体内暂不支持该语句", "803:9"),
    ("推导式暂不支持出现在此位置", "2793:13"),
    ("内建名称 `compile` 尚未实现", "317:16"),
    ("内建名称 `eval` 尚未实现", "318:5"),
]


def oracle(src, python, extra=()):
    result = subprocess.run([python, "-IBS", src, *extra], timeout=60, capture_output=True)
    assert not result.returncode and result.stdout and not result.stderr, result
    return result.stdout


def prepare(o):
    _, rows = gate.load_inputs(gate.ROOT)
    project, = [p for p in rows if p["id"] == "attrs"]
    assert len(rows) == 20 and gate.ROOT / "tests/projects" / project["entry"] == ENTRY
    assert gate.sha256(ENTRY) == "60d381f0618f73918588f70355992688335a039b2561afbe505f7902ef9411d5"
    store = o.evidence / "store"
    archive = store / "_dist/attrs-23.2.0.tar.gz"
    archive.parent.mkdir(parents=True)
    assert gate.sha256(o.archive) == "935dc3b529c262f6cf76e50877d35a4bd3c1de194fd41f47a2b7ae8f19971f30"
    shutil.copyfile(o.archive, archive)
    fetch.extract(archive, store / "attrs-23.2.0")
    _, roots = gate.audit_sources(gate.ROOT, store, [project])
    root, = roots
    differential = []
    for tag, python in (("39", o.cp39), ("312", sys.executable)):
        for name, params in (("attrs_oracle", (archive, ENTRY)), ("strict_int_trial", ()),
                             ("strict_int_source", (archive, o.evidence / ("cases" + tag)))):
            data = oracle(PROBE / (name + ".py"), python, params)
            (o.evidence / (name + tag)).write_bytes(data)
        pair = []
        for seed in ("0", "1"):
            log = o.evidence / f"shapes-{tag}-{seed}.json"
            result = subprocess.run([python, "-BS", HERE / "shapes.py", root, ENTRY, log],
                                    env=dict(LC_ALL="C.UTF-8", PYTHONHASHSEED=seed),
                                    capture_output=True, timeout=60, cwd=o.evidence)
            assert not result.returncode and result.stdout and not result.stderr, result
            differential.append(result.stdout)
            pair.append(json.loads(log.read_bytes()))
        delta = collections.Counter(x[1] for x, y in zip(*pair, strict=True) if x != y)
        assert delta == {"__hash__": 16}, delta
        print(tag, "73 对编译/执行；变更哈希种子后源码发生变化", delta, flush=True)
    assert len(set(differential)) == 1
    assert (o.evidence / "strict_int_source39").read_bytes() == (o.evidence / "strict_int_source312").read_bytes()
    return project, store, roots, differential[0]


def whole(o, project, store, roots, cp):
    proof = o.evidence / "original"
    proof.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / ENTRY.name
        shutil.copyfile(ENTRY, path)
        result = gate.run_process([o.cli, "--native", "run", "-I", *roots, path],
                                  Path(tmp), o.env, proof / "jit", 120, proof, check=False)
    assert not result["failure"] and result["exit"] == 1
    row = gate.run_case(o.cli, sys.executable, store, o.env, project,
                        {("attrs", "23.2.0"): "attrs-23.2.0.tar.gz"}, proof / "whole")
    assert row["status"] == "unsupported", row
    aot = proof / "whole/evidence"
    assert gate.streams(aot, "cp") == (cp, b"")
    gate.audit_sources(gate.ROOT, store, [project])
    expected = ([(UNKNOWN, "82:25")] if o.baseline else []) + ORIGINAL
    for stderr in (gate.streams(proof, "jit")[1], gate.streams(aot, "build")[1]):
        errors = re.findall(r"(?m)^\[E0100\] Error: (.+)\n[^\n]*?/attr/_make\.py:(\d+:\d+)", stderr.decode())
        print("原入口，非项目通过", errors, flush=True)
        assert errors == expected and len(gate.DIAGNOSTIC.findall(stderr)) == len(errors)


def check(o, src):
    cp = oracle(src, sys.executable)
    assert cp == oracle(src, o.cp39)
    label = src.stem
    # 旧试验要求固定 return 结构。本切编译真实函数，反转的返回值必须真正得到执行。
    reject = o.baseline and label != "shadow" or label.startswith("reject_") and label not in ("reject_reversed", "reject_new")
    proof = o.evidence / label
    proof.mkdir()
    (proof / "cp.stdout").write_bytes(cp)
    for pic in ("0", "1"):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            path = base / src.name
            shutil.copyfile(src, path)
            result = gate.run_process([o.cli, "--native", "run", path], base, dict(o.env, RYUPY_PIC=pic),
                                      proof / ("jit" + pic), 120, proof, check=False)
            out, err = gate.streams(proof, "jit" + pic)
            assert not result["failure"] and path.read_bytes() == src.read_bytes()
            if reject:
                assert result["exit"] == 1 and not out and err.startswith(("[E0100] Error: " + UNKNOWN).encode()), (label, err)
            else:
                assert result["exit"] == 0 and (out, err) == (cp, b""), (label, out, err[-1200:])
                dll = verified_managed(base / "__pycache__" / label, label)
                assert gate.sha256(dll.parent / "RyuPy.Runtime.dll") == o.runtime_sha
    if o.onefile and not reject and label in ("entry", "locked", "allocation"):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            path = base / src.name
            shutil.copyfile(src, path)
            row, binary = gate.build(o.cli, path, [], base / "build", proof, o.env)
            assert binary is not None, row
            intermediate, = [Path(line.split("：", 1)[1]) for line in gate.streams(proof, "build")[1].decode().splitlines()
                             if line.startswith("CIL 中间产物：")]
            assert intermediate.resolve().is_relative_to(base / "build") and intermediate.name == label + ".dll"
            assert gate.sha256(intermediate.parent / "RyuPy.Runtime.dll") == o.runtime_sha
            # relocate 在证据目录的同级创建搬迁和运行目录；每个用例必须独占该父目录。
            evidence = proof / "onefile"
            evidence.mkdir()
            result, streams = gate.relocate(binary, base, evidence)
            assert gate.execution_status(result, (cp, b""), streams) == "native"
    print(label, "明确拒绝" if reject else "双 PIC 一致", flush=True)


if __name__ == "__main__":
    assert __debug__ and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
    assert sys.version_info[:3] == (3, 12, 13) and sys.implementation.name == "cpython"
    parser = argparse.ArgumentParser()
    for flag in ("archive", "cp39", "cli", "runtime", "evidence"):
        parser.add_argument("--" + flag, type=lambda arg: Path(arg).resolve(), required=True)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--onefile", action="store_true")
    opts = parser.parse_args()
    opts.evidence.mkdir(parents=True)
    opts.runtime_sha = gate.sha256(opts.runtime / "RyuPy.Runtime.dll")
    print("基线" if opts.baseline else "候选", gate.sha256(opts.cli), opts.runtime_sha)
    opts.env = {k: os.environ[k] for k in ("HOME", "PATH", "DOTNET_ROOT", "TMPDIR") if k in os.environ}
    opts.env.update(LC_ALL="C.UTF-8", NO_COLOR="1")
    whole(opts, *prepare(opts))
    cases = sorted((opts.evidence / "cases312").glob("*.py"))
    assert len(cases) == 12
    for source in [HERE / "entry.py", HERE / "allocation.py", PROBE / "dispatch.py", *cases]:
        check(opts, source)
