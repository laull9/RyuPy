"""仅 B：JIT 和搬迁 OneFile 的严格正例及明确范围外的对照；不写公共能力表。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path.cwd() / "tests"))
import run_projects_onefile as gate

TEMP = Path(os.environ["RUNNER_TEMP"]).resolve()
CASES = {
    "utf8_calls": ("25f458465c978fe7a1371f08432cd8cd99e76afa537972871caf5e8e13ec3f2c",
                   "a916072c20b71dac1d294e582a5c6a6ca90abcf97a502ce2b753edf1e7ac99e4"),
    "utf8_exclusions": ("5e38c9af529703bdd9f99835f2a4cc139ae85d0ccd4fd98500b9f22f90f7a52e",
                        "215206721b2f83380325d999bd9a65c8c8affaceebc372d0ce13ac331ce59472"),
}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def observed(path, arm):
    meta = json.loads((path / f"{arm}.json").read_text())
    require(meta["exit"] == 0 and not meta["failure"] and meta["raw_streams_complete"], meta)
    out, err = gate.streams(path, arm)
    require(out and not err, (arm, err[-400:]))
    return out


def compare_original():
    root = TEMP / "logs/B"
    one = root / "onefile/evidence"
    answer = observed(root, "cp")
    require(sha256(answer).hexdigest() == "dce030fec84918a0e07d8e99e89faf7fceb1961f46974095fe3630869ff9332e",
            "original CP output")
    for path, arm in ((one, "cp"), (root, "jit"), (one, "native")):
        require(observed(path, arm) == answer, arm)
    print("private B only: unchanged entry matched; NOT default or full Click compatibility")


def reference(entry, env, evidence):
    truth = []
    for version in ("3.9.25", "3.12.13"):
        python = TEMP / version / "bin/python"
        # 证据文件名前缀不用带点的解释器版本，以免 with_suffix 覆盖。
        arm = "cp39" if version == "3.9.25" else "cp312"
        gate.run_process([python, "-EBS", entry], entry.parent, env, evidence / arm, 30, evidence)
        truth.append(observed(evidence, arm))
    require(truth[0] == truth[1] and sha256(truth[0]).hexdigest() == CASES[entry.stem][1], "CPython truth")
    if entry.stem == "utf8_calls":
        return truth[0]
    # CPython 真正支持的其它编码、错误策略、搜索钩子及 firstline 均不能记作本次支持。
    def refused(label):
        return label + " private UTF-8 lookup: unresolved codec\n"
    custom = "Example / Unregistered+42"
    return (refused("646") + refused("latin-1") + refused("utf-8-sig") + refused(custom) +
            "register absent\n" + refused(custom) + "private UTF-8 prototype requires strict errors\nfirstline\n").encode()


def run(name):
    cli = gate.ROOT / "target/release/ryupy"
    env = {k: os.environ[k] for k in ("HOME", "PATH", "DOTNET_ROOT") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
    case = TEMP / "logs/utf8" / name
    evidence = case / "evidence"
    evidence.mkdir(parents=True)
    data = (HERE / (name + ".py")).read_bytes()
    digest = CASES[name][0]
    require(sha256(data).hexdigest() == digest, name)
    with tempfile.TemporaryDirectory(dir=case) as scratch:
        workspace = Path(scratch)
        entry = workspace / (name + ".py")
        entry.write_bytes(data)
        expected = reference(entry, env, evidence)
        require(gate.sha256(entry) == digest, "CP changed input")
        gate.run_process([cli, "--native", "run", entry], workspace, env, evidence / "jit", 120, evidence, check=False)
        require(gate.sha256(entry) == digest, "JIT changed input")
        runtime, = gate.ROOT.glob("target/release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll")
        dlls = list((workspace / "__pycache__" / name).rglob("RyuPy.Runtime.dll"))
        matched = bool(dlls) and all(gate.sha256(p) == gate.sha256(runtime) for p in dlls)
        row, binary = gate.build(cli, entry, [], workspace / "aot", evidence, env)
        require(binary is not None and gate.sha256(entry) == digest, row)
        gate.write_json(evidence / "identity.json", dict(row, entry=digest, jit_verified=matched,
                        runtime=gate.sha256(runtime), onefile=gate.sha256(binary)))
        gate.relocate(binary, workspace, evidence)
    require(matched, "wrong JIT runtime")
    for arm in ("jit", "native"):
        require(observed(evidence, arm) == expected, (name, arm))
        print(name, arm, sha256(expected).hexdigest(), "private" if name == "utf8_calls" else "excluded")


if __name__ == "__main__":
    require(gate.ROOT == TEMP / "B" and gate.host_rid() == "linux-x64", "private B required")
    if sys.argv[1:] == ["--original"]:
        compare_original()
    else:
        errors = []
        for key in CASES:
            try:
                run(key)
            except Exception as error:
                errors.append((key, repr(error)))
        require(not errors, errors)
