"""普通可变数据类直接子类：双 CP、双 PIC 与移除源码后的 Linux OneFile；不修改固定项目分母。"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TESTS))
import run_projects_onefile as gate


def run():
    p = argparse.ArgumentParser()
    for name in ("cli", "cp39", "evidence"):
        p.add_argument("--" + name, required=True, type=lambda v: Path(v).resolve())
    controls = p.add_mutually_exclusive_group()
    controls.add_argument("--baseline", action="store_true")
    controls.add_argument("--baseline-factory", action="store_true")
    opt = p.parse_args()
    assert sys.version_info[:3] == (3, 12, 13) and sys.implementation.name == "cpython"
    assert subprocess.check_output([opt.cp39, "-V"]).strip() == b"Python 3.9.25"
    env = {k: os.environ[k] for k in ("HOME", "PATH", "DOTNET_ROOT", "TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1")
    for label, paths in (
        ("same", [TESTS / "e2e/stdlib/dataclasses_plain_child.py"]),
        ("cross", [TESTS / "projects/plain_dataclass_parent" / f for f in ("main.py", "records.py")]),
    ):
        proof = opt.evidence / label / "evidence"
        proof.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            for path in paths:
                shutil.copy2(path, base / path.name)
            entry = base / paths[0].name
            arms = []
            for python in (opt.cp39, sys.executable):
                command = "import runpy,sys;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2],run_name='__main__')"
                result = subprocess.run([python, "-IBS", "-c", command, base, entry], cwd=base,
                                        env=env, capture_output=True, timeout=60)
                assert result.returncode == 0 and result.stdout and not result.stderr, result
                arms.append(result.stdout)
            assert arms[0] == arms[1]
            (proof / "cp.stdout").write_bytes(arms[0])
            for pic in ("0", "1"):
                tag = "jit" + pic
                status = gate.run_process([opt.cli, "--native", "run", "-I", base, entry],
                                          base, dict(env, RYUPY_PIC=pic), proof / tag, 120, proof, check=False)
                out, err = gate.streams(proof, tag)
                if opt.baseline_factory:
                    # 上一版在第一个带工厂的根定义处停下，之前的输出必须精确匹配两份参考。
                    lines = 12 if label == "same" else 4
                    prefix = b"".join(arms[0].splitlines(keepends=True)[:lines])
                    assert status["exit"] == 1 and out == prefix and out != arms[0], (label, status, out, err)
                    assert b"runtime bases currently require an ordinary user class" in err, (label, err)
                elif opt.baseline:
                    marker = "装饰后的异常类、dataclass" if label == "same" else "runtime bases currently require an ordinary user class"
                    assert status["exit"] != 0 and not out and marker.encode() in err, (label, status, out, err)
                else:
                    assert status["exit"] == 0 and (out, err) == (arms[0], b""), (label, status, out, err)
            if opt.baseline or opt.baseline_factory:
                continue
            row, binary = gate.build(opt.cli, entry, [base], base / "build", proof, env)
            assert binary is not None, (row, gate.streams(proof, "build")[1])
            result, streams = gate.relocate(binary, base, proof)
            assert gate.execution_status(result, (arms[0], b""), streams) == "native", (label, result, streams)
            print(label, "双参考、双 PIC 和独立搬迁 OneFile 一致", flush=True)


if __name__ == "__main__":
    run()
