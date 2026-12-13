"""Markdown 的原项目入口不改动；独立应用访问的是同一组 catalog，不是主程序的内部快照。"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

if not __debug__:
    raise SystemExit("需要断言")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / key) for key in ("tests", "tests/aot", "tools/batch_sites")]
from cpython.support import built_product
from fetch_projects import LOCK, download, extract
from instance_class.contract import parse, sha
from measure import CATALOG, VERSION, catalog_files
from native_evidence import snapshot

PROBE = b'''import html.parser

for m in (html, html.parser):
    print(getattr(m, "__file__", "absent"))
    spec = getattr(m, "__spec__", None)
    print(hasattr(m, "__spec__"), spec is not None)
    print(getattr(spec, "origin", "absent"))
    for paths in (getattr(m, "__path__", None), getattr(spec, "submodule_search_locations", None)):
        print(paths is None, len(paths) if paths else 0)
        print(paths[0] if paths else "none")
'''
CLI = ROOT / "target/debug/ryupy"
DLL = "RyuPy.Runtime.dll"
BASE = Path("compiler-sources") / VERSION
TMP = Path(os.environ["RUNNER_TEMP"]).resolve()
OUT = TMP / "origin-receipts"
ENV = dict(PATH="", HOME=str(TMP), LC_ALL="C.UTF-8", DOTNET_ROOT=os.environ["DOTNET_ROOT"],
           PYTHONHOME="/missing", PYTHONPATH="/missing")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def receipt(label, **data):
    print(label, data, flush=True)
    (OUT / (label + ".json")).write_text(json.dumps(data, indent=2), encoding="utf-8")


def run(label, args, cwd, env):
    with subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
        try:
            out, err = p.communicate(timeout=90)
        except subprocess.TimeoutExpired:
            p.kill()
            raise
    # 不归档应用路径、用户数据、日志或二进制；只保留可复核摘要与首个诊断码。
    diag = re.search(rb"\[(E[0-9]{4})\]", err)
    first = diag.group(1).decode() if diag else None
    receipt(label, code=p.returncode, stdout=digest(out), stderr=digest(err), diagnostic=first)
    if p.returncode:
        for line in err.decode(errors="replace").splitlines():
            if ("Error:" in line or "[E0" in line) and "/" not in line and "\\" not in line:
                print(line[:200], flush=True)
                break
    return p.pid, p.returncode, out, err


def inspect(data, live, original, stage):
    """只判已知位置。不能拿应用输出当成读取文件的授权。"""
    rows = data.decode("utf-8").splitlines()
    assert len(rows) == 14
    result = {}
    for i, name in enumerate(("html", "html.parser")):
        path, spec, origin, package, first, locations, second = rows[i*7:i*7+7]
        def where(text, parent=False):
            for label, root in (("current", live), ("old-publish", original), ("staging", stage)):
                if root is not None:
                    target = root / CATALOG[name]
                    if text == str(target.parent if parent else target):
                        return label
            return text if text in ("None", "absent", "none") else "unrecognized"
        status = {"True True": "present", "True False": "none", "False False": "absent"}.get(spec)
        assert status and all(s in ("True 0", "False 0", "False 1") for s in (package, locations))
        result[name] = dict(file=where(path), spec=status, origin=where(origin), path=where(first, True),
                            locations=where(second, True), package_shape=package, spec_shape=locations)
    return result


def publish(label, entry, rt, files, facts, include=None):
    product = entry.parent / "app"
    extra = ["-I", include] if include else []
    env = dict(os.environ, XDG_CACHE_HOME=str(TMP / ("cache-" + label)))
    pid, code, _, log = run(label + "-build",
                            [CLI, "--native", "build", entry, *extra, "-o", product, "--diagnostic-stages"],
                            entry.parent, env)
    if code:
        assert label == "same-bytes" and b"[E0100]" in log
        folder = entry.parent / f"app.build-{pid}-1/attempt"
    else:
        folder = built_product(log, product, entry.stem, "jit").data
        assert sha(folder / DLL) == rt
        assert not any(f.name.startswith(("RyuPy.CPython", "cpython-provider", "ryupy-cpython", "libpython"))
                       for f in product.rglob("*"))
    plan = folder / (entry.stem + ".source-plan.json")
    assert plan.is_file()
    refs = parse(plan.read_bytes())["modules"]
    report = folder / "module-environment.json"
    assert code or report.is_file()
    rows = [] if code else parse(report.read_bytes())["modules"]
    selected = {r["module"]: r for r in rows}
    assert len(selected) == len(rows)
    catalog = {n for n, x in refs.items() if x["provider"] == "cpython_source"}
    signed = {n for n, r in selected.items() if r["catalog_authenticated"]}
    if label == "same-bytes":
        assert not catalog and not signed
        ref = refs["html.parser"]
        assert ref["provider"] == "user_source" and ref["catalog"] is None and not ref["provenance_authorized"]
        assert ref["source"] == str(entry.parent / CATALOG["html.parser"])
        assert not (folder / BASE).exists()
        receipt("same-bytes-source", provider=ref["provider"], authenticated=False, compiled=not code,
                execution=None if code else selected["html.parser"]["execution"],
                plan=sha(plan), source=sha(entry.parent / CATALOG["html.parser"]))
        return True
    assert catalog == signed == CATALOG.keys()
    assert selected["html"]["execution"] == "LegacySingleton"
    assert selected["html.parser"]["execution"] == "InstanceGlobals"
    stage = entry.parent / f".ryupy-cpython-jit-{pid}-0" / BASE
    assert not stage.parent.parent.exists() and not stage.parent.parent.is_symlink()
    for name, filename in CATALOG.items():
        ref = refs[name]
        assert ref["catalog"] == facts[name] and ref["provenance_authorized"] and selected[name]["compiled"]
        assert ref["source"] == str(stage / filename)
    deployed = folder / BASE
    assert {str(p.relative_to(deployed)): p.read_bytes() for p in deployed.rglob("*") if p.is_file()} == files
    receipt(label + "-catalog", plan=sha(plan), runtime=rt, pe=sha(folder / (entry.stem + ".dll")),
            files={k: sha(deployed / k) for k in CATALOG.values()}, stage_missing=True,
            execution={n: selected[n]["execution"] for n in CATALOG})
    return product, stage


def observe(label, entry, rt, files, facts, expected, include=None):
    product, stage = publish(label, entry, rt, files, facts, include)
    original = product / "internal" / BASE
    before = snapshot(product)[0]
    moved = TMP / ("实际 移位 " + label)
    results = []
    for phase in ("published", "moved", "removed"):
        if phase == "moved":
            product.rename(moved)
            assert not product.exists()
            product = moved
        if phase == "removed":
            shutil.rmtree(entry.parent)
            assert not entry.parent.exists()
        live = product / "internal" / BASE
        assert not stage.exists() and before == snapshot(product)[0]
        tag = label + "-" + phase
        _, code, out, err = run(tag, [product / entry.name.removesuffix(".py")], TMP, ENV)
        assert code == 0 and not err and before == snapshot(product)[0]
        if label == "observe":
            details = inspect(out, live, original, stage)
            receipt(tag + "-fields", observed=details, matched=details == expected)
            results.append(details == expected)
        else:
            assert out == expected
    return all(results)


def check(label, operation, *args):
    # 三路独立。命令退出码与首个诊断在 run() 记录；超时、启动或 I/O 失败不捕获。
    try:
        ok = operation(label, *args)
        assert type(ok) is bool
    except (AssertionError, ValueError, KeyError) as exc:
        tb = exc.__traceback__
        while tb.tb_next is not None:
            tb = tb.tb_next
        receipt(label + "-check", ok=False, failure=type(exc).__name__,
                function=tb.tb_frame.f_code.co_name, line=tb.tb_lineno)
        return False
    receipt(label + "-check", ok=ok)
    return ok


def markdown(label, runtime, files, facts):
    # 另跑未改的项目入口。它的输出校验不能代替观察程序，反之亦然。
    entry = TMP / "original/markdown_sample.py"
    entry.parent.mkdir()
    shutil.copyfile(ROOT / "tests/projects/entries" / entry.name, entry)
    assert sha(entry) == "78a03254033372f140726edaa44e1b9b70238c591b28403cdd4fdf30a45c0777"
    lock, = [x.split("\t") for x in LOCK.read_text().splitlines() if x.startswith("markdown\t")]
    assert lock[1:3] == ["3.5.2", "Markdown-3.5.2.tar.gz"] and lock[4].startswith("https://files.pythonhosted.org/")
    assert lock[3] == "e1ac7b3dc550ee80e602e71c1d168002f062e49f1b11e26a36264dafd4df2ef8"
    archive = entry.parent / lock[2]
    assert download(lock[4], archive) == lock[3]
    include = extract(archive, entry.parent / "src")
    _, code, out, err = run("cp-markdown", [sys.executable, "-BS", entry], TMP, {"PATH":"", "PYTHONPATH":str(include)})
    assert not code and not err and out
    return observe(label, entry, runtime, files, facts, out, include)


def main():
    assert ROOT == Path.cwd() and sys.version_info[:3] == (3, 12, 13)
    assert not any(key.startswith("RYUPY_") for key in os.environ)
    files, facts = catalog_files()
    marker, = (CLI.parent / "build").glob("ryupy-driver-*/out/runtime_payload.rs")
    rt = marker.parent / "dotnet-artifacts/bin/RyuPy.CPython/release" / DLL
    assert rt.read_bytes() in CLI.read_bytes()
    runtime, compiler = sha(rt), sha(CLI)
    receipt("tools", head=os.environ["GITHUB_SHA"], runtime=runtime, cli=compiler, probe=digest(PROBE))
    entries = {}
    for label in ("same-bytes", "observe"):
        entry = TMP / label / "observe.py"
        entry.parent.mkdir()
        entry.write_bytes(PROBE)
        entries[label] = entry
    source = entries["same-bytes"].parent
    for rel in CATALOG.values():
        f = source / rel
        f.parent.mkdir(exist_ok=True)
        f.write_bytes(files[rel])
    expected = []
    for name, version in (("limit39", "3.9.25"), ("cp", "3.12.13")):
        py = TMP / name / "bin/python"
        assert subprocess.check_output([py, "-IBS", "-c", "import sys;print(sys.version.split()[0])"]).decode().strip() == version
        _, code, out, err = run(name, [py, "-BS", "-X", "utf8", entries["same-bytes"]], TMP, {"PATH":""})
        assert not code and not err
        expected.append(inspect(out, source, None, None))
    a, b = expected
    assert a == b and all(r["file"] == r["origin"] == "current" and r["spec"] == "present" for r in a.values())
    assert a["html"]["path"] == a["html"]["locations"] == "current"
    assert a["html.parser"]["path"] == a["html.parser"]["locations"] == "none"
    receipt("oracle", fields=a)
    original = check("markdown", markdown, runtime, files, facts)
    denied = check("same-bytes", publish, entries["same-bytes"], runtime, files, facts)
    matches = check("observe", observe, entries["observe"], runtime, files, facts, a)
    assert runtime == sha(rt) and compiler == sha(CLI)
    receipt("result", original=original, same_bytes_not_authorized=denied,
            origin_contract=matches, timing=False, promotion=False)
    assert original and denied and matches, "三路须独立通过，不能相互替代"


if __name__ == "__main__":
    main()
