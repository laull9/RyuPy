"""7a 既有普通控制块类发布之后的真实class-body activation诊断；没有新帧产品。"""
import json,os,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native

def is_call(i,name):
    return i["Op"]=="call" and name in str(i["Arg"])

def physical(data,case):
    methods=data["Methods"]
    sources=[]
    for m in methods:
        if "__init_code_sources" in m["Name"]:
            sources.extend((m["Name"],i["Offset"],i["Arg"]) for i in m["IL"] if i["Op"]=="call" and "CodeSource" in str(i["Arg"]))
    assert sources,(case,"missing genuine module code source")
    print("FRAME7A_PHYSICAL_MODULE_SOURCES",case,sources,flush=True)
    class_bodies=[]
    for m in methods:
        il=m["IL"]
        if "__module_main" not in m["Name"]:
            continue
        starts=[j for j,i in enumerate(il) if is_call(i,"PyOps::MakeClass[")]
        for start in starts:
            end=next((j for j in range(start+1,len(il)) if is_call(il[j],"PyOps::FinalizeOrdinaryClass[")),None)
            assert end is not None,(case,m["Name"],start)
            class_name=next((x["Arg"] for x in reversed(il[max(0,start-7):start]) if x["Op"]=="ldstr"),None)
            assert isinstance(class_name,str),(case,start)
            prior=[(i["Offset"],i["Arg"]) for i in il[:start] if is_call(i,"PyTraceback::PushFrameWithOrigin[")]
            assert len(prior)==1,(case,prior)
            body_push=[(i["Offset"],i["Arg"]) for i in il[start:end] if "PushFrame" in str(i["Arg"]) and i["Op"]=="call"]
            body_lines=[i["Offset"] for i in il[start:end] if is_call(i,"PyTraceback::SetLine[")]
            receives=[(i["Offset"],i["Arg"]) for i in il if is_call(i,"PyOps::TracebackReceive[")]
            print("FRAME7A_PHYSICAL_CLASS_BODY",case,m["Name"],class_name,"outer_push",prior,"make",il[start]["Offset"],"finish",il[end]["Offset"],"body_push",body_push,"body_lines",body_lines,"actual_receivers",receives,flush=True)
            assert not body_push,(case,class_name,"old class body already has a separate logical push")
            class_bodies.append((m["Name"],class_name))
    assert class_bodies,case

def main():
    cli,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:4])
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
            root=Path(d);shutil.copytree(HERE/case,root,dirs_exist_ok=True);src=root/"main.py"
            cp=[subprocess.run([exe,"-BS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert all(c.returncode==0 and not c.stderr for c in cp),(case,cp)
            for tag,c in zip(("cp312","cp39"),cp):
                (evidence/(tag+".stdout")).write_bytes(c.stdout)
                print("FRAME7A_CP",case,tag,repr(c.stdout),flush=True)
            print("FRAME7A_CP_EQUAL",case,cp[0].stdout==cp[1].stdout,flush=True)
            def run(tag,cmd,e=env):
                row=native.run_process(cmd,root,e,evidence/tag,120,evidence,check=False)
                out,err=native.streams(evidence,tag)
                assert row["failure"] is None,(case,tag,row)
                print("FRAME7A_OLD_ACTUAL",case,tag,row["exit"],repr(out),repr(err),flush=True)
                return row["exit"],out,err
            observations=[run("default",[cli,"run",src])]
            for mode in ("0","1"):
                observations.append(run("pic"+mode,[cli,"--native","run",src],dict(env,RYUPY_PIC=mode)))
            if all(t[0]==1 and any(code in t[2] for code in (b"[E0100]",b"[E0101]",b"[E0102]")) for t in observations):
                result=run("pemade",[cli,"--native","build",src,"-o",root/"PE"])
                assert result[0]==1 and any(code in result[2] for code in (b"[E0100]",b"[E0101]",b"[E0102]"))
                decision,exe=native.build(cli,src,[],root/"out",evidence,env)
                assert exe is None and decision["status"]=="unsupported",decision
                print("FRAME7A_PREEXISTING_REFUSAL",case,flush=True)
                return
            assert all(x==observations[0] for x in observations),observations
            assert run("pemade",[cli,"--native","build",src,"-o",root/"PE"])[0]==0
            pe=root/"PE"/"internal"/"main.dll";assert pe.read_bytes()[:2]==b"MZ"
            assert run("pe",["dotnet",pe])==observations[0]
            data=json.loads(subprocess.check_output(["dotnet",reader,pe]))
            (evidence/"physical-pe.json").write_text(json.dumps(data,ensure_ascii=False))
            physical(data,case)
            decision,exe=native.build(cli,src,[],root/"out",evidence,env);assert exe is not None,decision
            row,streams=native.relocate(exe,root,evidence)
            assert row["failure"] is None and (row["exit"],*streams)==observations[0],(case,row,streams)
            print("FRAME7A_OLD_MOVED",case,"cp312_match",observations[0]==(0,cp[0].stdout,b""),"cp39_match",observations[0]==(0,cp[1].stdout,b""),repr(observations[0]),flush=True)
    fails=[]
    for case in ("repeat","default","warnings","warning_error","owner","inner_caught"):
        try:test(case)
        except Exception:
            traceback.print_exc()
            fails.append(case)
    print("FRAME7A_DIAGNOSTIC_FAILURES",fails,flush=True)
    assert not fails

if __name__=="__main__":main()
