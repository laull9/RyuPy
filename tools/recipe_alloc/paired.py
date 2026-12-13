"""复用原两项目的生成 CLI、oracle 与实载校验。只替换已核验的临时 Runtime。"""
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "batch_sites"))
import measure
from measure import run, sha
from check import FULL, verify

DLL = "RyuPy.Runtime.dll"
ORDER = ("off-B", "a0", "b0", "b1", "a1")


def read(path):
    return json.loads(path.read_bytes())


def runtimes(work, name):
    dirs = {k: work / (name if k == "A" else name + "-B") / "bin/RyuPy.Runtime/release" / DLL for k in "AB"}
    assert sha(dirs["A"]) != sha(dirs["B"])
    return dirs


def freeze(root):
    return {p.relative_to(root): sha(p) for p in root.rglob("*") if p.is_file()}


def exchange(root, original, runtime):
    dst = root / "internal" / DLL
    assert not dst.is_symlink() and dst.stat().st_nlink == 1
    shutil.copyfile(runtime, dst)
    expected = {**original, dst.relative_to(root): sha(runtime)}
    assert freeze(root) == expected
    return expected


def batch(work, out):
    # 原始 A 完整协议（含 oracle、映像、向量、phase 与 ops 前缀）不变。
    run.main(work, out)
    manifest = read(out / "manifest.json")
    dist = work / "instrumented"
    original = freeze(dist)
    runtime = runtimes(work, "out")
    assert manifest["mapped"][DLL] == sha(runtime["A"]) == original[Path("internal") / DLL]
    for tag in ORDER:
        mode = "off" if tag == "off-B" else "phase"
        arm = tag[-1] if mode == "off" else tag[0].upper()
        expected = exchange(dist, original, runtime[arm])
        try:
            subprocess.run([sys.executable, "-IBS", run.TOOLS / "check.py", tag, "64", mode],
                           cwd=work, timeout=45, check=True)
        finally:
            if (work / tag).is_dir():
                shutil.copytree(work / tag, out / tag)
        assert freeze(dist) == expected
        witness = read(out / tag / "receipt.json")
        assert witness["mapped"] == {**manifest["mapped"], DLL: sha(runtime[arm])}
        assert witness["digest"] == FULL and (out / tag / "stdout").read_bytes() == (out / "cp/stdout").read_bytes()
        assert (out / tag / "probe.json.alloc").exists() == (mode == "phase")


def markdown(work, out):
    # 保留既有双 CP、未创建目标、4 个 compiler-sources、源移除与 codec 关反例。
    # 从原 loader 暂存已锁定的参数、输入和空 PATH 环境；不改动第一次运行。
    context = []
    original_loader = measure.loader

    def remember(root, evidence):
        m = original_loader(root, evidence)
        witness = m.loader_witness

        def capture(exe, app, dll, env, cwd):
            if not context:
                assert not any(k.startswith("RYUPY_") for k in env) and env["PATH"] == ""
                context.append((m, witness, exe, app, dll, env, cwd))
            return witness(exe, app, dll, env, cwd)

        m.loader_witness = capture
        return m

    measure.loader = remember
    try:
        measure.markdown(work, out)
    finally:
        measure.loader = original_loader
    (m, witness, exe, app, dll, child, cwd), = context
    base = read(out / "receipt.json")
    runtime = runtimes(work, "codec")
    assert sha(dll) == sha(runtime["A"]) == base["runs"]["off"]["mapped"][DLL][2]
    expected_html = (out / "cp-3.12.13.html").read_bytes()
    assert expected_html == (out / "cp-3.9.25.html").read_bytes()
    assert m.sha(expected_html) == "54f20a68ed9af3645bd1bda68a0aae5961b1b3eb57b457b468794f013e372b93"
    original = freeze(exe.parent)
    for tag in ORDER:
        arm = "B" if tag == "off-B" else tag[0].upper()
        expected = exchange(exe.parent, original, runtime[arm])
        path = out / (tag + ".json")
        nonce = secrets.token_hex(16)
        env = dict(child, RYUPY_SITE_TRACE=str(path), RYUPY_SITE_SCOPE="main", RYUPY_BATCH_NONCE=nonce)
        assert not path.exists()
        status, html = witness(exe, app, dll, child if tag == "off-B" else env, cwd)
        assert status == (0, b"", b"") and html == expected_html and freeze(exe.parent) == expected
        assert path.exists() == (tag != "off-B")
        mapped = m.last_maps["mapped"]
        for name, (location, inode, digest) in mapped.items():
            p, i, h = base["runs"]["off"]["mapped"][name]
            assert location == p and list(inode) == i and digest == (sha(runtime[arm]) if name == DLL else h)
        (out / (tag + ".html")).write_bytes(html)
        (out / (tag + ".receipt.json")).write_text(json.dumps(dict(**m.last_maps, nonce=nonce, html=m.sha(html))))


def sample(folder, tag, is_md):
    arm = tag[0].upper()
    trace = read(folder / (tag + ".json" if is_md else tag + "/probe.json.alloc"))
    receipt = read(folder / (tag + ".receipt.json" if is_md else tag + "/receipt.json"))
    assert trace["arm"] == arm and not trace["invalid"] and trace["thread"] > 0
    assert (trace["nonce"], trace["pid"]) == (receipt["nonce"], receipt["pid"])
    rows = trace["process_thread_pattern_deque"]
    assert len(rows) == (1 if is_md else 73)
    for process, thread, pattern, deque in rows:
        assert process >= thread > 0 and min(pattern, deque) >= 0
        if arm == "A":
            assert pattern == deque == 0
    if not is_md:
        baseline = read(folder / tag / "probe.json")
        verify(baseline, 73, False, receipt["pid"], receipt["nonce"])
        assert all(r["bytes"] <= t[1] and r["tid"] == trace["thread"] for r, t in zip(baseline["rows"], rows))
        rows = rows[9:]
    sums = [sum(column) for column in zip(*rows)]
    if arm == "B":
        assert sums[2] > 0
    return sums


def compare(folder, is_md):
    rows = {tag: sample(folder, tag, is_md) for tag in ORDER[1:]}
    assert rows["b0"][2:] == rows["b1"][2:]
    savings = [[rows["a"+i][j] - rows["b"+i][j] for j in range(2)] for i in "01"]
    return dict(process_thread_pattern_deque=rows, process_thread_A_minus_B=savings)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("assertions required")
    work, out = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
    assert run.revision("HEAD:tools/batch_body") == "c59baa63cc96beed8c63565e86bf97621c72eeb6"
    assert run.revision("HEAD:tools/batch_sites") == "27c7521047ce10e4b620bbced686a63559e73b01"
    assert run.revision("HEAD:runtime/RyuPy.Runtime") == "e331be5bca1dcae4f4f398c3553a6396f4494c31"
    batch(work, out)
    markdown(work, out / "markdown")
    result = dict(head=run.revision("HEAD"), recipe_source=sha(HERE / "NativeRecipes.cs.txt"), arm_order=ORDER,
                  scope="JIT managed allocations only; process-wide GC and current thread; no speed claim",
                  batch_64_requests=compare(out, False), markdown_module_root=compare(out / "markdown", True),
                  promotion=False, timing=None, metadata_duplication="unresolved", source_free=False,
                  dynamic_execution="unverified")
    print(json.dumps(result, indent=2))
    (out / "allocations.json").write_text(json.dumps(result, indent=2))
