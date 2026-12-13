"""每组独立空缓存，核对内嵌 DLL、JIT 装载路径、ILC 输入和移走后的真实产物。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from types import SimpleNamespace


def digest(path):
    assert path.is_file() and not path.is_symlink(), path
    return sha256(path.read_bytes()).hexdigest()


def prove(arm, cli, data, want, helpers):
    out, run, match = (helpers[key] for key in ("OUT", "invoke", "match"))
    name = arm + "-dispatch"
    driver, = (cli.parent / "build").glob("ryupy-driver-*/out/runtime_payload.rs")
    runtime = driver.parent / "dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
    bundle, = re.findall(r'const BUNDLE_ID: &str = "([^"/]+)"', driver.read_text())
    assert runtime.read_bytes() in cli.read_bytes()
    record = dict(compiler=digest(cli), payload=digest(runtime), bundle=bundle,
                  source=sha256(data).hexdigest())
    evidence = out / (name + ".json")
    cache = out.parent / ("cache-" + arm)
    cache.mkdir()
    assert not os.environ.get("RYUPY_RUNTIME_DIR")
    os.environ["XDG_CACHE_HOME"] = str(cache)
    root = cache / "ryupy/runtime" / bundle
    with tempfile.TemporaryDirectory(dir=out.parent) as folder:
        work = Path(folder)
        entry = work / "sample.py"
        entry.write_bytes(data)
        trace = work / "dotnet.trace"
        env = dict(os.environ, DOTNET_HOST_TRACE="1", DOTNET_HOST_TRACEFILE=str(trace))
        jit = run(name + "-jit", [cli, "--native", "run", entry], work, 180, env)
        jit_dll, = work.glob("__pycache__/**/RyuPy.Runtime.dll")
        record.update(cache=digest(root / runtime.name), jit=digest(jit_dll),
                      host_path=str(jit_dll.resolve()) in trace.read_text(errors="replace"))
        assert (root / "ready").read_text() == bundle
        evidence.write_text(json.dumps(record, indent=2))
        assert record["jit"] == record["cache"] == record["payload"] and record["host_path"]
        match(name + "-jit", want, jit.stdout)
    with tempfile.TemporaryDirectory(dir=out.parent) as folder:
        work = Path(folder)
        inputs = work / "input"
        inputs.mkdir()
        entry = inputs / "sample.py"
        entry.write_bytes(data)
        dest = inputs / "out"
        build = run(name + "-build", [cli, "--native", "build", entry, "--onefile", "-o", dest], inputs, 900)
        binary = helpers["verified_native"](dest, SimpleNamespace(name="sample"), build.stderr, mode="onefile")
        assert set(binary.parent.iterdir()) == {binary}
        cil, = (dest / "sample.build").glob("attempt-*/sample.dll")
        record.update(cil=digest(cil), aot_input=digest(cil.with_name(runtime.name)), elf=digest(binary))
        evidence.write_text(json.dumps(record, indent=2))
        assert record["aot_input"] == record["payload"]
        assert digest(root / runtime.name) == record["payload"]
        target, cwd, home, tmp = [work / part for part in ("迁移 product", "独立 cwd", "home", "tmp")]
        for path in (target, cwd, home, tmp):
            path.mkdir()
        moved = Path(shutil.copy2(binary, target / "sample"))
        shutil.rmtree(inputs)
        assert not inputs.exists() and set(target.iterdir()) == {moved}
        assert digest(moved) == record["elf"]
        env = dict(PATH="", HOME=str(home), XDG_CACHE_HOME=str(home / ".cache"), TMPDIR=str(tmp),
                   PYTHONHOME="/missing", PYTHONPATH="/missing", DOTNET_ROOT="/missing", LC_ALL="C.UTF-8")
        actual = run(name + "-moved", [moved], cwd, 90, env)
        record.update(moved=digest(moved), stdout=sha256(actual.stdout).hexdigest())
        assert record["moved"] == record["elf"]
        evidence.write_text(json.dumps(record, indent=2))
        match(name + "-moved", want, actual.stdout)
    return record["payload"]
