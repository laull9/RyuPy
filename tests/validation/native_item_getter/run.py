"""隔离的 operator.itemgetter 实验。只消费实际 Python 输入和内嵌 Runtime，不参与产品发布。"""
import ast, hashlib, json, os, re, shutil, subprocess, sys, tempfile, traceback
from pathlib import Path
from types import SimpleNamespace

REV="0d4f1318def0d1957ccb9b645fe4b13328dd5eef"
FEATURE="native-item-getter"
FLAG="RYUPY_TEST_ITEM_GETTER"
WATCH="RYUPY_TEST_CIL_ENTRIES"
BEFORE,AFTER=[{"crates/ryupy-cli/Cargo.toml":"647fe7beeabe97f6a9389943b4ff6959b16890d75d725da116585ff4d36e105f","crates/ryupy-driver/Cargo.toml":"be78a0ed8d720d38f83c055352904447c8f24be000ea4216f945af42be5d6074","crates/ryupy-driver/runtime_bundle_build.rs":"c40cb749f3dbb9af95be17bd66e65acdfb7a3e929f8cb10e5c78202334ddf126","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"886c5afb7490c9d422a105c13165747f01a9253260064d7b9b490bd379430b18","runtime/RyuPy.Runtime/PyOperator.cs":"13b8f52df58e47102a863f5487cb01a4ecc08765f6061a0b1eb3ab2f03e24215","runtime/RyuPy.Runtime/PyObject.cs":"1330a6737d19c87631f122509beb2a9867d2e89b3bbfe61cfe7ed2f8c4542167"},{"crates/ryupy-cli/Cargo.toml":"eb0277507e93a00b2294cec5a72374df334a314d74767c38e931f153e4dac9a2","crates/ryupy-driver/Cargo.toml":"d01118ba0418aa0b6425092124c27892fb9a4640f5c0f4a8746784d9b7457d7b","crates/ryupy-driver/runtime_bundle_build.rs":"bca96fcf8d76116c7ee29c2f941aa9c468e94b1260195c748301f9535b8a88df","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"81c0186c698a24b19a70a8d1a4a221526fe948bc87a15bc6572fdb0091e07249","runtime/RyuPy.Runtime/PyOperator.cs":"5ffcce00a2d9e3f57c2aa01472c8e77d7d19784d13e25356a69544d6e5ac1c46","runtime/RyuPy.Runtime/PyObject.cs":"fbe665b1ae7a8b60c12de52ae2b10dab0c18189ff612e599ced90168ccd4a4e5","runtime/RyuPy.Runtime/PyItemGetter.cs":"4e04ec1f0a971ff8044076106f6dbb4932ec78b55c4d5e292c5f669d2491929e"}]
SOURCE={"entry":"import operator\nfrom operator import itemgetter\npick = itemgetter(-1)\nprint(itemgetter is operator.itemgetter, type(pick) is itemgetter, isinstance(pick, itemgetter), callable(pick), pick.__class__ is itemgetter)\nprint(pick([4, 5]), pick((2, 3)), pick(\"xy\"), itemgetter(\"z\")({\"z\": 9}))\nprint(pick.__call__((1, 7)), itemgetter.__call__(pick, [2, 8]), repr(pick), repr(itemgetter(\"y\", \"x\")))\nkeys = itemgetter(\"y\", \"x\", \"y\")\nvalues = {\"y\": [], \"x\": None}\nout = keys(values)\nprint(type(out) is tuple, out[0] is out[2], out[1] is None, out[2] is values[\"y\"])\nvalues[\"y\"] = 19\nprint(keys(values))\nprint(itemgetter((1, 2))({(1, 2): \"pair\"}))\nevents = []\nclass Source:\n    def __getitem__(self, key):\n        events.append(key)\n        if key == \"stop\":\n            raise ValueError(\"halt\")\n        return len(events)\nsrc = Source()\nprint(itemgetter(\"r\", \"r\", \"s\")(src), events)\ntry:\n    itemgetter(\"first\", \"stop\", \"never\")(src)\nexcept ValueError as error:\n    print(str(error), events)\nclass Echo:\n    def __getitem__(self, key):\n        return key\nchanging = [2]\nremember = itemgetter(changing)\nchanging.append(3)\nprint(remember(Echo()) is changing, remember(Echo()))\nrows = [(\"b\", 2), (\"c\", 1), (\"a\", 1)]\nprint(sorted(rows, key=itemgetter(1)), min(rows, key=itemgetter(1)))\nprint(sorted(rows, key=itemgetter(1, 0)), min(rows, key=itemgetter(1, 0)))\ntry:\n    itemgetter()\nexcept TypeError as error:\n    print(str(error))\ntry:\n    itemgetter(key=1)\nexcept TypeError as error:\n    print(str(error))\ntry:\n    pick()\nexcept TypeError as error:\n    print(str(error))\ntry:\n    pick(1, 2)\nexcept TypeError as error:\n    print(str(error))\ntry:\n    pick(obj=rows)\nexcept TypeError as error:\n    print(str(error))\ntry:\n    itemgetter(\"missing\")({})\nexcept KeyError:\n    print(\"missing\")\ntry:\n    pick([])\nexcept IndexError:\n    print(\"empty\")\ntry:\n    pick(3)\nexcept TypeError as error:\n    print(str(error))\n","arity":"from operator import itemgetter\nitemgetter()\n"}
EXPECTED={"entry":"True True True True True\n5 3 y 9\n7 8 operator.itemgetter(-1) operator.itemgetter('y', 'x')\nTrue True True True\n(19, None, 19)\npair\n(1, 2, 3) ['r', 'r', 's']\nhalt ['r', 'r', 's', 'first', 'stop']\nTrue [2, 3]\n[('c', 1), ('a', 1), ('b', 2)] ('c', 1)\n[('a', 1), ('c', 1), ('b', 2)] ('a', 1)\nitemgetter expected 1 argument, got 0\nitemgetter() takes no keyword arguments\nitemgetter expected 1 argument, got 0\nitemgetter expected 1 argument, got 2\nitemgetter() takes no keyword arguments\nmissing\nempty\n'int' object is not subscriptable\n","arity":""}
GUARD="ImportError: cannot import name 'itemgetter' from 'operator'"
ARITY=b"TypeError: itemgetter expected 1 argument, got 0"
LAYOUT=r'''// operator.itemgetter 逐项走真实的 Python 下标协议；保留键的身份，不预读接收者。
#if NATIVE_ITEM_GETTER
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

internal sealed class PyItemGetter : PyNativeObject, IPyNativeCallable
{
    internal static readonly PyNativeType Type = CreateType();
    private readonly object?[] keys;
    [ThreadStatic] private static HashSet<PyItemGetter>? showing;
    private PyItemGetter(object?[] args) => keys = (object?[])args.Clone();

    private static PyNativeType CreateType()
    {
        var type = new PyNativeType("itemgetter", "operator", Create, value => value is PyItemGetter);
        type.SetAttr("__class__", PyType.Get("type"));
        type.SetAttr("__base__", PyBaseObject.Type);
        type.SetAttr("__bases__", new PyTuple([PyBaseObject.Type]));
        type.SetAttr("__mro__", new PyTuple([type, PyBaseObject.Type]));
        type.SetAttr("__call__", new CallSlot(null));
        return type;
    }

    private static T Own<T>(T error) where T : PyBaseException => (T)PyErrors.PrepareRaise(error);
    private static void Check(int count, string[] keywords, bool creating)
    {
        if (keywords.Length != 0)
            throw Own(new PyTypeError("itemgetter() takes no keyword arguments"));
        if (creating ? count == 0 : count != 1)
            throw Own(new PyTypeError($"itemgetter expected 1 argument, got {count}"));
    }

    private static object Create(object?[] args, string[] keywords, object?[] values)
    {
        Check(args.Length, keywords, true);
        return new PyItemGetter(args);
    }

    public override string TypeName => "operator.itemgetter";
    public override string PythonRepr()
    {
        var seen = showing ??= new();
        if (!seen.Add(this)) return "operator.itemgetter(...)";
        try { return $"operator.itemgetter({string.Join(", ", Array.ConvertAll(keys, static k => PyRepr.Repr(k)))})"; }
        finally { seen.Remove(this); }
    }

    public override object GetAttr(string name) => name switch
    {
        "__class__" => Type,
        "__module__" => "operator",
        "__call__" => new CallSlot(this),
        _ => throw Own(Missing(name)),
    };

    public object? Invoke(object?[] args, string[] keywords, object?[] values)
    {
        Check(args.Length, keywords, false);
        if (keys.Length == 1) return PyOps.GetItem(args[0], keys[0]);
        var result = new object?[keys.Length];
        for (int i = 0; i < keys.Length; i++)
            result[i] = PyOps.GetItem(args[0], keys[i]);
        return new PyTuple(result);
    }

    private sealed class CallSlot(PyItemGetter? owner) : PyNativeObject, IPyNativeCallable
    {
        public override string TypeName => owner is null ? "wrapper_descriptor" : "method-wrapper";
        public override object GetAttr(string name) => name switch
        {
            "__class__" => PyType.Get(TypeName),
            "__name__" => "__call__",
            "__qualname__" => "itemgetter.__call__",
            "__objclass__" => Type,
            "__self__" when owner is not null => owner,
            _ => throw Own(Missing(name)),
        };

        public object? Invoke(object?[] args, string[] keywords, object?[] values)
        {
            if (owner is not null) return owner.Invoke(args, keywords, values);
            if (args.Length == 0)
                throw Own(new PyTypeError("descriptor '__call__' of 'operator.itemgetter' object needs an argument"));
            if (args[0] is not PyItemGetter getter)
                throw Own(new PyTypeError($"descriptor '__call__' requires a 'operator.itemgetter' object but received a '{PyRepr.TypeName(args[0])}'"));
            return getter.Invoke(args[1..], keywords, values);
        }
    }
}
#endif
'''
def apply():
    # 仅在隔离的诊断工作树运行，默认编译不发布 itemgetter。
    from pathlib import Path
    root=Path.cwd()/'runtime/RyuPy.Runtime'
    def replace(name,before,after,n=1):
        path=root/(name+'.cs')
        s=path.read_text()
        if s.count(before)!=n: raise ValueError((name,before,s.count(before)))
        path.write_text(s.replace(before,after))
    def add(name,before,body,n=1):
        replace(name,before,'#if NATIVE_ITEM_GETTER\n'+body+'\n#endif\n'+before,n)
    add('PyOperator','        result["attrgetter"] = PyAttrGetter.Type;',
        '        if (PyProvider.Current is null && Environment.GetEnvironmentVariable("RYUPY_TEST_ITEM_GETTER") == "1")\n            result["itemgetter"] = PyItemGetter.Type;')
    add('PyObject','            : native is PyAttrGetter ? PyAttrGetter.Type','            : native is PyItemGetter ? PyItemGetter.Type')
    def edit(file,anchor,extra):
        p=Path(file)
        data=p.read_text()
        assert data.count(anchor)==1
        p.write_text(data.replace(anchor,anchor+extra))
    edit("crates/ryupy-cli/Cargo.toml","[features]\n",'native-item-getter = ["ryupy-driver/native-item-getter"]\n')
    edit("crates/ryupy-driver/Cargo.toml","[features]\n",'native-item-getter = []\n')
    edit("crates/ryupy-driver/runtime_bundle_build.rs",'        .arg("build")\n',
    "        .arg(if cfg!(feature = \"native-item-getter\") {\n            \"-p:NativeItemGetter=true\"\n        } else {\n            \"-p:NativeItemGetter=false\"\n        })\n")
    edit(root/"RyuPy.Runtime.csproj",'<TargetFramework>net10.0</TargetFramework>\n',
    "    <DefineConstants Condition=\"'$(NativeItemGetter)' == 'true'\">$(DefineConstants);NATIVE_ITEM_GETTER;CIL_ENTRY_PROBE</DefineConstants>\n")
    (root/"PyItemGetter.cs").write_text(LAYOUT)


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

def oracle():
    for name,source in SOURCE.items():
        folder=OUT/name
        folder.mkdir()
        (folder/"input.source").write_text(source)
        row={"source":digest(source.encode()),"oracle":digest(EXPECTED[name].encode())}
        report["source"][name]=row
        with tempfile.TemporaryDirectory() as w:
            script=Path(w)/"entry.py"
            script.write_text(source)
            for tag,python,version in [("cp12",sys.executable,"3.12.13"),("cp13",os.environ["CP13"],"3.13.5")]:
                assert subprocess.check_output([python,"-ISB","-c","import sys; print(sys.implementation.name, sys.version.split()[0])"],text=True).strip()=="cpython "+version
                report["tools"][tag]=sha(python)
                p=subprocess.run([python,"-ISB",script],cwd=w,capture_output=True,timeout=30)
                (folder/(tag+".stdout")).write_bytes(p.stdout)
                (folder/(tag+".stderr")).write_bytes(p.stderr)
                assert p.stdout==EXPECTED[name].encode()
                if name=="arity":
                    assert p.returncode==1 and p.stderr.splitlines()[-1]==ARITY
                else:
                    assert p.returncode==0 and not p.stderr

def bundle():
    global cli
    target=Path(os.environ["CARGO_TARGET_DIR"]).resolve()
    assert not target.exists()
    cargo=["cargo","build","--locked","-p","ryupy-cli","--features",FEATURE,"--message-format=json-render-diagnostics"]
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
        assert set(row["features"])=={FEATURE},row["features"]
    for key in ("ryupy_hir","ryupy_mir"):
        [flags]=[r["features"] for r in rows if r.get("reason")=="compiler-artifact" and r["target"]["name"]==key]
        report[key+"_features"]=flags
        assert not flags,flags
    [build]=[r for r in rows if r.get("reason")=="build-script-executed" and r["package_id"]==driver["package_id"]]
    out=Path(build["out_dir"]).resolve(strict=True)
    assert out.is_relative_to(target)
    payload=out/"runtime_payload.rs"
    shutil.copyfile(payload,OUT/payload.name)
    [runtime]=re.findall(r'\("RyuPy\.Runtime\.dll", include_bytes!\("([^"]+)"\)\),',payload.read_text())
    dll=Path(runtime)
    assert not dll.is_symlink() and dll.resolve(strict=True)==out/"dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
    blob=dll.read_bytes()
    assert b"PyItemGetter\x00" in blob and b"CilEntryProbe\x00" in blob
    assert blob in cli.read_bytes()
    report.update(runtime_sha256=digest(blob),runtime_payload_sha256=sha(payload),cli_sha256=sha(cli),cargo_log_sha256=sha(log))
    check_source(AFTER)
    assert git("rev-parse","HEAD")==REV
    assert set(git("diff","--name-only").splitlines())==set(BEFORE)
    assert set(git("ls-files","--others","--exclude-standard").splitlines())==set(AFTER)-set(BEFORE)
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


def entries(file):
    rows=[json.loads(s) for s in file.read_text().splitlines()]
    assert rows and any(r["kind"]=="module" for r in rows)
    assert not any(r["kind"]=="native-template" for r in rows)
    return rows

def verify_calls(rows):
    from collections import Counter
    count=Counter(r["qualname"] for r in rows if r["kind"]=="function")
    assert count["Source.__getitem__"]==5 and count["Echo.__getitem__"]==2,count
    return dict(count)

def childrun(name,mode,folder,work,exe,row):
    watch=folder/"on.jsonl"
    clean={"HOME":str(work),"TMPDIR":str(work),"PATH":"","LC_ALL":"C.UTF-8",
           "PYTHONHOME":"/absent","PYTHONPATH":"/absent"}
    if mode=="jit":
        clean["DOTNET_ROOT"]=os.environ["DOTNET_ROOT"]
    if name=="entry":
        off=run_process([exe],work,clean,folder/"off",90,folder,check=False)
        out,err=streams(folder,"off")
        assert not off["failure"] and off["exit"]==1 and not out and GUARD.encode() in err
        row["same_image_off"]="operator.itemgetter absent"
    active={**clean,FLAG:"1"}
    proc=run_process([exe],work,{**active,WATCH:str(watch)},folder/"on",90,folder,check=False)
    out,err=streams(folder,"on")
    row.update(exit=proc["exit"],stdout=digest(out),stderr=digest(err),diagnostic=err.decode(errors="replace")[:1600])
    save()
    assert not proc["failure"] and sha(exe)==row["image"]
    rows=entries(watch)
    if name=="arity":
        assert proc["exit"]==1 and not out and err.splitlines()[-1]==ARITY,err
        assert not any(r["kind"]=="function" for r in rows)
    else:
        assert proc["exit"]==0 and not err and out==EXPECTED[name].encode(),(out,err)
        row["function_entries"]=verify_calls(rows)
    row["unknown_entries"]=sum(r["kind"]=="unknown" for r in rows)
    loaded=run_process([exe],work,{**active,"LD_DEBUG":"libs,files","LD_DEBUG_OUTPUT":str(work/"loader")},folder/"loaded",90,folder,check=False)
    raw=b"".join(p.read_bytes() for p in work.glob("loader.*"))
    (folder/"loader.log").write_bytes(raw)
    assert not loaded["failure"] and loaded["exit"]==proc["exit"] and streams(folder,"loaded")== (out,err)
    assert b"transferring control:" in raw and b"libc.so" in raw
    assert all(x not in raw.lower() for x in (b"libpython",b"ryupy.cpython",b"cpython-provider"))
    assert sha(exe)==row["image"]
    row["status"]="matched-TypeError" if name=="arity" else "matched"

def measure(name,mode):
    folder=OUT/name/mode
    folder.mkdir()
    row=report["runs"][name+"-"+mode]={"status":"preparing"}
    with tempfile.TemporaryDirectory(prefix="移动 ItemGetter ") as moved:
        dest=Path(moved)/"published"
        empty=Path(moved)/"empty"
        empty.mkdir()
        with tempfile.TemporaryDirectory(prefix="build-") as td:
            w=Path(td)
            main=w/"entry.py"
            main.write_text(SOURCE[name])
            build=w/"out"
            argv=[cli,"--native","build",main,"-o",build]
            if mode=="onefile":argv.append("--onefile")
            p=run_process(argv,w,env,folder/"build",1200,folder,check=False)
            err=streams(folder,"build")[1]
            assert sha(main)==report["source"][name]["source"] and sha(cli)==report["cli_sha256"]
            status,detail=build_status(p,err)
            row.update(build=status,build_diag=detail)
            if status!="built":
                print(err.decode(errors="replace")[:2500],flush=True)
                raise AssertionError((name,mode,detail))
            if mode=="jit":
                layout=built_product(err,build,"entry","jit")
                exe=layout.entry
                assert sha(layout.data/"RyuPy.Runtime.dll")==report["runtime_sha256"]
                row["runtime"]=report["runtime_sha256"]
                row["managed"]=sha(layout.data/"entry.dll")
            else:
                row["ilc"]=ilc_witness(build,err.decode(),main,folder,sha(main))
                exe=verified_native(build,SimpleNamespace(name="entry"),err,mode="onefile")
                assert list(exe.parent.iterdir())==[exe]
                dist=build/"entry.dist"
                assert dist.is_dir() and not any(p.suffix.lower() in (".py",".pyc") or "python" in p.name.lower() for p in dist.rglob("*"))
            assert exe.name=="entry" and not exe.is_symlink()
            row["image"]=sha(exe)
            shutil.move(exe.parent,dest)
        assert not w.exists() and not main.exists() and not build.exists()
        for file in dest.rglob("*"):
            assert not file.is_symlink() and file.suffix.lower() not in (".py",".pyc") and "python" not in file.name.lower(),file
        target=dest/"entry"
        assert target.read_bytes()[:4]==b"\x7fELF" and sha(target)==row["image"]
        if mode=="jit":
            assert sha(dest/"internal/RyuPy.Runtime.dll")==row["runtime"]
            assert sha(dest/"internal/entry.dll")==row["managed"]
        row["relocated"]=True
        childrun(name,mode,folder,empty,target,row)
    save()

def run():
    global env
    assert not OUT.is_relative_to(ROOT) and FLAG not in os.environ and WATCH not in os.environ
    assert "RYUPY_RUNTIME_DIR" not in os.environ and "RYUPY_TEST_UUID_VALUES" not in os.environ
    assert git("rev-parse","HEAD")==REV and not git("status","--porcelain")
    report.update(tree=git("rev-parse","HEAD^{tree}"),gate=sha(__file__),carrier=os.environ["GITHUB_SHA"])
    for name in ("cargo","rustc","dotnet","uv"):
        tool=Path(shutil.which(name)).resolve(strict=True)
        report["tools"][name]=dict(sha256=sha(tool),version=subprocess.check_output([name,"--version"],text=True).strip())
    assert report["tools"]["dotnet"]["version"]=="10.0.403"
    assert report["tools"]["rustc"]["version"].startswith("rustc 1.99.1 ")
    assert report["tools"]["uv"]["version"].startswith("uv 0.13.4")
    check_source(BEFORE)
    report["base_blobs"]={p:git("rev-parse","HEAD:"+p) for p in BEFORE}
    report["stage"]="dual-cpython"
    save()
    oracle()
    report["stage"]="scratch overlay"
    save()
    apply()
    check_source(AFTER)
    report["overlay_sha256"]=AFTER
    (OUT/"overlay.diff").write_bytes(subprocess.check_output(["git","diff","--no-ext-diff"]))
    (OUT/"PyItemGetter.cs").write_text(LAYOUT)
    report["stage"]="cargo+embedded"
    bundle()
    env={k:os.environ[k] for k in ("HOME","PATH","TMPDIR","DOTNET_ROOT","MSBUILDDISABLENODEREUSE","DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER","UseSharedCompilation") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    failed=[]
    for name in SOURCE:
        report["stage"]="jit-"+name
        save()
        try: measure(name,"jit")
        except Exception:
            traceback.print_exc()
            report["runs"].setdefault(name+"-jit",{})["status"]="unverified"
            failed.append(name)
            save()
    assert not failed,("AOT skipped",failed)
    report["stage"]="onefile"
    save()
    for name in SOURCE: measure(name,"onefile")
    check_source(AFTER)
    report.update(stage="done",status="bounded-user-entry-only")

if __name__=="__main__":
    assert __debug__ and sys.version_info[:3]==(3,12,13)
    ROOT=Path.cwd()
    OUT=Path(sys.argv[1]).resolve()
    OUT.mkdir()
    sys.path.insert(0,str(ROOT/"tests"))
    sys.path.insert(0,str(ROOT/"tests/cpython"))
    from run_projects_onefile import build_status,run_process,streams,verified_native,host_rid
    from support import built_product
    assert host_rid()=="linux-x64"
    report=dict(base=REV,status="pending",stage="initial",tools={},source={},runs={},full_operator=False,networkx=False)
    try:
        run()
    except Exception:
        report.update(status="failed",error=traceback.format_exc()[-1800:])
        raise
    finally:
        save()
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as md:
            print("### Native operator.itemgetter:",report["stage"],report["status"],file=md)
            print("Base:",REV,"; trial overlay only. No provider, full operator, pickle or project result.",file=md)
            for k,v in report["runs"].items(): print("*",k,v.get("status"),file=md)
