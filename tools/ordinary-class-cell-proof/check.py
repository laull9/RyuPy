"""真实普通类定义cell、同名遮蔽及fresh lexical class物理诊断。"""
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


def audit(binary, root, cwd, clean, expected, label):
    trace = root / "ld"
    trace.mkdir()
    logging = dict(clean, LD_DEBUG="files", LD_DEBUG_OUTPUT=str(trace / "open"))
    output([binary], cwd, logging, expected, label + "-audit")
    logs = sorted(trace.glob("open.*"))
    data = b"".join(p.read_bytes() for p in logs)
    if data.count(b"transferring control:") != 2:
        raise AssertionError("missing host loader receipts")
    for token in (b"libpython", b"ryupy.cpython", b"libcoreclr", b"libhostfxr", b"libhostpolicy", b"libryupy_cpython"):
        if token in data.lower():
            raise AssertionError(("unexpected dynamically loaded runtime", token))
    print(label, "loader", len(logs), hashlib.sha256(data).hexdigest(), flush=True)

def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def output(cmd, work, env, expected, label):
    p = subprocess.run(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=120)
    print(label, p.returncode, p.stdout, p.stderr, flush=True)
    if callable(expected):
        if not expected(p):
            raise AssertionError(label)
        return
    if (p.returncode, p.stdout, p.stderr) != (0, expected, b""):
        raise AssertionError(label)



def provenance(dest, binary, runtime_sha, label, names):
    build = (dest / "entry.build").resolve(strict=True)
    attempt, = build.glob("attempt-*")
    attempt = attempt.resolve(strict=True)
    if attempt.parent != build:
        raise AssertionError("attempt escaped build root")
    project, = attempt.rglob("Host.csproj")
    host = project.parent
    xml = ET.parse(project)
    name = xml.findtext("./PropertyGroup/AssemblyName") or ""
    if not name.startswith("RyuPyAotHost_") or xml.findtext("./PropertyGroup/PublishAot") != "true":
        raise AssertionError("unexpected publish host")
    refs = xml.findall("./ItemGroup/Reference/HintPath")
    targets = {Path(n.text).name: Path(n.text).resolve(strict=True) for n in refs}
    if len(refs) != 2 or set(targets) != {"entry.dll", "RyuPy.Runtime.dll"}:
        raise AssertionError(("unexpected host references", targets))
    if any(not p.is_relative_to(attempt) for p in targets.values()):
        raise AssertionError("managed reference escaped build attempt")
    verify_register(targets["entry.dll"], dest / "entry.dist" / "ryupy-artifact.json", label, names)
    if digest(targets["RyuPy.Runtime.dll"]) != runtime_sha:
        raise AssertionError("staged runtime differs from the matching CLI build")
    rsp, = attempt.rglob("*.ilc.rsp")
    host_dll = name + ".dll"
    inputs = {}
    for line in rsp.read_text(encoding="utf-8-sig").splitlines():
        arg = line.strip()
        ref = arg.startswith("-r:")
        candidate = Path(arg.removeprefix("-r:").strip('"'))
        key = candidate.name
        if key.lower() == "ryupy.cpython.dll" or "libpython" in key.lower():
            raise AssertionError("unexpected CPython input to ILC")
        if key not in targets and key != host_dll:
            continue
        if key in inputs or ref != (key in targets):
            raise AssertionError(("duplicate or misclassified ILC input", key))
        path = (host / candidate).resolve(strict=True)
        if not path.is_relative_to(attempt):
            raise AssertionError(("ILC input escaped build attempt", path))
        sha = digest(path)
        if key in targets and sha != digest(targets[key]):
            raise AssertionError(("ILC reference is not the staged input", key))
        inputs[key] = {"path": str(path.relative_to(attempt)), "sha256": sha}
    if inputs.keys() != {*targets, host_dll}:
        raise AssertionError(("incomplete actual ILC inputs", inputs))
    sdk = (host / "sdk.version").read_text(encoding="utf-8-sig").strip()
    if sdk != "10.0.404":
        raise AssertionError(("publish SDK changed", sdk))
    elf_sha = digest(binary)
    if digest(host.parent / "publish" / name) != elf_sha:
        raise AssertionError("published ELF differs from distribution")
    return {
        "attempt": attempt.name, "sdk": sdk, "project_sha256": digest(project),
        "response_sha256": digest(rsp), "embedded_runtime_sha256": runtime_sha,
        "elf_sha256": elf_sha, "inputs": inputs
    }



def verify_payload(dist, outer, replay, env):
    """Recreate the Linux RYUPYOF1 archive and check its exact Brotli bytes in the launcher."""
    if dist.is_symlink() or not dist.is_dir() or outer.is_symlink() or not outer.is_file():
        raise AssertionError("not a plain publication")
    nodes = sorted(dist.rglob("*"), key=lambda p: p.relative_to(dist).as_posix().encode())
    if not 1 <= len(nodes) <= 100 or not (dist / "entry").is_file():
        raise AssertionError("unexpected inner tree")
    replay.mkdir()
    raw = replay / "payload.raw"
    with raw.open("xb") as stream:
        stream.write(b"RYUPYOF1")
        stream.write(struct.pack("<I", 5) + b"entry")
        stream.write(struct.pack("<I", len(nodes)))
        for path in nodes:
            if path.is_symlink() or not (path.is_file() or path.is_dir()):
                raise AssertionError(path)
            if path.suffix.lower() in {".py", ".pyc", ".pyo"} or "libpython" in path.name.lower():
                raise AssertionError(path)
            name = path.relative_to(dist).as_posix().encode()
            stream.write(struct.pack("<I", len(name)) + name)
            data = path.read_bytes() if path.is_file() else b""
            stream.write(struct.pack("<BIQ", int(path.is_file()), path.stat().st_mode & 0o777, len(data)))
            stream.write(data)
        stream.write(b"ENDOF001")
    pack = Path.cwd() / "runtime" / "RyuPy.OneFile"
    for name in ("Pack.cs", "Pack.csproj"):
        shutil.copyfile(pack / name, replay / name)
    subprocess.run(["dotnet", "run", "--project", "Pack.csproj", "-c", "Release",
                    "-p:BaseIntermediateOutputPath=obj-pack/", "-p:ImportDirectoryBuildProps=false",
                    "-p:ImportDirectoryBuildTargets=false"], cwd=replay, env=env, check=True, timeout=180)
    br = replay / "payload.br"
    payload = br.read_bytes()
    if not payload or outer.read_bytes().count(payload) != 1:
        raise AssertionError("the reconstructed compressed payload was not unique in the OneFile ELF")
    return {"archive_sha256": digest(raw), "brotli_sha256": digest(br),
            "launcher_sha256": digest(outer), "nodes": len(nodes)}


def run(cmd, cwd, env, timeout=150):
    return subprocess.run(cmd,cwd=cwd,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)

def verify_register(pe, manifest_file, label, names):
    manifest=json.loads(manifest_file.read_bytes())
    assert {m["name"] for m in manifest["modules"]}==names
    assert {s["module_name"] for s in manifest["sources"]}==names
    decoder=Path.cwd()/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    p=subprocess.run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],capture_output=True,timeout=180)
    assert p.returncode==0,p.stderr[-500:]
    d=json.loads(p.stdout);assert d["sha256"]==digest(pe)
    methods=[m for m in d["methods"] if m.get("body")]
    cold,=[m for m in methods if m["method"]["name"]=="__init_functions"]
    print("ACTUAL_ENTRY", label,cold["method"],flush=True)
    calls=[(m["method"]["name"],x.get("target",{})) for m in methods for x in m["body"].get("instructions",[]) if x.get("target",{}).get("owner","").startswith("RyuPy.Runtime.PyModules")]
    print("ACTUAL_MODULE_CALLS", label,calls[:40],flush=True)
    class_calls=[]
    for m in methods:
        instructions=m["body"].get("instructions",[])
        for i,x in enumerate(instructions):
            target=x.get("target",{})
            if target.get("name") in ("PrepareSiblingClass","PrepareOrdinaryMiClass","PrepareRuntimeDerivedClass","LexicalClassPrepare","MakeClass","ClassCell","CaptureLinkedNamespaceValue","FinalizeOrdinaryClass"):
                class_calls.append((m["method"]["name"],x.get("offset"),target,[q.get("string") for q in instructions[max(0,i-20):i] if isinstance(q.get("string"),str)]))
    print("ACTUAL_CLASS_CALLS",label,class_calls,flush=True)
    cell_calls=[]
    lexical_reads=[]
    for m in methods:
        ins=m["body"].get("instructions",[])
        for i,x in enumerate(ins):
            target=x.get("target",{})
            if any(key in target.get("name","") for key in ("Cell","Closure","FunctionValue","FunctionOwned","FinalizeOrdinaryClass","LexicalClass","MakeFunction")):
                cell_calls.append((m["method"]["name"],i,x.get("offset"),target))
            if x.get("string")=="__class__":
                lexical_reads.append((m["method"]["name"],i,[(q.get("offset"),q.get("string"),q.get("target")) for q in ins[max(0,i-3):i+5]]))
    print("ACTUAL_CELL_CALLS",label,cell_calls,flush=True)
    print("ACTUAL_CLASS_NAME_READS",label,lexical_reads,flush=True)
    label_name=label.split("-",1)[1]
    free=[method for method,_,near in lexical_reads if any(t and t.get("name")=="CellGetFree" for _,_,t in near)]
    loads=[method for method,_,near in lexical_reads if any(t and t.get("name")=="LoadName" for _,_,t in near)]
    if label.startswith(("old_boundary-","cross_old-")) or label_name.startswith("boundary_") or label_name=="shadow_only":
        if label_name not in {"fresh","fresh_nested"}:
            assert not free,(label,free)
            print("ACTUAL_NO_NEW_CLASS_CELL",label,flush=True)
    else:
        assert free,(label,lexical_reads)
        assert any(t.get("name")=="CellNew" for _,_,_,t in cell_calls) and any(t.get("name")=="CellSet" for _,_,_,t in cell_calls) and any(t.get("name")=="ClassCellGuard" for _,_,_,t in cell_calls),cell_calls
        assert all(not method.endswith(("_defining","_inner","_receiver")) for method in loads),(label,loads)
        if label_name=="homonym":
            assert any(m.endswith("_outside") for m in loads) and any(m.endswith("_global_read") for m in loads),loads
        print("ACTUAL_DEFINING_CELL",label,free,flush=True)
        if label_name not in {"fresh","fresh_nested"}:
            # 真生成 PE 的同一 ModuleMain 构造/CellNew/终结/guard/fill/字段写，而非MIR报告。
            main_names=(("m1___module_main","m2___module_main") if label_name=="cross_two" else ("m1___module_main",) if label.startswith("imported-") else ("m0___module_main",))
            candidates=[]
            for method in methods:
                main_name=method["method"]["name"]
                if main_name not in main_names:
                    continue
                ins=method["body"]["instructions"]
                calls=[(i,x.get("target",{}).get("name")) for i,x in enumerate(ins) if x.get("target")]
                for j,(i,op) in enumerate(calls):
                    if op!="CellNew" or j==0 or calls[j-1][1]!="MakeClass":
                        continue
                    for k in range(j+1,len(calls)-2):
                        if [n for _,n in calls[k:k+3]]!=["FinalizeOrdinaryClass","ClassCellGuard","CellSet"]:
                            continue
                        fill=calls[k+2][0]
                        next_ops=ins[fill+1:fill+5]
                        stores=[(x["offset"],x.get("field_token"),x.get("field")) for x in next_ops if x["opcode"]=="0x80"]
                        if stores:
                            candidates.append((main_name,ins[calls[j-1][0]]["offset"],ins[i]["offset"],ins[fill]["offset"],stores))
                        break
            assert len(candidates)==len(main_names) and {row[0] for row in candidates}==set(main_names),(label,main_names,candidates)
            if label_name=="cross_two":
                assert len(free)==2 and {method.split("_",1)[0] for method in free}=={"m1","m2"},free
                fields={field[1] for row in candidates for field in row[4]}
                assert len(fields)==2,(label,fields,candidates)
            print("ACTUAL_ORDINARY_FRESH_PUBLICATION",label,candidates,flush=True)

def report(p,label):
    print(label,p.returncode,p.stdout,p.stderr,flush=True)
    return p



def verify(label,arm,cli,cp39,sha):
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    env.update(NO_COLOR="1",LANG="C.UTF-8",PYTHONHASHSEED="0")
    fixture=Path(__file__).parent/(label+".py")
    data=fixture.read_bytes()
    name=arm+"-"+label
    print("ORIGINAL_FIXTURE",name,digest(fixture),flush=True)
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        root=Path(tmp);src=root/"original";src.mkdir();entry=src/"entry.py";dest=src/"out"
        if arm in {"cross","cross_old"}:
            entry.write_bytes(data)
            sources={entry:data}
            for key in ("first","second"):
                source=Path(__file__).parent/("cross_"+key+".py")
                path=src/(key+".py")
                payload=source.read_bytes()
                path.write_bytes(payload)
                sources[path]=payload
                print("ACTUAL_HARD_SOURCE",name,key,digest(source),flush=True)
            names={"__main__","first","second"}
        elif arm!="imported":
            entry.write_bytes(data)
            sources={entry:data}
            names={"__main__"}
        else:
            graph=src/"graph.py";graph.write_bytes(data)
            entry.write_bytes(b"import graph\n")
            sources={graph:data,entry:b"import graph\n"}
            names={"__main__","graph"}
        ambient=root/"ambient";ambient.mkdir()
        refs=[report(run([cp,"-BS",entry],ambient,env),"CP-"+name+"-"+str(cp)) for cp in (cp39,sys.executable)]
        assert all(p.returncode==0 and not p.stderr for p in refs) and refs[0].stdout==refs[1].stdout,(name,refs)
        def semantic(p):
            return (p.returncode,p.stdout,p.stderr if p.returncode==0 else p.stderr.splitlines()[-1:])
        def equals(x,y):return (x.returncode,x.stdout,x.stderr)==(y.returncode,y.stdout,y.stderr)
        jit=report(run([cli,"--native","run",entry],ambient,env),name+"-native-JIT")
        positive=label in {"shadow_only","boundary_dictionary","boundary_generator"} or not label.startswith("boundary_") and arm not in {"old_boundary","cross_old"}
        if positive:
            assert equals(jit,refs[0]) and equals(jit,refs[1]),(name,jit)
        prior_boundary={
            "boundary_shadow":b"shadow False True\n",
            "boundary_descriptor":b"descriptor False\nowner False True\n",
            "boundary_factory":b"ordinary True\nowner False True\n",
            "boundary_hook":b"ordinary True\nowner False True\n",
        }.get(label)
        if prior_boundary is not None:
            assert (jit.returncode,jit.stdout,jit.stderr)==(0,prior_boundary,b""),(name,jit)
        print("JIT_COMPARISON",name,"CP39_EXACT",equals(jit,refs[0]),"CP312_EXACT",equals(jit,refs[1]),flush=True)
        build=report(run([cli,"--native","build",entry,"--onefile","-o",dest],ambient,env,timeout=900),name+"-native-BUILD")
        assert all(p.read_bytes()==original for p,original in sources.items())
        if build.returncode!=0:
            assert not positive and build.returncode==1 and b"[E01" in build.stderr and not build.stdout,(name,build.returncode,build.stdout,build.stderr)
            assert not list(dest.rglob("entry.dll")) and not list(dest.rglob("*.ilc.rsp")) and not list(dest.rglob("entry.onefile/entry"))
            print("ACTUAL_STATIC_BOUNDARY",name,"ENTRY_PE_PRESENT False ILC_PRESENT False LAUNCHER_PRESENT False",flush=True)
            return
        receipt=provenance(dest,dest/"entry.dist"/"entry",sha,name,names)
        dist=dest/"entry.dist";bundle=dest/"entry.onefile"
        assert list(bundle.iterdir())==[bundle/"entry"]
        receipt.update(verify_payload(dist,bundle/"entry",src/"replay",env))
        print("OneFile",name,json.dumps(receipt,sort_keys=True),flush=True)
        moved=root/"新 位置";moved.mkdir();binary=(bundle/"entry").rename(moved/"entry")
        shutil.rmtree(src)
        assert not src.exists() and list(moved.iterdir())==[binary] and digest(binary)==receipt["launcher_sha256"]
        assert binary.read_bytes()[:6]==bytes((127,69,76,70,2,1))
        scratch=root/"extract";scratch.mkdir()
        clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
        native=report(run([binary],ambient,clean),name+"-moved-OneFile")
        if positive:
            assert equals(native,refs[0]) and equals(native,refs[1]) and equals(native,jit),(name,native,jit)
        else:
            assert semantic(native)==semantic(jit),(name,native,jit)
        if prior_boundary is not None:
            assert (native.returncode,native.stdout,native.stderr)==(0,prior_boundary,b""),(name,native)
        def same(p):return semantic(p)==semantic(native)
        audit(binary,root,ambient,clean,same,name)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
        print("ACTUAL_PHYSICAL_DIFFERENTIAL",name,"JIT_EQ_CP39",equals(jit,refs[0]),"JIT_EQ_CP312",equals(jit,refs[1]),"AOT_EQ_CP39",equals(native,refs[0]),"AOT_EQ_CP312",equals(native,refs[1]),"AOT_EQ_JIT_EXIT_STDOUT_LAST",same(jit),flush=True)
        # 诊断，不以捕获不存在或运行期错误当作兼容。
if __name__=="__main__":
    cli,cp39,sha,label,arm=sys.argv[1:]
    verify(label,arm,str(Path(cli).resolve()),cp39,sha)
