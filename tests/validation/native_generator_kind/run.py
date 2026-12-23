"""隔离的 inspect 生成器实验。只消费实际 Python 输入和内嵌 Runtime，不参与产品发布。"""
import ast, hashlib, json, os, re, shutil, subprocess, sys, tempfile, traceback
from pathlib import Path
from types import SimpleNamespace

REV="0d4f1318def0d1957ccb9b645fe4b13328dd5eef"
FEATURE="native-generator-kind"
FLAG="RYUPY_TEST_GENERATOR_KIND"
WATCH="RYUPY_TEST_CIL_ENTRIES"
BEFORE,AFTER=[{"crates/ryupy-cli/Cargo.toml":"647fe7beeabe97f6a9389943b4ff6959b16890d75d725da116585ff4d36e105f","crates/ryupy-driver/Cargo.toml":"be78a0ed8d720d38f83c055352904447c8f24be000ea4216f945af42be5d6074","crates/ryupy-mir/Cargo.toml":"8ab81f9fd4d55e87d120c1a6d983397ffe3c57dc48788e8ad05e9069de760d49","crates/ryupy-mir/src/build.rs":"d7eb8bc81a6221baf9d816829835ceb3f3f3b184c74d673ef3266d8cecf6e006","crates/ryupy-mir/src/function_definition.rs":"f96c82e8d92294352701d712365a55e7fb43fde2e0a3116b8db1a56f00a64439","crates/ryupy-driver/runtime_bundle_build.rs":"c40cb749f3dbb9af95be17bd66e65acdfb7a3e929f8cb10e5c78202334ddf126","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"886c5afb7490c9d422a105c13165747f01a9253260064d7b9b490bd379430b18","runtime/RyuPy.Runtime/PyInspectModule.cs":"d467bfcca6c0f0050ef39a3b74e31351ffb5b75b30f4cf4dfb4a7f0ded06b930","runtime/RyuPy.Runtime/PyInspectFunctionKind.cs":"4703e4419d8c64aab42537190a5430cf88baaa79d8dec4dc2cbcf91b6729c031"},{"crates/ryupy-cli/Cargo.toml":"d9f04c6cc470ad46a9e211d9faf515d7a62df753df782e65950b0e5f157ddd7d","crates/ryupy-driver/Cargo.toml":"de3162f8013535e7ea5c05d184886c205fb39f5e9ad5113528ced8ace5cb31ad","crates/ryupy-mir/Cargo.toml":"fd25496e1d8c914238c5dd4d19fa76b37fd15b3d5bb0d5947e70886bcd2cf683","crates/ryupy-mir/src/build.rs":"bd942d230bbeb9615a0bfca7ab29040d5d8c755bf6ed341051b2c20db0f96a18","crates/ryupy-mir/src/function_definition.rs":"ff6ebbac1c4052494b03c5042fcef16915eb66f3274a68afc136d82b8a289218","crates/ryupy-driver/runtime_bundle_build.rs":"6e2aa41e0b9dc6308582c0e71f5dc59c97f5240b57f17bc70a791f3882a333f9","runtime/RyuPy.Runtime/RyuPy.Runtime.csproj":"c497e226fd9dec55b624852277a2f4d7ad1516680dd64c8e46e49374cd091bf3","runtime/RyuPy.Runtime/PyInspectModule.cs":"4ae9fe79688a1bed94d51698dfb36327589169c17cff709b0f2fa88f74aaad8c","runtime/RyuPy.Runtime/PyInspectFunctionKind.cs":"fb86121fa37def6c9f6c776f7caf7fe5edaf5036e4366138c08ce24e67479767","runtime/RyuPy.Runtime/PyNativeGeneratorKind.cs":"6209ff0f15de38ca254bb88ea92a98593ac74ac8bae3eccba54a8f3f72e1e744"}]
SOURCE={"entry":"import inspect\nfrom functools import partial\nq = inspect.isgeneratorfunction\nevents = []\n\ndef source(n):\n    events.append(n)\n    yield n\n\ndef factory():\n    return source(99)\n\ndef unreachable():\n    if False:\n        yield 5\n\ndef decorator():\n    def inner():\n        yield 7\n    return inner\n\nasync def coro():\n    return 1\n\nasync def agen():\n    yield 3\n\nclass Sample:\n    def ordinary(self):\n        return source(4)\n\n    def produce(self, label):\n        yield label\n\n    @classmethod\n    def cm(cls):\n        yield 1\n\n    @staticmethod\n    def sm():\n        yield 2\n\nclass Dispatch:\n    def __init__(self, fn):\n        self.__wrapped__ = fn\n        self.__name__ = \"source\"\n        self.__defaults__ = None\n        self.__kwdefaults__ = None\n\n    def __call__(self, n):\n        return self.__wrapped__(n)\n\nclass ReadProbe:\n    def __call__(self):\n        return 7\n\n    @property\n    def __code__(self):\n        events.append(\"code\")\n        return None\n\n    @property\n    def __defaults__(self):\n        events.append(\"defaults\")\n        return None\n\nclass Raises:\n    def __call__(self):\n        return 5\n\n    @property\n    def __code__(self):\n        raise ValueError(\"visible\")\n\nobj = Sample()\nproxy = Dispatch(source)\nfactory.__wrapped__ = source\nprint(q(source), q(factory), q(unreachable), q(decorator()), q(coro), q(agen))\nprint(q(Sample.produce), q(obj.produce), q(obj.ordinary), q(obj.cm), q(Sample.sm))\nprint(q(partial(source, 8)), q(partial(obj.produce, 9)), q(partial(factory)))\nprint(q(proxy), q(Dispatch), q(None), q(123), q(obj))\nprint(q(obj=source), q(source(1)), q(ReadProbe()), events)\ntry:\n    q(Raises())\nexcept ValueError:\n    print(\"visible\")\ntry:\n    q()\nexcept TypeError:\n    print(\"arity\")\nprint(next(source(42)), next(proxy(17)), next(partial(obj.produce, 8)()), events)\n","legacy":"import inspect\nimport random\nprint(inspect.isgeneratorfunction(random.random))\n","hook":"import inspect\nclass Dynamic:\n    def __call__(self):\n        return 0\n    def __getattr__(self, name):\n        raise AttributeError(name)\nprint(inspect.isgeneratorfunction(Dynamic()))\n","code":"import inspect\nclass Carrier:\n    def __call__(self):\n        return 0\n    def __init__(self):\n        self.__code__ = 4\nprint(inspect.isgeneratorfunction(Carrier()))\n"}
EXPECTED={"entry":"True False True True False False\nTrue True False True True\nTrue True False\nFalse False False False False\nTrue False False ['code', 'defaults']\nvisible\narity\n42 17 8 ['code', 'defaults', 42, 17]\n","legacy":"False\n","hook":"False\n","code":"False\n"}
GUARD="AttributeError: module 'inspect' has no attribute 'isgeneratorfunction'"
REFUSE={"legacy":"missing or replaced native function kind","hook":"dynamic callable inspection hooks","code":"unverified callable code metadata"}
LAYOUT=r'''// 只读 --native 下编译器确证的函数种类。不为桥接提供身份，不读取可修改的函数名。
#if NATIVE_GENERATOR_KIND
using System;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;

internal static class PyNativeGeneratorKind
{
    private sealed record Entry(PySignature Signature, long Kind);
    private static readonly ConditionalWeakTable<PyFunction,Entry> Kinds = new();

    internal static void Register(object function, long kind)
    {
        if (function is not PyFunction fn || PyProvider.Current is not null || kind is <8 or >12)
            throw new PyNotImplementedError("native generator kind registration requires an actual native function");
        if (!Kinds.TryAdd(fn,new Entry(fn.Signature,kind)))
            throw new PyRuntimeError("duplicate native generator kind");
    }

    internal static object Invoke(object?[] args, string[] names, object?[] values)
    {
        if (PyProvider.Current is not null) throw new PyNotImplementedError("foreign inspect domain");
        object? value=PyInspectModule.Arguments("isgeneratorfunction",["obj"],["pos"],[null],1,args,names,values)[0];
        while (true)
        {
            if (value is PyBoundMethod method)
            {
                value=method.Target is PyClassMethod boundClass ? boundClass.Value : method.Target;
                continue;
            }
            if (value is PyPartial partial)
            {
                value=partial.GetAttr("func");
                continue;
            }
            break;
        }
        if (value is PyFunction fn)
        {
            if (!Kinds.TryGetValue(fn,out var info) || !ReferenceEquals(info.Signature,fn.Signature))
                throw new PyNotImplementedError("missing or replaced native function kind");
            return info.Kind == 9;
        }
        if (value is IPyForeignObject)
            throw new PyNotImplementedError("foreign callable kind");
        if (value is PyInstance instance)
        {
            var cls=instance.Class;
            if (cls.HasForeignHierarchy || cls.TryLookup("__class__",out _,out _)
                || cls.TryLookup("__getattribute__",out _,out _) || cls.TryLookup("__getattr__",out _,out _)
                || cls.TryLookup("__partialmethod__",out _,out _))
                throw new PyNotImplementedError("dynamic callable inspection hooks");
            if (!cls.TryLookup("__call__",out _,out _)) return false;
            // _signature_is_functionlike：这五个读取各有可见副作用；不调用对象、不沿 __wrapped__ 追溯。
            PyInspectModule.OptionalAttr(instance,"__name__",out _);
            PyInspectModule.OptionalAttr(instance,"__code__",out var code);
            PyInspectModule.OptionalAttr(instance,"__defaults__",out _);
            PyInspectModule.OptionalAttr(instance,"__kwdefaults__",out _);
            PyInspectModule.OptionalAttr(instance,"__annotations__",out _);
            if (code is not null and not PyNone)
                throw new PyNotImplementedError("unverified callable code metadata");
            return false;
        }
        if (value is PyClass { HasForeignHierarchy: true })
            throw new PyNotImplementedError("foreign type inspection");
        if (value is PyClass or PyNativeType or PyType or PyBuiltinFunction or PyGenerator
            or null or PyNone or string or double or bool || PyInt.IsInt(value)) return false;
        throw new PyNotImplementedError("unverified generator-function subject");
    }
}
#endif
'''
def apply():
    # 仅在隔离的诊断工作树运行，默认编译不发布原生函数种类。
    from pathlib import Path
    root=Path.cwd()/'runtime/RyuPy.Runtime'
    def replace(name,before,after,n=1):
        path=root/(name+'.cs')
        s=path.read_text()
        if s.count(before)!=n: raise ValueError((name,before,s.count(before)))
        path.write_text(s.replace(before,after))
    def add(name,before,body,n=1):
        replace(name,before,'#if NATIVE_GENERATOR_KIND\n'+body+'\n#endif\n'+before,n)
    add('PyInspectModule','        RegisterIdentity(result["signature"]!, 15);',
        '        if (PyProvider.Current is null && Environment.GetEnvironmentVariable("RYUPY_TEST_GENERATOR_KIND") == "1")\n            result["isgeneratorfunction"] = Method("isgeneratorfunction", PyNativeGeneratorKind.Invoke);')
    add('PyInspectFunctionKind','        if (kind < 0 || kind > 4)',
        '        if (kind is >= 8 and <= 12) { PyNativeGeneratorKind.Register(actual, kind); return; }')
    def edit(file,anchor,extra):
        p=Path(file)
        data=p.read_text()
        assert data.count(anchor)==1
        p.write_text(data.replace(anchor,anchor+extra))
    edit("crates/ryupy-cli/Cargo.toml","[features]\n",'native-generator-kind = ["ryupy-driver/native-generator-kind"]\n')
    edit("crates/ryupy-driver/Cargo.toml","[features]\n",'native-generator-kind = ["ryupy-mir/native-generator-kind"]\n')
    edit("crates/ryupy-mir/Cargo.toml","[features]\n",'native-generator-kind = []\n')
    edit("crates/ryupy-mir/src/function_definition.rs","    OrdinaryNonModule = 4,\n",
        ''.join(f'    #[cfg(feature = "native-generator-kind")]\n    Native{name} = {tag},\n'
                for tag,name in enumerate(("OrdinaryModule","Generator","Coroutine","AsyncGenerator","OrdinaryNonModule"),8)))
    mir=Path("crates/ryupy-mir/src/build.rs")
    text=mir.read_text()
    anchor='introspection_kind: hir.info.introspection_profile.then_some('
    assert text.count(anchor)==1
    native="""introspection_kind: {
                        #[cfg(feature = "native-generator-kind")]
                        { if !hir.info.introspection_profile && !hir.info.foreign_class_construction {
                            Some(if hir_fn.is_async_generator {
                                crate::PythonFunctionKind::NativeAsyncGenerator
                            } else if hir_fn.is_coroutine {
                                crate::PythonFunctionKind::NativeCoroutine
                            } else if hir_fn.is_generator {
                                crate::PythonFunctionKind::NativeGenerator
                            } else if hir.top_functions.contains(&hir_fn_id) {
                                crate::PythonFunctionKind::NativeOrdinaryModule
                            } else {
                                crate::PythonFunctionKind::NativeOrdinaryNonModule
                            })
                        } else { None } }
                        #[cfg(not(feature = "native-generator-kind"))]
                        { None }
                    }.or_else(|| hir.info.introspection_profile.then_some("""
    tail='                    ),\n                }),\n            params: Vec::new(),'
    assert text.count(tail)==1
    mir.write_text(text.replace(anchor,native).replace(tail,tail.replace('),',')),',1)))
    edit("crates/ryupy-driver/runtime_bundle_build.rs",'        .arg("build")\n',
    "        .arg(if cfg!(feature = \"native-generator-kind\") {\n            \"-p:NativeGeneratorKind=true\"\n        } else {\n            \"-p:NativeGeneratorKind=false\"\n        })\n")
    edit(root/"RyuPy.Runtime.csproj",'<TargetFramework>net10.0</TargetFramework>\n',
    "    <DefineConstants Condition=\"'$(NativeGeneratorKind)' == 'true'\">$(DefineConstants);NATIVE_GENERATOR_KIND;CIL_ENTRY_PROBE</DefineConstants>\n")
    (root/"PyNativeGeneratorKind.cs").write_text(LAYOUT)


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
                assert p.returncode==0 and not p.stderr and p.stdout==EXPECTED[name].encode()

def bundle():
    global cli
    target=Path(os.environ["CARGO_TARGET_DIR"]).resolve()
    assert not target.exists()
    cargo=["cargo","build","--locked","-p","ryupy-cli","--features",FEATURE+",native-async-generators","--message-format=json-render-diagnostics"]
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
        assert set(row["features"])=={FEATURE,"native-coroutines","native-async-generators"},row["features"]
    for key in ("ryupy_hir","ryupy_mir"):
        [flags]=[r["features"] for r in rows if r.get("reason")=="compiler-artifact" and r["target"]["name"]==key]
        report[key+"_features"]=flags
        assert set(flags)=={"native-coroutines","native-async-generators"}|({FEATURE} if key=="ryupy_mir" else set()),flags
    [build]=[r for r in rows if r.get("reason")=="build-script-executed" and r["package_id"]==driver["package_id"]]
    out=Path(build["out_dir"]).resolve(strict=True)
    assert out.is_relative_to(target)
    payload=out/"runtime_payload.rs"
    shutil.copyfile(payload,OUT/payload.name)
    [runtime]=re.findall(r'\("RyuPy\.Runtime\.dll", include_bytes!\("([^"]+)"\)\),',payload.read_text())
    dll=Path(runtime)
    assert not dll.is_symlink() and dll.resolve(strict=True)==out/"dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll"
    blob=dll.read_bytes()
    assert b"PyNativeGeneratorKind\x00" in blob and b"CilEntryProbe\x00" in blob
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
    assert count["decorator"]==1 and count["Dispatch.__call__"]==1 and count["Dispatch.__init__"]==1,count
    assert not count["factory"] and not count["ReadProbe.__call__"] and not count["Raises.__call__"],count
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
        row["same_image_off"]="inspect attribute absent"
    active={**clean,FLAG:"1"}
    proc=run_process([exe],work,{**active,WATCH:str(watch)},folder/"on",90,folder,check=False)
    out,err=streams(folder,"on")
    row.update(exit=proc["exit"],stdout=digest(out),stderr=digest(err),diagnostic=err.decode(errors="replace")[:1600])
    save()
    assert not proc["failure"] and sha(exe)==row["image"]
    rows=entries(watch)
    if name!="entry":
        assert proc["exit"]==1 and not out and ("NotImplementedError: "+REFUSE[name]).encode() in err,err
        row["status"]="explicit runtime rejection"
        return
    assert proc["exit"]==0 and not err and out==EXPECTED[name].encode(),(out,err)
    row["function_entries"]=verify_calls(rows)
    row["unknown_entries"]=sum(r["kind"]=="unknown" for r in rows)
    loaded=run_process([exe],work,{**active,"LD_DEBUG":"libs,files","LD_DEBUG_OUTPUT":str(work/"loader")},folder/"loaded",90,folder,check=False)
    raw=b"".join(p.read_bytes() for p in work.glob("loader.*"))
    (folder/"loader.log").write_bytes(raw)
    assert not loaded["failure"] and loaded["exit"]==0 and streams(folder,"loaded")== (out,err)
    assert b"transferring control:" in raw and b"libc.so" in raw
    assert all(x not in raw.lower() for x in (b"libpython",b"ryupy.cpython",b"cpython-provider"))
    assert sha(exe)==row["image"]
    row["status"]="matched"

def measure(name,mode):
    folder=OUT/name/mode
    folder.mkdir()
    row=report["runs"][name+"-"+mode]={"status":"preparing"}
    with tempfile.TemporaryDirectory(prefix="移动 Inspect ") as moved:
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
    (OUT/"PyNativeGeneratorKind.cs").write_text(LAYOUT)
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
    measure("entry","onefile")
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
    report=dict(base=REV,status="pending",stage="initial",tools={},source={},runs={},full_inspect=False,networkx=False)
    try:
        run()
    except Exception:
        report.update(status="failed",error=traceback.format_exc()[-1800:])
        raise
    finally:
        save()
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as md:
            print("### Native inspect generator kind:",report["stage"],report["status"],file=md)
            print("Base:",REV,"; trial overlay only. No provider, full inspect, partialmethod or project result.",file=md)
            for k,v in report["runs"].items(): print("*",k,v.get("status"),file=md)
