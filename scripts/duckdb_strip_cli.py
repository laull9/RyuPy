#!/usr/bin/env python3
"""验证真实 CLI 的 PBS 裁剪选择，不替代冻结的耗时试验。"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import duckdb_strip_debug as proof

SWITCH = "--strip-libpython-debug"
ENV = proof.FLAG


def check_cli(cli, env, cwd, unsupported):
    def invoke(args, value=None):
        clean = dict(env)
        if value is not None:
            clean[ENV] = value
        return subprocess.run([cli, *args], cwd=cwd, env=clean, capture_output=True, timeout=30)

    for args in (["--help"], ["build", "--help"]):
        result = invoke(args)
        assert result.returncode == 0 and SWITCH.encode() in result.stdout, result
    print("CLI help ok", flush=True)

    def reject(args, expected=SWITCH, value=None):
        result = invoke(args, value)
        assert result.returncode > 0 and expected.encode() in result.stderr, (args, value, result)
        assert not list(cwd.iterdir())
        print("rejected", args, repr(value), result.stderr.decode().splitlines()[0], flush=True)

    app = "main.py"
    legacy = ["build", app, "--aot", SWITCH]
    if unsupported:
        reject([app, SWITCH], "Linux glibc x64")
        reject([*legacy, "--cpython-provider", "auto"], "Linux glibc x64")
        return
    reject(legacy, "--cpython-provider auto")
    reject([app, SWITCH, "--mode", "jit"])
    reject(["build", app, "--cpython-provider", "auto", SWITCH])
    reject(["run", app, SWITCH])
    reject(["probe", app, "--aot", SWITCH])
    reject([app, SWITCH, "--native"])
    reject([app, SWITCH, "--cpython-provider", "manifest.json"])
    reject([app, "--onefile", "--onefile-symbols", "detached", SWITCH])
    reject([*legacy, "--native-binding", "c.json", "--cpython-provider", "auto"])
    reject([SWITCH, *legacy, "--cpython-provider", "auto"])
    reject(["--cpython-provider", "other", *legacy, "--cpython-provider=auto"])
    for value in ("", "0", "1", "true"):
        reject([app, SWITCH], ENV, value)


def build(cli, inputs, folder, env, name, mode, base):
    app = inputs / "app.py"
    out = folder / "out"
    argv = [app] if mode == "onefile" else ["build", app, "--aot", "--cpython-provider", "auto"]
    build_env = dict(env, VIRTUAL_ENV=str(inputs / "venv"))
    assert ENV not in build_env
    if name.startswith("cli"):
        argv.append(SWITCH)
    elif name == "environment":
        build_env[ENV] = "1"
    print(name, mode, list(map(str, argv)), flush=True)
    built = duck.checked(duck.execute([cli, *argv, "-o", out], cwd=folder,
                                      env=build_env, timeout=1200), name)
    data = duck.provider_data(out, "app", mode)
    info, inventory = proof.inspect_stage(data, "stock" if name == "default" else "trimmed", base)
    moved = folder / "中文 搬迁"
    if mode == "onefile":
        src = duck.audit_onefile_output(out, "app")
        duck.check_generated_entry(built.stderr, src)
        moved.mkdir()
        shutil.copy2(src, moved)
    else:
        product = duck.built_product(built.stderr, out, "app", mode)
        src = product.entry
        shutil.copytree(product.root, moved, symlinks=True)
    exe = moved / src.name
    duck.image_header(exe, "linux-x64")
    assert proof.sha(exe) == proof.sha(src)
    shutil.rmtree(out)
    return exe, inventory, info


def projects(cli, env, work, py, output):
    cache = (Path(env["XDG_CACHE_HOME"]) / "ryupy/cpython-auto/"
             "cpython-3.9.25+20251031-x86_64-unknown-linux-gnu").resolve(strict=True)
    base = proof.original(cache)
    inputs = work / "inputs"
    inputs.mkdir()
    for name in ("app.py", "report.py"):
        shutil.copy2(duck.HERE / name, inputs / name)
    shutil.copytree(py.absolute().parent.parent, inputs / "venv", symlinks=True)
    python = inputs / "venv/bin/python"
    db = work / "只读 数据.duckdb"
    duck.checked(duck.execute([python, "-I", "-B", "-c", duck.SEED, db, duck.VERSION],
                              cwd=work, env=env), "seed")
    before = db.read_bytes()
    oracle = duck.checked(duck.execute([python, "-B", inputs / "app.py", db], cwd=work, env=env), "CP")
    assert proof.sha(work / "report.html") == proof.HTML and db.read_bytes() == before
    frozen = {"pbs": (cache, proof.snapshot(cache)), "inputs": (inputs, proof.snapshot(inputs))}
    modes = {"cli-one": "onefile", "cli-dir": "standalone", "environment": "standalone", "default": "onefile"}
    products = {}
    for name, mode in modes.items():
        folder = work / name
        (folder / "oracle").mkdir(parents=True)
        shutil.copy2(work / "report.html", folder / "oracle/report.html")
        try:
            products[name] = build(cli, inputs, folder, env, name, mode, base)
        finally:
            proof.audit(output / "inputs.jsonl", name, mode, frozen)
    shutil.rmtree(inputs)
    empty = work / "empty"
    empty.mkdir()
    polluted = dict(env, PATH=str(empty), PYTHONHOME=str(work / "missing"), PYTHONPATH=str(work / "none"))
    reports = {name: product[2] for name, product in products.items()}
    for name, mode in modes.items():
        exe, inventory, _ = products[name]
        duck.validate(mode, exe, inventory, work / name, polluted, oracle, db, before)
    assert reports["cli-dir"] == reports["environment"]
    for key in ("proof", "sha256", "bytes", "abi"):
        assert reports["cli-dir"][key] == reports["cli-one"][key]
    assert reports["cli-one"]["other_elf"] == reports["default"]["other_elf"]
    (output / "products.json").write_text(json.dumps(reports, indent=2))
    print("CLI = environment for deployed libpython; subsequent default has DWARF", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("禁止关闭断言")
    parser = argparse.ArgumentParser()
    parser.add_argument("--ryupy", type=Path, required=True)
    parser.add_argument("--unsupported", action="store_true")
    parser.add_argument("--python", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cli = args.ryupy.resolve(strict=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("RYUPY_", "PYTHON"))}
    with tempfile.TemporaryDirectory() as tmp:
        check_cli(cli, env, Path(tmp), args.unsupported)
    if not args.unsupported:
        sys.path.insert(0, str(ROOT / "tests/general_projects/duckdb_report"))
        import run as duck
        proof.duck = duck
        assert duck.rid() == "linux-x64"
        env = {k: v for k, v in duck.environment().items() if not k.startswith(("VIRTUAL_ENV", "CONDA"))}
        env["SOURCE_DATE_EPOCH"] = "1704067200"
        with tempfile.TemporaryDirectory(prefix="duck-cli-") as tmp:
            work = Path(tmp).resolve()
            assert not work.is_relative_to(ROOT)
            projects(cli, env, work, args.python, args.output.resolve(strict=True))
