"""One missing physical control, preserving the original fixture and expected output."""
import copy
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

ROOT=Path.cwd()
H=Path(__file__).resolve().parent
CLI,CP39,SHA,READER=sys.argv[1:]
CLI=str(Path(CLI).resolve())
CP39=str(Path(CP39).resolve())
READER=str(Path(READER).resolve())
assert __debug__
FROZEN={
    "entry.py":"38c2e8a260ce9d1fa66a8e3777d6e1605b29ed26ec32356139c5d2e2e7fa794a",
    "scalar_types.py":"d00362bc794ef8f46d4b1ee5ccc930819ff2aa6f291327456aa7878601197f86",
}
gate=runpy.run_path(str(H/"check.py"))
trial=gate["trial"]
scope=trial.__globals__
assert set(scope["cases"]["data_cross"])==set(FROZEN)
for filename,source in scope["cases"]["data_cross"].items():
    assert hashlib.sha256(source.encode()).hexdigest()==FROZEN[filename]
old_run=scope["run"]
oracles={str(Path(CP39).resolve()),str(Path(sys.executable).resolve())}
oracle_seen=set()
def oracle_only_path(cmd,cwd,env,timeout=150):
    if len(cmd)==3 and str(Path(cmd[0]).resolve()) in oracles and cmd[1]=="-IBS":
        cp=str(Path(cmd[0]).resolve())
        entry=Path(cmd[2]).resolve(strict=True)
        source=entry.parent
        assert entry.name=="entry.py" and cwd!=source
        assert set(p.name for p in source.iterdir())==set(FROZEN)
        for filename,sha in FROZEN.items():
            assert hashlib.sha256((source/filename).read_bytes()).hexdigest()==sha
        program=("import runpy,sys\n"
                 "from pathlib import Path\n"
                 "root=Path(sys.argv[1]).resolve(strict=True)\n"
                 "entry=Path(sys.argv[2]).resolve(strict=True)\n"
                 "assert entry.parent==root and entry.name=='entry.py'\n"
                 "assert root.is_dir()\n"
                 "sys.path.insert(0,str(root))\n"
                 "sys.argv=[str(entry)]\n"
                 "runpy.run_path(str(entry),run_name='__main__')\n")
        oracle_seen.add(cp)
        print("ATTESTED_CP_FIXTURE_PATH",cp,source,FROZEN,flush=True)
        return old_run([cp,"-IBS","-c",program,str(source),str(entry)],cwd,env,timeout=timeout)
    return old_run(cmd,cwd,env,timeout=timeout)
scope["run"]=oracle_only_path

hard=runpy.run_path(str(ROOT/"tests/validation/hybrid_native_owner_demand/hard_pe.py"))
registrations,callarg=hard["registrations"],hard["callarg"]
old_register=scope["actual_register"]
def raw_registrations(data):
    return [(method,index) for method in data["Methods"]
            for index,row in enumerate(method["IL"])
            if any(callarg(row,name) for name in
                   ("RegisterSourceLocated","RegisterRetryAwareSourceLocated",
                    "RegisterCallableRetrySourceLocated","RegisterInstanceSourceLocated"))]
def validate_actual(data,manifest,report=False):
    owner_map={m["name"]:m for m in manifest["modules"]}
    assert set(owner_map)=={"__main__","scalar_types"}
    assert {s["module_name"] for s in manifest["sources"]}==set(owner_map)
    raw=raw_registrations(data)
    assert len(raw)==2 and all("::__init_functions[" in method["Name"] for method,_ in raw),raw
    regs,seals,methods=registrations(data)
    assert set(regs)==set(owner_map) and len({r["init"] for r in regs.values()})==2
    for owner,reg in regs.items():
        row=owner_map[owner]
        assert reg["registration"]=="RegisterSourceLocated" and reg["package"]==""
        assert Path(reg["file"]).name==("entry.py" if owner=="__main__" else "scalar_types.py"),(owner,reg)
        for role in ("init","getter","setter"):
            declared=row[role]
            assert reg[role] in methods
            assert reg[role].startswith(declared["owner"]+"::"+declared["name"]+"["),(owner,role,reg,declared)
        assert row["init"]["signature"]=="static void ()"
        body=methods[reg["init"]]["IL"]
        calls=[i for i,r in enumerate(body) if callarg(r,"PrepareIntSubclass","PyOps")]
        if owner=="scalar_types":
            assert len(calls)==2,(owner,calls)
            previous=-1
            for class_name,i in zip(("Wide","Small"),calls):
                strings=[r["Arg"] for r in body[previous+1:i] if r["Op"]=="ldstr"]
                assert class_name in strings,(class_name,strings)
                previous=i
        else:
            assert not calls
            strings={r["Arg"] for r in body if r["Op"]=="ldstr"}
            assert {"Wide","Small"}<=strings and any(isinstance(v,str) and v.split("\t",1)[0]=="scalar_types" for v in strings),strings
        if report:
            print("ACTUAL_SCALAR_MODULE_INIT",owner,reg,row["init"],"prepare_offsets",[body[i]["Offset"] for i in calls],flush=True)
    return regs

def verify_exact(pe,manifest_file,label,names):
    assert label=="explicit/data_cross" and names=={"__main__","scalar_types"}
    old_register(pe,manifest_file,label,names)
    manifest=json.loads(manifest_file.read_bytes())
    audit=subprocess.run(["dotnet",READER,str(pe)],cwd=ROOT,capture_output=True,timeout=180)
    assert audit.returncode==0,audit.stderr
    data=json.loads(audit.stdout)
    regs=validate_actual(data,manifest,report=True)
    # Mutate only a deep copy of the real decoded instruction list, not the actual artifact.
    # Both guards inspect the precise module-name and ldftn arguments of RegisterSourceLocated.
    for mutation in ("duplicate","wrong-init"):
        bad=copy.deepcopy(data)
        method,index=next((method,index) for method,index in raw_registrations(bad)
                          if method["IL"][index-16]["Arg"]=="scalar_types")
        il=method["IL"]
        assert il[index-16]["Op"]=="ldstr" and il[index-8]["Op"]=="ldftn"
        entry_method,entry_index=next((m,i) for m,i in raw_registrations(bad)
                                      if m["IL"][i-16]["Arg"]=="__main__")
        entry_il=entry_method["IL"]
        if mutation=="duplicate":
            # Same call count, same targets; one module name duplicated and the other absent.
            entry_il[entry_index-16]["Arg"]="scalar_types"
        else:
            # Same call count and two unique valid initializer methods; wrong per-module ownership.
            assert il[index-8]["Arg"]==regs["scalar_types"]["init"]
            assert entry_il[entry_index-8]["Arg"]==regs["__main__"]["init"]
            il[index-8]["Arg"],entry_il[entry_index-8]["Arg"]=entry_il[entry_index-8]["Arg"],il[index-8]["Arg"]
        try:
            validate_actual(bad,manifest)
        except AssertionError:
            print("SCALAR_PE_MUTANT_REJECTED",mutation,"real_decoded_IL_copy",flush=True)
        else:
            raise AssertionError(("unrejected per-module receipt mutation",mutation))
    validate_actual(data,manifest)

scope["provenance"].__globals__["verify_register"]=verify_exact
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8",PYTHONHASHSEED="0")
trial("explicit","data_cross",CLI,CP39,SHA,env)
assert oracle_seen==oracles
print("SCALAR_DATA_CROSS_SUPPLEMENT_ACTUAL_PASS",flush=True)
