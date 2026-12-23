"""A/B: default JIT and native Linux x64, existing explicit mode, no case-specific compiler logic."""
from pathlib import Path
import os,sys,tempfile,importlib.util,hashlib,subprocess,runpy,json,traceback
BASE,NEW,CP39,CP312,NEWRT,OUT=(Path(s).resolve(strict=True) for s in sys.argv[1:])
spec=importlib.util.spec_from_file_location("gate",BASE/"tests/validation/native/frozen_disjoint/aot.py")
gate=importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate);gate.STEM="entry"
rejection=b"do-not-use-as-a-native-success"
def obs(cmd,cwd,sink,env=None):
    p=subprocess.run(cmd,cwd=cwd,env=env,timeout=1800,capture_output=True)
    for suffix,data in [("out",p.stdout),("err",p.stderr),("exit",str(p.returncode).encode())]:
        (sink.parent/(sink.name+"."+suffix)).write_bytes(data)
    return (p.returncode,p.stdout,p.stderr)
def make(files,d):
    d.mkdir()
    for name,code in files.items():(d/(name+".py")).write_text(code)
"""同一模块的失败/重试：模块、函数、被捕获字典的身份与值分别观察。"""
def graph(mode):
    assert mode in ("legacy","demand")
    state="old_fn=None\nold_mod=None\nold_env=None\nepoch=0\n"
    origin=("import state\nimport origin as current\nlabel='old' if state.epoch==0 else 'new'\n"
            +"def fn(): return label\n"
            +("def environment(): return globals()\ncurrent_env=globals()\n" if mode=="demand" else "")
            +"if state.epoch==0:\n    state.old_fn=fn\n    state.old_mod=current\n"
            +("    state.old_env=current_env\n" if mode=="demand" else "")
            +"    state.epoch=1\n    raise ValueError('first')\n")
    entry="""import state
try:
    import origin
except ValueError:
    print('first failed')
import origin
fresh=origin.fn
print('module identity',state.old_mod is not origin)
print('function identity',state.old_fn is not fresh)
try:
    print('module labels',state.old_mod.label,origin.label)
except Exception as e:
    print('module error',type(e).__name__)
try:
    print('function labels',state.old_fn(),fresh())
except Exception as e:
    print('function error',type(e).__name__)
origin.fn=state.old_fn
try:
    print('reinstalled',origin.fn is state.old_fn,origin.fn(),fresh())
except Exception as e:
    print('reinstalled error',type(e).__name__)
"""
    if mode=="demand":
        entry+="""try:
    new_env=origin.environment()
    print('mapping identity',state.old_env is not new_env,origin.current_env is new_env)
    print('mapping labels',state.old_env['label'],new_env['label'])
except Exception as e:
    print('mapping error',type(e).__name__)
"""
    return {"entry":entry,"origin":origin,"state":state}
def expected(mode):
    common=b"first failed\nmodule identity True\nfunction identity True\nmodule labels old new\nfunction labels old new\nreinstalled True old new\n"
    return common+(b"mapping identity True True\nmapping labels old new\n" if mode=="demand" else b"")

manifest_check=gate.verify_manifest
def native(mode,files,cp,proof):
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            work=Path(tmp)/"source"; make(files,work); out=work/"out"
            b=obs([NEW,"--native","build",work/"entry.py","--onefile","-o",out],work,proof/"build")
            if b[0]!=0:
                assert not list(out.rglob("entry.onefile/entry")) and b[2],(mode,b)
                print("OBSERVED_BUILD_REFUSAL",mode,b[0],b[2][-400:],flush=True)
                return {"built":False,"exit":b[0]}
            layout=gate.application_layout(out/"entry.dist")
            import manifest_verify as mv
            doc=json.loads(layout.manifest.read_text(),object_pairs_hook=mv.no_duplicate_keys)
            (proof/"original-manifest.json").write_bytes(layout.manifest.read_bytes())
            assert doc["compiler"]["options"]["instance_modules"]==[]
            rows={}
            for m in doc["modules"]:
                mod=m["name"]; assert mod not in rows
                if m["getter"] is None:
                    assert m["setter"] is None and m["exports"]==[] and m["environment_reason"]=="ordinary-direct-globals",m
                    rows[mod]="InstanceGlobals"
                else:
                    mv.method(m["getter"]);mv.method(m["setter"])
                    assert m["environment_reason"] not in ("ordinary-direct-globals","explicit-instance"),m
                    rows[mod]="LegacySingleton"
                mv.method(m["init"])
            assert set(rows)==set(files)-{"entry"}|{"__main__"},rows
            print("ACTUAL_MANIFEST",mode,doc["schema_version"],rows,flush=True)
            # 旧 schema1/2 聚合验收仅支持显式实例。这里直接查真实清单的三源码成员、工具链和物理发布；
            # 之后再单独核三个模块的真实业务 PE 注册调用、ILC 实际托管输入和清空路径后的可执行文件。
            def actual_manifest(publish,app,rid,sdk,expected_instance_modules):
                assert expected_instance_modules==() and rid=="linux-x64" and sdk=="10.0.404"
                if all(v=="LegacySingleton" for v in rows.values()):
                    return manifest_check(publish,app,rid,sdk,expected_instance_modules=())
                assert mode=="demand" and rows=={"origin":"InstanceGlobals","state":"LegacySingleton","__main__":"LegacySingleton"}
                assert doc["kind"]=="ryupy-native-aot-artifact" and doc["target"]=={"rid":rid,"native_format":"ELF","architecture":"x64"}
                assert doc["toolchain"]["sdk_version"]==sdk and doc["toolchain"]["target_framework_major"]==10
                assert {i["module_name"] for i in doc["sources"]}==set(rows) and len(doc["sources"])==3
                assert app.samefile(publish/"entry");mv.image_header(app,rid)
                layout.check_artifact_paths(doc["artifacts"])
                actual=mv.check_artifacts(publish,doc["artifacts"],layout.relative_manifest,windows=False,
                    allow_omitted=doc["schema_version"]==1 or layout.canonical)
                [entry]=[i for i in doc["artifacts"] if i["role"]=="native_executable"]
                assert actual[entry["relative_path"]].samefile(app)
                if layout.canonical:layout.check_public_root(app)
                return doc
            gate.verify_manifest=actual_manifest
            pe,=(out/"entry.build").glob("attempt-*/entry.dll")
            decoder=BASE/"tests/validation/source_provenance/ci/read_pe_decoder.py"
            proc=subprocess.run([CP312,"-B",decoder,pe,"old","actual-module-ledger"],capture_output=True,timeout=180)
            assert proc.returncode==0,proc.stderr[-500:]
            decoded=json.loads(proc.stdout)
            assert decoded["sha256"]==hashlib.sha256(pe.read_bytes()).hexdigest()
            methods={m["token"]:m for m in decoded["methods"]}
            cold,=[m for m in methods.values() if m["method"]["name"]=="__init_functions"]
            ixs=cold["body"]["instructions"]; regs={}; inits=set()
            for i,ins in enumerate(ixs):
                ref=ins.get("target",{})
                if ins["opcode"]!="0x28" or ref.get("owner")!="RyuPy.Runtime.PyModules" or not ref.get("name","").startswith("Register"): continue
                name=ref["name"]; assert name in ("RegisterSourceLocated","RegisterInstanceSourceLocated"),name
                legacy=name=="RegisterSourceLocated";start=i-(16 if legacy else 9);assert start>=0
                assert ixs[start]["opcode"]=="0x72"
                mod=ixs[start]["string"];assert mod not in regs and mod in rows
                vals=(7 if legacy else 6); targets=[]
                for k,delegate in enumerate(("PyModuleInit","PyModuleGet","PyModuleSet") if legacy else ("PyModuleExecute",)):
                    nil,fp,ctor=ixs[start+vals+3*k:start+vals+3*k+3]
                    assert nil["opcode"]=="0x14" and fp["opcode"]=="0xfe06" and fp["token"] in methods
                    assert ctor["opcode"]=="0x73" and ctor["target"]["owner"]=="RyuPy.Runtime."+delegate and ctor["target"]["name"]==".ctor"
                    target=methods[fp["token"]];assert target["flags"]&0x10 and target["body"] is not None
                    targets.append((fp["token"],target["method"]["name"],target["method"]["signature_hex"]))
                if legacy:
                    assert targets[0][2]=="000001",targets
                else:
                    # RyuPy emits CLASS + TypeRef System.Object (not the shorter ELEMENT_TYPE_OBJECT).
                    bs=bytes.fromhex(targets[0][2]); assert bs[:4]==bytes.fromhex("00010112")
                    data=bs[4:]; assert len(data)==1 and data[0]<128 and data[0]&3==1
                    original=sys.argv; sys.argv=[str(decoder.with_name("pe_metadata.py")),str(pe)]
                    try: md=runpy.run_path(sys.argv[0])
                    finally: sys.argv=original
                    tables,string=md["tables"],md["string"];rid=data[0]>>2
                    assert 1<=rid<=len(tables[1]);resolution,nt,ns=tables[1][rid-1]
                    assert (string(ns),string(nt))==("System","Object") and resolution&3==2
                    ar=resolution>>2;assert 1<=ar<=len(tables[35])
                    assert string(tables[35][ar-1][6])=="System.Runtime"
                assert targets[0][0] not in inits;inits.add(targets[0][0])
                assert rows[mod]==("LegacySingleton" if legacy else "InstanceGlobals"),(mod,name,rows,targets)
                regs[mod]={"register":name,"target":targets[0],"all_delegates":targets}
            assert set(regs)==set(rows),regs
            (proof/"actual-registration.json").write_text(json.dumps(regs,ensure_ascii=False,indent=2))
            exe=gate.inspect(out,"onefile",b[2],NEWRT,set(rows),proof)
            exedir=root/"只有产物";exe.parent.rename(exedir)
        assert not work.exists() and list(exedir.iterdir())==[exedir/"entry"]
        empty=root/"empty";empty.mkdir()
        env=dict(PATH="",LD_LIBRARY_PATH="",HOME=str(empty),TMPDIR=str(empty),PYTHONPATH="/absent",PYTHONHOME="/absent",DOTNET_ROOT="/absent",LC_ALL="C.UTF-8")
        native_result=obs([exedir/"entry"],empty,proof/"onefile",env)
        traces=root/"trace";traces.mkdir()
        again=obs([exedir/"entry"],empty,proof/"loader-run",dict(env,LD_DEBUG="libs,files",LD_DEBUG_OUTPUT=str(traces/"loader")))
        raw=b"".join(q.read_bytes() for q in traces.glob("loader.*"))
        assert again==native_result and raw.count(b"transferring control: ")==2 and not any(k in raw.lower() for k in gate.DENY)
        (proof/"loader.log").write_bytes(raw)
        print("PROBE_NATIVE",mode,rows,"CP_MATCH",native_result==cp,native_result[0],native_result[1],native_result[2][-300:],flush=True)
        return {"built":True,"routes":rows,"cp_match":native_result==cp,"exit":native_result[0],
                "intended_origin_route":rows["origin"]==("InstanceGlobals" if mode=="demand" else "LegacySingleton")}
for mode in ("legacy","demand"):
    files=graph(mode); proof=OUT/mode;proof.mkdir()
    assert ('globals()' in files["origin"])==(mode=="demand") and all('globals()' not in v for k,v in files.items() if k!="origin")
    with tempfile.TemporaryDirectory() as td:
        wd=Path(td)/"source";make(files,wd)
        controls=[obs([py,"-IBS","-c","import sys;sys.path.insert(0,'.');exec(compile(open('entry.py','rb').read(),'entry.py','exec'))"],wd,proof/n) for py,n in ((CP39,"cp39"),(CP312,"cp312"))]
        assert controls==[(0,expected(mode),b"")]*2,(mode,controls)
        jit=obs([NEW,"--native","run",wd/"entry.py"],wd,proof/"jit")
        print("PROBE_JIT",mode,"CP_MATCH",jit==controls[0],jit[0],jit[1],jit[2][-300:],flush=True)
    result=native(mode,files,controls[0],proof); result["jit_match"]=jit==controls[0]
    (proof/"observation.json").write_text(json.dumps(result,ensure_ascii=False))
