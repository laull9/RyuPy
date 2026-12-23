"""NetworkX 3.3 unchanged coreviews module vs package. Not the full project gate.
Args: RyuPy repo, sdist, optional Linux Release CLI, optionally second candidate CLI.
"""
from pathlib import Path
import hashlib
import io
import os
import subprocess
import sys
import tarfile
import tempfile

FILE = "42eea4ba93955415ca3941419173a1fb861012e3cbe9de953f22446990b96de1"
PROBE = """from collections.abc import Mapping
print(v.AtlasView.__bases__ == (Mapping,), v.MultiAdjacencyView.__bases__ == (v.AdjacencyView,))
print(v.UnionAtlas.__slots__, v.UnionMultiInner.__slots__)
d = {"a":{"weight":5}}
a = v.AtlasView(d)
old = a.copy()
d["b"] = {"weight":8}
a["a"]["weight"] = 7
print(isinstance(a, Mapping), len(a), list(a), d["a"], old)
try:
    a.other = 1
except AttributeError:
    print("no-dict")
adj = {"n":d}
multi = {"n":{"p":d}}
print(v.AdjacencyView(adj)["n"]["b"])
print(v.MultiAdjacencyView(multi)["n"]["p"]["a"])
r = {"a":{"weight":0},"c":{"weight":9}}
u = v.UnionAtlas(d, r)
print(len(u), sorted(u), u["a"], u["c"], u.copy()["a"])
print(v.UnionAdjacency(adj,{"n":r})["n"]["c"])
print(v.UnionMultiInner(adj, {"n":r})["n"]["c"])
print(v.UnionMultiAdjacency(multi, {"n":{"p":r}})["n"]["p"]["c"])
def node(n): return n != "b"
def edge(i,j): return j == "a"
def triple(i,j,k): return k != "a"
f = v.FilterAtlas(d,node)
f.other = 42
print(list(f), f.other, f["a"])
print(list(v.FilterAdjacency(adj,node,edge)["n"]))
print(list(v.FilterMultiInner(adj,node,edge)["n"]))
print(list(v.FilterMultiAdjacency(multi,node,triple)["n"]["p"]))
"""

def prepare(archive, dest):
    raw = archive.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "0c127d8b2f4865f59ae9cb8aafcd60b5c70f3241ebd66f7defad7c4ab90126c9"
    (dest / "_dist").mkdir()
    (dest / "_dist/networkx-3.3.tar.gz").write_bytes(raw)
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:gz") as ar:
        for info in ar:
            if info.isdir():
                continue
            assert info.name.startswith("networkx-3.3/") and info.isfile() and info.size < 2097152
            p = dest / "networkx-3.3" / info.name
            assert p.resolve().is_relative_to(dest / "networkx-3.3")
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open("xb") as fp:
                fp.write(ar.extractfile(info).read())
    _, rows = load_inputs(repo)
    [row] = [r for r in rows if r["id"] == "networkx" and r["version"] == "3.3"]
    sources, [path] = audit_sources(repo, dest, [row])
    print("Audited files:", len(sources["networkx==3.3"]["files"]))
    original = Path(path) / "networkx/classes/coreviews.py"
    assert sha256(original) == FILE
    return original.read_bytes(), Path(path), row

def run(cmd, cwd, environ, expect=None):
    p = subprocess.run(cmd, cwd=cwd, env=environ, timeout=180, capture_output=True)
    assert not p.returncode and not p.stderr, (cmd, p.returncode, p.stderr[:1024])
    if expect is not None:
        assert (p.stdout,p.stderr) == expect, (cmd, p.stdout,p.stderr)
    return (p.stdout,p.stderr)

def trial(cli, work, data, expected):
    inputs = work / "inputs"
    evidence = work / "evidence"
    inputs.mkdir(parents=True)
    evidence.mkdir()
    entry = inputs / "main.py"
    entry.write_text("import coreviews as v\n" + PROBE)
    module = inputs / "coreviews.py"
    module.write_bytes(data)
    assert sha256(module) == FILE
    run([sys.executable, "-EBS", entry], inputs, env, expected)
    if cli is None:
        print("CPython package == standalone unchanged file; no product CLI requested.")
        return True
    ok = True
    key = sha256(cli)
    jit = inputs / "jit"
    try:
        run([cli, "--native", "build", entry, "-o", jit], work, env)
        for pic in ("0","1"):
            run([jit / "main"], work, dict(env, RYUPY_PIC=pic), expected)
        print(key, "JIT PIC 0/1 passed")
    except AssertionError as e:
        print(key, "JIT failed", e)
        ok = False
    row, exe = build(cli,entry,[],inputs / "aot", evidence,env)
    assert sha256(module) == FILE and sha256(cli) == key
    if not exe:
        print(key, "OneFile build failed", row, (evidence/"build.stderr").read_bytes()[:1024])
        return False
    result, streams = relocate(exe, inputs, evidence)
    if result["failure"] or result["exit"] != 0 or streams != expected:
        print(key, "OneFile run failed", result, streams)
        return False
    print(key, "relocated OneFile passed")
    return ok

if __name__ == "__main__":
    if not __debug__ or not 3 <= len(sys.argv) <= 5: raise SystemExit(__doc__)
    repo, archive, *arms = (Path(p).resolve(strict=True) for p in sys.argv[1:])
    sys.path.insert(0, str(repo / "tests"))
    from run_projects_onefile import audit_sources,build,host_rid,load_inputs,relocate,sha256
    assert sys.implementation.name == "cpython" and sys.version_info[:3] == (3,12,13)
    assert host_rid() == "linux-x64"
    env = {k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
    with tempfile.TemporaryDirectory() as tmp:
        package = Path(tmp)
        data, source, row = prepare(archive,package)
        intro = "import sys\nsys.path.insert(0, " + repr(str(source)) + ")\n"
        full = package / "probe.py"
        full.write_text(intro + "from networkx.classes import coreviews as v\n"
                        "assert v.__file__ == " + repr(str(source / "networkx/classes/coreviews.py")) + "\n" + PROBE)
        expected = run([sys.executable, "-IBS", full], package, env)
        assert hashlib.sha256(expected[0]).hexdigest() == "89d589a00ebaf27cc49380e506a44890f7c80ea972ed2a97b09168ca68444039"
        audit_sources(repo, package, [row])
        print(hashlib.sha256(expected[0]).hexdigest(), expected[0])
    with tempfile.TemporaryDirectory() as tmp:
        results = [trial(cli, Path(tmp)/str(i), data, expected) for i,cli in enumerate(arms or [None])]
        if not results[-1]: raise SystemExit(1)
