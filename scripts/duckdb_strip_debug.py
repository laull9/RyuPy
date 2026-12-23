"""固定 Linux x64 PBS 3.9.25；比较真实 DuckDB 报表端到端，不测冷启动或纯 CIL。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

POLICIES = ("stock", "trimmed")
MODES = ("standalone", "onefile")
FLAG = "RYUPY_CPYTHON_STRIP_DEBUG"
SONAME = "libpython3.9.so.1.0"
ALIAS = "libpython3.9.so"
PAIR = ["python/lib/" + n for n in (SONAME, ALIAS)]
# GitHub PBS 20251031 install_only.tar.gz SHA256 42834f61eb6df43432c3dd6ab9ca3fdf8c06d10a404ebdb53d6902e6b9570b08。
# 只认证此公开原件；不代表支持保留任意重签 ELF、外置签名或调试器能力。
ORIGINAL = "421a99e56462b5d98f41c2627c3cceb2ac9df14b052a86a989efde54216c195c"
HTML = "f5b4be8bdd11ec15d6866afd468ccf97a9cade5c06c290cbd30c9d9ae22593c7"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def snapshot(root):
    result = {}
    for p in sorted(root.rglob("*")):
        key = p.relative_to(root).as_posix()
        value = os.readlink(p) if p.is_symlink() else sha(p) if p.is_file() else None
        result[key] = [p.lstat().st_mode, value]
    return result


def digest(index):
    return hashlib.sha256(json.dumps(index, sort_keys=True).encode()).hexdigest()


def changes(before, after):
    return [{"path": key, "before": before.get(key), "after": after.get(key)}
            for key in sorted(before.keys() | after.keys()) if before.get(key) != after.get(key)]


def audit(receipt, policy, mode, roots):
    record = {"arm": policy, "layout": mode, "trees": {}}
    failed = []
    for name, (root, before) in roots.items():
        after = snapshot(root)
        diff = changes(before, after)
        record["trees"][name] = {"before_sha256": digest(before), "after_sha256": digest(after),
                                 "changed": len(diff), "diff": diff}
        if diff:
            failed.append((name, len(diff), diff[0]))
    with receipt.open("a") as f:
        print(json.dumps(record, sort_keys=True), file=f)
    assert not failed, (policy, mode, "changed trees: count, first path and mode/hash or link", failed)


def warm_tools(repo, cache, env, receipt):
    # b714 的 pip 子进程用 -I 但无 -B；--no-compile 不阻止它重写解释器自己的 pyc。
    # 仅一次性副本做冷启动，复用真正的隔离安装器，不对 PBS/venv/源码豁免任何路径。
    helper = repo / "crates/ryupy-driver/src/cpython_build_tools.py"
    target = cache.parents[1] / "build-tools/packaging-25.0"
    assert not target.exists()
    with tempfile.TemporaryDirectory(prefix="pip-private-") as temp:
        private = Path(temp).resolve() / "python"
        shutil.copytree(cache, private, symlinks=True)
        before = snapshot(private)
        py = private / "bin/python3.9"
        assert py.resolve(strict=True).is_relative_to(private)
        command = helper.read_text(encoding="utf-8") + """
assert Path(sys.prefix).resolve() == Path(sys.argv[1])
assert prepare_build_tools(sys.argv[2]) == sys.argv[3]
"""
        subprocess.run([py, "-I", "-X", "utf8", "-S", "-B", "-c", command,
                        private, cache.parents[1], target], cwd=temp, env=env, check=True, timeout=360)
        diff = changes(before, snapshot(private))
        with receipt.open("a") as f:
            print(json.dumps({"arm": "private-pip", "layout": "disposable", "changed": len(diff),
                              "helper_sha256": sha(helper), "diff": diff}), file=f)
        print("PRIVATE_PIP", len(diff), diff[:1], flush=True)
        assert all(row["path"].endswith("/__pycache__") or
                   ("/__pycache__/" in row["path"] and row["path"].endswith(".cpython-39.pyc"))
                   for row in diff), "unexpected writes in private installer copy"
    return target


def tool(*command):
    return subprocess.check_output(command, env=dict(os.environ, LC_ALL="C", DEBUGINFOD_URLS=""),
                                   text=True, timeout=60)


def inspect_elf(path, stripped):
    sections = tool("readelf", "-SW", path)
    assert (".debug_info " in sections) == (not stripped)
    assert (".debug_line " in sections) == (not stripped)
    assert ".dynsym " in sections and ".symtab " in sections
    assert tool("patchelf", "--print-soname", path).strip() == SONAME
    symbols = tool("nm", "-D", "--format=posix", path)
    address, = [s.split()[2] for s in symbols.splitlines() if s.startswith("Py_GetBuildInfo T ")]
    line = tool("addr2line", "-e", path, address).strip()
    assert line.startswith("??:") if stripped else line.endswith("getbuildinfo.c:36"), line
    abi = {"dynamic_symbols": hashlib.sha256(symbols.encode()).hexdigest(),
           "needed": tool("patchelf", "--print-needed", path).splitlines()}
    return {"bytes": path.stat().st_size, "sha256": sha(path), "line": line, "abi": abi}


def original(cache):
    src = cache / "lib" / SONAME
    alias = src.with_name(ALIAS)
    assert alias.is_symlink() and alias.resolve(strict=True) == src
    assert not src.is_symlink() and sha(src) == ORIGINAL
    return inspect_elf(src, False)


def is_elf(path):
    with path.open("rb") as stream:
        return stream.read(4) == b"\x7fELF"


def inspect_stage(data, policy, base):
    report = json.loads((data / "cpython-provider.json").read_text())
    assert report["rid"] == "linux-x64" and report["python_version"] == "3.9.25"
    assert report["build_configuration"]["source_build"] == "python-build-standalone@20251031"
    assert report["execution"] == "ryupy_compiled_entry" and not report["delegated_local_modules"]
    rows = report["dependency_collection"]["distributions"]
    assert {d["name"]: d["version"] for d in rows} == duck.PACKAGES
    assert all(d["licenses"] and d["source"]["wheel_tags"] for d in rows)
    inventory = {d["name"]: set(d["files"]) for d in rows}
    files = {row["path"]: row["bytes"] for row in report["files"]}
    main, alias = [data / n for n in PAIR]
    for p, n in zip((main, alias), PAIR):
        assert not p.is_symlink() and p.stat().st_nlink == 1 and p.stat().st_size == files[n]
    assert sha(main) == sha(alias)
    trimmed = policy == "trimmed"
    evidence = inspect_elf(main, trimmed)
    assert evidence["abi"] == base["abi"]
    if trimmed:
        proof = report["libpython_strip_debug"]
        assert proof["phase"] == "before_native_relocation" and proof["tool"] == "objcopy --strip-debug"
        assert proof["paths"] == PAIR and proof["source_and_staged_copies_identical"] is True
        assert proof["bytes_per_file_before"] == base["bytes"]
        assert 0 < proof["bytes_per_file_after"] <= evidence["bytes"] < base["bytes"]
        evidence["proof"] = proof
    else:
        assert "libpython_strip_debug" not in report
    # patchelf 可改写 RPATH，故对比两臂的同阶段最终映像，而不是拿它等同于原始 wheel。
    other = {n: sha(data / n) for n in files if n not in PAIR and ".so" in Path(n).name
             and is_elf(data / n)}
    assert "python/lib/libpython3.so" in other
    other["libryupy_cpython.so"] = sha(data / "libryupy_cpython.so")
    for ext in ("_duckdb.", "_speedups."):
        assert any(Path(n).name.startswith(ext) for n in other), ext
    evidence["other_elf"] = other
    return evidence, inventory


def build(cli, inputs, folder, env, mode, policy, base):
    out = folder / ("build-" + mode)
    flags = [] if mode == "onefile" else ["--mode", mode]
    build_env = dict(env, VIRTUAL_ENV=str(inputs / "venv"))
    assert FLAG not in build_env
    if policy == "trimmed":
        build_env[FLAG] = "1"
    built = duck.checked(duck.execute([cli, inputs / "app.py", *flags, "-o", out], cwd=folder,
                                       env=build_env, timeout=1200), policy + mode)
    evidence, inventory = inspect_stage(duck.provider_data(out, "app", mode), policy, base)
    moved = folder / ("搬迁 空格 " + mode)
    if mode == "onefile":
        src = duck.audit_onefile_output(out, "app")
        duck.check_generated_entry(built.stderr, src)
        moved.mkdir()
        shutil.copy2(src, moved)
    else:
        product = duck.built_product(built.stderr, out, "app", mode)
        src = product.entry
        shutil.copytree(product.root, moved, symlinks=True)
    executable = moved / src.name
    duck.image_header(executable, "linux-x64")
    assert sha(src) == sha(executable)
    shutil.rmtree(out)
    evidence["executable"] = sha(executable)
    evidence["product_bytes"] = sum(p.stat().st_size for p in moved.rglob("*") if p.is_file())
    print(policy, mode, evidence["product_bytes"], evidence["line"], flush=True)
    return executable, inventory, evidence


def signature_control(stock, trimmed):
    """仅测试本轮生成的分离签名；不假定发行已有签名，也不声称产品会识别签名。"""
    with tempfile.TemporaryDirectory() as t:
        key, pub, sig = [Path(t) / n for n in ("key", "pub", "sig")]
        tool("openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256", "-out", key)
        tool("openssl", "pkey", "-in", key, "-pubout", "-out", pub)
        tool("openssl", "dgst", "-sha256", "-sign", key, "-out", sig, stock)
        check = ["openssl", "dgst", "-sha256", "-verify", pub, "-signature", sig]
        assert tool(*check, stock).strip() == "Verified OK"
        bad = subprocess.run([*check, trimmed], capture_output=True, timeout=60,
                             env=dict(os.environ, LC_ALL="C"))
        assert bad.returncode == 1 and b"Verification failure" in bad.stdout + bad.stderr
        print("Detached signature: stock verified; trimmed requires signing again", flush=True)


def exercise(products, root, env, db, before, oracle, html):
    observations = {m: [] for m in MODES}
    # 两臂各一次预热，随后每形态八个交错配对，每个进程独立工作及临时目录。
    for i in range(-1, 8):
        for mode in (MODES if i % 2 == 0 else MODES[::-1]):
            row = {}
            for policy in (POLICIES if i % 4 < 2 else POLICIES[::-1]):
                cwd = root / f"run-{i}-{mode}-{policy}"
                cwd.mkdir()
                tmp = cwd / "tmp"
                tmp.mkdir()
                private = dict(env, TMPDIR=str(tmp), TEMP=str(tmp), TMP=str(tmp))
                exe = products[policy, mode][0]
                start = time.perf_counter_ns()
                result = duck.execute([exe, db], cwd=cwd, env=private)
                row[policy] = time.perf_counter_ns() - start
                assert result.returncode == 0 and result.stdout == oracle.stdout and result.stderr == oracle.stderr
                assert (cwd / "report.html").read_bytes() == html and db.read_bytes() == before
                if mode == "onefile":
                    assert not any(tmp.iterdir())
            if i >= 0:
                observations[mode].append(row)
    return observations


def main(args):
    cli = args.ryupy.resolve(strict=True)
    py = args.python.absolute()
    env = {k: v for k, v in duck.environment().items() if not k.startswith(("VIRTUAL_ENV", "CONDA"))}
    env["SOURCE_DATE_EPOCH"] = "1704067200"
    assert duck.rid() == "linux-x64" and (py.parent.parent / "pyvenv.cfg").is_file()
    duck.image_header(cli, "linux-x64")
    cache = (Path(env["XDG_CACHE_HOME"]) / "ryupy/cpython-auto/"
             "cpython-3.9.25+20251031-x86_64-unknown-linux-gnu").resolve(strict=True)
    base = original(cache)
    before_cache = snapshot(cache)
    receipt = args.output.with_suffix(".inputs.jsonl")
    roots = {"pbs": (cache, before_cache)}
    try:
        tools = warm_tools(args.repo.resolve(), cache, env, receipt)
    finally:
        audit(receipt, "prepare", "build-tools", roots)
    roots["packaging"] = (tools, snapshot(tools))
    products = {}
    with tempfile.TemporaryDirectory(prefix="duck-strip-") as temp:
        work = Path(temp).resolve()
        assert not work.is_relative_to(duck.ROOT)
        inputs = work / "inputs"
        inputs.mkdir()
        shutil.copytree(py.parent.parent, inputs / "venv", symlinks=True)
        for name in ("app.py", "report.py"):
            shutil.copy2(duck.HERE / name, inputs / name)
        private = inputs / "venv/bin/python"
        db = work / "只读 数据.duckdb"
        duck.checked(duck.execute([private, "-I", "-B", "-c", duck.SEED, db, duck.VERSION],
                                  cwd=work, env=env), "建库")
        before = db.read_bytes()
        oracle = duck.checked(duck.execute([private, "-B", inputs / "app.py", db], cwd=work, env=env), "CP")
        html = (work / "report.html").read_bytes()
        assert sha(work / "report.html") == HTML and html.count(b"<tr>") == 14 and db.read_bytes() == before
        frozen = snapshot(inputs)
        roots["inputs"] = (inputs, frozen)
        for policy in POLICIES:
            folder = work / policy
            (folder / "oracle").mkdir(parents=True)
            shutil.copy2(work / "report.html", folder / "oracle/report.html")
            for mode in MODES:
                with tempfile.TemporaryDirectory(prefix="arm-xdg-") as isolated:
                    build_env = dict(env, XDG_CACHE_HOME=isolated)
                    build_roots = dict(roots)
                    for name in ("pbs", "packaging"):
                        src, index = roots[name]
                        dest = Path(isolated) / src.relative_to(cache.parents[2])
                        shutil.copytree(src, dest, symlinks=True)
                        build_roots["clone-" + name] = (dest, index)
                    audit(receipt, policy, mode + "-before", build_roots)
                    try:
                        products[policy, mode] = build(cli, inputs, folder, build_env, mode, policy, base)
                    finally:
                        audit(receipt, policy, mode + "-after", build_roots)
        shutil.rmtree(inputs)
        assert not inputs.exists() and not list(work.glob("*/build-*"))
        empty = work / "empty"
        empty.mkdir()
        polluted = dict(env, PATH=str(empty), PYTHONHOME=str(work / "no-python"), PYTHONPATH=str(work / "no-site"))
        for mode in MODES:
            a, b = [products[p, mode][2] for p in POLICIES]
            assert a["other_elf"] == b["other_elf"]
            assert b["product_bytes"] < a["product_bytes"]
        signature_control(*(products[p, "standalone"][0].parent / "internal" / PAIR[0] for p in POLICIES))
        samples = exercise(products, work, polluted, db, before, oracle, html)
        report = {"scope": "linux-x64-duckdb-complete-process-warm-cache", "samples_ns": samples,
                  "cache": digest(before_cache), "inputs": digest(frozen), "html": HTML, "source": base, "products": {}}
        for mode in MODES:
            # 原项目验证会主动移走目录中的 _duckdb，因此放在所有完整产品采样之后。
            for policy in POLICIES:
                exe, inventory, info = products[policy, mode]
                duck.validate(mode, exe, inventory, work / policy, polluted, oracle, db, before)
                host = json.loads((work / policy / ("run-" + mode) / "host.json").read_text())
                assert Path(host["python_library"]).name == SONAME
                report["products"][policy + "-" + mode] = info
            sizes = {p: products[p, mode][2]["product_bytes"] for p in POLICIES}
            ratio = statistics.median(row["trimmed"] / row["stock"] for row in samples[mode])
            print("DUCK_REPORT", mode, sizes, "paired_total_ratio", round(ratio, 5), flush=True)
        with args.output.open("x") as f:
            json.dump(report, f, indent=2)


if __name__ == "__main__":
    if not __debug__ or sys.platform != "linux":
        raise SystemExit("需要启用断言的 Linux x64")
    parser = argparse.ArgumentParser()
    for name in ("repo", "ryupy", "python", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.repo.resolve() / "tests/general_projects/duckdb_report"))
    import run as duck
    main(args)
