"""Compare two unmodified CPython oracles with fresh linked JIT deployments. Not an AOT pass."""
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import zipfile

assert __debug__ and len(sys.argv) == 9
wheel, audit, cp9, cp12, base, base_rt, trial, trial_rt = map(Path, sys.argv[1:])
assert all(p.is_absolute() and p.is_file() for p in (wheel, audit, cp9, cp12, base, base_rt, trial, trial_rt))
env = {k: v for k, v in os.environ.items() if not k.startswith(("RYUPY_", "PYTHON", "COMPlus_", "CORECLR_"))}
env.update(LC_ALL="C.UTF-8", NO_COLOR="1")
digest = lambda b: sha256(b).hexdigest()
identity = {p: digest(p.read_bytes()) for p in (base, base_rt, trial, trial_rt, audit)}
assert len(set(identity.values())) == len(identity)
assert digest(wheel.read_bytes()) == "850ba148bd908d7e2411587e247a1e4f0327839c40e2e5e6d05a007ecc69911d"
with zipfile.ZipFile(wheel) as z:
    assert z.namelist().count("pyparsing/warnings.py") == 1
    raw = z.read("pyparsing/warnings.py")
assert digest(raw) == "c1058d33b29a975d0e4011c7706f5281dc1a05e15b51eddf0c41777dc1c11c21"
fixtures = runpy.run_path(str(Path(__file__).with_name("cases.py")))
cases = fixtures["CASES"]
cases["ppwarn"] = raw.decode()
refused = {"fake_builtin", "shadow_leaf", "broader", "incompatible", "duplicate", "same", "inherited", "unsupported"}
assert len(cases) == 28 and set(cases) >= refused
print("warning", digest(raw), "identities", {str(k): v for k, v in identity.items()}, flush=True)


def run(args, cwd, config=env):
    return subprocess.run(args, cwd=cwd, env=config, capture_output=True, timeout=120)


def inspect(pe, candidate):
    result = run(["dotnet", audit, pe], pe.parent)
    assert not result.returncode and not result.stderr
    doc = json.loads(result.stdout)
    assert doc["Sha256"].lower() == digest(pe.read_bytes())
    calls = [op for m in doc["Methods"] for op in m["IL"] if op["Op"] == "call"]
    for suffix, expected in [
        ("PyOps::PrepareOrdinaryMiClass[0;0;2](String,Object[])->Object", 1),
        ("PyErrors::MatchDynamicException[0;0;2](Object,Object)->Boolean", 4 if candidate else 3),
    ]:
        found = [op["Raw"] for op in calls if op["Arg"] == "[RyuPy.Runtime]RyuPy.Runtime." + suffix]
        assert len(found) == expected and all(len(s) == 10 and s.startswith("28") and s.endswith("0A") for s in found)
        print("PE", suffix, found, flush=True)


def oracle(cp, entry, key):
    r = run([cp, "-SB", entry], entry.parent)
    if key in ("incompatible", "duplicate"):
        detail = b"instance lay-out conflict" if key == "incompatible" else b"duplicate base class A"
        assert r.returncode == 1 and not r.stdout and b"TypeError:" in r.stderr and detail in r.stderr, r
        return detail
    assert not r.returncode and not r.stderr, (key, r)
    if key in ("broader", "same"):
        assert r.stdout == b"True True True\n", key
    return r.stdout


def check(top, key, candidate):
    cli, runtime = (trial, trial_rt) if candidate else (base, base_rt)
    with tempfile.TemporaryDirectory(dir=top) as tmp:
        root = Path(tmp)
        with tempfile.TemporaryDirectory(dir=root) as folder:
            source = Path(folder)
            (source / "ppwarn.py").write_bytes(raw)
            entry = source / (key + ".py")
            entry.write_bytes(cases[key].encode())
            if key == "external":
                (source / "subject.py").write_text(fixtures["SUBJECT"])
            expected = oracle(cp12, entry, key)
            assert expected == oracle(cp9, entry, key), key
            if key == "main":
                assert digest(expected) == "77d9bbf5def493cef66d47f1a30820dee4d6dd0776ed80f1944d250248964610"
            if key == "ppwarn":
                for mode in ("--aot", "--onefile"):
                    out = source / mode[2:]
                    r = run([cli, "--native", "build", entry, mode, "-o", out], source)
                    assert r.returncode == 1 and r.stderr.count(b"E0100") == 1
                    assert "普通多继承C3当前仅支持Legacy JIT" in r.stderr.decode()
                    assert not any(p.suffix in (".dll", ".exe") or p.name == "ppwarn" for p in out.rglob("*"))
                    print("expected rejection", mode, "C3", flush=True)
            out = source / "stage"
            build = run([cli, "--native", "build", entry, "-o", out], source)
            assert not build.returncode, (key, build.stderr)
            assert (source / "ppwarn.py").read_bytes() == raw
            dest = root / "搬迁 JIT"
            out.rename(dest)
        assert not source.exists() and not out.exists()
        exe = dest / key
        pe = dest / "internal" / (key + ".dll")
        rt = pe.parent / "RyuPy.Runtime.dll"
        assert all(p.is_file() and not p.is_symlink() for p in (exe, pe, rt))
        assert not any("libpython" in p.name.lower() or p.suffix in (".py", ".pyc") for p in dest.rglob("*"))
        assert digest(rt.read_bytes()) == identity[runtime]
        if key == "main":
            inspect(pe, candidate)
        expect_failure = key in refused or (not candidate and key in ("ppwarn", "main", "import_only"))
        for pic in ("0", "1"):
            r = run([exe], root, dict(env, PATH="", PYTHONPATH="/invalid", PYTHONHOME="/invalid", RYUPY_PIC=pic))
            if expect_failure:
                assert r.returncode == 1 and not r.stdout, (key, r)
                reason = "lexical class factory does not support unfinished or special-layout ancestor"
                if key == "shadow_leaf":
                    reason = "ordinary multiple inheritance requires real ordinary classes or object"
                if key == "unsupported":
                    reason = "unsupported warning diamond namespace"
                assert r.stderr.decode().strip().endswith("NotImplementedError: " + reason), (key, r)
                if not candidate:
                    assert b'File "ppwarn.py", line 5' in r.stderr
            else:
                assert (r.returncode, r.stdout, r.stderr) == (0, expected, b""), (key, expected, r)
        print("trial" if candidate else "stock", key, "refused (not parity)" if expect_failure else "equal",
              digest(pe.read_bytes()), digest(expected), "PIC=0,1", flush=True)


with tempfile.TemporaryDirectory() as top:
    for cp, required in ((cp9, "3.9.25"), (cp12, "3.12.13")):
        r = run([cp, "-ISB", "-c", "import sys;print(sys.implementation.name,sys.version.split()[0])"], top)
        assert r.returncode == 0 and r.stdout.decode().strip() == "cpython " + required
    for key in ("ppwarn", "main", "import_only", "single", "plain"):
        check(top, key, False)
    for key in cases:
        check(top, key, True)
assert all(digest(p.read_bytes()) == h for p, h in identity.items())
print("OK", len(cases) - len(refused), "positive entries;", len(refused), "refusals; no AOT or full package claim")
