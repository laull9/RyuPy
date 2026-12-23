"""独立诊断：两条原始正例、五条边界；不改 pending 和固定项目分母。"""
import os
from pathlib import Path
import sys
import tempfile

import run_projects_onefile as gate

ROOT = gate.ROOT
FIXTURES = ROOT / "tests/cases/callable_typing_cache"
POSITIVE = ("pending_ellipsis_metadata", "ellipsis_result")
MIXED = "typing.Callable argument conversion is not supported for this value"
PARAM = b"AttributeError: module 'typing' has no attribute 'ParamSpec'"
# CP 3.9 与 3.12 的 get_args 归一化确有分歧，不能用平台无关的伪造答案替代。
LIMITS = {
    "mixed_first": ("[[..., int], str]", MIXED, (True, False)),
    "mixed_last": ("[[int, ...], str]", MIXED, (False, False)),
    "nested": ("[[(int,)], str]", "typing ordinary alias parameter collection is not supported for this argument",
               (False, True)),
    "forward_call": ('[..., "ForwardResult()"]',
                     "ForwardRef expression is outside the supported ASCII type-reference syntax", (True, True)),
}
PARAM_CASE = "pending_parameter_expressions"


def source(name):
    if name in LIMITS:
        arg = LIMITS[name][0]
        return f"import typing as t\na = t.Callable{arg}\nprint(t.get_args(a) is a.__args__)\n".encode()
    return (FIXTURES / name / "entry.py").read_bytes()


def reject(result, streams, expected):
    # 必须是真实运行的确定错误；编译错误、信号、超时和多余输出不算拒绝。
    out, err = streams
    lines = err.splitlines()
    if (result["exit"] != 1 or result["failure"] or out or not lines or lines[-1] != expected
            or (len(lines) > 1 and lines[0] != b"Traceback (most recent call last):")):
        raise ValueError((result, out[:500], err[-500:]))


def oracle(name, commands, entry, cwd, env, evidence):
    samples = []
    for i, python in enumerate(commands):
        arm = ("cp39", "cp312")[i]
        run = gate.run_process([python, "-EBS", entry], cwd, env, evidence / arm, 30, evidence, check=False)
        streams = gate.streams(evidence, arm)
        if name == PARAM_CASE and not i:
            reject(run, streams, PARAM)
            continue
        if run["exit"] or run["failure"] or not streams[0] or streams[1]:
            raise ValueError((name, arm, run, streams))
        if name in LIMITS and streams[0] != f"{LIMITS[name][2][i]}\n".encode():
            raise ValueError((name, arm, streams))
        samples.append(streams)
    if name in POSITIVE and samples[0] != samples[1]:
        raise ValueError((name, samples))
    return samples[-1]


def check(name, cli, commands, env, case):
    evidence = case / "evidence"
    evidence.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=case) as temp:
        workspace = Path(temp)
        entry = workspace / "entry.py"
        data = source(name)
        entry.write_bytes(data)
        cp = oracle(name, commands, entry, workspace, env, evidence)
        jit = gate.run_process([cli, "--native", "run", entry], workspace, env,
                               evidence / "jit", 120, evidence, check=False)
        if entry.read_bytes() != data:
            raise ValueError("JIT changed input")
        # 两形态都必须生成、执行；即使 JIT 行为有误，也尽量保留单文件的结果。
        row, binary = gate.build(cli, entry, [], workspace / "aot", evidence, env)
        if binary is None or entry.read_bytes() != data:
            raise ValueError(row)
        native, streams = gate.relocate(binary, workspace, evidence)
    for arm, result, actual in (("jit", jit, gate.streams(evidence, "jit")), ("onefile", native, streams)):
        if name in POSITIVE:
            if result["failure"] or result["exit"] != 0 or actual != cp:
                raise ValueError((arm, result, actual[0][:500], actual[1][-500:]))
        else:
            error = PARAM if name == PARAM_CASE else ("NotImplementedError: " + LIMITS[name][1]).encode()
            reject(result, actual, error)
        print(name, arm, "matched" if name in POSITIVE else "unsupported (not a pass)", flush=True)


def main():
    commands = (Path(sys.argv[1]).resolve(), Path(sys.executable).resolve())
    output = Path(sys.argv[2]).resolve()
    if output.is_relative_to(ROOT) or gate.host_rid() != "linux-x64":
        raise ValueError("expected Linux x64 and fresh external output")
    output.mkdir()
    cli = ROOT / "target/release/ryupy"
    env = {k: os.environ[k] for k in ("HOME", "PATH", "DOTNET_ROOT") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
    failures = []
    for name in (*POSITIVE, *LIMITS, PARAM_CASE):
        try:
            check(name, cli, commands, env, output / name)
        except Exception as error:
            failures.append(name)
            print(name, repr(error), file=sys.stderr, flush=True)
    if failures:
        raise SystemExit(f"invalid controls: {failures}")


if __name__ == "__main__":
    main()
