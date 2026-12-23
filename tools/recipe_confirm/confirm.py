"""S3 一次确认。每族独立预注册，任一形态、证据、压力或漂移失败则整族不发布比值。"""
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

if not __debug__:
    raise SystemExit("必须启用断言")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from builds import MODES, OUT, REV, TEMP, aot, blocks, md, prepare, s3, sha256, write_json
from project_gate_contract import GateError
from project_cost import BATCH, SEEDS, sample, snapshot, deadline

ORDERS = ("ABMC", "MCBA", "AMBC", "BACM", "BMAC", "MACB",
          "AMCB", "ACBM", "BMCA", "BAMC", "MBAC", "MABC")
REPEAT = 2
BUDGET = 1200
CAP = 576
DRIFT = 1.10
CLEAN = dict(PATH="", LC_ALL="C.UTF-8", NO_COLOR="1", COLUMNS="80")


def markdown(command, env, root, doc, expected):
    # 一次原始 stdin → 文件 CLI。包含创建进程、启动、I/O、业务和退出，不称为稳态。
    with tempfile.TemporaryDirectory(dir=root) as t:
        cwd = Path(t)
        target = cwd / md.OUTPUT
        target.write_bytes(md.OLD)
        child = dict(env, HOME=t, TMPDIR=t)
        start = time.perf_counter_ns()
        r = subprocess.run(command, input=doc, env=child, cwd=cwd, capture_output=True, timeout=60)
        elapsed = time.perf_counter_ns() - start
        assert (r.returncode, r.stdout, r.stderr) == (0, b"", b""), (r.returncode, r.stderr[-900:])
        assert list(cwd.iterdir()) == [target] and target.read_bytes() == expected
        return {"process_ns": elapsed}


def trial(job, scratch, doc, expected, observe=False):
    command, mode, env, _ = job
    if observe and doc is None:
        return resident(job, scratch, expected)
    if doc is not None:
        return markdown(command, env, scratch, doc, expected)
    result, receipt = sample(command, mode, env, scratch, True)
    assert result == (expected, b"", {}), result[1][-1000:]
    return receipt


def sample_process(pid, mode, exe, cwd, inner):
    rows = snapshot(pid, mode, exe, cwd, stats=True)
    for role, row in rows.items():
        n, start, dev, ino = row["identity"]
        proc = Path("/proc") / str(n)
        image = proc / "exe"
        stat = (proc / "stat").read_text().rsplit(")", 1)[1].split()
        assert stat[19] == start and md.identity(image.stat()) == (dev, ino)
        if mode == "onefile" and role == "worker":
            assert n != pid and int(stat[1]) == pid and not image.samefile(exe)
        else:
            assert image.samefile(exe)
        row.update(user_ticks=int(stat[11]), system_ticks=int(stat[12]), ticks_per_second=os.sysconf("SC_CLK_TCK"))
        row["exe_sha256"] = sha256(image)
        assert row["exe_sha256"] == (inner if inner and role == "worker" else sha256(exe))
        assert md.identity(image.stat()) == (dev, ino)
    return rows


def resident(job, scratch, expected):
    """干净、独立的驻留观察；临时目录的真实子进程与外壳分列，不相加。"""
    cmd, mode, env, inner = job
    with tempfile.TemporaryDirectory(dir=scratch) as t, deadline(90):
        child = dict(env, HOME=t, TMPDIR=t, XDG_CACHE_HOME=t + "/.cache")
        with subprocess.Popen(cmd, cwd=t, env=child, stdin=-1, stdout=-1, stderr=-1, start_new_session=True) as p:
            try:
                assert p.stdout.readline(256) == b"ready\n"
                if mode == "oracle":
                    # 同一真实 CP 进程。业务脚本是存在的普通文件，但绝不是 /proc/PID/exe。
                    try:
                        sample_process(p.pid, mode, cmd[-1], Path(t), inner)
                    except GateError as exc:
                        assert str(exc) == "观察到非预期进程映像"
                    else:
                        raise AssertionError("未拒绝业务脚本冒充 CP 解释器")
                rss = {"ready": sample_process(p.pid, mode, cmd[0], Path(t), inner)}
                if mode == "oracle":
                    rss["ready"]["worker"]["script_as_exe_rejected"] = True
                replies = []
                for group in (SEEDS[:1], SEEDS[1:9], SEEDS[9:]):
                    p.stdin.write(b"".join(b"%d\n" % n for n in group))
                    p.stdin.flush()
                    replies.extend(p.stdout.readline(4096) for _ in group)
                rss["after_work"] = sample_process(p.pid, mode, cmd[0], Path(t), inner)
                assert all(rss["ready"][k]["identity"] == row["identity"] for k, row in rss["after_work"].items())
                assert p.communicate(b"stop\n") == (b"", b"")
                assert not p.returncode and b"".join(replies) == expected and not list(Path(t).iterdir())
                return rss
            finally:
                if p.poll() is None:
                    os.killpg(p.pid, 9)
                    p.wait()


def witness(job, scratch, doc, expected, proof):
    """仅独立观察轮：暂扣 stdin，核实本次实载映像和动态库；随后跑完原负载。"""
    cmd, mode, env, inner = job
    with tempfile.TemporaryDirectory(dir=scratch) as t:
        cwd, exe = Path(t), cmd[0]
        target = cwd / md.OUTPUT
        if doc is not None:
            target.write_bytes(md.OLD)
        child = dict(env, HOME=t, TMPDIR=t, LD_DEBUG="libs,files", LD_DEBUG_OUTPUT=str(proof / "loader"))
        with subprocess.Popen(cmd, cwd=t, env=child, stdin=-1, stdout=-1, stderr=-1, start_new_session=True) as p:
            try:
                end = time.monotonic() + 30
                while p.poll() is None and time.monotonic() < end:
                    try:
                        info = sample_process(p.pid, mode, exe, cwd, inner)
                        base = Path("/proc") / str(info["worker"]["identity"][0])
                        if mode == "jit":
                            paths = [exe.parent / "internal" / n for n in (exe.name + ".dll", s3.DLL)]
                            maps = [s.split(None, 5) for s in (base / "maps").read_text().splitlines()]
                            if not all(any(len(m) == 6 and m[5] == str(f) and int(m[4]) == f.stat().st_ino
                                           and os.makedev(*(int(v, 16) for v in m[3].split(":"))) == f.stat().st_dev
                                           for m in maps) for f in paths):
                                raise FileNotFoundError
                        break
                    except (FileNotFoundError, ValueError):
                        time.sleep(.02)
                else:
                    raise ValueError("缺少执行身份")
                assert (base / "fd/0").samefile(Path("/proc/self/fd") / str(p.stdin.fileno()))
                worker = info["worker"]["exe_sha256"]
                data = doc if doc is not None else b"".join(b"%d\n" % i for i in SEEDS) + b"stop\n"
                out, err = p.communicate(data, timeout=60)
            finally:
                if p.poll() is None:
                    os.killpg(p.pid, 9)
                    p.wait()
        assert not p.returncode and not err, (p.returncode, err[-1000:])
        if doc is None:
            assert out == b"ready\n" + expected and not list(cwd.iterdir())
        else:
            assert not out and list(cwd.iterdir()) == [target] and target.read_bytes() == expected
        logs = {int(f.suffix[1:]): f for f in proof.glob("loader.*") if f.suffix[1:].isdigit()}
        assert logs.keys() == {row["identity"][0] for row in info.values()}
        for f in logs.values():
            data = f.read_bytes().lower()
            assert b"transferring control:" in data and b"libc.so" in data
            assert not any(k in data for k in (aot.DENY[:5] if mode == "jit" else aot.DENY))
            assert (b"libcoreclr.so" in data) == (mode == "jit")
        return dict(process=info, worker_sha256=worker, loader=[sha256(f) for f in logs.values()])


def schedule(block):
    # 每个四臂前缀镜像，去掉 C（同轮 CP）和 M 即 ABBA 或 BAAB。后一半互换方向。
    order = ORDERS[block]
    return (order + order[::-1]) * REPEAT


def summary(raw, field):
    assert len(raw) == 12
    means, halves = [], []
    for i, row in enumerate(raw):
        assert row["order"] == schedule(i) and len(row["raw"]) == 8 * REPEAT
        sides = []
        for side in range(2):
            values = {k: [v[field] for j, (a, v) in enumerate(zip(row["order"], row["raw"], strict=True))
                          if a == k and (j % 8) // 4 == side] for k in "ACMB"}
            assert all(len(v) == REPEAT and all(type(x) is int and x > 0 for x in v) for v in values.values())
            sides.append({k: statistics.mean(v) for k, v in values.items()})
        halves.append(sides)
        means.append({a: statistics.mean(t[a] for t in sides) for a in "ACMB"})
    median = statistics.median
    bad = []
    def check(key, ratio):
        if not 1 / DRIFT <= ratio <= DRIFT:
            bad.append(key)
    for arm in "ACMB":
        check(arm, median(r[arm] for r in means[6:]) / median(r[arm] for r in means[:6]))
    result = dict(median_ns={a: median(m[a] for m in means) for a in "ACMB"})
    for left, right in ("AB", "AM", "MB"):
        ratios = [m[right] / m[left] for m in means]
        x, y = median(ratios[:6]), median(ratios[6:])
        u, v = [median(h[j][right] / h[j][left] for i, h in enumerate(halves) for j in (0, 1)
                       if (ORDERS[i][::1-2*j].index(left) < ORDERS[i][::1-2*j].index(right)) == direction)
                for direction in (True, False)]
        key = right + "_over_" + left
        check(key + ":前后", y / x)
        check(key + ":顺序", u / v)
        result[key] = dict(paired=median(ratios), halves=[x, y], by_order=[u, v],
                           both_orders_and_halves_lower=max(x, y, u, v) < 1)
    return result, bad


def execute(case, root, proof, report):
    config = s3.read(OUT / "preflight.json")["config"]
    assert config == blocks.host()["config"]
    products, oracle, doc, expected = prepare(case, root, proof)
    jobs = {}
    for mode in MODES:
        agents = jobs[mode] = {"C": (list(oracle[0]), "oracle", dict(CLEAN, PYTHONPATH=oracle[1], PYTHONHASHSEED="0"), None)}
        for arm in "AMB":
            exe, inner = products[mode, arm]
            env = dict(CLEAN, DOTNET_ROOT=os.environ["DOTNET_ROOT"], DOTNET_NOLOGO="1") if mode == "jit" else CLEAN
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
            if arm != "C":
                dest = proof / key
                dest.mkdir(exist_ok=True)
                obs["mapped"] = witness(job, root, doc, expected, dest)
            controls = trial(job, root, doc, expected, True)
            if doc is None:
                obs["rss"] = controls
    assert blocks.files(root) == originals
    blocks.publish(proof / "observed.json", report)
    time.sleep(30)
    start = time.monotonic()
    count = 0
    results = report["samples"] = {k: [] for k in MODES}
    for i in range(len(ORDERS)):
        for mode in MODES[i % 3:] + MODES[:i % 3]:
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


def selftest():
    # 单测只验证预注册顺序、时间统计和漂移拒绝，绝不充作业务数据。
    from itertools import permutations
    assert set(ORDERS + tuple(r[::-1] for r in ORDERS)) == {"".join(v) for v in permutations("ABMC")}
    assert sum(len(schedule(i)) for i in range(12)) * len(MODES) == CAP
    for side in (ORDERS[:6], ORDERS[6:]):
        assert all(sum(r.index(a) < r.index(b) for r in side) == 3 for a, b in ("AB", "AM", "MB"))
    rows = [{"order": schedule(i), "raw": [{"t": {"A": 8, "B": 4, "C": 2, "M": 6}[k]}
                                           for k in schedule(i)]} for i in range(12)]
    good, bad = summary(rows, "t")
    assert not bad and good["B_over_A"]["paired"] == .5
    for row in rows[6:]:
        for k, m in zip(row["order"], row["raw"], strict=True):
            if k == "B":
                m["t"] *= 2
    assert "B" in summary(rows, "t")[1]
    rows[-1]["raw"].pop()
    try:
        summary(rows, "t")
    except AssertionError:
        return
    raise AssertionError("未拒绝缺失样本")


def main(case):
    assert os.environ["GITHUB_RUN_ATTEMPT"] == "1" and s3.run.revision("HEAD") == REV
    assert not any(k.startswith("RYUPY_") for k in os.environ)
    assert sys.version_info[:3] == (3, 12, 13) and not os.environ.get("PYTHONOPTIMIZE")
    assert os.environ["GITHUB_SHA"] != REV
    if case == "preflight":
        selftest()
        write_json(OUT / "preflight.json", blocks.host())
        return
    assert case in ("batch", "markdown") and SEEDS == [11, *range(101, 109), *range(201, 265)] and BATCH == 64
    proof = OUT / case
    proof.mkdir()
    report = dict(trigger=os.environ["GITHUB_SHA"], product=REV, run=os.environ["GITHUB_RUN_ID"],
                  case=case, timing="invalid-no-result", promotion=False, diagnostic_only=True, summary=None)
    try:
        with tempfile.TemporaryDirectory(dir=TEMP) as t:
            invalid, summaries = execute(case, Path(t), proof, report)
        report["drift"] = invalid
        if invalid:
            report["timing"] = "unstable-no-result"
            raise ValueError(invalid)
        report.update(timing="diagnostic-only", summary=summaries)
    finally:
        blocks.publish(proof / "result.json", report)


if __name__ == "__main__":
    main(sys.argv[1])
