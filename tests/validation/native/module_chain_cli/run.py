"""一次隔离的原生 CLI JIT 试验。保留拒绝和部分证据，绝不把原始片段算作六整包。"""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from project import project, require
from sources import ARCHIVE, MODULE, ROOT, source, sha256

TREES = {"tests/projects": "76e4cfe166173968b5b984af597725b7fe38376b",
         "crates": "7cd2d39c66887ee35cc727351f325d213a459ed7",
         "runtime": "a0dad09dd5dbeb09e39f9f644c3a9b7fb9da2bd9",
         "Cargo.lock": "04e25e11437942680d3ca8e138245d0c5a3ee3f7"}
GUARD = "NotImplementedError: runtime bases currently require an ordinary user class"
EXEC = "[E0100] Error: 内建名称 `exec` 尚未实现"
SHA = lambda data: sha256(data).hexdigest()


def git(ref, root=ROOT):
    return subprocess.check_output(["git", "rev-parse", ref], cwd=root).decode().strip()


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_", "CARGO_FEATURE_"))}
    return dict(env, NO_COLOR="1", TERM="dumb", **extra)


def fixture(folder, name, data, module):
    folder.mkdir(parents=True)
    entry = folder / (name + ".py")
    entry.write_bytes(data)
    imports = []
    if name == "six_sample":
        lib = folder / "upstream"
        lib.mkdir()
        (lib / "six.py").write_bytes(module)
        imports = [lib]
    return entry, imports


def freeze(opts, report):
    require(sys.implementation.name == "cpython" and sys.version_info[:3] == (3,12,13), "CP 3.12.13")
    report.update(head=git("HEAD"), tree=git("HEAD^{tree}"), inputs=TREES, complete_package=False,
                  provider=False, runtime_complete=False, aot=False, promotion=False)
    report["tools"]={} if opts.cp_only else {cmd:subprocess.check_output([cmd,"--version"]).decode().splitlines()[0] for cmd in ("rustc","cargo","dotnet")}
    require(report["head"] == os.environ.get("GITHUB_SHA", report["head"]), "非目标版本")
    # 固定旧实验的提交与完整树；新提交只提供诊断外壳，不能充当产品证据。
    base = opts.baseline.resolve(strict=True)
    report.update(product_head=git("HEAD", base), product_tree=git("HEAD^{tree}", base))
    require(report["product_head"] == "47b5b429e0617192597050e00440ab584c37e0ac"
            and report["product_tree"] == "3e00b1eaae1fe85c03290b9b6027dd8112aa8d35", "不是 47b5 实验基线")
    require(all(git("HEAD:" + k, base)==v for k,v in TREES.items()), "产品树变化")
    require(git("HEAD:tests/projects") == TREES["tests/projects"], "测试矩阵变化")
    subprocess.run(["git", "diff", "--exit-code", "--quiet", "HEAD"], cwd=base, check=True)
    lock = base / "tests/projects/lock.tsv"
    require(SHA(lock.read_bytes()) == "108a09f5f7d506e2dc4cb5157dc51b0c3e1891334ebfaa20ae0ad9800fe34f78", "锁文件")
    row, = [s.split("\t") for s in lock.read_text().splitlines() if s.startswith("six\t1.16.0\t")]
    require(row[3] == ARCHIVE, "锁定 sdist")
    module, part = source(opts.archive)
    app = (base / "tests/projects/entries/six_sample.py").read_bytes()
    require(SHA(app) == "dd4a8d034ad6d74d78e1bf3f96a57f8d30ccced78c6b7ff2b33ac91d09968b4a", "原入口")
    old = base / "tests/aot/native_module_layout"
    controls = runpy.run_path(str(old / "controls.py"))["CASES"]
    cases = {"six_sample": app, "axis": (old / "axis.py").read_bytes(),
             "indirect": controls["indirect"][0].encode()+b'print("unreachable")\n',
             "original": part, "independent": (HERE / "independent.py").read_bytes()}
    report.update(archive=ARCHIVE, module=MODULE, byte_slices=[[85,141],[245,248]],
                  fixtures={k:SHA(v) for k,v in cases.items()}, cp={})
    expected = {}
    for ver, cp in [("3.9.25", opts.cp39), ("3.12.13", Path(sys.executable))]:
        cmd = [cp, "-IBS"]
        observed = subprocess.check_output(cmd+["-c","import sys;print(sys.implementation.name,*sys.version_info[:3])"])
        require(observed.decode().strip()=="cpython "+ver.replace(".", " "), "解释器变化")
        outputs = report["cp"][ver] = {"python_sha":SHA(cp.read_bytes())}
        for name, data in cases.items():
            entry, libs = fixture(opts.work/ver/name, name, data, module)
            launch = [entry] if not libs else ["-c", "import runpy,sys;sys.path.insert(0,sys.argv[1]);runpy.run_path(sys.argv[2],run_name='__main__')", *libs, entry]
            res = subprocess.run(cmd+launch,cwd=entry.parent,capture_output=True,timeout=60,env=clean_env())
            require(res.returncode==0 and not res.stderr and res.stdout, "CP "+ver+" "+name)
            require(expected.setdefault(name,res.stdout)==res.stdout, "CP 差分 "+name)
            outputs[name]=dict(stdout=res.stdout.decode(),sha256=SHA(res.stdout))
            if name=="original" and ver=="3.12.13":
                log = opts.work/"profile.json"
                prof = subprocess.run(cmd+[HERE/"witness.py",entry,log],cwd=entry.parent,
                                      capture_output=True,timeout=60,env=clean_env())
                require(not prof.returncode and prof.stdout==res.stdout and not prof.stderr, "CP profile")
                report["reference"]=json.loads(log.read_text())
    unit = opts.work / "src"
    unit.mkdir()
    # 从提交提取，不复制原始工作区的修改、构建物、凭据或缓存。
    with subprocess.Popen(["git","archive","--format=tar",report["product_head"]],cwd=base,stdout=subprocess.PIPE) as p:
        with tarfile.open(fileobj=p.stdout, mode="r|") as tar:
            tar.extractall(unit, filter="data")
        require(p.wait()==0, "git archive")
    return unit, cases, module, expected


def build(unit, work, arm, row):
    features={"default":[],"old":["native-module-subclass"],"chain":["native-module-chain"],"witness":["native-module-chain"]}
    target = work / ("probe-target" if arm=="witness" else "target")
    cmd=["cargo","build","--locked","--message-format=json-render-diagnostics","-p","ryupy-cli"]
    if features[arm]:
        cmd+=["--features",",".join(features[arm])]
    result=subprocess.run(cmd,cwd=unit,capture_output=True,timeout=1200,
                          env=clean_env(CARGO_TARGET_DIR=str(target),CilEntryProbe=str(arm=="witness").lower()))
    row.update(features=features[arm],build_exit=result.returncode,build_stderr_sha=SHA(result.stderr))
    if result.returncode:
        row["build_error"]=safe_head(result.stderr.decode(errors="replace"))
        raise RuntimeError("cargo "+arm)
    msgs=[json.loads(line) for line in result.stdout.splitlines()]
    drv,=[m for m in msgs if m["reason"]=="build-script-executed" and "ryupy-driver" in m["package_id"]]
    image=Path(drv["out_dir"])/"dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
    entry,=[m for m in msgs if m["reason"]=="compiler-artifact" and m["target"]["name"]=="ryupy" and m["executable"]]
    cli=Path(entry["executable"])
    actual=sorted(set(entry["features"]) & {"native-module-chain","native-module-subclass"})
    require(actual==sorted(set(features[arm])|({"native-module-subclass"} if arm!="default" else set())),"feature 泄漏")
    require(cli.resolve().is_relative_to(target) and image.resolve().is_relative_to(target),"非隔离输出")
    raw=cli.read_bytes()
    require(image.read_bytes() in raw,"运行时未内嵌")
    row.update(cli_sha256=SHA(raw),runtime=SHA(image.read_bytes()),actual=actual)
    return cli


def safe_head(s):
    # 仅记录原因、文件基名及坐标，不上传任意原始日志或本机绝对路径。
    lines=[]
    for line in s.splitlines():
        frame=re.search(r'File "([^"]+)", line (\d+)',line)
        if frame:
            lines.append(Path(frame[1]).name+":"+frame[2])
        elif re.search(r"\[E\d+\]|\.py:\d+|^error|: error |(?:Error|Exception):|panicked at",line):
            lines.append(re.sub(r"[^\s]*/([^\s/]+)",r"\1",line)[:170])
    return lines[:8]


def frame_counts(rows, entry):
    # 仅保留有限位置和封闭类别；不抄录文件名、模块名、函数名或其他任意事件字段。
    def scope(value, allowed):
        return "missing" if value is None else "entry" if value in allowed else "other"

    def line(value):
        return value if type(value) is int and 0 <= value < 2**31 else None

    groups = {}
    for index, event in enumerate(rows, 1):
        kind = event.get("kind")
        key = (kind if kind in ("module", "function", "unknown") else "other",
               scope(event.get("module"), ("__main__",)),
               scope(event.get("file"), (str(entry), entry.name)),
               event.get("qualname") is not None,
               line(event.get("first_line")), line(event.get("statement")))
        groups.setdefault(key, []).append(index)
    return [dict(kind=k, module_scope=m, file_scope=f, named=n, first_line=a, statement=b,
                 count=len(indices), positions=indices)
            for (k, m, f, n, a, b), indices in groups.items()]


def run_one(opts,report,arm,cli,name,data,module,expected,row):
    folder=opts.work/"run"/arm/name
    entry,libs=fixture(folder,name,data,module)
    trace=folder/"events.jsonl"
    command=[cli,"--native","run",entry,"--diagnostic-stages"]
    if libs: command+=["-I",*libs]
    result=subprocess.run(command,cwd=folder,env=clean_env(RYUPY_TEST_CIL_ENTRIES=str(trace)),
                          capture_output=True,timeout=150)
    err=result.stderr.decode(errors="replace")
    stages=re.findall(r"^\[ryupy-stage\] event=([\w-]+) stage=([\w-]+)",err,re.M)
    residual="\n".join(s for s in err.splitlines() if not s.startswith("[ryupy-stage]"))
    row.update(exit=result.returncode,stdout_sha256=SHA(result.stdout),stderr_sha256=SHA(result.stderr),
               emitted=(folder/"__pycache__"/name/"internal"/(name+".dll")).exists(),
               diagnostic=safe_head(residual),stages=stages[-3:],entered=trace.exists())
    require(entry.read_bytes()==data and all((p/"six.py").read_bytes()==module for p in libs),"源码被改写")
    require(arm=="witness" or not trace.exists(),"探针泄漏")
    if name=="six_sample":
        # 错误码、消息和坐标必须属于同一诊断，不用别处的 exec 报错蒙混过关。
        site=re.escape(EXEC)+r"\n[^\n]*?\bsix\.py:735:\d+\b"
        require(result.returncode==1 and not result.stdout and re.search(site,residual), "原件 :735 拒绝变化")
        row["full_six_refused"]=True
        return
    if arm=="default" or (arm=="old" and name=="indirect"):
        require(result.returncode==1 and not result.stdout and GUARD in residual and not trace.exists(),"旧门变化")
        return
    require(result.returncode==0 and not residual and result.stdout==expected and stages,"真实 JIT 不一致")
    row["stdout"]=result.stdout.decode()
    internal=folder/"__pycache__"/name/"internal"
    pe=(internal/(name+".dll")).read_bytes()
    env=json.loads((internal/"module-environment.json").read_bytes())
    plan=json.loads((internal/(name+".source-plan.json")).read_bytes())["modules"]
    owner,=env["modules"]
    require(owner["module"]=="__main__" and owner["execution"]=="LegacySingleton" and owner["compiled"] is True,"owner")
    require(all(m.get("provider") in (None,"user_source","csharp_runtime") for m in plan.values()),"非原生来源")
    sources={k:Path(m["source"]).resolve(strict=True) for k,m in plan.items() if m.get("provider")=="user_source"}
    require(sources=={"__main__":entry} and not any("python" in f.name.lower() for f in internal.rglob("*")),"来源闭包")
    require(SHA((internal/"RyuPy.Runtime.dll").read_bytes())==report["arms"][arm]["runtime"],"Runtime 串臂")
    row.update(assembly=SHA(pe),owner="LegacySingleton",sources=list(sources),providers={k:m.get("provider") for k,m in plan.items()})
    if arm=="witness":
        rows=[json.loads(line) for line in trace.read_text().splitlines()]
        if 0 < len(rows) <= 128:
            row["frame_counts"] = frame_counts(rows, entry)
        compare=runpy.run_path(str(opts.baseline/"tests/projects/compiled_class_graph.py"))["compare"]
        stats=compare(report["reference"],rows)
        if "frame_counts" in row:
            row["witness"] = stats
        require(not stats["cil_unknown"] and not stats["cp_modules_without_cil_statement"],"未归类帧")
        require(all(e["module"]=="__main__" and Path(e["file"]).name==entry.name for e in rows),"事件来源")
        require(sum(e["kind"]=="module" for e in rows)==1,"入口数")


def gate(opts,report):
    unit,cases,module,expected=freeze(opts,report)
    if opts.cp_only:
        report["projected"]=project(unit)
        report["state"]="offline-only"
        return
    errors=[]
    runs={"default":["six_sample","axis"],"old":["axis","indirect"],
          "chain":["original","independent","axis","indirect","six_sample"],"witness":["original"]}
    arms=report["arms"]={}
    for arm,names in runs.items():
        if arm=="witness" and errors:
            break
        if arm=="chain":
            # default 和 old 必须先用未投影树；仅以后两臂能看到私有覆盖层。
            report["projected"]=project(unit)
        meta=arms[arm]={"cases":{},"projected":arm in ("chain","witness")}
        cli=build(unit,opts.work,arm,meta)
        require(len({b["runtime"] for b in arms.values()})==len(arms),"DLL 串臂")
        for name in names:
            row=meta["cases"][name]={}
            try:
                run_one(opts,report,arm,cli,name,cases[name],module,expected[name],row)
            except Exception as error:
                row["failed"]=type(error).__name__
                if isinstance(error,RuntimeError):
                    row["reason"]=str(error)[:110]
                errors.append([arm,name,type(error).__name__])
            print(arm,name,row.get("exit"),row.get("reason",row.get("failed","ok")),row.get("diagnostic",[])[:2],flush=True)
    report["failures"]=errors
    require(not errors,"JIT 或控制失败")
    report["state"]="jit-slices-only"


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    for key in ("archive","cp39","work","report","baseline"):
        ap.add_argument("--"+key,type=Path,required=True)
    ap.add_argument("--cp-only",action="store_true")
    args=ap.parse_args()
    args.work=args.work.resolve()
    args.work.mkdir()
    evidence={"state":"blocked"}
    try:
        gate(args,evidence)
    finally:
        args.report.write_text(json.dumps(evidence,indent=2,ensure_ascii=False))
