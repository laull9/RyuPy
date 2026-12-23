"""Linux x64：固定双 CP 同轮逐字比较，真实原生 JIT 与仅公开入口搬迁。"""
import os
from pathlib import Path
import shutil
import sys
import tempfile

TESTS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TESTS))
import run_projects_onefile as gate

SOURCE = Path(__file__).resolve().parent / "case"
DIGEST = {
    "main.py": "6e15f9c97aa034d57fe3bade6529f4f297d09953cbfa844a20e59dfc10df9ecf",
    "canopy/__init__.py": "c9052532798803492c76d77df3026c5dc24f1309b4c29c9fb9646f2682f7e5ba",
    "canopy/branch.py": "b780f1e9d5d4215fbc0301617dcbe36f369fac072755377e601de72214d63878",
}


def verify(root):
    for name, digest in DIGEST.items():
        if gate.sha256(root / name) != digest:
            raise ValueError("输入改变：" + name)


def oracle(cp39, source, evidence):
    expected = None
    for label, executable, version in (("cp39", cp39, "3.9.25"), ("cp312", sys.executable, "3.12.13")):
        python = Path(executable).resolve(strict=True)
        env = {"LC_ALL": "C.UTF-8", "PATH": ""}
        gate.run_process([python, "-IBS", "-c",
                          "import sys; print(sys.implementation.name, sys.version.split()[0])"],
                         source.parent, env, evidence / (label + "-version"), 30, evidence)
        if gate.streams(evidence, label + "-version") != (("cpython " + version + "\n").encode(), b""):
            raise ValueError("解释器版本不符")
        gate.run_process([python, "-EBS", source], source.parent, env, evidence / label, 30, evidence)
        actual = gate.streams(evidence, label)
        if not actual[0] or actual[1] or (expected is not None and actual != expected):
            raise ValueError("双 CP 输出不符")
        expected = actual
    return expected


def main(cp39, directory):
    if directory.is_relative_to(gate.ROOT) or gate.host_rid() != "linux-x64":
        raise ValueError("需要仓外独占目录及 Linux x64")
    directory.mkdir()
    evidence = directory / "evidence"
    evidence.mkdir()
    cli = gate.ROOT / "target/release/ryupy"
    env = {k: os.environ[k] for k in ("PATH", "HOME", "DOTNET_ROOT") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        root = Path(tmp)
        for name in DIGEST:
            (root / name).parent.mkdir(exist_ok=True)
            shutil.copyfile(SOURCE / name, root / name)
        source = root / "main.py"
        verify(root)
        expected = oracle(cp39, source, evidence)
        jit = gate.run_process([cli, "--native", "run", source], root, env, evidence / "jit",
                               180, evidence, check=False)
        verify(root)
        row, binary = gate.build(cli, source, [], root / "out", evidence, env)
        verify(root)
        if binary is None:
            raise ValueError(row)
        digest = gate.sha256(binary)
        native, moved = gate.relocate(binary, root, evidence)
        if gate.sha256(directory / "搬迁 product" / binary.name) != digest:
            raise ValueError("搬迁前后哈希不符")
        gate.write_json(evidence / "identity.json", dict(row, cli=gate.sha256(cli), source=DIGEST,
                        elf=digest, oracle=gate.sha256(evidence / "cp312.stdout")))
    for label, result, streams in (("jit", jit, gate.streams(evidence, "jit")), ("onefile", native, moved)):
        if result["exit"] != 0 or result["failure"] or not result["raw_streams_complete"] or streams != expected:
            raise ValueError((label, result, streams))
        print(label, len(expected[0]), gate.sha256(evidence / "cp312.stdout"))


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]).resolve())
