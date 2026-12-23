"""控制块类实际公开绑定：新旧CLI、双CP、真实PE和搬迁OneFile；未证旧域逐项保留。"""
import json, os, re, shutil, subprocess, sys, tempfile, traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import run_projects_onefile as native

POSITIVE = {"success_default", "prior_identity", "prior_identity_reverse", "loop_repeat", "bare_self", "with_scope", "not_run"}
CONTROL = {"cell_control", "family_control", "typed_control", "direct_control", "metadata_control", "walrus_guard"}
CLASS_NAMES = {"success_default":"Future", "prior_identity":"Saved", "prior_identity_reverse":"Saved", "loop_repeat":"Again", "bare_self":"DirectSelf", "with_scope":"Suppressed", "not_run":"Skipped"}
OLD_RED = {"success_default", "prior_identity", "prior_identity_reverse", "loop_repeat", "bare_self", "with_scope"}


def norm(data):
    return {r["Name"]:[r["Signature"],r["MaxStack"],r["InitLocals"],r["Locals"],r["EH"],[(i["Offset"],i["Op"],i["Arg"]) for i in r["IL"]]] for r in data["Methods"]}


def call(i, name):
    return i["Op"] == "call" and name in str(i["Arg"])


def slot(ins, prefix="ldloc"):
    op = ins["Op"]
    if op.startswith(prefix + ".") and op[-1].isdigit():
        return int(op[-1])
    return ins["Arg"] if op in (prefix, prefix + ".s") else None


def publication(data, case, new):
    name=CLASS_NAMES[case]
    methods=data["Methods"]
    mains=[m for m in methods if "__module_main" in m["Name"]]
    assert len(mains)==1,mains
    il=mains[0]["IL"]
    starts=[j for j,i in enumerate(il) if call(i,"PyOps::MakeClass[") and any(x["Op"]=="ldstr" and x["Arg"]==name for x in il[max(0,j-7):j])]
    stores=[(j,i["Arg"]) for j,i in enumerate(il) if i["Op"]=="stsfld" and re.search(r"__mv\d+_"+re.escape(name)+":",str(i["Arg"]))]
    if not starts and case=="not_run":
        if new:
            assert len(stores)==1 and il[stores[0][0]-1]["Op"]=="ldnull", stores
            field=stores[0][1]
            assert any(call(i,"PyErrors::LoadName[") and j>=2 and m["IL"][j-1]["Arg"]==name and m["IL"][j-2]["Op"]=="ldsfld" and m["IL"][j-2]["Arg"]==field for m in methods for j,i in enumerate(m["IL"]))
        return {"dead_body": True, "public":stores}
    assert len(starts)==1,(case,starts)
    start=starts[0]
    finish=next(j for j in range(start+1,len(il)) if call(il[j],"PyOps::FinalizeOrdinaryClass["))
    actual=slot(il[start+1],"stloc")
    assert actual is not None and slot(il[finish-1])==actual
    internals=[(j,i["Arg"]) for j,i in enumerate(il) if start<j and i["Op"]=="stsfld" and "__class_" in str(i["Arg"]) and slot(il[j-1])==actual]
    assert len(internals)==1,(case,internals)
    internal,private=internals[0]
    if not new:
        assert start<internal<finish,(case,start,internal,finish)
        return {"make":il[start]["Offset"],"internal":il[internal]["Offset"],"finalize":il[finish]["Offset"],"private":private,"public_fields":stores}
    assert start<finish<internal and all(i["Arg"]!=private or i["Op"]!="stsfld" for i in il[:finish])
    assert len(stores)==(3 if case in ("prior_identity","prior_identity_reverse") else 2),(case,stores)
    assert len({arg for _,arg in stores})==1
    init=stores[0][0]
    pub,field=stores[-1]
    assert init<start<finish<internal<pub and il[init-1]["Op"]=="ldnull"
    if len(stores)==3:
        assert init<stores[1][0]<start
    assert slot(il[pub-1])==actual or (il[pub-1]["Op"]=="ldsfld" and il[pub-1]["Arg"]==private)
    reads=[(m["Name"],i["Offset"]) for m in methods for j,i in enumerate(m["IL"]) if call(i,"PyErrors::LoadName[") and j>=2 and m["IL"][j-1]["Arg"]==name and m["IL"][j-2]["Op"]=="ldsfld" and m["IL"][j-2]["Arg"]==field]
    assert reads,(case,field)
    if case=="bare_self":
        assert any(mains[0]["Name"]==m and il[start]["Offset"]<offset<il[finish]["Offset"] for m,offset in reads),reads
    assert not any(call(i,"PyModuleInstances::ClassCellGuard[") for i in il[start:pub]),case
    return {"make":il[start]["Offset"],"finalize":il[finish]["Offset"],"internal":il[internal]["Offset"],"public":il[pub]["Offset"],"owner":actual,"field":field,"loads":reads}


def main():
    old, new, cp39, proof = map(lambda p:Path(p).resolve(),sys.argv[1:5])
    assert sys.version_info[:3]==(3,12,13)
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1",PYTHONHASHSEED="0")
    tool=proof/"tool";tool.mkdir(parents=True)
    base=HERE.parents[1]/"validation/foreach_pe_audit"
    for f in ("PeAudit.csproj","Program.cs"):shutil.copyfile(base/f,tool/f)
    subprocess.run(["dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin"],check=True,capture_output=True)
    reader=tool/"bin/PeAudit.dll"

    def test(case):
        evidence=proof/case/"evidence";evidence.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/(case+".py"),src)
            cp=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert cp[0].returncode==cp[1].returncode==0 and not(cp[0].stderr or cp[1].stderr) and cp[0].stdout==cp[1].stdout,cp
            target=(0,cp[0].stdout,b"")
            for tag,c in zip(("cp312","cp39"),cp):(evidence/(tag+".stdout")).write_bytes(c.stdout)
            def run(tag,cmd,e=env):
                row=native.run_process(cmd,root,e,evidence/tag,120,evidence,check=False)
                out,err=native.streams(evidence,tag)
                assert row["failure"] is None,(case,tag,row)
                print("PUBLICATION_GATE",case,tag,row["exit"],repr(out),repr(err),flush=True)
                return row["exit"],out,err
            old_jit=run("old",[old,"--native","run",src])
            new_jit=run("default",[new,"run",src])
            if case=="duplicate" or (case=="walrus_guard" and old_jit[0]==1 and b"[E0100]" in old_jit[2]):
                code=b"[E0102]" if case=="duplicate" else b"[E0100]"
                assert old_jit[0]==new_jit[0]==1 and code in old_jit[2] and code in new_jit[2]
                for mode in ("0","1"):
                    out=run("pic"+mode,[new,"--native","run",src],dict(env,RYUPY_PIC=mode))
                    assert out[0]==1 and code in out[2]
                row,exe=native.build(new,src,[],root/"out",evidence,env)
                assert exe is None and row["status"]=="unsupported",row
                print("PUBLICATION_PREEXISTING_COMPILE_GUARD",case,code,flush=True)
                return
            if case in POSITIVE:
                assert new_jit==target,(case,target,new_jit)
                if case in OLD_RED: assert old_jit!=target,(case,old_jit)
            else:
                assert case in CONTROL and new_jit==old_jit,(case,old_jit,new_jit)
                if case in ("family_control","typed_control","metadata_control"):assert new_jit==target
            for mode in ("0","1"):
                assert run("pic"+mode,[new,"--native","run",src],dict(env,RYUPY_PIC=mode))==new_jit
            data={}
            for label,cli,expected in (("old",old,old_jit),("new",new,new_jit)):
                directory=root/(label+"PE")
                assert run(label+"pemade",[cli,"--native","build",src,"-o",directory])[0]==0
                pe=directory/"internal"/"main.dll";assert pe.read_bytes()[:2]==b"MZ"
                assert run(label+"pe",["dotnet",pe])==expected
                data[label]=json.loads(subprocess.check_output(["dotnet",reader,pe]))
                (evidence/(label+"-physical-pe.json")).write_text(json.dumps(data[label],ensure_ascii=False))
            if case in POSITIVE:
                physical_old=publication(data["old"],case,False)
                physical_new=publication(data["new"],case,True)
                print("PUBLICATION_ACTUAL_PHYSICAL",case,physical_old,physical_new,flush=True)
            else:
                assert norm(data["old"])==norm(data["new"]),(case,"guarded old PE changed")
                print("PUBLICATION_GUARD_PE_IDENTICAL",case,flush=True)
            row,exe=native.build(new,src,[],root/"out",evidence,env);assert exe is not None,row
            row,streams=native.relocate(exe,root,evidence)
            assert row["failure"] is None and (row["exit"],*streams)==new_jit,(case,row,streams,new_jit)
            print("PUBLICATION_ACTUAL_COMPLETE",case,"old_matches_CP",old_jit==target,"new_matches_CP",new_jit==target,repr(new_jit),flush=True)

    failed=[]
    for case in ("success_default","prior_identity","prior_identity_reverse","loop_repeat","bare_self","with_scope","not_run","cell_control","family_control","typed_control","direct_control","metadata_control","walrus_guard","duplicate"):
        try:test(case)
        except Exception:
            traceback.print_exc()
            failed.append(case)
    print("PUBLICATION_FAILURES",failed,flush=True)
    assert not failed


if __name__=="__main__":main()
