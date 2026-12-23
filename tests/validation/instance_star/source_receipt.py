"""原始来源的闭图、顶层语法、实际事件与逐模块 HIR 分开取证。无发射许可。"""
import ast
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT / "tests")]
import fetch_projects
from gate import BASE, CLI, ENV, PY

ARCHIVE = "a1bac0ce561155ecc3ed78ca94d3c9378656ad4c94c1270de543f621420f94ad"
ENTRY = "a8a097e28016d41efe5aca02b8a62615dee5da648b3f7a06119363c9ea121584"
TRACE = "1e0b26329ac8a461902ba65ebec06fce548ca9c1711dfd479a4611aba9ee7cb1"
SAMPLE = ROOT / "tests/projects/entries/pyparsing_sample.py"
CASE = "original_sites_tests::resolved_sources"


def digest(path):
    assert path.resolve(strict=True) == path and path.is_file() and path.stat().st_nlink == 1
    return sha256(path.read_bytes()).hexdigest()


def original(work):
    row, = [s.split("\t") for s in fetch_projects.LOCK.read_text().splitlines() if s.startswith("pyparsing\t")]
    assert row[:4] == ["pyparsing", "3.1.2", "pyparsing-3.1.2.tar.gz", ARCHIVE]
    assert row[4].startswith("https://files.pythonhosted.org/packages/") and digest(SAMPLE) == ENTRY
    dist = work / row[2]
    assert fetch_projects.download(row[4], dist) == ARCHIVE and digest(dist) == ARCHIVE
    return SAMPLE, fetch_projects.extract(dist, work / "source") / "pyparsing"


def fixture(root):
    pkg = root / "catalog"
    pkg.mkdir()
    entry = root / "client.py"
    entry.write_text("import catalog\nprint(catalog.ok)\n")
    (pkg / "__init__.py").write_text(
        "from .issuer import left as first, right as second\nfrom .viewer import *\n")
    (pkg / "issuer.py").write_text("left = []\nright = []\n")
    (pkg / "viewer.py").write_text(
        "from .issuer import left as held, right as seen\nfrom . import first\n"
        "ok = held is first and first is not seen\n")
    return entry, pkg


def oracle(entry, package, old):
    traces = []
    for exe, version in [(old, "3.9.25"), (PY, "3.12.13")]:
        assert sp.check_output([exe, "-IBS", "-c", "import sys; print(sys.version.split()[0])"],
                               env=ENV, timeout=10).decode().strip() == version
        cp = sp.run([exe, "-IBS", HERE / "source_events.py", entry, package],
                    capture_output=True, env=ENV, timeout=45)
        assert cp.returncode == 0 and not cp.stderr, (version, cp.stderr)
        trace = json.loads(cp.stdout)
        plain = sp.run([exe, "-BS", entry], capture_output=True, timeout=45,
                       env=dict(ENV, PYTHONPATH=str(package.parent)))
        assert plain.returncode == 0 and not plain.stderr and plain.stdout == trace["output"].encode()
        traces.append(trace)
    assert traces[0] == traces[1]
    return traces[0]


def rust_graph(entry, root):
    env = dict(os.environ, RYUPY_TEST_SOURCE_ENTRY=str(entry), RYUPY_TEST_SOURCE_ROOT=str(root))
    proc = sp.run(["cargo", "test", "--locked", "-p", "ryupy-driver", "--lib", CASE,
                   "--", "--exact", "--ignored", "--nocapture"], env=env, cwd=ROOT,
                  stdout=sp.PIPE, text=True, timeout=300)
    assert proc.returncode == 0 and "1 passed; 0 failed" in proc.stdout, proc.stdout
    line, = [v for v in proc.stdout.splitlines() if v.startswith("SOURCE_RECEIPT ")]
    return json.loads(line.split(" ", 1)[1])


def coordinates(path, package, ids):
    raw = path.read_bytes()
    starts = [0] + [i + 1 for i, b in enumerate(raw) if b == 10]

    def pos(x):
        return [starts[x.lineno - 1] + x.col_offset, starts[x.end_lineno - 1] + x.end_col_offset]

    rows = []
    for stmt in ast.parse(raw).body:
        if not isinstance(stmt, (ast.Import, ast.ImportFrom)):
            continue
        kind = "import" if isinstance(stmt, ast.Import) else "from"
        names = [[a.name, a.asname, pos(a)] for a in stmt.names]
        raw_name = getattr(stmt, "module", None)
        level = getattr(stmt, "level", 0)
        target = None
        if level:
            assert level == 1
            src = package + ("." + raw_name if raw_name else "")
            target = [src, ids[src]]
        rows.append([stmt.lineno, kind, level, raw_name, names, pos(stmt), target])
    return rows


def verify(paths, graph, trace):
    ids = {n: g["id"] for n, g in graph.items()}
    assert paths.keys() == graph.keys() and len(set(ids.values())) == len(ids)
    assert trace["loaded"].keys() <= graph.keys()
    for name, path in paths.items():
        g = graph[name]
        assert g["sha256"] == digest(path) and g["instance"] == (name != "__main__")
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        assert g["package"] == package and g["sites"] == coordinates(path, package, ids)
        if name not in trace["loaded"]:
            continue
        assert trace["loaded"][name] == g["sha256"]
        expected, writes = [], []
        for line, kind, _, raw, names, _, src in g["sites"]:
            if src:
                expected.append([line, src[0]])
                writes.extend([line, src[0], key, alias or key] for key, alias, _ in names if key != "*")
            elif kind == "import":
                expected.extend([line, key] for key, _, _ in names)
            else:
                expected.append([line, raw])
        assert expected == [e[1:3] for e in trace["events"] if e[0] == name]
        assert writes == [e[1:5] for e in trace["bindings"] if e[0] == name]
    if "catalog" in paths:
        assert [e[3] for e in trace["events"]] == ["cold", "cold", "warm", "initializing"]
        assert trace["output"] == "True\n"
    else:
        assert sha256(json.dumps(trace, sort_keys=True, separators=(",", ":")).encode()).hexdigest() == TRACE
        assert trace["partial"] == [["pyparsing.helpers", 7, "pyparsing.core", "__diag__", "__diag__", 62, 189]]
        assert trace["nested"] == [["pyparsing.core", 81, "functools"]]
        assert [e[4:6] for e in trace["bindings"] if e[6].startswith("module:")] == [
            ["unicode", 37], ["testing", 245], ["common", 246]]
        assert Counter(e[3] for e in trace["events"]) == dict(cold=9, warm=17, initializing=1, absolute=43)


def negative(paths, graph, trace):
    for i in range(5):
        g, t = deepcopy(graph), deepcopy(trace)
        first = g["catalog"]["sites"][0]
        if i == 0:
            first[5][0] += 1
        elif i == 1:
            first[4].reverse()
        elif i == 2:
            first[4][0][1] = "second"
        elif i == 3:
            first[6][1] = g["catalog.viewer"]["id"]
        else:
            t["events"][2][3] = "cold"
        try:
            verify(paths, g, t)
        except AssertionError:
            continue
        raise AssertionError(("accepted mutant", i))


def exercise(entry, package, old, evidence):
    paths = {"__main__": entry, package.name: package / "__init__.py"}
    paths.update({package.name + "." + p.stem: p for p in package.glob("*.py") if p.stem != "__init__"})
    if entry == SAMPLE:
        paths["pyparsing.diagram"] = package / "diagram/__init__.py"
    before = {p: digest(p) for p in paths.values()}
    trace = oracle(entry, package, old)
    graph = rust_graph(entry, package.parent)
    evidence.write_text(json.dumps(dict(authority=False, stock=trace, isolated_hir=graph), sort_keys=True))
    verify(paths, graph, trace)
    if entry != SAMPLE:
        negative(paths, graph, trace)
    assert before == {p: digest(p) for p in paths.values()}
    for name, row in graph.items():
        print("isolated HIR", name, len(row["sites"]), "sites;", len(row["hir"]), "diagnostics",
              [(d["code"], d["primary"][1], d["message"]) for d in row["hir"][:1]])
    print("stock only", package.name, Counter(e[3] for e in trace["events"]),
          "bindings", len(trace["bindings"]), "receipt", digest(evidence))


def refused(work, evidence, label, entry, package, args, reason):
    out = work / label
    out.mkdir()
    cmd = [CLI, "--native", *args, "build", entry, "-o", out, "-I", package.parent]
    proc = sp.run(cmd, cwd=work, capture_output=True, timeout=90, env=ENV)
    diagnostic = proc.stderr.decode().replace(str(work), "<work>").replace(str(ROOT), "<repo>")
    (evidence / (label + ".json")).write_text(json.dumps(dict(
        mode=label, exit=proc.returncode, stderr=diagnostic, stdout_size=len(proc.stdout),
        cli=sha256(CLI.read_bytes()).hexdigest(), entry=digest(entry), product=(out / entry.stem).exists())))
    assert proc.returncode == 1 and not (out / entry.stem).exists(), (label, diagnostic[:500])
    assert "E0100" in diagnostic and reason in diagnostic, (label, diagnostic[:500])
    print(label, "product refused; diagnostics retained:", diagnostic.splitlines()[:3])


if __name__ == "__main__":
    assert __debug__ and sys.version_info[:3] == (3, 12, 13) and CLI.is_file()
    evidence = Path(os.environ["RUNNER_TEMP"]) / "native-source-receipts"
    evidence.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        entry, package = original(work)
        exercise(entry, package, sys.argv[2], evidence / "original.json")
        exercise(*fixture(work), sys.argv[2], evidence / "mutants.json")
        # 两次正常产品编译都应拒绝：上面的诊断不会改变发射资格。
        refused(work, evidence, "full-default", entry, package, [], "from ... import *")
        names = "pyparsing.util,pyparsing.exceptions,pyparsing.actions,pyparsing.results,pyparsing.core,pyparsing.helpers:__diag__"
        refused(work, evidence, "full-s2", entry, package, [*BASE, "pyparsing", "--experimental-instance-star-plan", names],
                "不授权子模块发现")
