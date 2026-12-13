"""冻结实例 globals 的 JIT 合同。各场景独立收据，预期外的失败和错放均为红。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from inputs import cases

BASE = "7ce14a7c13c0c893f604ba56d03992ade7924b58"
TREE = "465cd5f20c5e36d82e14ecae0f1ca3a7dc0a9a44"
PROJECTS = "76e4cfe166173968b5b984af597725b7fe38376b"
NEGATIVE = {"bare": 1, "disabled": 6, "full": 735}
HELPER = dict(name="CallDirectGlobals", owner="RyuPy.Runtime.PyModuleInstances", signature_hex="00021c1c1c")
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("RYUPY_", "PYTHON"))}
ENV.update(NO_COLOR="1", TERM="dumb")


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(root, ref):
    return subprocess.check_output(["git", "rev-parse", ref], cwd=root).decode().strip()


def identify(args, report):
    require(__debug__, "禁用断言")
    assert sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
    assert sys.implementation.name == "cpython" and sys.version_info[:3] == (3, 12, 13)
    report.update(head=git(HERE, "HEAD"), tree=git(HERE, "HEAD^{tree}"),
                  product_head=git(args.baseline, "HEAD"), product_tree=git(args.baseline, "HEAD^{tree}"))
    require(report["head"] == os.environ.get("GITHUB_SHA", report["head"]), "测试版本变化")
    require((report["product_head"], report["product_tree"]) == (BASE, TREE), "产品不是 7ce14a7c")
    require(git(HERE, "HEAD:tests/projects") == git(args.baseline, "HEAD:tests/projects") == PROJECTS, "矩阵变化")
    subprocess.run(["git", "diff", "--exit-code", "--quiet", "HEAD"], cwd=args.baseline, check=True)
    report["oracles"] = {}
    for ver, cp in [("3.9.25", args.cp39), ("3.12.13", Path(sys.executable))]:
        seen = subprocess.check_output([cp, "-IBS", "-c", "import sys; print(sys.implementation.name,*sys.version_info[:3])"])
        require(seen.decode().strip() == "cpython " + ver.replace(".", " "), "非目标解释器")
        report["oracles"][ver] = digest(cp.read_bytes())
    if args.cp_only:
        return None
    target = Path(os.environ["CARGO_TARGET_DIR"]).resolve(strict=True)
    messages = [json.loads(line) for line in args.cargo_log.read_bytes().splitlines()]
    drv, = [m for m in messages if m["reason"] == "build-script-executed" and "ryupy-driver" in m["package_id"]]
    app, = [m for m in messages if m["reason"] == "compiler-artifact" and m["target"]["name"] == "ryupy" and m["executable"]]
    cli = Path(app["executable"]).resolve(strict=True)
    image = Path(drv["out_dir"]) / "dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
    require(cli.is_relative_to(target) and image.resolve(strict=True).is_relative_to(target), "构建位置变化")
    require(image.read_bytes() in cli.read_bytes(), "非内嵌运行时")
    report.update(cli=digest(cli.read_bytes()), runtime=digest(image.read_bytes()), features=app["features"])
    require(not app["features"], "非默认编译特性")
    return cli


def inspect_pe(root, pe, label, row):
    # 仅读取旧版 decoder 的 ECMA 指令流（old 模式不套用另一测试图的专用检查）。
    decoder = root / "tests/validation/source_provenance/ci/read_pe_decoder.py"
    data = subprocess.run([sys.executable, "-IBS", decoder, pe, "old", "globals"],
                          env=ENV, capture_output=True, timeout=40)
    require(not data.returncode and not data.stderr, "ECMA 解码失败")
    decoded = json.loads(data.stdout)
    require(decoded["sha256"] == row["pe"], "PE 变化")
    calls = row["direct_sites"] = []
    for method in decoded["methods"]:
        ins = (method["body"] or {}).get("instructions", [])
        for index, op in enumerate(ins):
            if op["opcode"] not in ("0x28", "0x6f") or op.get("target", {}).get("name") != HELPER["name"]:
                continue
            require(op["target"] == HELPER and op["opcode"] == "0x28" and index >= 2, "非规范调用")
            name = method["method"]["name"]
            role, = [tag for tag in ("__module_main", "read", "passed") if name.endswith("_" + tag)]
            context = ins[index-2]["opcode"]
            calls.append(dict(role=role, token=method["token"], offset=op["offset"], context=context))
            require(context == ("0x3" if role == "passed" else "0x2"), "上下文传入不符")
    expected = ["__module_main"] + (["passed", "read"] if label in ("independent", "callable") else [])
    require(sorted(item["role"] for item in calls) == expected, "实际 helper 分布变化")


def issued(root, folder, entry, module, row, report, label):
    internal = folder / "__pycache__" / entry.stem / "internal"
    pe = internal / (entry.stem + ".dll")
    if not pe.exists():
        return
    row.update(pe=digest(pe.read_bytes()), runtime=digest((internal / "RyuPy.Runtime.dll").read_bytes()))
    require(row["runtime"] == report["runtime"], "Runtime 变化")
    require(not any("python" in p.name.lower() for p in internal.rglob("*")), "非纯原生输出")
    plan = json.loads((internal / (entry.stem + ".source-plan.json")).read_bytes())["modules"]
    expected = {"__main__": entry, "subject": module}
    sources = {k: Path(v["source"]).resolve(strict=True) for k, v in plan.items() if v.get("provider") == "user_source"}
    require(sources == expected and all(m.get("provider") in (None, "user_source", "csharp_runtime")
                                        for m in plan.values()), "实际来源变化")
    owners = json.loads((internal / "module-environment.json").read_bytes())["modules"]
    require(len(owners) == 2 and {m["module"] for m in owners} == set(expected), "模块图变化")
    row["owners"] = {m["module"]: [m["execution"], m.get("direct_globals", False)] for m in owners}
    require(all(m["compiled"] is True and not m.get("provider_namespace") and not m.get("package_globals")
                for m in owners), "编译归属变化")
    require(row["owners"] == {"__main__": ["LegacySingleton", False], "subject": ["InstanceGlobals", True]},
            "实例选择变化")
    inspect_pe(root, pe, label, row)


def one(args, report, cli, label, app, src, row):
    folder = args.work / label
    folder.mkdir()
    entry = folder / ("six_sample.py" if label == "full" else "entry.py")
    module = folder / ("six.py" if label == "full" else "subject.py")
    entry.write_bytes(app)
    module.write_bytes(src)
    row.update(entry=digest(app), source=digest(src), expected="reject" if label in NEGATIVE else "equal", cp={})
    launch = "import runpy,sys;sys.path.insert(0,'.');runpy.run_path(sys.argv[1],run_name='__main__')"
    for ver, cp in [("3.9.25", args.cp39), ("3.12.13", Path(sys.executable))]:
        p = subprocess.run([cp, "-IBS", "-c", launch, entry.name], cwd=folder,
                           env=ENV, capture_output=True, timeout=40)
        require(not p.returncode and not p.stderr and p.stdout, "CP 失败 " + ver)
        row["cp"][ver] = digest(p.stdout)
    require(len(set(row["cp"].values())) == 1, "解释器差异")
    row["oracle_stdout"] = p.stdout.decode()
    if label == "full":
        require(digest(p.stdout) == "eea0d3f3f438e8f3a0f42f9a9ad48c4a9fdf70afa0e2bf9be10e017676708227", "整包 CP 对照变化")
    require(entry.read_bytes() == app and module.read_bytes() == src, "CP 后源码变化")
    if args.cp_only:
        row["state"] = "oracle-only"
        return
    flags = [] if label == "full" else ["--instance-module", "subject"]
    if label not in ("disabled", "full"):
        flags.append("--instance-direct-globals")
    row["flags"] = flags
    got = subprocess.run([cli, "--native", *flags, "run", entry, "--diagnostic-stages"],
                         cwd=folder, capture_output=True, env=ENV, timeout=120)
    err = got.stderr.decode(errors="replace")
    stages = re.findall(r"^\[ryupy-stage\] event=([\w-]+) stage=([\w-]+)", err, re.M)
    rest = "\n".join(line for line in err.splitlines() if not line.startswith("[ryupy-stage]"))
    row.update(exit=got.returncode, stdout_sha=digest(got.stdout), stderr_sha=digest(got.stderr), stages=stages[-3:],
               errors=re.findall(r"\b(?:E\d{4}|\w{0,50}Error|\w{0,50}Exception)\b", rest)[:6],
               sites=re.findall(r'\b((?:subject|entry|six|six_sample)\.py)(?::|", line )(\d+)', rest)[:6])
    require(entry.read_bytes() == app and module.read_bytes() == src, "JIT 后源码变化")
    if label in NEGATIVE:
        message = ("内建名称 `exec` 尚未实现" if label == "full" else "实例模块首切暂不支持环境名字 `globals` 的读写")
        site = re.escape("[E0100] Error: " + message) + r"\n[^\n]*?\b" + re.escape(module.name)
        no_pe = not any(f.name == entry.stem + ".dll" for f in folder.rglob("*.dll"))
        require(got.returncode == 1 and not got.stdout and no_pe
                and re.search(site + ":" + str(NEGATIVE[label]) + r":\d+\b", rest), "未按合同拒绝")
        row["state"] = "expected-refusal"
        return
    row["spec_name_error"] = "NameError: name '__spec__' is not defined" in rest
    if got.stdout == p.stdout:
        row["actual_stdout"] = got.stdout.decode()
    row["matches"] = got.returncode == 0 and not rest and got.stdout == p.stdout
    issued(args.baseline, folder, entry, module, row, report, label)
    require(row["matches"] and stages and "pe" in row, "原生结果或发射不符")
    row["state"] = "jit-equal"


def run(args, report):
    cli = identify(args, report)
    inputs = cases(args.baseline, args.archive)
    rows = report["cases"] = {}
    for label, (app, source) in inputs.items():
        row = rows[label] = {"state": "failed"}
        try:
            one(args, report, cli, label, app, source, row)
        except Exception as error:
            row["error"] = type(error).__name__
            if isinstance(error, RuntimeError):
                row["reason"] = str(error)[:90]
        print(label, row["state"], row.get("exit"), row.get("errors"), row.get("reason"), flush=True)
    report["failures"] = [k for k, row in rows.items() if row["state"] == "failed"]
    require(not report["failures"], "有场景未通过")
    report["state"] = "oracle-only" if args.cp_only else "jit-complete-isolated-inputs"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for key in ("baseline", "cp39", "archive", "work", "report"):
        ap.add_argument("--" + key, type=Path, required=True)
    ap.add_argument("--cargo-log", type=Path)
    ap.add_argument("--cp-only", action="store_true")
    args = ap.parse_args()
    args.work = args.work.resolve()
    args.work.mkdir()
    evidence = dict(state="blocked", full_package=False, aot=False, promotion=False)
    try:
        run(args, evidence)
    finally:
        args.report.write_text(json.dumps(evidence, ensure_ascii=False, indent=2))
