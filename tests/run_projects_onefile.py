#!/usr/bin/env python3
"""固定 20 个入口的 Linux x64 原生单文件实测，独立于默认 JIT 晋升门。"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

from benchlib.artifact import host_rid, verified_native
from project_gate_contract import GateError, audit_sources, load_inputs, stderr_matches
from run_projects_baseline import source_dirs
from run_projects_gate import ROOT, candidate_identity, executable, run_process, write_json


MODE = "native-aot-onefile"
DIAGNOSTIC = re.compile(rb"^\[E\d{4}\] Error:[^\r\n]+", re.MULTILINE)


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def build_status(process, stderr):
    """只认完整的正常 CLI 源码拒绝，不把超时、信号或工具链错误折算为不支持。"""
    if process["failure"] or process["exit"] not in (0, 1):
        return "build-error", None
    if process["exit"] == 0:
        return "built", None
    diagnostic = DIAGNOSTIC.search(stderr)
    if diagnostic is not None and not re.search(rb"^error:", stderr, re.MULTILINE) and "已生成 ".encode() not in stderr:
        return "unsupported", diagnostic.group().decode("utf-8", errors="replace")
    return "build-error", None


def execution_status(result, cp, native):
    """沿用固定项目当前 warning 契约，只允许省略同轮 CP 的 SyntaxWarning。"""
    if result["failure"] or result["exit"] is None or result["exit"] < 0:
        return "runtime-infrastructure-error"
    if result["exit"] != 0:
        return "runtime-error"
    if native[0] != cp[0] or not stderr_matches(native[1], cp[1]):
        return "output-mismatch"
    return "native"


def streams(evidence, arm):
    return tuple((evidence / f"{arm}.{extension}").read_bytes() for extension in ("stdout", "stderr"))


def build(cli, entry, paths, build_dir, evidence, env):
    command = [cli, "--native", "build", entry, "--onefile", "-o", build_dir]
    for path in paths:
        command.extend(("-I", path))
    result = run_process(command, build_dir.parent, env, evidence / "build", 360, evidence, check=False)
    errors = streams(evidence, "build")[1]
    status, diagnostic = build_status(result, errors)
    if status != "built":
        return {"status": status, "detail": diagnostic, "build_exit": result["exit"]}, None
    # 先核实外壳 ELF 和同次发布路径，再仅复制公开可执行入口。
    binary = verified_native(build_dir, SimpleNamespace(name=entry.stem), errors, mode="onefile")
    if binary.relative_to(build_dir) != Path(f"{entry.stem}.onefile") / entry.stem:
        raise GateError("单文件产物不在本轮独占根")
    if {item.name for item in binary.parent.iterdir()} != {binary.name}:
        raise GateError("单文件公开目录包含旁件")
    dist = build_dir / (entry.stem + ".dist")
    if not dist.is_dir() or any(p.name == "cpython-provider.json" or p.name.startswith("libpython")
                                for p in dist.rglob("*")):
        raise GateError("缺私有 NativeAOT 树或发现不应出现的 CPython provider")
    return {"archive_bytes": binary.stat().st_size, "build_exit": 0}, binary


def relocate(binary, workspace, evidence):
    """发布仍按普通 Linux 系统库运行；源码、原发布树、.NET 和 Python 不进入运行环境。"""
    delivery = evidence.parent / "搬迁 product"
    delivery.mkdir()
    deployed = delivery / binary.name
    shutil.copy2(binary, deployed)
    shutil.rmtree(workspace)
    if workspace.exists():
        raise GateError("运行前未清除构建源码和原产物")
    scratch = evidence.parent / "runtime"
    scratch.mkdir()
    cwd, home, temp = (scratch / name for name in ("cwd", "home", "tmp"))
    for directory in (cwd, home, temp):
        directory.mkdir()
    # 不继承任何宿主 PYTHON、.NET、LD、媒体或 RYUPY 实验开关。
    env = {"PATH": "", "LC_ALL": "C.UTF-8", "NO_COLOR": "1",
           "HOME": str(home), "TMPDIR": str(temp), "XDG_CACHE_HOME": str(home / ".cache")}
    result = run_process([deployed], cwd, env, evidence / "native", 60, evidence, check=False)
    return result, streams(evidence, "native")


def run_case(cli, python, original_store, env, project, archives, case, owners=None):
    case.mkdir()
    evidence = case / "evidence"
    evidence.mkdir()
    # 每个项目只复制其 manifest 声明的原始包（包括传递依赖）；不修改入口或资源。
    with tempfile.TemporaryDirectory(prefix="inputs-", dir=case) as temp:
        workspace = Path(temp)
        local_store = workspace / "sources"
        (local_store / "_dist").mkdir(parents=True)
        required = [(project["pypi"], project["version"])]
        if project["deps"] != "-":
            required.extend(dep.strip().split("==", 1) for dep in project["deps"].split(","))
        for name, version in required:
            package = f"{name}-{version}"
            shutil.copytree(original_store / package, local_store / package)
            archive = archives[name, version]
            shutil.copyfile(original_store / "_dist" / archive, local_store / "_dist" / archive)
        audit_sources(ROOT, local_store, [project])
        paths = source_dirs([project], local_store)
        entry = workspace / Path(project["entry"]).name
        shutil.copyfile(ROOT / "tests/projects" / project["entry"], entry)
        cp_cwd = workspace / "cpython-cwd"
        cp_cwd.mkdir()
        cp_env = {**env, "PYTHONPATH": os.pathsep.join(paths), "PYTHONHASHSEED": "0", "PYTHON_COLORS": "0"}
        run_process([python, "-SB", entry], cp_cwd, cp_env, evidence / "cp", 60, evidence)
        cp = streams(evidence, "cp")
        row, binary = build(cli, entry, paths, workspace / "build", evidence, env)
        if binary is not None:
            if owners is not None:
                # 观察失败不能改变原入口结果；只有独立性能报告拒收归属不全的样本。
                from project_cost import product
                try:
                    dist = workspace / 'build' / (entry.stem + '.dist')
                    owners[project['id']] = product(dist, entry.stem, [project['import']])
                except (OSError, ValueError, KeyError, TypeError, AssertionError) as exc:
                    owners[project['id']] = {'error': str(exc)}
            result, native = relocate(binary, workspace, evidence)
            row.update(status=execution_status(result, cp, native), runtime_exit=result["exit"])
        row.update(id=project["id"], version=project["version"], mode=MODE, cp_passed=True)
        return row


def execute(cli, store, output, profile=False, profile_allocations=False):
    if host_rid() != "linux-x64" or sys.implementation.name != "cpython":
        raise GateError("该门仅验收 Linux x64 和固定 CPython")
    if ".".join(map(str, sys.version_info[:3])) != (ROOT / "tests/pinned-python.txt").read_text().strip():
        raise GateError("CPython 版本不匹配")
    identity = candidate_identity(ROOT)
    if identity["status"] or (os.environ.get("GITHUB_SHA", identity["head"]) != identity["head"]):
        raise GateError("测试必须针对干净的实际候选源码")
    python, dotnet = Path(sys.executable).resolve(strict=True), executable("dotnet")
    env = {key: os.environ[key] for key in ("PATH", "HOME", "TMPDIR", "DOTNET_ROOT") if key in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
    sdk = subprocess.check_output([dotnet, "--version"], cwd=output, env=env, text=True, timeout=15).strip()
    if sdk != "10.0.403":
        raise GateError(f".NET SDK 版本不匹配：{sdk}")
    tools = {path: sha256(path) for path in (cli, python, dotnet)}
    contract, rows = load_inputs(ROOT)
    sources, _ = audit_sources(ROOT, store, rows)
    archives = {}
    for line in (ROOT / "tests/projects/lock.tsv").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            name, version, archive, *_ = line.split("\t")
            archives[name, version] = archive
    write_json(output / "run.json", {"mode": MODE, "head": identity["head"], "sdk": sdk,
               "tools": {str(path): digest for path, digest in tools.items()}, "sources": sources})
    results = []
    owners = {} if profile else None
    for project in rows:
        pid = project["id"]
        try:
            row = run_case(cli, python, store, env, project, archives, output / pid, owners)
        except (OSError, ValueError, AssertionError) as error:
            row = {"id": pid, "mode": MODE, "status": "invalid-evidence", "detail": str(error)}
        results.append(row)
        write_json(output / "partial.json", results)
        print(f"{pid}: {row['status']} {row.get('detail') or ''}", flush=True)
    if (candidate_identity(ROOT) != identity or audit_sources(ROOT, store, rows)[0] != sources
            or any(sha256(path) != sha for path, sha in tools.items())):
        raise GateError("运行期间候选、工具或固定输入发生变化")
    if {row["id"] for row in results} != set(contract["project_ids"]) or len(results) != 20:
        raise GateError("固定 20 项结果不完整")
    counts = Counter(row["status"] for row in results)
    valid = not any(counts[key] for key in ("invalid-evidence", "build-error", "runtime-infrastructure-error"))
    report = {"mode": MODE, "valid": valid, "denominator": 20, "native": counts["native"],
              "cp_passed": sum(row.get("cp_passed", False) for row in results),
              "counts": dict(counts), "results": results}
    write_json(output / "summary.json", report)
    print(json.dumps({key: value for key, value in report.items() if key != "results"},
                     ensure_ascii=False), flush=True)
    if profile and valid:
        from project_cost import suite
        try:
            diagnostic = suite(cli, python, store, env, rows, results, archives, output, build, owners,
                               profile_allocations=profile_allocations)
            if (candidate_identity(ROOT) != identity or audit_sources(ROOT, store, rows)[0] != sources
                    or any(sha256(path) != sha for path, sha in tools.items())):
                raise GateError("诊断期间候选、工具或固定输入发生变化")
            diagnostic.update(host=host_rid(), candidate_tools_sources_unchanged=True)
            write_json(output / 'cost.json', diagnostic)
            return 0 if diagnostic['diagnostics_complete'] else 2
        except (OSError, ValueError, AssertionError, subprocess.SubprocessError) as error:
            # 不能让额外观察抹掉已完成的原 20 项成绩。
            write_json(output / 'cost.json', dict(diagnostics_complete=False, error=str(error)))
            print(str(error), file=sys.stderr)
            return 2
    print(f"全局成本诊断未运行（{host_rid()}，未评估计时漂移或性能收益）", flush=True)
    return 0 if valid else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True)
    parser.add_argument("--source-store", type=Path, default=ROOT / "third_party/projects")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile", action="store_true", help="附加原版进程与组合吞吐诊断，独立报告")
    parser.add_argument("--profile-allocations", action="store_true", help="另跑三原件和组合的 OneFile 分配观察，包含 --profile")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(ROOT) or args.output.is_symlink():
        parser.error("证据必须写入仓库外的新目录")
    try:
        output.mkdir()
    except OSError as error:
        parser.error(str(error))
    try:
        return execute(executable(args.cli), args.source_store.resolve(strict=True), output,
                       args.profile or args.profile_allocations, args.profile_allocations)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        write_json(output / "summary.json", {"mode": MODE, "valid": False, "error": str(error)})
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
