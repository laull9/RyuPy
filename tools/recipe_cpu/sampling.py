"""独立 CPU 诊断；主线程 PC 自耗。进程 CPU、信号损失和无法归属的余量另列。"""
from bisect import bisect_right
from collections import Counter
import os
from pathlib import Path
import re
import resource
import signal
import statistics
import struct
import subprocess
import tempfile
import time

from confirm import CLEAN, SEEDS, deadline, md, sha256
from ownership import category

PERIODS = (3997000, 7019000)
# 两种频率在干净进程两边；每种 6 次，每个入口总计 18 进程，闭环验证后才输出。
ORDER = (0, *PERIODS, *PERIODS[::-1], 0) * 3


def mark(events, phase):
    events.append((time.monotonic_ns(), phase))


def workload(p, cwd, document, expected):
    events = [(0, "startup")]
    if document is None:
        assert p.stdout.readline(256) == b"ready\n"
        data = []
        for key, group in (("first", SEEDS[:1]), ("warmup", SEEDS[1:9]), ("requests64", SEEDS[9:])):
            mark(events, key)
            p.stdin.write(b"".join(b"%d\n" % n for n in group))
            p.stdin.flush()
            data.extend(p.stdout.readline(4096) for _ in group)
        mark(events, "exit")
        assert p.communicate(b"stop\n") == (b"", b"") and b"".join(data) == expected
        assert not list(cwd.iterdir())
    else:
        # 只在本子进程主线程已阻塞于 stdin 管道的可证情形拆分 CLI；否则全程混合。
        base = Path("/proc") / str(p.pid)
        end = time.monotonic() + 2
        while time.monotonic() < end and p.poll() is None:
            if (base / "wchan").read_text().strip() in ("anon_pipe_read", "pipe_read"):
                assert (base / "fd/0").samefile(Path("/proc/self/fd") / str(p.stdin.fileno()))
                mark(events, "document_through_exit")
                break
            time.sleep(.005)
        else:
            events = [(0, "cli_unsplit")]
        assert p.communicate(document) == (b"", b"")
        target = cwd / md.OUTPUT
        assert list(cwd.iterdir()) == [target] and target.read_bytes() == expected
    assert p.returncode == 0
    return events


def decode(raw, events, pid, period, lookup):
    magic, owner, stride, n, elapsed, user, system, lo, hi = struct.unpack("<9Q", raw[:72])
    assert (magic, owner, stride) == (0x5301, pid, period)
    assert len(raw) == 72 + 24 * n and 0 < n <= 32768 and lo < hi and 0 < user + system
    assert abs((user + system) * 1000 - elapsed) < 5000000
    buckets = {label: dict(samples=0, dropped=0, counts=Counter(), resolution=Counter(), top=Counter())
               for _, label in events}
    last = drops = 0
    for stamp, pc, lost in struct.iter_unpack("<3Q", raw[72:]):
        assert last < stamp <= time.monotonic_ns() and (pc == 0 or lo <= pc < hi)
        last = stamp
        phase = buckets[events[bisect_right([t for t, _ in events], stamp) - 1][1]]
        symbol, source = lookup(pc)
        bucket = "external" if source == "external" else category(symbol)
        phase["samples"] += 1
        # 只在收到信号时看见 overrun；不能把丢失 PC 填成接收时的方法。
        phase["dropped"] += lost
        drops += lost
        phase["counts"][bucket] += 1
        phase["resolution"][source] += 1
        # 仅导出 Runtime 的静态类型/方法标签，不存绝对地址、源码、参数或业务值。
        public = re.search(r"_(Py[A-Za-z0-9]+__[A-Za-z0-9_]{1,70})", symbol)
        if public:
            phase["top"][public[1]] += 1
    expected = elapsed // period
    return dict(pid=pid, period_ns=period, main_cpu_ns=elapsed, main_user_us=user, main_sys_us=system,
                samples=n, overrun=drops, clock_minus_delivered_and_overrun=expected-n-drops,
                lifecycle_verified=True, phases=buckets)


def process(cmd, so, period, lookup, document, expected):
    with tempfile.TemporaryDirectory() as t, tempfile.TemporaryFile() as f, deadline(45):
        cwd = Path(t)
        if document is not None:
            (cwd / md.OUTPUT).write_bytes(md.OLD)
        env = dict(CLEAN, HOME=t, TMPDIR=t)
        if period:
            env.update(LD_PRELOAD=str(so), CPU_RECEIPT_FD=str(f.fileno()), CPU_PERIOD_NS=str(period))
        # 单线程、串行、进程内没有别的 wait；仅统计本次直接 standalone 入口退出资源。
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        with subprocess.Popen(cmd, env=env, cwd=cwd, stdin=-1, stdout=-1, stderr=-1,
                              start_new_session=True, pass_fds=(f.fileno(),) if period else ()) as p:
            try:
                events = workload(p, cwd, document, expected)
            except BaseException:
                if p.poll() is None:
                    os.killpg(p.pid, signal.SIGKILL)
                    p.wait()
                print("诊断运行失败", p.pid, period, p.returncode, flush=True)
                raise
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        user = round((after.ru_utime - before.ru_utime) * 1e6)
        system = round((after.ru_stime - before.ru_stime) * 1e6)
        assert user > 0 and system >= 0
        rec = dict(user_us=user, sys_us=system, period_ns=period)
        if period:
            f.seek(0)
            rec.update(decode(f.read(), events, p.pid, period, lookup))
            rec["outside_main_window_us"] = user + system - rec["main_user_us"] - rec["main_sys_us"]
            assert rec["outside_main_window_us"] >= -5000
        return rec


def qualify(rows):
    assert tuple(r["period_ns"] for r in rows) == ORDER
    cpus = {k: statistics.median(r["user_us"] + r["sys_us"] for r in rows if r["period_ns"] == k)
            for k in (0, *PERIODS)}
    report = {}
    for k in PERIODS:
        arm = [r for r in rows if r["period_ns"] == k]
        ratio = cpus[k] / cpus[0]
        assert .80 <= ratio <= 1.20, ("探针开销或宿主噪声未过门", k, ratio)
        n = sum(r["samples"] for r in arm)
        dropped = sum(r["overrun"] for r in arm)
        missed = sum(abs(r["clock_minus_delivered_and_overrun"]) for r in arm)
        assert n >= 80 and dropped * 4 <= n and missed <= 2 * len(arm), ("采样不足", k, n, dropped, missed)
        by_phase = {}
        labels = arm[0]["phases"].keys()
        assert all(r["phases"].keys() == labels for r in arm)
        for phase in labels:
            values = [r["phases"][phase] for r in arm]
            counts = sum((Counter(r["counts"]) for r in values), Counter())
            top = sum((Counter(r["top"]) for r in values), Counter())
            samples = sum(r["samples"] for r in values)
            assert sum(counts.values()) == samples
            unresolved = counts["unknown"] + counts["external"] + counts["compiled_body_unmapped"]
            if phase in ("requests64", "document_through_exit", "cli_unsplit"):
                assert samples >= 50 and unresolved * 2 <= samples, ("业务 PC 归属覆盖不足", phase, counts)
            residual = unresolved + counts["other_runtime"] + counts["other_resolved"]
            by_phase[phase] = dict(samples=samples, unresolved=unresolved, unclassified_including_resolved=residual,
                                   category_coverage_ok=samples >= 50 and residual * 2 <= samples, counts=counts,
                                   top_runtime=top.most_common(24))
        report[k] = dict(check_only_cpu_over_clean=ratio, delivered=n, overrun=dropped,
                         missed_abs=missed, by_phase=by_phase)
    return report
