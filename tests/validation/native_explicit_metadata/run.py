"""Closed distribution snapshot CLI, no product change. Metadata is not import permission."""
import ast, hashlib, json, os, re, shutil, subprocess, sys, tempfile, traceback, tarfile
from pathlib import Path
from types import SimpleNamespace
REV="0d4f1318def0d1957ccb9b645fe4b13328dd5eef"
ARCHIVE_SHA="0c127d8b2f4865f59ae9cb8aafcd60b5c70f3241ebd66f7defad7c4ab90126c9"
EGG={"PKG-INFO":"349dd832dd79d96a280b95ffbb9dd5aa8141d1a457096fc599fc52b5a839ecf2",
     "SOURCES.txt":"74b2131d80d6a609119889e9169d01d4b4475a412faaf2f3123a7811446f67b2",
     "dependency_links.txt":"01ba4719c80b6fe911b091a7c05124b64eeece964e09c058ef8f9805daca546b",
     "entry_points.txt":"6f4156fb39be9bd8ad07e6649bbc3ff1cf725fd58619383eaff37f037d8f006b",
     "not-zip-safe":"01ba4719c80b6fe911b091a7c05124b64eeece964e09c058ef8f9805daca546b",
     "requires.txt":"ac651ed011d7233e91111bdbf30bb93479cfc28a763a6bd710c9ba2129367dba",
     "top_level.txt":"b37324fbb28e96efa40f7f70f1783f297a0fe59fcc56f801faea64cae384e079"}
ENTRY="from importlib.metadata import entry_points\ndef discover(group):\n    return entry_points(group=group)\nfor point in discover(\"networkx.backends\"):\n    print(point.group, point.name, point.value)\nprint(\"info\", len(discover(\"networkx.backend_info\")))\npoints = discover(\"sample.plugins\")\nprint(\"count\", len(points))\nfor point in points:\n    print(point.group, point.name, point.value)\nboth = points.select(name=\"same\")\nprint(\"order\", len(both), both[\"same\"].value)\nprint(\"other\", len(points.select(group=\"unrelated\")))\nprint(\"before load\")\ntask = both[\"same\"].load()\nprint(task(6), task is points[\"same\"].load())\ntry:\n    points[\"external\"].load()\nexcept ModuleNotFoundError:\n    print(\"unlisted rejected\")\n"
EXPECTED="networkx.backends nx-loopback networkx.classes.tests.dispatch_interface:dispatcher\ninfo 0\ncount 3\nsample.plugins same signed_plugin:run\nsample.plugins external absent_plugin:run\nsample.plugins same ignored_plugin:run\norder 2 signed_plugin:run\nother 0\nbefore load\nauthorized initialized\n42 True\nunlisted rejected\n"
PLUGIN="print('authorized initialized')\ndef run(x):\n    return x * 7\n"
DECOY="print('OUTSIDE EXECUTED')\ndef run(x):\n    return -1\n"
NAMES=["sdist","first","second","shadow"]
CASES={"first":("alpha","1","same = signed_plugin:run\nexternal = absent_plugin:run\n"),
       "second":("beta","1","same = ignored_plugin:run\n"),
       "shadow":("alpha","2","same = shadow_plugin:run\n")}
def digest(data):
    return hashlib.sha256(data).hexdigest()

def sha(p):
    with Path(p).open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()

def git(*args):
    return subprocess.check_output(["git",*args],text=True).strip()

def check_source(table):
    for name,d in table.items():
        assert not Path(name).is_symlink() and sha(name)==d,name

def save():
    (OUT/"summary.json").write_text(json.dumps(report,indent=2))
    print(report["stage"],report["status"],flush=True)


def prepare(w):
    assert sha(ARCH)==ARCHIVE_SHA
    (w/"entry.py").write_text(ENTRY)
    (w/"signed_plugin.py").write_text(PLUGIN)
    egg=w/"sdist/networkx.egg-info"
    egg.mkdir(parents=True)
    with tarfile.open(ARCH,"r:gz") as archive:
        prefix="networkx-3.3/networkx.egg-info/"
        found=set()
        for m in archive:
            if not m.name.startswith(prefix) or m.isdir():continue
            key=m.name[len(prefix):]
            assert key in EGG and key not in found and m.isfile() and m.size<1048576
            data=archive.extractfile(m).read()
            assert digest(data)==EGG[key]
            (egg/key).write_bytes(data)
            found.add(key)
        assert found==EGG.keys()
    for folder,(pkg,v,eps) in CASES.items():
        d=w/folder/(pkg+"-"+v+".dist-info")
        d.mkdir(parents=True)
        (d/"METADATA").write_text("Metadata-Version: 2.1\nName: "+pkg+"\nVersion: "+v+"\n")
        (d/"entry_points.txt").write_text("[sample.plugins]\n"+eps)
    req=dict(schema_version=1,mode="closed_snapshot",roots=[dict(id=n,path=n) for n in NAMES])
    (w/"request.json").write_text(json.dumps(req))
    return [w/n for n in NAMES]

def oracle():
    with tempfile.TemporaryDirectory() as work:
        w=Path(work)
        roots=prepare(w)
        runner="import runpy,sys; sys.path[:0]=sys.argv[1:]; runpy.run_path('entry.py',run_name='__main__')"
        for tag,python,version in [("cp12",sys.executable,"3.12.13"),("cp13",os.environ["CP13"],"3.13.5")]:
            assert subprocess.check_output([python,"-ISB","-c","import sys; print(sys.implementation.name, sys.version.split()[0])"],text=True).strip()=="cpython "+version
            p=subprocess.run([python,"-ISB","-c",runner,w,*roots],cwd=w,capture_output=True,timeout=60)
            (OUT/(tag+".stdout")).write_bytes(p.stdout)
            (OUT/(tag+".stderr")).write_bytes(p.stderr)
            assert p.returncode==0 and p.stdout==EXPECTED.encode() and not p.stderr,(p.stdout,p.stderr)
            report[tag]=dict(version=version,python=sha(python),oracle=digest(p.stdout))
        report.update(archive=sha(ARCH),egg=EGG,entry=sha(w/"entry.py"),plugin=sha(w/"signed_plugin.py"),request=sha(w/"request.json"))
        for name in ["entry.py","signed_plugin.py","request.json"]:
            shutil.copyfile(w/name,OUT/(name+".source"))
        save()

def audit(w,build,folder):
    [p]=list(build.rglob("distribution-metadata.json"))
    shutil.copyfile(p,folder/p.name)
    m=json.loads(p.read_bytes())
    assert m["schema_version"]==1 and m["mode"]=="closed_snapshot" and m["roots"]==NAMES,m
    assert len(m["distributions"])==4
    full=[]
    for d,n in zip(m["distributions"],NAMES,strict=True):
        name,v=("networkx","3.3") if n=="sdist" else CASES[n][:2]
        kind="egg-info" if n=="sdist" else "dist-info"
        path=name+".egg-info" if n=="sdist" else name+"-"+v+".dist-info"
        actual=w/n/path
        assert d["path"]==path and d["metadata_name"]==name and d["metadata_version"]==v
        assert d["root"]==n and d["kind"]==kind and d["discovery_key"]==name and d["shadowed"]==(n=="shadow") and d["directories"]==[]
        files=[]
        for q in sorted(actual.iterdir()):
            files.append(dict(path=q.name,size=q.stat().st_size,sha256=sha(q)))
        assert d["files"]==files
        full.append(dict(root=n,path=path,kind=kind,metadata_name=name,metadata_version=v,discovery_key=name,
                         shadowed=n=="shadow",directories=[],files=[dict(f,hex=(actual/f["path"]).read_bytes().hex()) for f in files]))
    payload=json.dumps(dict(schema_version=1,mode="closed_snapshot",roots=NAMES,distributions=full),separators=(",",":"))
    assert digest(payload.encode())==m["payload_sha256"]
    return payload
def bundle():
    global cli
    target=Path(os.environ["CARGO_TARGET_DIR"]).resolve()
    assert not target.exists()
    cargo=["cargo","build","--locked","-p","ryupy-cli","--target-dir",str(target),"--message-format=json-render-diagnostics"]
    report["cargo"]=cargo
    save()
    log=OUT/"cargo.jsonl"
    with log.open("wb") as stream:
        subprocess.run(cargo,stdout=stream,check=True,timeout=1800)
    rows=[json.loads(x) for x in log.read_text().splitlines()]
    assert rows[-1]["reason"]=="build-finished" and rows[-1]["success"]
    [clirow]=[r for r in rows if r.get("executable") and r["target"]["name"]=="ryupy"]
    cli=Path(clirow["executable"]).resolve(strict=True)
    assert cli==target/"debug/ryupy"
    [driver]=[r for r in rows if r.get("reason")=="compiler-artifact" and r["target"]["name"]=="ryupy_driver"]
    for key,row in [("cli",clirow),("driver",driver)]:
        report[key+"_features"]=row["features"]
        assert row["features"]==[],row["features"]
    [build]=[r for r in rows if r.get("reason")=="build-script-executed" and r["package_id"]==driver["package_id"]]
    out=Path(build["out_dir"]).resolve(strict=True)
    assert out.is_relative_to(target)
    payload=out/"runtime_payload.rs"
    shutil.copyfile(payload,OUT/payload.name)
    [runtime]=re.findall(r'\("RyuPy\.Runtime\.dll", include_bytes!\("([^"]+)"\)\),',payload.read_text())
    dll=Path(runtime)
    assert not dll.is_symlink() and dll.resolve(strict=True)==out/"dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
    blob=dll.read_bytes()
    assert b"PyDistributionSnapshot\x00" in blob and b"PyImportlibMetadata\x00" in blob
    assert blob in cli.read_bytes()
    report.update(runtime_sha256=digest(blob),runtime_payload_sha256=sha(payload),cli_sha256=sha(cli),cargo_log_sha256=sha(log))
    assert git("rev-parse","HEAD")==REV and not git("status","--porcelain")
    save()

def ilc_witness(build,log,main,evidence,source_sha):
    [pe]=[Path(line.partition("：")[2]) for line in log.splitlines() if line.startswith("CIL 中间产物：")]
    assert pe.name==main.stem+".dll" and pe.resolve(strict=True).is_relative_to(build)
    staged=pe.parent/"RyuPy.Runtime.dll"
    assert digest(staged.read_bytes())==report["runtime_sha256"]
    [rsp]=[p for p in build.rglob("*.ilc.rsp") if p.name.startswith("RyuPyAotHost_")]
    [host]=[p for p in rsp.parents if p.is_relative_to(build) and (p/"Host.csproj").is_file()]
    assert subprocess.check_output(["dotnet","--version"],cwd=host,text=True,env=env).strip()=="10.0.403"
    if (host/"sdk.version").exists():
        assert (host/"sdk.version").read_text(encoding="utf-8-sig").strip()=="10.0.403"
    shutil.copyfile(rsp,evidence/"actual.ilc.rsp")
    inputs={}
    for line in rsp.read_text(encoding="utf-8-sig").splitlines():
        arg=line.strip()
        if not arg.startswith("-r:"):
            continue
        item=Path(arg[3:].strip('"'))
        if item.name not in (pe.name,staged.name):
            continue
        assert item.name not in inputs
        actual=host/item
        assert actual.is_file() and not actual.is_symlink()
        sha=digest(actual.read_bytes())
        assert sha==digest((pe.parent/item.name).read_bytes())
        inputs[item.name]={"ref":str(actual),"sha256":sha}
    assert set(inputs)=={pe.name,staged.name}
    witness=dict(inputs=inputs,rsp_sha256=digest(rsp.read_bytes()),managed=digest(pe.read_bytes()),
                 runtime=report["runtime_sha256"],source_sha256=source_sha)
    (evidence/"ilc.json").write_text(json.dumps(witness,indent=2))
    return witness


GUARD=b"NotImplementedError: importlib.metadata: entry_points requires a closed distribution snapshot"
def measure(name,mode):
    folder=OUT/(mode+"-"+name)
    folder.mkdir()
    row=report["runs"][folder.name]={"status":"preparing"}
    with tempfile.TemporaryDirectory(prefix="移动 Snapshot ") as moved:
        dest=Path(moved)/"published"
        empty=Path(moved)/"empty"
        empty.mkdir()
        with tempfile.TemporaryDirectory(prefix="build-") as td:
            w=Path(td)
            prepare(w)
            main=w/"entry.py"
            request=w/"request.json"
            build=w/"out"
            assert sha(main)==report["entry"] and sha(request)==report["request"] and sha(w/"signed_plugin.py")==report["plugin"]
            argv=[cli,"--native"]
            if name!="off":argv.extend(["--distribution-metadata",request])
            argv.extend(["build",main,"--include-module","signed_plugin","-o",build])
            if mode=="onefile":argv.append("--onefile")
            d=w/"first/alpha-1.dist-info"
            if name=="broken":
                (d/"METADATA").write_text("Name: alpha\n")
            elif name=="link":
                (d/"entry_points.txt").rename(w/"entry_points.txt")
                (d/"entry_points.txt").symlink_to(w/"entry_points.txt")
            p=run_process(argv,w,env,folder/"build",1200,folder,check=False)
            raw,err=streams(folder,"build")
            assert sha(cli)==report["cli_sha256"]
            row.update(exit_build=p["exit"],diagnostic=err[-1400:].decode(errors="replace"))
            save()
            if name in ("broken","link"):
                reason="分发身份字段Version缺失或歧义" if name=="broken" else "分发路径不接受链接"
                assert not p["failure"] and p["exit"]!=0 and reason.encode() in raw+err,(name,err[-900:])
                assert not list(build.rglob("entry")) and not list(build.rglob("distribution-metadata.json"))
                row["status"]="build-rejected"
                return
            assert not p["failure"] and p["exit"]==0,err[-1000:]
            if mode=="jit":
                layout=built_product(err,build,"entry","jit")
                exe=layout.entry
                assert sha(layout.data/"RyuPy.Runtime.dll")==report["runtime_sha256"]
                pe=layout.data/"entry.dll"
            else:
                row["ilc"]=ilc_witness(build,err.decode(),main,folder,sha(main))
                pe=Path(row["ilc"]["inputs"]["entry.dll"]["ref"])
                exe=verified_native(build,SimpleNamespace(name="entry"),err,mode="onefile")
                assert list(exe.parent.iterdir())==[exe]
                dist=build/"entry.dist"
                assert dist.is_dir() and not any(p.suffix.lower() in (".py",".pyc") or "python" in p.name.lower() for p in dist.rglob("*"))
            row.update(managed=sha(pe),image=sha(exe),runtime=report["runtime_sha256"])
            if name=="on":
                payload=audit(w,build,folder)
                row["payload"]=digest(payload.encode())
                assert payload.encode("utf-16le") in pe.read_bytes()
            else:
                row["auto_report"]=[str(q) for q in build.rglob("distribution-metadata.json")]
            save()
            assert exe.name=="entry" and not exe.is_symlink()
            shutil.move(exe.parent,dest)
        assert not w.exists() and not main.exists() and not build.exists()
        for file in dest.rglob("*"):
            assert not file.is_symlink() and file.suffix.lower() not in (".py",".pyc") and "python" not in file.name.lower(),file
            assert not file.name.endswith((".egg-info",".dist-info")) and file.name not in ("entry_points.txt","METADATA","PKG-INFO","request.json")
        target=dest/"entry"
        assert target.read_bytes()[:4]==b"\x7fELF" and sha(target)==row["image"]
        if mode=="jit":
            assert sha(dest/"internal/RyuPy.Runtime.dll")==row["runtime"]
            assert sha(dest/"internal/entry.dll")==row["managed"]
        clean={"HOME":str(empty),"TMPDIR":str(empty),"PATH":"","LC_ALL":"C.UTF-8","PYTHONHOME":"/absent","PYTHONPATH":"/absent"}
        if mode=="jit":clean["DOTNET_ROOT"]=os.environ["DOTNET_ROOT"]
        proc=run_process([target],empty,clean,folder/"native",90,folder,check=False)
        out,err=streams(folder,"native")
        row.update(relocated=True,exit=proc["exit"],stdout=digest(out),stderr=digest(err),error=err.decode(errors="replace")[:1200])
        save()
        assert not proc["failure"] and sha(target)==row["image"]
        if name=="on":
            assert proc["exit"]==0 and not err and out==EXPECTED.encode(),(out,err)
        else:
            assert proc["exit"]==1 and not out and err.splitlines()[-1]==GUARD,(out,err)
        # A second process has same-name decoys outside the artifact, deliberately visible via cwd and PYTHONPATH.
        for leaf in ("signed_plugin","absent_plugin"):
            (empty/(leaf+".py")).write_text(DECOY)
        fake=empty/"alpha-1.dist-info"
        fake.mkdir()
        (fake/"METADATA").write_text("Name: alpha\nVersion: 1\n")
        (fake/"entry_points.txt").write_text("[sample.plugins]\nsame = absent_plugin:run\n")
        loaded=run_process([target],empty,{**clean,"PYTHONPATH":str(empty),"LD_DEBUG":"libs,files",
                   "LD_DEBUG_OUTPUT":str(empty/"loader")},folder/"loaded",90,folder,check=False)
        raw=b"".join(p.read_bytes() for p in empty.glob("loader.*"))
        (folder/"loader.log").write_bytes(raw)
        assert not loaded["failure"] and loaded["exit"]==proc["exit"] and streams(folder,"loaded")== (out,err)
        assert b"transferring control:" in raw and b"libc.so" in raw
        assert all(x not in raw.lower() for x in (b"libpython",b"ryupy.cpython",b"cpython-provider"))
        assert sha(target)==row["image"] and not list(empty.rglob("*.pyc"))
        row["status"]="matched" if name=="on" else "unconfigured-refused"
    save()

def run():
    global env
    assert not OUT.is_relative_to(ROOT) and "RYUPY_RUNTIME_DIR" not in os.environ
    assert git("rev-parse","HEAD")==REV and not git("status","--porcelain")
    report.update(tree=git("rev-parse","HEAD^{tree}"),gate=sha(__file__),carrier=os.environ["GITHUB_SHA"])
    for name in ("cargo","rustc","dotnet","uv"):
        tool=Path(shutil.which(name)).resolve(strict=True)
        report["tools"][name]=dict(sha256=sha(tool),version=subprocess.check_output([name,"--version"],text=True).strip())
    assert report["tools"]["dotnet"]["version"]=="10.0.403"
    assert report["tools"]["rustc"]["version"].startswith("rustc 1.99.1 ")
    assert report["tools"]["uv"]["version"].startswith("uv 0.13.4")
    report["stage"]="dual-cpython"
    save()
    oracle()
    env={k:os.environ[k] for k in ("HOME","PATH","TMPDIR","DOTNET_ROOT","MSBUILDDISABLENODEREUSE","DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER","UseSharedCompilation") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    report["stage"]="cargo+embedded"
    bundle()
    for mode,names in [("jit",("broken","link","off","on")),("onefile",("off","on"))]:
        failed=[]
        for name in names:
            report["stage"]=mode+"-"+name
            save()
            try: measure(name,mode)
            except Exception:
                traceback.print_exc()
                report["runs"][mode+"-"+name].update(status="unverified",failure=traceback.format_exc()[-1200:])
                failed.append(name)
            save()
        assert not failed,(mode,failed)
    assert report["runs"]["jit-on"]["payload"]==report["runs"]["onefile-on"]["payload"]
    assert not git("status","--porcelain")
    report.update(stage="done",status="explicit-distribution-qualified")

if __name__=="__main__":
    assert __debug__ and sys.version_info[:3]==(3,12,13)
    ROOT=Path.cwd()
    OUT=Path(sys.argv[1]).resolve()
    ARCH=Path(sys.argv[2]).resolve()
    OUT.mkdir()
    sys.path.insert(0,str(ROOT/"tests"))
    sys.path.insert(0,str(ROOT/"tests/cpython"))
    from run_projects_onefile import run_process,streams,verified_native,host_rid
    from support import built_product
    assert host_rid()=="linux-x64"
    report=dict(base=REV,status="pending",stage="initial",tools={},runs={},full_plugins=False,networkx_business=False)
    try:
        run()
    except Exception:
        report.update(status="failed",error=traceback.format_exc()[-1800:])
        raise
    finally:
        save()
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as md:
            print("### Closed distribution metadata:",report["stage"],report["status"],file=md)
            print("Explicit roots only. The NetworkX sdist contributes metadata, not business-code execution.",file=md)
            for k,v in report["runs"].items(): print("*",k,v.get("status"),file=md)
