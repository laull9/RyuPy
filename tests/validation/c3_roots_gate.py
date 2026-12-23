"""复用既有真实 ILC、产物和 loader 核查；使用独立双、三根类语义源。"""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

source, cli, py39, py312, runtime, proof = (Path(x).resolve(strict=True) for x in sys.argv[1:])
folder = source / "tests/validation/native/frozen_disjoint"
spec = importlib.util.spec_from_file_location("native_artifact_validation", folder / "aot.py")
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)
helper.STEM = "entry"
fixture = source / "tests/e2e/phase3/m3_11_ordinary_mi_root_mixins.py"
with tempfile.TemporaryDirectory(prefix="c3-") as temp:
    root = Path(temp)
    dest = root / "独立 搬迁"
    with tempfile.TemporaryDirectory(dir=root) as build_root:
        work = Path(build_root)
        entry = work / "entry.py"
        shutil.copyfile(fixture, entry)
        expected = helper.run([py312, "-IBS", entry], work)
        assert expected and helper.run([py39, "-IBS", entry], work) == expected
        assert helper.run([cli, "--native", "run", entry], work) == expected
        out = work / "out"
        p = subprocess.run([cli, "--native", "build", entry, "--onefile", "-o", out],
                           cwd=work, capture_output=True, timeout=1800)
        (proof / "build.stderr").write_bytes(p.stderr)
        assert p.returncode == 0, p.stderr[-3000:]
        exe = helper.inspect(out, "onefile", p.stderr, runtime, {"__main__"}, proof)
        exe.parent.rename(dest)
    assert not work.exists()
    scratch = root / "空"
    scratch.mkdir()
    env = dict(HOME=str(scratch), TMPDIR=str(scratch), PATH="", LC_ALL="C.UTF-8",
               PYTHONHOME="/invalid", PYTHONPATH="/invalid", DOTNET_ROOT="/invalid")
    actual = helper.run([dest / "entry"], scratch, env)
    assert actual == expected and not list(scratch.iterdir())
    trace = helper.loader(dest / "entry", (expected, b""), standalone=False)
    assert not any(bad in trace.lower() for bad in helper.DENY)
    assert trace.count(b"transferring control: ") == 2
    (proof / "loader.log").write_bytes(trace)
    (proof / "oracle.stdout").write_bytes(expected)
    (proof / "moved.stdout").write_bytes(actual)
    print("C3_ROOTS_ONEFILE_ACCEPTED", len(actual), helper.digest(actual))
