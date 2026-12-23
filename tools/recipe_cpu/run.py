"""独立诊断 12a17f89 的 A。原包、JIT 资格和目录 ILC 收据复用；不运行 AB 计时。"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

if not __debug__:
    raise SystemExit("必须启用断言")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "recipe_confirm")]
from builds import OUT, REV, SEM, WORK, blocks, md, publish, s3, sha256, write_json
from confirm import CLEAN, witness
import ownership
import sampling


def stock():
    assert s3.run.revision("HEAD") == REV and s3.run.revision("HEAD^{tree}") == "ddb72f3009c072cca8b33eaa9d4c8302ac427ea4"
    assert not any(k.startswith(("RYUPY_", "LD_PRELOAD", "CPU_RECEIPT_")) for k in os.environ)
    assert os.environ["GITHUB_RUN_ATTEMPT"] == "1" and sys.version_info[:3] == (3, 12, 13)
    ownership.selftest()
    so = WORK / "self.so"
    assert not so.exists()
    subprocess.run(["gcc", "-fPIC", "-Wall", "-Wextra", "-Werror", "-O2", "-fvisibility=hidden",
                    "-shared", "-o", so, HERE / "self.c", "-Wl,-z,now,-z,relro", "-lrt"], check=True)
    cli = sha256(s3.CLI)
    profiles = s3.build("A", WORK, SEM)
    hashes = {key: sha256(f) for key, f in profiles.items()}
    assert len(set(hashes.values())) == 2
    reader = s3.controls("A", WORK, SEM, profiles)
    batch = s3.stock_batch(WORK, SEM)
    markdown = s3.stock_markdown(WORK, SEM / "markdown")
    s3.qualify("A", WORK, SEM, profiles, batch, markdown)
    assert hashes == {key: sha256(f) for key, f in profiles.items()} and cli == sha256(s3.CLI)
    write_json(SEM / "A.json", dict(trigger=os.environ["GITHUB_SHA"], product=REV, cli=cli,
               runtimes=hashes, reader=reader, sampler=sha256(so), source=sha256(HERE / "self.c")))
    print("A 真实入口 JIT 与双 CP 资格通过；仅诊断目录 NativeAOT", flush=True)


def inspect(case, report):
    stock = s3.read(SEM / "A.json")
    so = WORK / "self.so"
    assert s3.run.revision("HEAD") == REV == stock["product"]
    assert stock["trigger"] == os.environ["GITHUB_SHA"] and sha256(s3.CLI) == stock["cli"]
    assert stock["sampler"] == sha256(so) and stock["source"] == sha256(HERE / "self.c")
    batch = case == "batch"
    profile = "out" if batch else "codec"
    if batch:
        src = WORK / "app"
        entry = src / "batch_report.py"
        paths = (WORK / "paths.txt").read_text().splitlines()
        sources = {k: v[1] for k, v in s3.read(SEM / "batch.json")["sources"].items()}
        expected, doc = (SEM / "cp/stdout").read_bytes(), None
        assert len(expected.splitlines()) == 73 and md.sha(expected) == "0441b551b4a76864790b1ad65f20d54fcc077485dac25bbec4df4b842cb1c17f"
    else:
        src = WORK / "md-src"
        md.REPO = WORK / "md-input"
        _, doc = md.md_source(src)
        entry, paths = src / "markdown/__main__.py", ["-I", src]
        receipt = s3.read(SEM / "markdown/receipt.json")
        sources = {k: v[1] for k, v in receipt["source"].items()}
        sources.update({k: v["sha256"] for k, v in receipt["catalog"].items()})
        expected = (SEM / "markdown/off.html").read_bytes()
        assert md.sha(expected) == s3.MARKDOWN
    report.update(oracle=md.sha(expected), sources=sources, document=md.sha(doc) if doc else None)
    runtime = WORK / profile / "bin/RyuPy.Runtime/release" / s3.DLL
    assert sha256(runtime) == stock["runtimes"][profile]
    proof = OUT / (case + "-build")
    target = WORK / ("独立 CPU " + case)
    worker = publish(entry, paths, "A", "standalone", runtime, sources, target, proof)
    shutil.rmtree(src)
    receipt = s3.read(proof / "receipt.json")
    exe = target / entry.stem
    assert not src.exists() and worker == sha256(exe) and receipt["dist"] == blocks.files(target)
    report["symbols"], lookup = ownership.qualify(exe, proof, receipt, sha256)
    cmd = [exe] if batch else [exe, *md.FLAGS, "--file=" + md.OUTPUT]
    report["control"] = witness((cmd, "standalone", CLEAN, worker), WORK, doc, expected, proof)
    rows = report["rows"] = []
    start = time.monotonic()
    for period in sampling.ORDER:
        assert time.monotonic() - start < 120
        rows.append(sampling.process(cmd, so, period, lookup, doc, expected))
    assert time.monotonic() - start <= 120 and receipt["dist"] == blocks.files(target)
    assert stock["sampler"] == sha256(so) and sha256(runtime) == stock["runtimes"][profile]
    assert sha256(s3.CLI) == stock["cli"]
    report["qualified"] = sampling.qualify(rows)
    print(case, "两档主线程 PC 诊断完成；不计性能结果", flush=True)


if __name__ == "__main__":
    action, = sys.argv[1:]
    if action == "stock":
        stock()
    else:
        assert action in ("batch", "markdown")
        record = dict(case=action, product=REV, timing=None, promotion=False,
                      trigger=os.environ["GITHUB_SHA"], qualified=None)
        try:
            inspect(action, record)
        finally:
            write_json(OUT / (action + ".json"), record)
