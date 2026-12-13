"""Serial native sys limit; unchanged Markdown diagnostics are not project scores."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile


CLI = Path(sys.argv[1]).resolve()
CP = (sys.argv[2], sys.executable)
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("RYUPY_", "PYTHON"))}
CHILD = dict(ENV, PATH="", PYTHONHOME="/missing", PYTHONPATH="/absent")
sha = lambda data: hashlib.sha256(data).hexdigest()


def checked(args, **kwargs):
    p = sp.run(args, capture_output=True, timeout=40, **kwargs)
    assert not p.returncode and not p.stderr, (p.returncode, p.stderr[:600])
    return p.stdout


def verify_payload(root, catalog):
    files = {}
    for path in sorted(root.rglob("*")):
        assert not path.is_symlink(), path
        if not path.is_file():
            continue
        name = path.name.lower()
        if path.suffix.lower() in (".py", ".pyc", ".pyo") or name.startswith(
                ("libpython", "libryupy_cpython")) or name in (
                "ryupy-cpython.json", "cpython-provider.json", "ryupy.cpython.dll"):
            key = path.relative_to(root).as_posix()
            files[key] = path.read_bytes()
            role = "source" if path.suffix == ".py" else "unexpected-provider-or-bytecode"
            print("payload", role, key, sha(files[key]), flush=True)
    if not files:
        return
    assert catalog and all(key.endswith(".py") for key in files), sorted(files)
    # These are compiler inputs deployed with the product, not a provider or proof of execution.
    directory = Path("crates/ryupy-driver/catalog")
    manifest = (directory / "facts-v2.json").read_bytes()
    prefix = "internal/compiler-sources/" + json.loads(manifest)["catalog_version"] + "/"
    with tarfile.open(directory / "cpython-sources.tar") as tar:
        assert (root / prefix / "manifest.json").read_bytes() == manifest
        for local, member in (("legacy-manifest.json", "manifest.json"), ("LICENSE.txt", "LICENSE.txt")):
            assert (root / prefix / local).read_bytes() == tar.extractfile(member).read()
        sources = {prefix + m.name: tar.extractfile(m).read() for m in tar
                   if m.isfile() and m.name.endswith(".py")}
    report = (root / "internal/module-environment.json").read_bytes()
    print("compiler decisions", sha(report), "catalog", sha(manifest), flush=True)
    rows = json.loads(report)["modules"]
    for key, data in files.items():
        assert key in sources and data == sources[key], key
        module = key.removeprefix(prefix).removesuffix(".py").removesuffix("/__init__").replace("/", ".")
        row, = [r for r in rows if r["module"] == module]
        print("catalog", key, module, row["execution"], "candidate", row["candidate"],
              "compiled", row["compiled"], "authenticated", row["catalog_authenticated"], flush=True)
        assert row["catalog_authenticated"] is True, key


def build(root, source, entry, *, catalog=False):
    out = root / "product"
    out.mkdir()
    diagnostics = ["--diagnostic-stages"] if catalog else []
    sp.run([CLI, "--native", "build", entry, "-I", source, "-o", out, *diagnostics],
           cwd=root, env=ENV, check=True, timeout=120)
    moved = root / ("移动 " + entry.stem)
    out.rename(moved)
    print(entry.stem, "entry", sha(entry.read_bytes()),
          "PE", sha((moved / "internal" / (entry.stem + ".dll")).read_bytes()),
          "runtime", sha((moved / "internal/RyuPy.Runtime.dll").read_bytes()), flush=True)
    verify_payload(moved, catalog)
    shutil.rmtree(source)
    return moved / entry.stem


def limits(root):
    source = root / "limits"
    source.mkdir()
    entry = source / "probe.py"
    code = Path(__file__).with_name("probe.py").read_text()
    entry.write_text(code)
    exe = build(root, source, entry)
    for raw in (None, "91", "137", "0", "-3", "invalid", "2147483648"):
        limit = int(raw) if raw in ("91", "137") else 1000
        # CP setter in the same top-level frame: no wrapper frame at the recursion boundary.
        oracle = f"import sys; sys.setrecursionlimit({limit})\n" + code if limit < 200 else code
        expected = f"{limit}\npositional rejected\nkeyword rejected\n"
        if limit < 200:
            expected += f"17\nlimit reached\n17 {limit}\n"
        expected += f"-1 {limit}\n"
        for cp in CP:
            assert checked([cp, "-IBS", "-c", oracle], env=ENV) == expected.encode()
        env = CHILD if raw is None else dict(CHILD, RYUPY_RECURSION_LIMIT=raw)
        assert checked([exe], env=env, cwd=root) == expected.encode()
        print("limit", raw, limit, sha(expected.encode()), flush=True)


def markdown(root):
    raw = Path("third_party/projects/_dist/Markdown-3.5.2.tar.gz").read_bytes()
    assert sha(raw) == "e1ac7b3dc550ee80e602e71c1d168002f062e49f1b11e26a36264dafd4df2ef8"
    print("Markdown diagnostic only; archive", sha(raw), flush=True)
    source = root / "src"
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        for f in tar:
            if f.isfile() and f.name.startswith("Markdown-3.5.2/markdown/") and f.name.endswith(".py"):
                path = source / f.name.split("/", 1)[1]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(tar.extractfile(f).read())
        docs = {name: tar.extractfile(f"Markdown-3.5.2/docs/extensions/{name}.md").read()
                for name in ("extra", "md_in_html", "meta_data", "nl2br", "tables", "toc", "wikilinks")}
    manifest = "".join(sha(f.read_bytes()) + "  " + str(f.relative_to(source)) + "\n"
                       for f in sorted(source.rglob("*.py"), key=lambda p: str(p)))
    assert sha(manifest.encode()) == "e528448e31f490fb74ea89e2badfd76be207127f7578a41c30e9e878cbdb81e4"
    print("source manifest", sha(manifest.encode()), flush=True)
    entry = source / "markdown/__main__.py"
    flags = ["-e", "utf-8", "-o", "html"]
    refs = {}
    for name, data in docs.items():
        a, b = [checked([cp, "-BS", entry, *flags], env=dict(ENV, PYTHONPATH=str(source)),
                        input=data, cwd=root) for cp in CP]
        assert a and a == b, name
        refs[name] = a
    exe = build(root, source, entry, catalog=True)
    unknown = []
    for name, data in docs.items():
        p = sp.run([exe, *flags], env=CHILD, input=data, cwd=root, capture_output=True, timeout=40)
        print(name, "stdin/CP/out/err/exit", sha(data), sha(refs[name]), sha(p.stdout), sha(p.stderr),
              p.returncode, p.stderr.decode(errors="replace").splitlines()[-3:], flush=True)
        if p.returncode == 0 and p.stdout == refs[name] and not p.stderr:
            print(name, "matched CP", flush=True)
        elif (p.returncode == 1 and not p.stdout and b"Traceback" in p.stderr
              and b"AttributeError:" in p.stderr and b"getrecursionlimit" not in p.stderr
              and (b"util.py" in p.stderr or b"core.py" in p.stderr)):
            print(name, "blocked; not a pass", flush=True)
        else:
            unknown.append(name)
    assert not unknown, ("unexpected result or recursion getter regression", unknown)


if __name__ == "__main__":
    assert not sys.flags.optimize
    for py, version in zip(CP, ("3.9.25", "3.12.13")):
        assert checked([py, "-IBS", "-c", "import sys; print(sys.version.split()[0])"], env=ENV).strip() == version.encode()
    print("CLI", sha(CLI.read_bytes()), flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        limits(Path(tmp))
        markdown(Path(tmp))
