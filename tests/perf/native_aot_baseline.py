"""固定 26 项 Linux standalone 基线；复用 run_benchmarks 的构建、采样和双流合同。"""
import argparse
from dataclasses import replace
import hashlib
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from benchlib import measure, report, suite
from benchlib.artifact import host_rid

# a65d0216 的完整输入树；改变输入要显式另立基线，不能沿用旧结果。
TREE = "34beef759f91c5a3429a5beb086cc5ab0be96575"
NAMES = """hello fib mandelbrot bigint matmul nbody sieve spectral_norm
calls dynamic attrs oop containers dict_ops list_ops set_tuple str_concat strings
nqueens sorting exceptions records closures comprehensions decorators generators""".split()
RUNS = 6


def output(*cmd):
    return subprocess.check_output(cmd, cwd=ROOT, text=True).strip()


def fingerprint(path):
    # 只记录本次明确冻结的两个测试工具，不给普通产物或源码逐文件计算摘要。
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def validate(row):
    """不接受 pending、任意失败、空样本、非有限值或未交替的同序结果。"""
    if row.status != "ok" or row.backend != "aot" or not row.native:
        raise RuntimeError((row.bench.name, row.status, row.note))
    expected = [["cpython", "ryupy"], ["ryupy", "cpython"]] * (RUNS // 2)
    if row.sampling_order != expected or row.variants:
        raise RuntimeError((row.bench.name, row.sampling_order))
    for series in (row.cpython, row.ryupy):
        if series is None or len(series.wall_ms) != RUNS or len(series.maxrss) != RUNS:
            raise RuntimeError(f"{row.bench.name} 缺少成对时间或 RSS 样本")
        if not all(math.isfinite(n) and n > 0 for n in series.wall_ms + series.maxrss):
            raise RuntimeError(f"{row.bench.name} 含无效时间或 RSS 样本")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    dest = args.output.resolve()
    if dest.is_relative_to(ROOT) or dest.exists() or args.output.is_symlink():
        parser.error("报告必须是仓库外的新文件")
    if host_rid() != "linux-x64" or sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 12, 13):
        parser.error("仅支持 Linux x64 CPython 3.12.13")
    benches = suite.discover(ROOT / "tests/benchmarks")
    if [b.name for b in benches] != NAMES or any(b.pending for b in benches):
        parser.error("原版 26 项清单不匹配")
    commit = output("git", "rev-parse", "HEAD")
    if (commit != os.environ["GITHUB_SHA"] or output("git", "status", "--porcelain")
            or output("git", "rev-parse", "HEAD:tests/benchmarks") != TREE):
        parser.error("源码或固定基准树不匹配")
    for key in list(os.environ):
        if key.startswith(("RYUPY_", "PYTHON", "DOTNET_STARTUP_HOOKS", "CORECLR_")):
            del os.environ[key]
    cli = args.cli.resolve(strict=True)
    python = Path(sys.executable)
    version = tomllib.loads((ROOT / "Cargo.toml").read_text())["workspace"]["package"]["version"]
    if output(cli, "--version") != f"ryupy {version}":
        parser.error("Release CLI 版本与源码不符")
    env = report.environment(ROOT, str(python), RUNS, 1, "aot", native=True)
    if env["python"] != "3.12.13" or env["dotnet"] != "10.0.403":
        parser.error("解释器或 SDK 版本不匹配")
    env.update(source_sha=commit, benchmark_tree=TREE, cli_version=version, cli_sha256=fingerprint(cli),
               python_sha256=fingerprint(python), python_build=sys.version, mode="standalone",
               runner="GitHub-hosted shared linux-x64", cli_origin="current-source-release")
    print(env, flush=True)
    summary = [
        "### NativeAOT standalone / CPython 3.12.13",
        f"源码 {commit}。共享 runner 非专机，不与 11 月 Apple M5 数值直接比较。",
        "1 次热身 + 6 对交替新进程；墙钟和进程峰值 RSS 均为中位数，独立统计轮不计入。速度比 > 1 表示 AOT 更快。",
        "| 基准 | CP ms | AOT ms | CP/AOT | CP RSS MiB | AOT RSS MiB |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    rows = []
    for bench in benches:
        # 仅默认主臂；dynamic 的 PIC 关闭实验不是基准主臂，不得扰动 AB/BA。
        print("开始", bench.name, flush=True)
        with tempfile.TemporaryDirectory(dir=measure.get_safe_external_dir(ROOT)) as tmp:
            plan = measure.Plan(ROOT, str(python), 1, RUNS, True, False, Path(tmp), backend="aot", native=True)
            row = measure.measure_bench(plan, cli, None, replace(bench, variants=[]))
            validate(row)
        rows.append(row)
        cp, aot = row.cpython, row.ryupy
        line = (f"| {bench.name} | {median(cp.wall_ms):.3f} | {median(aot.wall_ms):.3f} | "
                f"{report.speedup(row):.3f} | {median(cp.maxrss)/2**20:.2f} | {median(aot.maxrss)/2**20:.2f} |")
        print(line, flush=True)
        summary.append(line)
    if env["cli_sha256"] != fingerprint(cli) or env["python_sha256"] != fingerprint(python):
        raise RuntimeError("运行期间工具被替换")
    report.save(dest, env, rows)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as handle:
        print(*summary, *report.summary(rows), sep="\n", file=handle)


if __name__ == "__main__":
    main()
