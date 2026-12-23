"""隔离执行，复用原始两个入口和 loader 见证；不修改检出或目标程序。"""
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import tarfile
import shutil
import sys
import urllib.request

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "batch_body"
sys.path.insert(0, str(BASE))
import run
from stage import put, require
from check import sha


def batch(work, out):
    # 只给原 ops8/16/64 子进程新开独立文件，cp、off2、phase2 不启用。
    runner = work / "checked"
    runner.mkdir()
    src = (BASE / "check.py").read_text()
    marker = "                   RYUPY_BATCH_NONCE=nonce)"
    src = put(src, marker, marker + """
    if mode == "ops":
        env.update(RYUPY_SITE_TRACE=str(out / "sites.json"), RYUPY_SITE_SCOPE="parse")""")
    (runner / "check.py").write_text(src)
    shutil.copyfile(BASE / "review.py", runner / "review.py")
    run.TOOLS = runner
    run.main(work, out)
    for tag in ("cp", "off2", "phase2"):
        require(not (out / tag / "sites.json").exists(), "unexpected observer")


def loader(root, out):
    # 保留相同的三重映像、stdin 管道和输出哨兵；另存实际 pid 和加载快照。
    path = run.REPO / "tests/validation/native_codec_file/probe.py"
    require(run.revision("HEAD:tests/validation/native_codec_file/probe.py") ==
            "e35eb71b17828e53ad143bc502cb16e93a7a775d", "loader changed")
    src = put(path.read_text(), "                    fields = line.split(None, 5)",
              """                    assert "libpython" not in line.lower()
                    fields = line.split(None, 5)""")
    marker = '                    assert identity((base / "fd/0").stat()) == identity(pipe)'
    src = put(src, marker, marker + """
                    global last_maps
                    last_maps = dict(pid=proc.pid, mapped={k: (str(p), inode, h)
                                                          for k, (p, inode, h) in wanted.items()})""")
    # 原 build 使用 capture；在同一 Popen 保存 CLI pid，核验事务编译阶段的 catalog 输出根。
    src = put(src, "    proc = subprocess.run(args, input=data, capture_output=True, timeout=90, env=env, cwd=cwd)\n"
              "    return proc.returncode, proc.stdout, proc.stderr", """    global last_pid
    with subprocess.Popen(args, stdin=-1, stdout=-1, stderr=-1, env=env, cwd=cwd) as proc:
        last_pid = proc.pid
        try:
            stdout, stderr = proc.communicate(input=data, timeout=90)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        return proc.returncode, stdout, stderr""")
    instrument = root / "witness.py"
    instrument.write_text(src)
    shutil.copyfile(instrument, out / "witness.py")
    spec = importlib.util.spec_from_file_location("witness", instrument)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


CATALOG = {
    "_markupbase": "_markupbase.py", "html": "html/__init__.py",
    "html.entities": "html/entities.py", "html.parser": "html/parser.py",
}
VERSION = "cpython-3.12.13-catalog-2"


def catalog_files():
    folder = run.REPO / "crates/ryupy-driver/catalog"
    archive, metadata = folder / "cpython-sources.tar", folder / "facts-v2.json"
    assert sha(archive) == "7a6f3d5a28f5bcc7843e81ecb2433867408d61441c53041e1ecf299b1bb9b34b"
    assert sha(metadata) == "d5ee79ab3de5a2b1a28ba6d618061edae506b06a289b2f0912a49777ce8e2721"
    with tarfile.open(archive) as tar:
        members = tar.getmembers()
        assert [m.name for m in members] == [*CATALOG.values(), "LICENSE.txt", "manifest.json"]
        assert all(m.isfile() for m in members)
        files = {m.name: tar.extractfile(m).read() for m in members}
    files["legacy-manifest.json"] = files.pop("manifest.json")
    files["manifest.json"] = metadata.read_bytes()
    facts = json.loads(files["manifest.json"])
    assert facts["catalog_version"] == VERSION
    return files, facts["modules"]


def audit_sources(dist, pid, source, originals, rows, refs, receipt):
    files, facts = catalog_files()
    env = {v["module"]: v for v in rows}
    assert len(env) == len(rows) and all(v["compiled"] is True for v in rows)
    assert {k for k, v in env.items() if v["catalog_authenticated"]} == CATALOG.keys()
    # JIT compile(inner) → canonicalize(internal) → rename。报告记录编译候选的绝对路径；
    # 检查同一次实际 CLI pid，不能把这个旧路径拿来替代产品中相对根和真实字节。
    base = Path("compiler-sources") / VERSION
    deployed = dist / "internal" / base
    assert deployed.resolve(strict=True) == deployed
    shipped = {str(p.relative_to(deployed)): p for p in deployed.rglob("*") if p.is_file()}
    assert shipped.keys() == files.keys()
    assert not any(p.is_symlink() for p in deployed.rglob("*"))
    assert all(p.read_bytes() == files[k] for k, p in shipped.items())
    assert set(dist.rglob("*.py")) == {deployed / f for f in CATALOG.values()}
    assert not list(dist.rglob("*.pyc"))
    receipt["catalog"] = {}
    receipt["compiler_source_retention"] = dict(pid=pid, version=VERSION, source_free=False,
        deployed={str(p.relative_to(dist)): sha(p) for p in shipped.values()})
    candidate = None
    for name, ref in refs.items():
        provider = ref["provider"]
        assert provider in (None, "user_source", "csharp_runtime", "cpython_source")
        if provider not in ("user_source", "cpython_source"):
            continue
        path = Path(ref["source"])
        decision = env[name]
        assert ref["status"] == "source_selected"
        if provider == "user_source":
            assert decision["execution"] == "LegacySingleton" and decision["catalog_authenticated"] is False
            assert ref["provenance_authorized"] is False and ref["catalog"] is None
            assert path.resolve(strict=True) == path
            key = str(path.relative_to(source))
            assert path.read_bytes() == originals[key]
            receipt["source"][name] = [key, sha(path)]
            continue
        key = CATALOG[name]
        token = facts[name]
        assert ref["catalog"] == token and ref["version"] == token["source_version"]
        assert ref["provenance_authorized"] is True and ref["registration"] == "candidate"
        assert decision["catalog_authenticated"] is True and decision["candidate"] is True
        instance = name == "html.parser"
        assert decision["execution"] == ("InstanceGlobals" if instance else "LegacySingleton")
        assert decision["relative_from_import"] is instance and decision["ordinary_name_handlers"] is instance
        if instance:
            assert decision["reason"] == "compiler-catalog-authenticated-source"
        candidate = candidate or path.relative_to(dist.parent).parts[0]
        assert re.fullmatch(rf"\.ryupy-cpython-jit-{pid}-[0-9]+", candidate)
        assert path == dist.parent / candidate / base / key
        receipt["catalog"][name] = dict(source=str(path), execution=decision["execution"],
            deployed=str(shipped[key].relative_to(dist)), sha256=sha(shipped[key]))
    assert receipt["catalog"].keys() == CATALOG.keys()
    assert receipt["source"].keys() | CATALOG.keys() == env.keys()
    assert len(receipt["source"]) > 1
    assert receipt["source"]["__main__"] == ["markdown/__main__.py", sha(source / "markdown/__main__.py")]


def markdown(work, out):
    out.mkdir()
    root, cwd, source = work / "md-input", work / "移 位", work / "md-src"
    cwd.mkdir()
    root.mkdir()
    (cwd / "ordinary").write_bytes(b"keep")
    m = loader(root, out)
    m.REPO = root  # 只让 md_source 在私有目录寻找 sdist；CLI 保持检出构建。
    row, = [s.split("\t") for s in (run.REPO / "tests/projects/lock.tsv").read_text().splitlines()
            if s.startswith("markdown\t")]
    assert row[1:3] == ["3.5.2", "Markdown-3.5.2.tar.gz"] and row[4].startswith("https://files.pythonhosted.org/")
    archive = root / "third_party/projects/_dist" / row[2]
    archive.parent.mkdir(parents=True)
    with urllib.request.urlopen(row[4], timeout=30) as response, archive.open("xb") as dest:
        shutil.copyfileobj(response, dest)
    assert sha(archive) == row[3]
    originals, doc = m.md_source(source)
    m.WITNESS = ("stdin-map", b"", ["--file=" + m.OUTPUT], doc)
    env = dict(LC_ALL="C.UTF-8", PATH=os.environ["PATH"], DOTNET_ROOT=os.environ["DOTNET_ROOT"],
               HOME=str(root), TMPDIR=str(root), DOTNET_NOLOGO="1", DOTNET_CLI_TELEMETRY_OPTOUT="1",
               NO_COLOR="1", COLUMNS="80")
    entry = source / "markdown/__main__.py"
    receipt = dict(entry=sha(entry), archive=sha(archive), doc=m.sha(doc), cli=sha(m.CLI),
                   flags=m.FLAGS + m.WITNESS[2], source={}, oracles={}, runs={}, dynamic_execution="unverified")
    refs = []
    for py, version in ((Path(sys.executable), "3.12.13"), (m.CP[1], "3.9.25")):
        actual = m.capture([py, "-BS", "-c", "import sys;print(sys.implementation.name,sys.version.split()[0])"],
                           b"", env, cwd)
        assert actual == (0, f"cpython {version}\n".encode(), b"")
        status, html = m.runfile([py, "-BS", entry], dict(env, PYTHONPATH=str(source), PYTHONHASHSEED="0"),
                                 cwd, m.WITNESS)
        assert status == (0, b"", b"") and html and html != m.OLD
        (out / f"cp-{version}.html").write_bytes(html)
        refs.append(html)
        receipt["oracles"][version] = dict(python=sha(py), html=m.sha(html))
    assert refs[0] == refs[1]

    a, b = (work / d / "bin/RyuPy.Runtime/release" / m.RUNTIME for d in ("out", "codec"))
    assert sha(a) != sha(b)
    dist = work / "md-dist"
    m.build(entry, dist, b.parent, env, cwd, source)
    assert originals == {str(p.relative_to(source)): p.read_bytes() for p in source.rglob("*.py")}
    for key in ("module-environment.json", "__main__.source-plan.json"):
        shutil.copyfile(dist / "internal" / key, out / key)
    rows = json.loads((out / "module-environment.json").read_bytes())["modules"]
    refs_by_name = json.loads((out / "__main__.source-plan.json").read_bytes())["modules"]
    audit_sources(dist, m.last_pid, source, originals, rows, refs_by_name, receipt)
    assert receipt["cli"] == sha(m.CLI)
    shutil.rmtree(source)
    moved = cwd / "fixed"
    shutil.move(dist, moved)
    exe, app, dll = moved / "__main__", moved / "internal/__main__.dll", moved / "internal" / m.RUNTIME
    def files():
        return {str(p.relative_to(moved)): sha(p) for p in moved.rglob("*") if p.is_file()}
    original = files()
    child = dict(env, PATH="", PYTHONPATH="/absent", PYTHONHOME="/missing")
    shutil.copyfile(a, dll)
    target = cwd / m.OUTPUT
    assert target.is_file() and target.read_bytes() == refs[0]
    target.unlink()
    before = set(cwd.iterdir())
    off = m.capture([exe, *m.FLAGS, *m.WITNESS[2]], doc, child, cwd)
    assert off[:2] == (1, b"") and b"AttributeError: module 'codecs' has no attribute 'open'" in off[2]
    assert not target.exists() and set(cwd.iterdir()) == before and sha(dll) == sha(a)
    (out / "codec-off.stderr").write_bytes(off[2])
    receipt["codec_off"] = dict(runtime=sha(a), exit=off[0], created=False)
    shutil.copyfile(b, dll)
    for tag in ("off", "on", "repeat"):
        trace = out / (tag + ".json")
        nonce = secrets.token_hex(16)
        observed = dict(child, RYUPY_SITE_TRACE=str(trace), RYUPY_SITE_SCOPE="main", RYUPY_BATCH_NONCE=nonce)
        assert not trace.exists() and files() == original
        status, html = m.loader_witness(exe, app, dll, child if tag == "off" else observed, cwd)
        assert status == (0, b"", b"") and html == refs[0] and files() == original
        assert trace.exists() is (tag != "off")
        (out / (tag + ".html")).write_bytes(html)
        receipt["runs"][tag] = dict(**m.last_maps, nonce=nonce, html=m.sha(html))
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("assertions required")
    work, evidence = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
    batch(work, evidence)
    markdown(work, evidence / "markdown")
