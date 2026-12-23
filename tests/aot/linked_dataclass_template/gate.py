"""硬编译模块跨界模板：双支持版本 oracle、3.9 版本负例及来源失效后的保守拒绝。"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import run_projects_onefile as gate


def main():
    p = argparse.ArgumentParser()
    for k in ("cli", "cp39", "cp310", "evidence"):
        p.add_argument("--" + k, required=True, type=lambda x: Path(x).resolve())
    p.add_argument("--stock", action="store_true")
    o = p.parse_args()
    assert sys.version_info[:3] == (3, 12, 13)
    env = {k: os.environ[k] for k in ("HOME", "PATH", "DOTNET_ROOT", "TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1")
    assert subprocess.check_output([o.cp39, "-V"]).strip() == b"Python 3.9.25"
    assert subprocess.check_output([o.cp310, "-V"]).strip() == b"Python 3.10.19"
    reject = {
        "wrong_owner": ("imported base provenance [] []", "True ['body', ('hook', 'Receipt', 'body-value')]"),
        "stale_receiver": ("stale imported template ['body', ('hook', 'Receipt', 'body-value')]", "False 8"),
        "rebound": ("stale imported template ['changed'] []", "True"),
    }
    for name in (("main",) if o.stock else ("main", *reject)):
        proof = o.evidence / name / "evidence"
        proof.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for src in (HERE / "src").glob("*.py"):
                shutil.copy2(src, root / src.name)
            entry = root / (name + ".py")
            args = ["-IBS", "-c", "import runpy,sys;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2],run_name='__main__')", root, entry]
            oracle = subprocess.run([sys.executable, *args], cwd=root, env=env, capture_output=True, timeout=60)
            alt = subprocess.run([o.cp310, *args], cwd=root, env=env, capture_output=True, timeout=60)
            assert (oracle.returncode, oracle.stdout, oracle.stderr) == (0, alt.stdout, b"")
            assert alt.returncode == 0 and not alt.stderr and oracle.stdout
            if name == "main":
                old = subprocess.run([o.cp39, *args], cwd=root, env=env, capture_output=True, timeout=60)
                assert old.returncode == 1 and not old.stdout and b"unexpected keyword argument 'slots'" in old.stderr
            (proof / "cp.stdout").write_bytes(oracle.stdout)
            expected = None
            for pic in ("0", "1"):
                tag = "jit" + pic
                row = gate.run_process([o.cli, "--native", "run", entry], root, dict(env, RYUPY_PIC=pic),
                                       proof / tag, 120, proof, check=False)
                out, err = gate.streams(proof, tag)
                if o.stock:
                    assert row["exit"] == 1 and not out and b"runtime bases currently require an ordinary user class" in err, (name,row,out,err)
                    continue
                assert not row["failure"] and row["exit"] == 0 and not err, (name,row,out,err)
                if name == "main":
                    assert out == oracle.stdout, (out, oracle.stdout)
                else:
                    suffix, final = reject[name]
                    assert ("unsupported native dataclass template " + suffix).encode() in out.splitlines()
                    assert out.splitlines()[-1] == final.encode() and out != oracle.stdout
                if expected is not None:
                    assert out == expected
                expected = out
            if o.stock:
                continue
            row, binary = gate.build(o.cli, entry, [], root / "build", proof, env)
            assert binary is not None, (name,row,gate.streams(proof, "build")[1])
            result, streams = gate.relocate(binary, root, proof)
            assert result["exit"] == 0 and not result["failure"] and streams == (expected, b""), (name,result,streams)
            print(name, "双PIC与搬迁OneFile", "双CP一致" if name == "main" else "只核保守拒绝", flush=True)


if __name__ == "__main__":
    main()
