"""日期定义者实验：仅原生 JIT，同树新旧臂分别构建；不覆盖 AOT、用户日期子类或完整类字典。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile

HERE = Path(__file__).resolve().parent
TESTS = Path.cwd() / "tests"
helper = runpy.run_path(str(TESTS / "aot/int_from_bytes/check.py"))
execute, check_managed, sha = (helper[k] for k in ("execute", "check_managed", "sha"))
CASES = {
    "primary": (HERE, "93b86af7a9867cc46d817060198c09b4a9f8898b"),
    "errors": (HERE, "06fd5f0f048170da7d82c73adb9fd21a4693148c"),
    "scope": (HERE, "941e52ca1475c68a733649e3ee4ba22f1d21807a"),
    "legacy": (HERE, "4c51a97d14c324610989c5ca974d256d825267bd"),
    "indirect": (HERE, "b9b745124f2b8e53a3fcf2b26cffe63c864c34ca"),
    "m3_7_datetime": (TESTS / "e2e/phase3", "b0d5cc2ea82665ae7ca03d08df8a2388fb6ebbfd"),
    "m3_7_datetime_edges": (TESTS / "e2e/phase3", "4cae7c4e2f46145b9600b4f28483ea9864ccdb59"),
    "supported_positive": (TESTS / "aot/ordinary_mi/fixtures", "84beb4911090c2037c0f1a42014f3430f35cc9a7"),
}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cp39", required=True, type=Path)
    p.add_argument("--evidence", required=True, type=Path)
    p.add_argument("--cli", type=Path)
    p.add_argument("--runtime", type=Path)
    p.add_argument("--arm", choices=["on", "off", "cp"], required=True)
    p.add_argument("--mapping", action="store_true")
    opts = p.parse_args()
    if opts.mapping:
        if opts.arm == "off":
            p.error("mapping requires the dedicated candidate")
        CASES["mapping"] = HERE, "1457df10e3345b403aae0bf0e8c2c1fbeab74b0f"
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
            and sys.implementation.name == "cpython" and sys.version_info[:3] == (3, 12, 13)):
        p.error("requires CPython 3.12.13 -IBS")
    if "RYUPY_RUNTIME_DIR" in os.environ or "NativeTypeOwners" in os.environ:
        p.error("no Runtime override or build properties at run time")
    env = {k: os.environ[k] for k in ("HOME", "PATH", "TMPDIR", "DOTNET_ROOT") if k in os.environ}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
    root = opts.evidence.resolve()
    root.mkdir(parents=True)
    older = opts.cp39.resolve(strict=True)
    if execute([older, "-IBS", "-c", "import sys;print(sys.implementation.name,*sys.version_info[:3])"],
               HERE, env, root, "version39") != b"cpython 3 9 25\n":
        raise ValueError("wrong CPython")
    native = opts.arm != "cp"
    if bool(opts.cli) != native or bool(opts.runtime) != native:
        p.error("CLI arms require CLI and embedded Runtime")
    if native:
        sys.path.insert(0, str(TESTS))
        from benchlib.artifact import verified_managed
        cli = opts.cli.resolve(strict=True)
        cli_sha = sha(cli.read_bytes())
        dll = sha(opts.runtime.resolve(strict=True).read_bytes())
    failed = []
    for label, (source, blob) in CASES.items():
        if opts.arm == "off" and label in ("primary", "errors", "scope"):
            continue
        proof = root / label
        proof.mkdir()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                cwd = Path(tmp)
                entry = cwd / (label + ".py")
                payload = (source / entry.name).read_bytes()
                if hashlib.sha1(b"blob %d\0" % len(payload) + payload).hexdigest() != blob:
                    raise ValueError("input blob changed")
                entry.write_bytes(payload)
                c39 = execute([older, "-IBS", entry], cwd, env, proof, "cp39")
                expected = execute([sys.executable, "-IBS", entry], cwd, env, proof, "cp312")
                if expected != c39 or entry.read_bytes() != payload:
                    raise ValueError("oracles differ or fixture changed")
                print(opts.arm, label, blob, "CP", sha(expected), flush=True)
                if label == "mapping" and sha(expected) != "5e8cfecc40421d58a39fb6397c4271b86a8654a53f5352c8b0d4c0c1c4710cbf":
                    raise ValueError("unexpected mapping oracle")
                if not native:
                    continue
                mode = "CP parity"
                if label == "legacy" and opts.arm == "off":
                    mode = "baseline missing class method"
                    expected = b"2020-01-02T03:04:00\nmissing class method\n"
                elif label == "scope":
                    mode = "unsupported enumeration, not parity"
                    expected = b"date no class table\ndatetime no class table\n"
                result = execute([cli, "--native", "run", entry], cwd, env, proof, "jit")
                pe = verified_managed(cwd / "__pycache__" / label, label)
                receipt = dict(cli=cli_sha, runtime=dll, pe=check_managed(pe, dll),
                               expected=mode, source=blob, actual=sha(result), cp=sha(c39))
                (proof / "identity.json").write_text(json.dumps(receipt))
                if result != expected or entry.read_bytes() != payload:
                    raise ValueError("JIT mismatch or input changed")
                print(label, receipt, flush=True)
        except Exception as exc:
            print(label, repr(exc), flush=True)
            failed.append(label)
    if failed:
        raise SystemExit(f"failed: {failed}")


if __name__ == "__main__":
    main()
