"""在同一组输入上比较缓存启停、真实持久化 PE 及删除输入后搬迁的原生可执行文件。"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from aot.bound_method_value.gate import native, package


def run_cases(here, cases, compare):
    parser = argparse.ArgumentParser()
    for name in ("cp39", "cli", "evidence", "archive"):
        parser.add_argument("--" + name, type=lambda value: Path(value).resolve(), required=True)
    parser.add_argument("--stock", action="store_true")
    o = parser.parse_args()
    assert sys.version_info[:3] == (3, 12, 13)
    assert subprocess.check_output([o.cp39, "-V"]).strip() == b"Python 3.9.25"
    env = {k: os.environ[k] for k in ("PATH", "HOME", "DOTNET_ROOT", "TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1")

    for case in cases(o.stock):
        proof = o.evidence / case / "evidence"
        proof.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "main.py"
            shutil.copyfile(here / (case + ".py"), source)
            if case == "consumer":
                package(o.archive, root)
            runner = "import runpy,sys; sys.path.insert(0,sys.argv[1]); runpy.run_path(sys.argv[2],run_name='__main__')"
            a, b = [subprocess.run([exe, "-IBS", "-c", runner, root, source], cwd=root, env=env,
                                   capture_output=True, timeout=60) for exe in (sys.executable, o.cp39)]
            assert a.returncode == b.returncode == 0 and a.stdout == b.stdout and a.stdout and not (a.stderr or b.stderr)
            (proof / "cp39.stdout").write_bytes(b.stdout)
            (proof / "cp312.stdout").write_bytes(a.stdout)

            def invoke(arm, cmd, cwd, settings):
                row = native.run_process(cmd, cwd, settings, proof / arm, 120, proof, check=False)
                out, err = native.streams(proof, arm)
                assert not row["failure"] and row["exit"] == 0 and not err, (case, arm, row, err)
                return out

            cli_out = invoke("cli", [o.cli, "run", source], root, env)
            off = invoke("pic0", [o.cli, "--native", "run", source], root, dict(env, RYUPY_PIC="0"))
            on = invoke("pic1", [o.cli, "--native", "run", source], root, dict(env, RYUPY_PIC="1"))
            verdict = compare(case, o.stock, a.stdout, off, on)
            assert cli_out == on

            result = native.run_process([o.cli, "--native", "build", source, "-o", root / "PE"], root, env,
                                        proof / "pemade", 120, proof, check=False)
            assert not result["failure"] and result["exit"] == 0, (case, result, native.streams(proof, "pemade"))
            pe = root / "PE" / "internal" / "main.dll"
            assert pe.read_bytes()[:2] == b"MZ" and not list(pe.parent.glob("*CPython*"))
            if case == "main":
                dest = o.evidence / "assembly"
                dest.mkdir()
                for dep in pe.parent.glob("*.dll"):
                    if dep != pe: shutil.copy2(dep, dest / dep.name)
            assert invoke("pe", [shutil.which("dotnet"), pe], proof, env) == on
            build, one = native.build(o.cli, source, [], root / "build", proof, env)
            assert one is not None, (case, build)
            row, streams = native.relocate(one, root, proof)
            assert not row["failure"] and row["exit"] == 0 and streams == (on, b""), (case, row, streams)
            print(case, "双 CP/双 PIC/CLI/实际 PE/删源 OneFile",
                  verdict or ("验证旧边界" if o.stock else "对齐"), len(on), "字节", flush=True)


def compare_cache(case, stock, expected, off, on):
    assert off == expected
    if not stock:
        assert on == expected
    elif case == "main":
        assert on != expected and b"[('server', 7), ('b', 7), ('a', 7), ('b', 7)]" in on
        assert b"property ['x', 'x', 'x', 'y', 'y', 'y'] [1]" in on
    else:
        assert on != expected and b"query [1, 'wrong-owner', 'wrong-owner', 'wrong-owner']" in on


if __name__ == "__main__":
    run_cases(HERE, lambda _: ("main", "consumer"), compare_cache)
