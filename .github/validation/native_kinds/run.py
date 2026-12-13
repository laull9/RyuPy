"""用独立启动器和独立加载器记录确认真实 JIT 产品；不把标记当执行覆盖。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT, E = (Path(x).resolve(strict=True) for x in sys.argv[1:])
DOTNET = Path(shutil.which("dotnet")).resolve().parent
assert not (ROOT / "src").exists() and not (ROOT / "candidate").exists()


def sha(file):
    return sha256(file.read_bytes()).hexdigest()


def launch(arm, name, directory, wanted):
    x = E / arm / name
    x.mkdir()
    tree = ROOT / ("无源码 " + directory)
    (ROOT / directory).rename(tree)
    assert sorted(f.name for f in tree.iterdir()) == sorted(["internal", name])
    for f in tree.rglob("*"):
        assert not f.is_symlink() and f.suffix.lower() not in {".py", ".pyo", ".pyc", ".pyz", ".pyd"}
        assert "libpython" not in f.name.lower() and "cpython" not in f.name.lower(), f
    internal = tree / "internal"
    rt = (E / arm / "toolchain.sha256").read_text().splitlines()[1].split()[0]
    assert sha(internal / "RyuPy.Runtime.dll") == rt
    exe = tree / name
    managed = internal / (name + ".dll")
    (x / "sha.json").write_text(json.dumps({"launcher": sha(exe), "runtime": rt, "pe": sha(managed)}))
    if name == "main":
        official = json.loads((E / arm / "official.json").read_bytes())
        original = (E / arm / "pe.sha256").read_text().split()[0]
        assert official["arm"] == arm and official["sha256"] == sha(managed) == original
        assert len(official["result"]["Calls"]) == (10 if arm == "on" else 0)
        if arm == "off" or official["tail"] is not None:
            tail = official["tail"]
            assert tail["LastWidth"] == 5 and tail["OldMax"] == tail["Last"] + 1
            assert tail["End"] == tail["Last"] + 5 == tail["Handler"] + tail["Length"]
            assert official["negatives"] == [
                f'handler-end:{tail["Token"]}:{tail["End"] + 1}',
                f'branch:{tail["Token"]}:{tail["Last"] + 1}']
        rows = json.loads(shutil.copyfile(internal / "module-environment.json", x / "modules.json").read_bytes())["modules"]
        assert sorted(r["module"] for r in rows) == ["__main__", "keeper", "pause", "subject"]
        assert all(r["compiled"] and not r.get("provider_namespace") for r in rows)
        owners = [r for r in rows if r["execution"] == "InstanceGlobals"]
        assert len(owners) == 1 and owners[0]["module"] == "subject"
        assert owners[0]["reason"] == "explicit-instance" and owners[0]["hard"]
    work = ROOT / ("work " + directory)
    work.mkdir()
    env = {"PATH": "/missing", "PYTHONHOME": "/missing", "PYTHONPATH": "/missing",
           "LC_ALL": "C.UTF-8", "HOME": str(work), "TMPDIR": str(work), "LD_DEBUG": "libs",
           "LD_DEBUG_OUTPUT": str(x / "loader"), "DOTNET_ROOT": str(DOTNET)}
    p = subprocess.run([exe], cwd=work, env=env, capture_output=True, timeout=45)
    (x / "stdout").write_bytes(p.stdout)
    (x / "stderr").write_bytes(p.stderr)
    (x / "code").write_text(str(p.returncode))
    traces = list(x.glob("loader.*"))
    assert len(traces) == 1 and traces[0].suffix[1:].isdecimal()
    raw = traces[0].read_bytes()
    assert b"libpython" not in raw.lower()
    for marker in (b"initialize program: ", b"transferring control: "):
        assert [v.split(marker, 1)[1].strip() for v in raw.splitlines() if marker in v] == [os.fsencode(exe)]
    if wanted is None:
        assert p.returncode > 0 and not p.stdout
        assert b"AttributeError" in p.stderr and b"inspect" in p.stderr and b"isroutine" in p.stderr, p.stderr
    else:
        assert p.returncode == 0 and not p.stderr, p.stderr
        assert p.stdout == wanted, p.stdout


failures = []
for args in [
    ("off", "exports", "exports-off", b"False False False False\n"),
    ("on", "exports", "exports-on", b"True True True True\n"),
    ("off", "main", "off", None),
    ("on", "main", "on", (E / "cp.3.12.13").read_bytes()),
    ("on", "reject", "reject", b"denied partial-bound\ndenied unknown\ndenied mark\ndenied partialmethod\ndenied code\n"),
]:
    try:
        launch(*args)
        print("PASS", *args[:2], flush=True)
    except Exception as exc:
        failures.append((args[:2], repr(exc)))
        print("FAIL", *args[:2], repr(exc), flush=True)
assert not failures, failures
