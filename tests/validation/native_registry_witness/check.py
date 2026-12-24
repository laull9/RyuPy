import hashlib,json,os,pathlib,subprocess,tempfile
root=pathlib.Path(os.environ["REGISTRY_WITNESS_ROOT"])
repo=pathlib.Path.cwd()
out=root/"receipts";out.mkdir(parents=True,exist_ok=True)
src=repo/"runtime/RyuPy.Runtime/PyFunctools.cs"
original=src.read_bytes()
original_text=original.decode()
def replace_once(s,needle,replacement):
    assert s.count(needle)==1,(needle,s.count(needle))
    return s.replace(needle,replacement)
def append_member(s,member):
    assert s.endswith("}\n")
    return s[:-2]+member+"\n}\n"
variants={
 "base":original_text,
 "irrelevant":append_member(original_text,"    private static int RegistryWitnessUnrelated() => 731;"),
 "extra_registrar":append_member(original_text,'    private static void RegistryWitnessExtra() => PyModules.RegisterNative("__ryupy_registry_witness_probe__", new Dictionary<string, object?>());'),
 "initializer":replace_once(original_text,'"__doc__"','"__doc_registry_witness_probe__"'),
 "delegate":append_member(replace_once(original_text,"a => PyLruCache.Decorator(a[0], a[1])","RegistryWitnessDelegate"),
     "    private static object? RegistryWitnessDelegate(object?[] a) => PyLruCache.Decorator(a[0], a[1]);")
}
features=["NativeModuleSubclass","NativeFrozenForward","RecordsGuardDiagnostics","NativeTypeFactory","NativeIntSubclass","RyuPyLocalReductionProbe","NativeUuidValues","RyuPyNativeAsyncGenerators","RyuPyNativeTextAbi"]
def run(args,log,cwd=None):
    p=subprocess.run(args,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    log.write_bytes(p.stdout)
    if p.returncode: print(p.stdout.decode(errors="replace"),flush=True);raise RuntimeError((args,p.returncode))
all_results={}
try:
    for label,body in variants.items():
        src.write_bytes(body.encode())
        path=root/label;path.mkdir()
        # Exactly the default build flags from runtime_bundle_build.rs.
        run(["dotnet","build",str(repo/"runtime/RyuPy.CPython/RyuPy.CPython.csproj"),"-c","Release","-p:Platform=AnyCPU","-p:UseSharedCompilation=false","-nologo","-v","q","--artifacts-path",str(path/"runtime"),*["-p:"+x+"=false" for x in features]],out/(label+"-build.txt"))
        runtime=path/"runtime/bin/RyuPy.CPython/release"
        dll=runtime/"RyuPy.Runtime.dll"
        run(["dotnet","build",str(repo/"tests/validation/native_registry_witness/Witness.csproj"),"-c","Release","-nologo","-v","q","--artifacts-path",str(path/"host"),"-p:RuntimeDir="+str(runtime)],out/(label+"-host.txt"))
        host=path/"host/bin/Witness/release/Witness.dll"
        report=out/(label+".json")
        cwd=path/"empty";cwd.mkdir()
        run(["dotnet",str(host),str(dll),str(report)],out/(label+"-observe.txt"),cwd)
        result=json.loads(report.read_text())
        assert result["diagnostic_only"] and not result["closure_complete"]
        assert result["sha"]==hashlib.sha256(dll.read_bytes()).hexdigest()
        assert len(result["registryWitness"]["keys"])==68
        assert len(result["registryWitness"]["builtins"])==120
        all_results[label]=result
        print("ACTUAL_DIAGNOSTIC",label,{k:result[k] for k in ["sha","methods","sites","caller_count","lru_token","warn_token","registry_sha","selected_effect_roots_sha"]},flush=True)
        src.write_bytes(original)
finally:
    src.write_bytes(original)
    subprocess.run(["git","diff","--exit-code","--","runtime"],check=True)
b=all_results["base"]
assert (b["methods"],b["sites"],b["caller_count"])==(8980,71,22)
for k,v in all_results.items():
    if k!="base":assert v["sha"]!=b["sha"]
u=all_results["irrelevant"];assert u["methods"]==b["methods"]+1
assert u["registry_sha"]==b["registry_sha"] and u["selected_effect_roots_sha"]==b["selected_effect_roots_sha"]
r=all_results["extra_registrar"];assert r["sites"]==b["sites"]+1 and r["caller_count"]==b["caller_count"]+1
assert len([x for x in r["registryWitness"]["symbols"] if x["Literal"]=="__ryupy_registry_witness_probe__"])==1
assert r["registry_sha"]!=b["registry_sha"]
i=all_results["initializer"];assert i["registry_sha"]==b["registry_sha"] and i["selected_effect_roots_sha"]!=b["selected_effect_roots_sha"]
d=all_results["delegate"];assert d["registry_sha"]==b["registry_sha"] and d["selected_effect_roots_sha"]!=b["selected_effect_roots_sha"]
assert b["effects"]["lru"]!=d["effects"]["lru"] and "RegistryWitnessDelegate" in d["effects"]["lru"]
print("CANONICAL_ACTUAL_NATIVE_WITNESS_DIAGNOSTIC_ONLY_OK", "explicitly not whole effect closure or new product permission")
