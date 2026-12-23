"""独立 records 输入重放：固定 CPython 校验，或两份冻结 CLI 的平衡 NativeAOT 配对。

从仓库根目录以固定 Python 运行 tests/perf/records_controls.py --check-only；
实测改用 --old <旧CLI> --new <新CLI> --runs 30。JSON 输出到 stdout，勿存入仓库。
包含启动、读取 CSV、解析、四次聚合和输出；不是含数据生成的原始 records 基准。
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import groupby
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aot_hotspot_pair import execution_orders, measure, suite

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "tests/benchmarks/records.py"
USERS = ("ann", "bob", "cyd", "dee", "eve", "fay", "gus", "hal")
ACTIONS = ("buy", "view", "cart", "refund")
SEED = 20261212
Row = tuple[str, str, int]


def require(value, message):
    if not value:
        raise ValueError(message)


def user_name(number: int) -> str:
    # 所有用户均为三个 ASCII 码元，不把键长度差异混入基数对照。
    return "".join(chr(97 + (number // divisor) % 26) for divisor in (676, 26, 1))


def cases():
    rows = []
    state = 7
    for _ in range(60000):
        state = (1103515245 * state + 12345) & 0x7fffffff
        rows.append((USERS[state & 7], ACTIONS[(state >> 3) & 3], state % 997))
    yield "ordered", rows
    shuffled = rows.copy()
    random.Random(SEED).shuffle(shuffled)
    require(shuffled != rows and Counter(shuffled) == Counter(rows), "乱序更改了行集合")
    yield "shuffled", shuffled

    # 只改用户名，保留乱序组的每个动作、金额及其顺序。每个动作各 15,000 次。
    # 同一动作的用户编号独立置乱，避免热用户只集中在开头。
    for name, slots in (("skew", [0] * 12000 + list(range(1, 3001))),
                        ("wide", list(range(7500)) * 2)):
        rng = random.Random(SEED)
        queues = {}
        for action in ACTIONS:
            ids = slots.copy()
            rng.shuffle(ids)
            queues[action] = ids
        data = [(user_name(queues[a].pop()), a, v) for _, a, v in shuffled]
        require(not any(queues.values()), "用户槽位没有用完")
        yield name, data


def encode(rows: list[Row]) -> bytes:
    return "\n".join(f"{u},{a},{v}" for u, a, v in rows).encode("ascii")


def oracle(rows: list[Row]) -> bytes:
    # 排序分段求和，不使用被测程序的字典累计、元组键计数或 Record.weight。
    # 同分按首次出现的下标稳定排序，避免把按用户名排序当成业务顺序。
    summary = []
    indexed = sorted(enumerate(rows), key=lambda item: item[1][0])
    for user, events in groupby(indexed, key=lambda item: item[1][0]):
        group = list(events)
        purchases = [v for _, (_, a, v) in group if a == "buy"]
        score = sum(row[2] for _, row in group) + sum(purchases)
        summary.append((-score, group[0][0], user, len(purchases)))
    return "".join("%-5s%10d%6d\n" % (u, -s, n)
                   for s, _, u, n in sorted(summary)).encode("ascii")


def replay_source(original: str) -> str:
    hook = "\ntext = generate(60000)\n"
    require(original.count(hook) == 1, "原程序入口已变，拒绝静默替换")
    return original.replace(hook, '\nwith open("records.csv", "r", encoding="utf-8") as stream:\n'
                                  '    text = stream.read()\n')


def checked(command, directory, expected, data=None):
    env = {"PATH": "/nonexistent", "PYTHONHASHSEED": "0", "LC_ALL": "C.UTF-8",
           "HOME": str(directory)}
    path = directory / "records.csv"
    if data is not None:
        require(path.read_bytes() == data, "输入在执行前被修改")
    sample = measure.run_once(command, env, directory, None)
    require(sample.exit_code == 0 and not sample.stderr and sample.stdout == expected,
            f"{command[0]} 退出 {sample.exit_code}，输出不符：{sample.stderr[:300]!r}")
    if data is not None:
        require(path.read_bytes() == data, "输入在执行中被修改")
    return {"ms": sample.wall_ms, "rss_bytes": sample.max_rss_bytes}


def products(root, script, old, new):
    commands = {"CP": [sys.executable, "-B", str(script)]}
    identities = {}
    if old is None:
        return commands, identities
    # 不接受同一个冻结 CLI 的副本，也不允许共享环境覆盖嵌入的运行时。
    require(old.read_bytes() != new.read_bytes(), "两臂 CLI 内容相同")
    require("RYUPY_RUNTIME_DIR" not in os.environ, "请取消 RYUPY_RUNTIME_DIR 覆盖")
    for label, cli in (("A", old), ("B", new)):
        digest = sha256(cli.read_bytes()).hexdigest()
        exe, _, error, status = measure.build_case(
            ROOT, cli, suite.parse_header(script), root / label, backend="aot", native=True)
        require(exe is not None, f"{label}: {status}: {error}")
        require(digest == sha256(cli.read_bytes()).hexdigest(), "构建中 CLI 已变更")
        moved = root / ("搬迁 " + label)
        shutil.copytree(exe.parent, moved)
        exe.parent.rename(exe.parent.with_name(exe.parent.name + ".hidden"))
        entry = moved / exe.name
        commands[label] = [str(entry)]
        identities[label] = {"cli_sha256": digest, "entry_sha256": sha256(entry.read_bytes()).hexdigest()}
    require(identities["A"]["entry_sha256"] != identities["B"]["entry_sha256"],
            "两臂产物逐字相同，拒绝作为优化对照")
    return commands, identities


def run(root, args):
    script = root / "replay.py"
    original = SOURCE.read_text(encoding="utf-8")
    script.write_text(replay_source(original), encoding="utf-8")
    commands, identities = products(root, script, args.old, args.new)
    report = {"scope": "cpython-check-only" if args.check_only else "native-aot-replay",
              "python": sys.version.split()[0], "seed": SEED, "products": identities,
              "source_sha256": sha256(original.encode()).hexdigest(),
              "replay_sha256": sha256(script.read_bytes()).hexdigest(), "cases": {}}
    work = root / "独立 工作目录"
    work.mkdir()
    path = work / "records.csv"
    for name, rows in cases():
        data, expected = encode(rows), oracle(rows)
        if name == "ordered":
            # 同时核对原始生成器的每一行，报表相等本身不能证明行顺序相同。
            emit = ("import runpy, sys; ns = runpy.run_path(sys.argv[1]); "
                    "sys.stdout.flush(); sys.stdout.buffer.write(ns['text'].encode('ascii'))")
            checked([sys.executable, "-B", "-c", emit, str(SOURCE)], work, expected + data)
        # 同一路径先供应不同的有效数据，拒绝只打印固定报表的假阳性。
        user, action, value = rows[0]
        changed = [(user, action, value + 1), *rows[1:]]
        other, target = encode(changed), oracle(changed)
        require(target != expected, "突变没有改变报表")
        path.write_bytes(other)
        for command in commands.values():
            checked(command, work, target, other)
        path.write_bytes(data)
        counts = Counter((u, a) for u, a, _ in rows)
        info = {"rows": len(rows), "pairs": len(counts), "max_pair_rows": max(counts.values()),
                "input_sha256": sha256(data).hexdigest(), "output_sha256": sha256(expected).hexdigest()}
        report["cases"][name] = info
        for command in commands.values():
            checked(command, work, expected, data)
        if args.check_only:
            continue
        samples = []
        for order in execution_orders(args.runs, balanced=True)[1:]:
            samples.append({"order": order, **{
                label: checked(commands[label], work, expected, data) for label in order}})
        ratios = [row["B"]["ms"] / row["A"]["ms"] for row in samples]
        info.update(samples=samples, median_b_over_a=statistics.median(ratios),
                    b_faster=sum(r < 1 for r in ratios))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--old", type=Path)
    parser.add_argument("--new", type=Path)
    parser.add_argument("--runs", type=int, default=30)
    args = parser.parse_args()
    if args.check_only:
        if args.old or args.new:
            parser.error("--check-only 不接受产品路径")
    elif not (args.old and args.new and args.runs > 0 and args.runs % 6 == 0):
        parser.error("须同时给出 --old、--new 及 6 的正整数倍样本数")
    else:
        args.old, args.new = args.old.resolve(strict=True), args.new.resolve(strict=True)
    require(hasattr(os, "wait4"), "配对采样目前仅支持 POSIX wait4")
    pinned = (ROOT / "tests/pinned-python.txt").read_text().strip()
    require(sys.implementation.name == "cpython" and sys.version.split()[0] == pinned,
            f"须由固定 CPython {pinned} 执行")
    with tempfile.TemporaryDirectory(dir=measure.get_safe_external_dir(ROOT)) as tmp:
        print(json.dumps(run(Path(tmp), args), indent=2))


if __name__ == "__main__":
    main()
