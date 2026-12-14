"""Linux NativeAOT standalone: stock, regex, string, both. Same runner, diagnostic only."""
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

if not __debug__:
    raise SystemExit("必须启用断言")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "recipe_confirm"))
from builds import OUT, REV, SEM, TEMP, WORK, md, pe_timestamp_equivalence, publish, s3, sha256, write_json
import factors
from confirm import BATCH, CLEAN, DRIFT, REPEAT, SEEDS, blocks, trial, witness

# Linux directory, 2x2. CP is the fifth matched reference, not a treatment.
ARMS = "ARSB"
ALL = ARMS + "C"
# For each of five shifts, use P Q P' Q' where Q = 2P mod 5 and ' denotes reverse.
# Next five shifts use additive inversion. The 200-trial cycle has no self transitions,
# ten instances of each directed non-self pair, including the real unscored R predecessor.
def design(i):
    sign = 1 if i < 5 else -1
    p, q = ("".join(ALL[sign*(i + k*j) % 5] for j in (0, 1, 4, 2, 3)) for k in (1, 2))
    return p, q, p[::-1], q[::-1]


ORDERS = tuple(design(i) for i in range(10))
MODES = ("standalone",)
CAP, BUDGET = 200, 900


def runtime_path(arm, profile):
    tag = profile if arm == "A" else profile + "-" + arm
    return WORK / tag / "bin/RyuPy.Runtime/release" / s3.DLL


def tested(arm, profile):
    # 以刚执行的测试程序集和本轮 Runtime 的实际字节为准。不得复用另一路布局的产物。
    rt = runtime_path(arm, profile)
    tested_rt = rt.parents[2] / "RyuPy.Runtime.Tests/release" / s3.DLL
    assert sha256(tested_rt) == sha256(rt)
    trx = SEM / (arm + "-" + profile + ".trx")
    tests = ET.parse(trx).findall(".//{*}UnitTestResult")
    assert tests and all(row.get("outcome") == "Passed" for row in tests)
    names = sorted(row.get("testName") for row in tests)
    for guard in ("SerializedPointsAndMethodBodies", "VerifyStoredMapAndObservableRegex", "EncodedCodePointsAreDecodedBeforeProjection", "SplitSurrogateMetadataIsNeverCollapsedIntoAScalar",
                  "WidthIsPythonCodepoints", "EqualUtf16DoesNotCollapseSeparateSurrogateCodePoints"):
        assert any(guard in item for item in names), guard
    return names


def edge(entry, profiles):
    # 同一输入的 CP 3.9.25、3.12.13 退出码与两路原始字节；单编一份 JIT 业务 PE，搬迁后交叉验证四个 Runtime。
    proof = SEM / entry.stem
    proof.mkdir()
    with tempfile.TemporaryDirectory(dir=WORK) as folder:
        cwd = Path(folder)
        stage = cwd / "source"
        stage.mkdir()
        src = stage / entry.name
        shutil.copyfile(entry, src)
        rows = []
        for key, python in (("cp39", TEMP / "limit39/bin/python"), ("cp312", Path(sys.executable))):
            row = md.capture([python, "-IBS", src], b"", CLEAN, cwd)
            assert row[0] == 0 and row[1] and not row[2]
            (proof / (key + ".stdout")).write_bytes(row[1])
            rows.append(row)
        assert rows[0] == rows[1]
        app = cwd / "移 位"
        md.build(src, stage / "dist", profiles["A"]["out"].parent, os.environ, stage)
        assert sha256(entry) == sha256(src)
        (stage / "dist").rename(app)
        shutil.rmtree(stage)
        original = s3.freeze(app)
        for arm, values in profiles.items():
            for label, runtime in values.items():
                current = s3.exchange(app, original, runtime)
                env = dict(CLEAN, DOTNET_ROOT=os.environ["DOTNET_ROOT"])
                record = md.capture([app / entry.stem], b"", env, cwd)
                (proof / (arm + "-" + label + ".stdout")).write_bytes(record[1])
                assert record == rows[0] and s3.freeze(app) == current, (arm, label, record[0], record[2][-500:])
        return dict(source=sha256(entry), output=md.sha(rows[0][1]), pe=sha256(app / "internal" / (entry.stem + ".dll")))


def qualify():
    selftest()
    write_json(OUT / "preregistered-order.json", balance(ORDERS))
    factors.verify_text()
    factors.verify_maps()
    write_json(OUT / "preflight.json", blocks.host())
    cli = sha256(s3.CLI)
    # 测试工程已由工作流移到副本外。重新核实源码仍是未施加任何 S3 overlay 的原样 A。
    s3.overlay.verify(WORK / "stock", False)
    profiles, hashes, names = {}, set(), []
    for arm in ARMS:
        profiles[arm] = {}
        for key in ("out", "codec"):
            names.append(tested(arm, key))
            rt = profiles[arm][key] = runtime_path(arm, key)
            hashes.add(sha256(rt))
    assert len(hashes) == 8 and all(n == names[0] for n in names)
    edges = {}
    for path in ("tests/projects/probes/unicode_coordinates.py", "tests/fixtures/str_subclass/regex_subject.py"):
        edges[path] = edge(Path.cwd() / path, profiles)
    batch = s3.stock_batch(WORK, SEM)
    doc = s3.stock_markdown(WORK, SEM / "markdown")
    for arm in ARMS:
        s3.qualify(arm, WORK, SEM, profiles[arm], batch, doc)
        write_json(SEM / (arm + ".json"), dict(passed=True, coordinates=False, strings=arm in "SB", regex=arm in "RB", sealed_recipes=False,
                   test_count=len(names[0]), runtimes={k: sha256(v) for k, v in profiles[arm].items()}))
    assert cli == sha256(s3.CLI)
    write_json(SEM / "inputs.json", dict(head=REV, cli=cli, edges=edges, trigger=os.environ["GITHUB_SHA"]))


def prepare(case, dest, proof):
    proof.mkdir()
    dest.mkdir()
    assert s3.run.revision("HEAD^{tree}") == "__BASE_TREE__"
    cli = sha256(s3.CLI)
    assert cli == s3.read(SEM / "inputs.json")["cli"]
    batch = case == "batch"
    profile = "out" if batch else "codec"
    if batch:
        src = WORK / "app"
        entry = src / "batch_report.py"
        paths = (WORK / "paths.txt").read_text().splitlines()
        sources = {k: v[1] for k, v in s3.read(SEM / "batch.json")["sources"].items()}
        expected, doc = (SEM / "cp/stdout").read_bytes(), None
    else:
        src = WORK / "md-src"
        md.REPO = WORK / "md-input"
        _, doc = md.md_source(src)
        entry, paths = src / "markdown/__main__.py", ["-I", src]
        receipt = s3.read(SEM / "markdown/receipt.json")
        sources = {k: v[1] for k, v in receipt["source"].items()}
        sources.update({k: v["sha256"] for k, v in receipt["catalog"].items()})
        expected = (SEM / "markdown/off.html").read_bytes()
    # 另留 CP 专用目录；编译器读取的原路径必须在实际执行前删除。
    copied = dest / "oracle"
    shutil.copytree(src, copied)
    locations = [str(copied / Path(p).relative_to(src)) for p in paths[1::2]]
    oracle = [Path(sys.executable), "-BS", copied / entry.relative_to(src)], os.pathsep.join(locations)
    name = entry.stem
    products, refs, hashes = {}, {}, {}
    for arm in ARMS:
        runtime = runtime_path(arm, profile)
        identity = s3.read(SEM / (arm + ".json"))
        assert identity["passed"] and sha256(runtime) == identity["runtimes"][profile]
        for mode in MODES:
            moved = dest / (mode + " 独立 " + arm)
            path = proof / (mode + "-" + arm)
            worker = publish(entry, paths, arm, mode, runtime, sources, moved, path)
            pe = path / (name + ".dll")
            key = mode + "-" + arm
            hashes[key] = pe_timestamp_equivalence(refs.setdefault(mode, pe.read_bytes()), pe.read_bytes())
            products[mode, arm] = (moved / name, worker)
        assert sha256(runtime) == identity["runtimes"][profile]
    assert cli == sha256(s3.CLI) and blocks.files(copied) == blocks.files(src)
    shutil.rmtree(src)
    assert not src.exists()
    write_json(proof / "inputs.json", dict(cli=cli, source_removed=str(src), pe=hashes, sources=sources))
    return products, oracle, doc, expected


def schedule(i):
    return "".join(ORDERS[i])


def balance(orders):
    from collections import Counter
    from itertools import permutations
    assert len(orders) == 10
    pairs = list(permutations(ALL, 2))
    slots = set(permutations(range(5), 2))
    for block in orders:
        assert len(block) == 4 and all(len(row) == 5 and set(row) == set(ALL) for row in block)
        for x,y in pairs:
            assert sum(row.index(x) < row.index(y) for row in block) == 2
    for half in (orders[:5], orders[5:]):
        assert all(set(col) == set(ALL) for col in zip(*("".join(block) for block in half), strict=True))
        for x,y in pairs:
            assert {(r.index(x),r.index(y)) for block in half for r in block} == slots
    # Include the real, unscored R predecessor. No synthetic wrap-around.
    rows = [r for block in orders for r in block]
    seq = "".join(rows)
    transitions = Counter(zip("R"+seq[:-1], seq, strict=True))
    assert transitions == Counter({p:10 for p in pairs})
    result = {}
    for x,y in pairs:
        for before in (True,False):
            idx = [i for i,c in enumerate(seq) if c == y and
                   (rows[i//5].index(x) < rows[i//5].index(y)) == before]
            positions = [sum(i%5 == k for i in idx) for k in range(5)]
            prev = Counter(("R"+seq)[i] for i in idx)
            assert positions == ([0,2,4,6,8] if before else [8,6,4,2,0])
            assert prev == Counter({c: ((8 if c==x else 4) if before else (2 if c==x else 6))
                                    for c in ALL if c != y})
            result[x+y+(":X_before_Y" if before else ":Y_before_X")] = dict(Y_position=positions,
                                                                               Y_predecessor=dict(prev))
    return dict(orders=orders, predecessor="unscored full R execution before EACH workload",
                transitions={x+y:n for (x,y),n in transitions.items()}, conditioned=result,
                limit="Direction is not separable from row position or predecessor. "
                      "Y's conditional position counts differ by up to 8/20; predecessor X by 6/20, "
                      "others by 2/20. Includes block boundaries, not equal elapsed time or CPU residency.",
                scope="Independent metric gates: batch steady64, batch process, Markdown process. "
                      "Batch ready is diagnostic only and cannot validate or invalidate those endpoints. "
                      "All share common semantic, host, architecture, memory, and completeness gates.",
                threshold=DRIFT)


def summary(raw, field):
    assert len(raw) == 10
    means, groups = [], []
    for i, row in enumerate(raw):
        assert row["order"] == schedule(i) and len(row["raw"]) == 20
        groups.append([dict(zip(order,[v[field] for v in row["raw"][j*5:j*5+5]],strict=True))
                       for j,order in enumerate(ORDERS[i])])
        assert all(type(v) is int and v > 0 for group in groups[-1] for v in group.values())
        means.append({a: statistics.mean(g[a] for g in groups[-1]) for a in ALL})

    def directional(left, right, ratio):
        # Each direction gets TWO 5-arm rows per block. As before take ratios
        # of within-direction means, then median over the ten matched blocks.
        values = []
        for before in (True, False):
            block_ratios = []
            for i, block in enumerate(groups):
                matched = [g for g, order in zip(block, ORDERS[i], strict=True)
                           if (order.index(left) < order.index(right)) == before]
                assert len(matched) == 2
                block_ratios.append(ratio({a: statistics.mean(g[a] for g in matched) for a in ALL}))
            values.append(statistics.median(block_ratios))
        return values

    median = statistics.median
    bad = []
    def check(key, ratio):
        if not 1 / DRIFT <= ratio <= DRIFT:
            bad.append(key)
    def describe(ratios):
        ordered = sorted(ratios)
        return dict(paired=median(ratios), blocks=ratios, central_order_stats=[ordered[1], ordered[-2]],
                    halves=[median(ratios[:5]), median(ratios[5:])])
    for arm in ALL:
        check(arm, median(r[arm] for r in means[5:]) / median(r[arm] for r in means[:5]))
    result = dict(median_ns={a: median(m[a] for m in means) for a in ALL})
    for left, right in ("AB", "CB", "AR", "AS", "RB", "SB"):
        key = right + "_over_" + left
        record = result[key] = describe([m[right] / m[left] for m in means])
        x, y = record["halves"]
        u, v = directional(left, right, lambda m: m[right]/m[left])
        check(key + ":period", y / x)
        check(key + ":order", u / v)
        record.update(by_order=[u, v], both_orders_and_halves_lower=max(x, y, u, v) < 1)
    for key, ratio in (
        ("regex_main", lambda m: math.sqrt((m["R"]/m["A"])*(m["B"]/m["S"]))),
        ("string_main", lambda m: math.sqrt((m["S"]/m["A"])*(m["B"]/m["R"]))),
        ("interaction", lambda m: m["B"]*m["A"]/(m["S"]*m["R"]))):
        record = result[key] = describe([ratio(m) for m in means])
        x, y = record["halves"]
        u, v = directional("A", "B", ratio)
        check(key + ":period", y / x)
        check(key + ":order", u / v)
        record["by_AB_order"] = [u, v]
    result["B_minus_C_ns"] = describe([m["B"]-m["C"] for m in means])
    return result, bad


def checked(case, root, proof, report):
    config = s3.read(OUT / "preflight.json")["config"]
    assert config == blocks.host()["config"]
    products, oracle, doc, expected = prepare(case, root, proof)
    jobs = {}
    for mode in MODES:
        agents = jobs[mode] = {"C": (list(oracle[0]), "oracle", dict(CLEAN, PYTHONPATH=oracle[1], PYTHONHASHSEED="0"), None)}
        for arm in ARMS:
            exe, inner = products[mode, arm]
            env = CLEAN
            agents[arm] = ([exe], mode, env, inner)
        if doc is not None:
            for cmd, *_ in agents.values():
                cmd.extend([*md.FLAGS, "--file=" + md.OUTPUT])
    subprocess.run(["dotnet", "build-server", "shutdown"], timeout=45, check=True)
    originals = report["files"] = blocks.files(root)
    report["oracle"] = dict(bytes=len(expected), sha256=md.sha(expected), python=sha256(Path(sys.executable)),
                            stdin=md.sha(doc) if doc else SEEDS, stderr_bytes=0, exit=0)
    report["observations"] = {}
    for mode, agents in jobs.items():
        for arm, job in agents.items():
            key = mode + "-" + arm
            obs = report["observations"][key] = {"argv": list(map(str, job[0]))}
            assert not any(k.startswith(("RYUPY_", "LD_")) for k in job[2])
            trial(job, root, doc, expected)  # one complete uninstrumented warmup
    assert blocks.files(root) == originals
    blocks.publish(proof / "observed.json", report)
    return jobs, doc, expected, originals, config


def measure(root, proof, report, jobs, doc, expected, originals, config):
    # Unscored real predecessor, no probe and exactly the same clean exec as a scored trial.
    assert MODES == ("standalone",)
    report["lead_in"] = dict(arm="R", scored=False, raw=trial(jobs["standalone"]["R"], root, doc, expected))
    start = time.monotonic()
    count = 0
    results = report["samples"] = {k: [] for k in MODES}
    for i in range(len(ORDERS)):
        for mode in MODES[i % len(MODES):] + MODES[:i % len(MODES)]:
            block = dict(order=schedule(i), raw=[], before=blocks.host())
            results[mode].append(block)
            for arm in block["order"]:
                count += 1
                assert count <= CAP and time.monotonic() - start < BUDGET
                block["raw"].append(trial(jobs[mode][arm], root, doc, expected))
            block["after"] = blocks.host()
            blocks.check_block(block["before"], block["after"], config)
    assert count == CAP and time.monotonic() - start <= BUDGET
    assert blocks.files(root) == originals and sha256(s3.CLI) == s3.read(proof / "inputs.json")["cli"]
    assert sha256(Path(sys.executable)) == report["oracle"]["python"]
    subprocess.run(["git", "diff", "--exit-code", "HEAD"], check=True)
    fields = ("process_ns",) if doc is not None else ("ready_ns", "batch_ns", "process_ns")
    invalid, summaries = {}, {}
    for mode in MODES:
        summaries[mode] = {}
        for key in fields:
            result, failures = summary(results[mode], key)
            summaries[mode][key] = result
            if failures:
                invalid[mode + "/" + key] = failures
    return invalid, summaries


def classify(case, invalid, findings):
    fields = ("batch_ns", "process_ns", "ready_ns") if case == "batch" else ("process_ns",)
    assert case in ("batch", "markdown") and set(findings) == {"standalone"}
    assert set(findings["standalone"]) == set(fields)
    assert set(invalid) <= {"standalone/"+k for k in fields}
    decisions, accepted, failed = {}, {}, []
    for field in fields:
        primary = field != "ready_ns"
        refused = "standalone/"+field in invalid
        if refused and primary:
            failed.append(case+"/"+field)
        decisions[field] = dict(primary=primary, decision="invalid-no-result" if refused else "same-host-only")
        accepted[field] = None if refused else findings["standalone"][field]
    return dict(timing="per-metric", gates=decisions, summary={"standalone":accepted}),failed


def selftest():
    assert BATCH == 64 and len(SEEDS) == 73 and REPEAT == 2 and len(ORDERS) == 10
    assert CAP == sum(len(schedule(i)) for i in range(10)) * len(MODES)
    balance(ORDERS)
    rows = [{"order": schedule(i), "raw": [{"t": {"A": 16, "B": 4, "C": 2, "R": 8, "S": 8}[k]}
                                           for k in schedule(i)]} for i in range(10)]
    good, bad = summary(rows, "t")
    assert not bad and good["B_over_A"]["paired"] == .25 and good["B_over_C"]["paired"] == 2
    assert good["interaction"]["paired"] == 1 and good["string_main"]["paired"] == .5
    probe = {"standalone": dict.fromkeys(("batch_ns","process_ns","ready_ns"),good)}
    only_ready, failures = classify("batch", {"standalone/ready_ns":["B_over_C:order"]},probe)
    assert only_ready["summary"]["standalone"] == dict(batch_ns=good,process_ns=good,ready_ns=None) and not failures
    steady, failures = classify("batch", {"standalone/batch_ns":["B"]},probe)
    assert steady["summary"]["standalone"]["batch_ns"] is None and failures == ["batch/batch_ns"]
    for row in rows[5:]:
        for k, m in zip(row["order"], row["raw"], strict=True):
            if k == "B":
                m["t"] *= 2
    assert "B" in summary(rows, "t")[1]
    rows[-1]["raw"].pop()
    try:
        summary(rows, "t")
    except AssertionError:
        return
    raise AssertionError("partial sample accepted")


def confirm():
    # 双入口资格全部完成后才进入计时。两轮共用一个提交、同一台机器与同一固定 CLI。
    reports, tasks, invalid, findings = {}, {}, {}, {}
    try:
        with tempfile.TemporaryDirectory(dir=TEMP) as t:
            for case in ("batch", "markdown"):
                report = reports[case] = dict(trigger=os.environ["GITHUB_SHA"], product=REV,
                    run=os.environ["GITHUB_RUN_ID"], case=case, timing="invalid-no-result",
                    promotion=False, diagnostic_only=True, summary=None)
                args = Path(t) / case, OUT / case, report
                tasks[case] = (*args, *checked(case, *args))
            time.sleep(30)
            for case, args in tasks.items():
                invalid[case], findings[case] = measure(*args)
                reports[case]["drift"] = invalid[case]
            factors.memory(tasks, trial, witness)
            for root, _, record, _, _, _, original, _ in tasks.values():
                assert blocks.files(root) == original and sha256(Path(sys.executable)) == record["oracle"]["python"]
        # No metric is released until every shared guard has passed. A primary
        # drift failure still fails CI; no rejected metric has a summary.
        accepted = {case: classify(case, invalid[case], findings[case]) for case in tasks}
        failed = []
        for case,(receipt,bad) in accepted.items():
            reports[case].update(receipt)
            failed.extend(bad)
        if failed:
            raise ValueError(("rejected primary endpoints", failed))
    finally:
        write_json(OUT / "coordinate-results.json", reports)


if __name__ == "__main__":
    assert os.environ["GITHUB_RUN_ATTEMPT"] == "1" and s3.run.revision("HEAD") == REV
    assert not any(k.startswith(("RYUPY_", "CPU_RECEIPT_", "LD_PRELOAD")) for k in os.environ)
    assert sys.version_info[:3] == (3, 12, 13)
    action, = sys.argv[1:]
    if action == "qualify":
        qualify()
    else:
        assert action == "confirm" and s3.read(SEM / "inputs.json")["trigger"] == os.environ["GITHUB_SHA"]
        confirm()
