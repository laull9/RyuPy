"""隔离核对原包仍拒绝、原函数片段实际传播与裸抛版本边界。"""
from hashlib import sha256
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import traceback

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
OUT = Path(os.environ["RUNNER_TEMP"]) / "logs"
sys.path.insert(0, str(HERE))
from probe import source, fixture
from provenance import prove

harness = ROOT / "tests/validation/condition_lines/native.py"
assert sha256(harness.read_bytes()).hexdigest() == "8dae40f6e8ebb875c02d044337a61d35dcb67bfef717b7c2a4206b450f05068f"
helpers = runpy.run_path(str(harness))
invoke, relocate, match = (helpers[key] for key in ("invoke", "relocate", "match"))


def unchanged(cli, arm, entry, data, phase):
    # 不执行原包的动态代码，也不把任何非零状态都算作预期拒绝。
    with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp:
        root = Path(tmp)
        store = root / "six-1.16.0"
        store.mkdir()
        (store / "six.py").write_bytes(data)
        script = root / entry.name
        script.write_bytes(entry.read_bytes())
        dest = root / "build"
        args = (["run", "-I", store, script] if phase == "jit" else
                ["build", script, "--onefile", "-o", dest, "-I", store])
        run = subprocess.run([cli, "--native", *args], cwd=root, capture_output=True, timeout=180)
        label = f"{arm}-unchanged-{phase}"
        for suffix, raw in (("stdout", run.stdout), ("stderr", run.stderr), ("exit", str(run.returncode).encode())):
            (OUT / (label + "." + suffix)).write_bytes(raw)
        assert run.returncode == 1 and not run.stdout
        assert b"E0100" in run.stderr and b"`exec`" in run.stderr
        assert not list(dest.rglob("six_sample"))


def main():
    cp39, archive, mode = sys.argv[1:]
    assert mode in ("oracle", "compare") and __debug__
    entry = ROOT / "tests/projects/entries/six_sample.py"
    data = source(Path(archive), entry)
    full = fixture(data)
    body = (HERE / "body.py").read_bytes()
    assert full.endswith(body)
    sources = {"method": full[:-len(body)] + (HERE / "method.py").read_bytes(), "matrix": full,
               "bare": (HERE / "bare.py").read_bytes()}
    sources.update({key: (HERE / (key + ".py")).read_bytes() for key in ("dispatch", "overrides")})
    expected = {}
    for tag, py in (("39", cp39), ("312", sys.executable)):
        report = invoke("original-" + tag, [py, "-IBS", HERE / "probe.py", archive, entry], ROOT)
        assert b"registered-not-called 713 1\n" in report.stdout
        for name, raw in sources.items():
            with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp:
                script = Path(tmp) / "sample.py"
                script.write_bytes(raw)
                result = invoke(name + "-" + tag, [py, "-IBS", script], tmp).stdout
                if name == "bare":
                    assert result == (b"True 12 False\n4 True\n" if tag == "39" else b"True 12 True\n")
                elif tag == "312":
                    match(name, expected[name], result)
                if name == "matrix":
                    assert report.stdout.endswith(result) and len(result.splitlines()) == 21
                expected[name] = result
                (OUT / (name + "-source.sha256")).write_text(sha256(raw).hexdigest())
    assert expected["method"] == b"selected True 718 True\n"
    assert expected["dispatch"] == b"True True\n" * 2
    if mode == "oracle":
        return
    failures = []
    hashes = set()
    for arm, route in (("A", b"False False\n"), ("B0", b"True False\n"), ("B", b"True True\n")):
        cli = ROOT.parent / ("tb-" + arm) / "target/release/ryupy"
        try:
            hashes.add(prove(arm, cli, sources["dispatch"], route * 2, helpers))
        except Exception:
            failures.append(arm + "-dispatch")
            traceback.print_exc()
        if arm == "B0":
            continue
        for name in (("unchanged", "method") if arm == "A" else ("unchanged", *sources)):
            if name == "dispatch":
                continue
            for phase in ("jit", "aot"):
                label = f"{arm}-{name}-{phase}"
                try:
                    if name == "unchanged":
                        unchanged(cli, arm, entry, data, phase)
                        continue
                    want = (b"unsupported 'ValueError' object has no attribute 'with_traceback' 718\n"
                            if arm == "A" else expected[name])
                    if phase == "aot":
                        relocate(label, cli, sources[name], want)
                    else:
                        with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp:
                            script = Path(tmp) / "sample.py"
                            script.write_bytes(sources[name])
                            run = invoke(label, [cli, "--native", "run", script], tmp, 180)
                            match(label, want, run.stdout)
                except Exception:
                    failures.append(label)
                    traceback.print_exc()
    if len(hashes) != 3:
        failures.append("missing-or-identical-runtime")
    if failures:
        raise SystemExit(str(failures))


if __name__ == "__main__":
    main()
