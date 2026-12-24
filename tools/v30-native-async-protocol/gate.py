"""独立隔离 async-generator 协议；不把原框架、事件循环或 CPython provider 计入通过。"""
import argparse
import hashlib
import json
import os
import difflib
import xml.etree.ElementTree as ET
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/coroutines/async_generator"
NAMES = ("protocol", "ag_resource", "cancel", "abandon")
GOLDEN = "fe51e408e5269381f4f7ae956719557856dd5280945f3351938329506ec46d34"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("cli", "legacy", "default", "python39", "python312", "python313", "out", "pe"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--runtime-sha", required=True)
    parser.add_argument("--arm", choices=["guards","jit", "directory", "onefile"], required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    cli = args.cli.resolve(strict=True)
    legacy = args.legacy.resolve(strict=True)
    receipt = {
        "arm": args.arm, "contract": "3.12.13", "scope": "protocol-only",
        "cli": sha(cli.read_bytes()), "legacy": sha(legacy.read_bytes()),
        "steps": [], "result": "running",
    }

    def save():
        (out / "result.json").write_text(json.dumps(receipt, indent=2) + "\n")

    def run(label, argv, cwd, env=None, expected=0):
        print("running", label, flush=True)
        row = {"label": label, "phase": "running"}
        receipt["steps"].append(row)
        save()
        p = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, timeout=1500)
        (out / (label + ".stdout")).write_bytes(p.stdout)
        (out / (label + ".stderr")).write_bytes(p.stderr)
        row.update(exit=p.returncode, stdout=sha(p.stdout), stderr=sha(p.stderr), phase="returned")
        save()
        require(p.returncode == expected, (label, p.returncode, p.stderr[-1000:]))
        return p

    save()
    require(receipt["cli"] != receipt["legacy"], "两臂 CLI 相同")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        src = tmp / "input"
        src.mkdir()
        for name in (*NAMES, "main"):
            shutil.copyfile(FIXTURE / (name + ".py"), src / (name + ".py"))
        receipt["sources"] = {p.name: sha(p.read_bytes()) for p in sorted(src.iterdir())}
        refs = {}
        for exe, version in [(args.python39, "3.9.25"), (args.python312, "3.12.13"), (args.python313, "3.13.3")]:
            version_check = run("version-" + version, [exe.absolute(), "-IBS", "-c",
                "import sys;print(sys.implementation.name,sys.version.split()[0])"], src)
            require(version_check.stdout == f"cpython {version}\n".encode(), version)
            p = run(version, [exe.absolute(), "-EBSs", "main.py"], src)
            require(not p.stderr, version)
            refs[version] = p.stdout
            print("ACTUAL_CP",version,len(p.stdout),sha(p.stdout),repr(p.stdout),flush=True)
        expected = refs["3.12.13"]
        require(sha(expected) == GOLDEN, "3.12 合同发生变化")
        prefix = expected.removesuffix(b"pause\nTrue []\nbusy aclose(): asynchronous generator is already running\n")
        require(len(prefix.splitlines()) == 61 and refs["3.13.3"] == prefix + b"pause\nFalse ['clean']\nclosed\n",
                "3.13 非预期分歧或未观察到 op.close 差异")
        print("CP39_DIFF",list(difflib.unified_diff(refs["3.9.25"].decode().splitlines(),expected.decode().splitlines())),flush=True)
        receipt["oracle_equal"] = {v: x==expected for v,x in refs.items()}
        if args.arm == "guards":
            for label, tool, flags, diagnostic in [("default-off", args.default, [], "异步生成器尚未接入"), ("trace-v1", cli, ["--trace-product-v1"], "原生协程独立使用完整状态机"), ("foreign-provider", cli, ["--cpython-entry"], "--native")]:
                argv=[tool,"--native","protocol.py","--mode","jit",*flags,"-o",tmp/label]
                result=run(label,argv,src,expected=2 if label=="foreign-provider" else 1)
                require(not result.stdout and diagnostic.encode() in result.stderr,(label,result.stderr))
                require(not list((tmp/label).rglob("*.dll")) and not list((tmp/label).rglob("*.ilc.rsp")),label)
                print("REAL_BOUNDARY",label,result.returncode,repr(result.stderr),flush=True)
            refused = run("legacy", [legacy, "--native", "protocol.py", "--mode", "jit",
                "-o", tmp / "legacy"], src, expected=1)
            require(not refused.stdout and b"E0100" in refused.stderr
                    and "异步生成器尚未接入".encode() in refused.stderr, "原协程门拒绝原因不符")
            # 不允许 Legacy 的生成器能力被显式实例入口、普通实例或实例方法借用。
            for label, entry, owner, body, reason in [
                ("entry-task", "owner.py", "__main__", b"async def task():\n    pass\n", "异步函数"),
                ("entry-stream", "owner.py", "__main__", b"async def stream():\n    yield 7\n", "异步函数"),
                ("module-stream", "using.py", "owner", b"async def stream():\n    yield 7\n", "异步函数"),
                ("method-stream", "using.py", "owner",
                 b"class Service:\n    async def stream(self):\n        yield 7\n", "异步生成器尚未接入"),
            ]:
                (src / "owner.py").write_bytes(body)
                (src / "using.py").write_bytes(b"import owner\n")
                refused = run(label, [cli, "--native", entry, "--instance-module", owner,
                    "--mode", "jit", "-o", tmp / label], src, expected=1)
                require(not refused.stdout and b"E0100" in refused.stderr and
                        reason.encode() in refused.stderr, "实例边界未按预期拒绝: " + label)
                (src / "using.py").unlink()
                (src / "owner.py").unlink()
            for label, code in [("return", b"async def f():\n    yield 1\n    return 2\n"),
                                ("delegate", b"async def f():\n    yield from []\n")]:
                (src / "bad.py").write_bytes(code)
                refused = run(label, [cli, "--native", "bad.py", "--mode", "jit",
                    "-o", tmp / label], src, expected=1)
                require(not refused.stdout and b"E0100" in refused.stderr and
                        "异步生成器不允许".encode() in refused.stderr, "非法控制流未按协议拒绝")
                (src / "bad.py").unlink()
            receipt["result"]="guards-only-passed"
            save()
            print("ACTUAL_GUARDS_PASS",flush=True)
            return
        build = tmp / "product"
        if args.arm == "jit":
            flags = ["main.py", "--mode", "jit"]
        else:
            flags = ["build", "main.py", "--aot" if args.arm == "directory" else "--onefile"]
        run("build", [cli, "--native", *flags, "-o", build], src)
        product = {"jit": build, "directory": build / "main.dist",
                   "onefile": build / "main.onefile"}[args.arm]
        if args.arm == "jit":
            candidates=list(build.rglob("main.dll"))
            require(len(candidates)==1,("JIT application PE",candidates))
            dll=candidates[0]
        else:
            response,=list((build/"main.build").rglob("*.ilc.rsp"))
            response_bytes=response.read_bytes()
            project,=list((build/"main.build").rglob("Host.csproj"))
            host=project.parent
            x=ET.parse(project)
            require(x.findtext("./PropertyGroup/PublishAot")=="true","not real ILC host")
            refs={Path(n.text).name:(host/Path(n.text)).resolve(strict=True) for n in x.findall("./ItemGroup/Reference/HintPath")}
            require(set(refs)=={"main.dll","RyuPy.Runtime.dll"},refs)
            dll=refs["main.dll"]
            require(sha(refs["RyuPy.Runtime.dll"].read_bytes())==args.runtime_sha,"wrong matching Runtime")
            rsp_refs={}
            for line in response.read_text(encoding="utf-8-sig").splitlines():
                value=line.strip()
                if value.startswith("-r:"):
                    path=Path(value[3:].strip('"'))
                    require(path.name.lower()!="ryupy.cpython.dll" and "libpython" not in path.name.lower(),value)
                    if path.name in refs:
                        require(path.name not in rsp_refs,value)
                        rsp_refs[path.name]=(host/path).resolve(strict=True)
            require(set(rsp_refs)==set(refs) and all(sha(rsp_refs[k].read_bytes())==sha(refs[k].read_bytes()) for k in refs),rsp_refs)
            require((host/"sdk.version").read_text(encoding="utf-8-sig").strip()=="10.0.404","wrong publish SDK")
            dist=build/"main.dist"
            manifest,=list(dist.rglob("ryupy-artifact.json"))
            shutil.copyfile(manifest,out/"manifest.json")
            data=json.loads(manifest.read_bytes())
            require({row["name"] for row in data["modules"]}=={"__main__",*NAMES},"missing actual modules")
            require(not list(dist.rglob("cpython-provider.json")),"unexpected provider")
            (out/"ilc.rsp").write_bytes(response_bytes)
            print("ACTUAL_ILC",args.arm,sha(response_bytes),{k:sha(v.read_bytes()) for k,v in refs.items()},flush=True)
            if args.arm=="onefile":
                require(list(product.iterdir())==[product/"main"],"not a physical OneFile")
                import struct
                replay=tmp/"replay";replay.mkdir()
                with (replay/"payload.raw").open("xb") as stream:
                    stream.write(b"RYUPYOF1"+struct.pack("<I",4)+b"main")
                    nodes=sorted(dist.rglob("*"),key=lambda v:v.relative_to(dist).as_posix().encode())
                    stream.write(struct.pack("<I",len(nodes)))
                    for path in nodes:
                        require(not path.is_symlink() and (path.is_dir() or path.is_file()),path)
                        require(path.suffix.lower() not in (".py",".pyc",".pyo") and "libpython" not in path.name.lower(),path)
                        name=path.relative_to(dist).as_posix().encode()
                        stream.write(struct.pack("<I",len(name))+name)
                        payload=path.read_bytes() if path.is_file() else b""
                        stream.write(struct.pack("<BIQ",int(path.is_file()),path.stat().st_mode&0o777,len(payload))+payload)
                    stream.write(b"ENDOF001")
                for name in ("Pack.cs","Pack.csproj"):
                    shutil.copyfile(ROOT/"runtime/RyuPy.OneFile"/name,replay/name)
                run("repack",["dotnet","run","--project","Pack.csproj","-c","Release","-p:BaseIntermediateOutputPath=obj-pack/","-p:ImportDirectoryBuildProps=false","-p:ImportDirectoryBuildTargets=false"],replay)
                compressed=(replay/"payload.br").read_bytes()
                require(compressed and (product/"main").read_bytes().count(compressed)==1,"OneFile payload did not bind exact inner AOT")
                print("ACTUAL_ONEFILE_PAYLOAD",sha(compressed),sha((product/"main").read_bytes()),len(nodes),flush=True)
        pe=run("pe",["dotnet",args.pe,dll],src)
        decoded=json.loads(pe.stdout)
        require(decoded["Sha256"].lower()==sha(dll.read_bytes()),"wrong PE identity")
        hits={}
        for m in decoded["Methods"]:
            for i in m["IL"]:
                if i["Op"]=="call" and str(i["Arg"]).startswith("[RyuPy.Runtime]RyuPy.Runtime.PyOps::"):
                    member=str(i["Arg"]).split("::",1)[1].split("[",1)[0]
                    if member.startswith(("Coroutine","AsyncGenerator")):
                        hits.setdefault(member,[]).append((m["Name"],i["Offset"],i["Arg"]))
        for member in ("CoroutineCreate","CoroutineAwaitStart","AsyncGeneratorCreate","AsyncGeneratorItem"):
            require(hits.get(member),("missing actual runtime call",member,hits.keys()))
        print("ACTUAL_PRODUCED_PE",args.arm,decoded["Sha256"],{k:len(v) for k,v in hits.items()},flush=True)
        (out/"pe-calls.json").write_text(json.dumps(hits,indent=2))

        moved = tmp / "搬迁 空格"
        product.rename(moved)
        shutil.rmtree(src)
        if build.exists():
            shutil.rmtree(build)
        require(not any(p.suffix in {".py", ".pyc"} or "cpython" in p.name.lower()
                        or "libpython" in p.name.lower() for p in moved.rglob("*")), "意外部署 Python")
        exe = moved / "main"
        receipt["product"] = sha(exe.read_bytes())
        work = tmp / "empty"
        work.mkdir()
        env = None
        if args.arm != "jit":
            libs = run("elf", ["readelf", "-d", exe], work)
            require(b"libpython" not in libs.stdout.lower(), "意外链接 Python")
            env = {"PATH": "/missing", "PYTHONHOME": "/missing", "PYTHONPATH": "/missing",
                   "LC_ALL": "C.UTF-8", "HOME": str(work), "TMPDIR": str(work)}
        p = run("moved", [exe], work, env)
        require(p.stdout == expected and not p.stderr, "真实双流不匹配")
        print("ACTUAL_MOVED",args.arm,p.returncode,sha(p.stdout),repr(p.stdout),sha(p.stderr),flush=True)
        if args.arm!="jit":
            trace=tmp/"ld";trace.mkdir()
            traced=run("loader-audit",[exe],work,dict(env,LD_DEBUG="files",LD_DEBUG_OUTPUT=str(trace/"open")))
            require(traced.stdout==expected and not traced.stderr,"audited run changed behavior")
            raw=b"".join(p.read_bytes() for p in sorted(trace.glob("open.*")))
            require(raw.count(b"transferring control:")==2 if args.arm=="onefile" else raw.count(b"transferring control:")==1,"wrong actual loader count")
            for token in (b"libpython", b"ryupy.cpython", b"libcoreclr", b"libhostfxr", b"libhostpolicy"):
                require(token not in raw.lower(),token)
            require(not any(work.iterdir()),("temporary residue",list(work.iterdir())))
            (out/"loader.log").write_bytes(raw)
            print("ACTUAL_LOADER",args.arm,sha(raw),raw.count(b"transferring control:"),flush=True)

    receipt["result"] = "passed"
    save()
    print(args.arm, "PASS", GOLDEN)


if __name__ == "__main__":
    main()
