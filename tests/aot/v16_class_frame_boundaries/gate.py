"""真实类体后Finish与类体前元数据旧边界：仅诊断，不假定全CP一致。"""
import json,os,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native


def relevant(i,name):
    return i["Op"]=="call" and name in str(i["Arg"])


def main():
    cli,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:4])
    assert sys.version_info[:3]==(3,12,13)
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    tool=proof/"tool";tool.mkdir(parents=True)
    base=HERE.parents[1]/"validation/foreach_pe_audit"
    for f in ("PeAudit.csproj","Program.cs"):shutil.copyfile(base/f,tool/f)
    subprocess.run(["dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin"],check=True,capture_output=True)
    reader=tool/"bin/PeAudit.dll"

    def test(case):
        evidence=proof/case/"evidence";evidence.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/case/"main.py",src)
            cp=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert all(p.returncode==0 and not p.stderr for p in cp) and cp[0].stdout==cp[1].stdout,(case,cp)
            for tag,p in zip(("cp312","cp39"),cp):
                (evidence/(tag+".stdout")).write_bytes(p.stdout)
                print("CLASS_FRAME_BOUNDARY_CP",case,tag,repr(p.stdout),flush=True)
            def run(tag,cmd,e=env):
                row=native.run_process(cmd,root,e,evidence/tag,120,evidence,check=False)
                out,err=native.streams(evidence,tag)
                assert row["failure"] is None,(case,tag,row)
                print("CLASS_FRAME_BOUNDARY_NATIVE",case,tag,row["exit"],repr(out),repr(err),flush=True)
                return row["exit"],out,err
            result=run("default",[cli,"run",src])
            refusal=result[0]==1 and b"[E0100]" in result[2]
            diagnostic="默认静态模块暂不支持删除__name__的初始绑定与元数据协议".encode()
            def exact_refusal(row):
                assert case=="metadata" and row[0]==1 and not row[1] and b"[E0100]" in row[2] and diagnostic in row[2],row
            for mode in ("0","1"):
                pic=run("pic"+mode,[cli,"--native","run",src],dict(env,RYUPY_PIC=mode))
                if refusal:exact_refusal(pic)
                else: assert pic==result
            build=run("pemade",[cli,"--native","build",src,"-o",root/"PE"])
            if refusal:
                exact_refusal(result);exact_refusal(build)
                b,exe=native.build(cli,src,[],root/"out",evidence,env)
                assert exe is None and b["status"]=="unsupported",(case,b)
                print("CLASS_FRAME_BOUNDARY_COMPILE_REFUSAL",case,result,b,flush=True)
                return
            assert build[0]==0,build
            pe=root/"PE"/"internal"/"main.dll";assert pe.read_bytes()[:2]==b"MZ"
            assert run("pe",["dotnet",pe])==result
            data=json.loads(subprocess.check_output(["dotnet",reader,pe]))
            (evidence/"physical-pe.json").write_text(json.dumps(data,ensure_ascii=False))
            mains=[m for m in data["Methods"] if "__module_main" in m["Name"]];assert len(mains)==1
            il=mains[0]["IL"];name={"finish":"Bad","metadata":"Missing"}[case]
            make=[j for j,i in enumerate(il) if relevant(i,"PyOps::MakeClass[") and any(x["Op"]=="ldstr" and x["Arg"]==name for x in il[max(0,j-7):j])]
            assert len(make)==1,(case,make)
            make=make[0]
            finish=[j for j,i in enumerate(il) if j>make and relevant(i,"PyOps::FinalizeOrdinaryClass[")]
            assert len(finish)==1,finish
            finish=finish[0]
            body=[j for j,i in enumerate(il) if make<j<finish and i["Op"]=="ldstr" and i["Arg"]=="body"]
            assert len(body)==1,(case,body)
            control=[(i["Offset"],i["Arg"]) for i in il if relevant(i,"PyTraceback::PushFrameWithOrigin[")]
            assert len(control)==1,control
            if case=="finish":
                qualifier=[j for j,i in enumerate(il) if i["Op"]=="ldstr" and i["Arg"]=="__qualname__" and body[0]<j<finish]
                after=[j for j,i in enumerate(il) if i["Op"]=="ldstr" and i["Arg"]=="after" and body[0]<j<finish]
                assert len(qualifier)==len(after)==1 and body[0]<qualifier[0]<after[0]<finish
                relevant_il=il[qualifier[0]-3:after[0]]
                print("CLASS_FRAME_FINISH_QUALNAME_PHYSICAL",relevant_il,flush=True)
                def slot(i,prefix):
                    if i["Op"] in (prefix,prefix+".s"):return i["Arg"]
                    if i["Op"].startswith(prefix+".") and i["Op"][-1].isdigit():return int(i["Op"][-1])
                    return None
                owner=slot(il[make+1],"stloc")
                assert owner is not None and slot(il[qualifier[0]-1],"ldloc")==owner and slot(il[finish-1],"ldloc")==owner,(owner,relevant_il)
                writes=[i for i in il[qualifier[0]:after[0]] if relevant(i,"PyPic::SetAttr[")]
                assert len(writes)==1,writes
            print("CLASS_FRAME_BOUNDARY_PE",case,"make",il[make]["Offset"],"body",il[body[0]]["Offset"],"finish",il[finish]["Offset"],"module_push",control,flush=True)
            if case=="finish":
                runtime=root/"PE"/"internal"/"RyuPy.Runtime.dll"
                rt=json.loads(subprocess.check_output(["dotnet",reader,runtime]))
                required={"PyOps::MakeClassCore[":("PyClassNamespaceMetadata::Capture[",),
                    "PyClassNamespaceMetadata::Capture[":("TryGetModule[",),
                    "PyClass::FinalizeOrdinaryConstructionCore[":("PyClassNamespaceMetadata::ValidateQualname[",),
                    "PyOps::FinalizeOrdinaryClass[":("FinalizeOrdinaryConstruction[","PyErrors::PrepareRaise[")}
                proofrows=[]
                for method,targets in required.items():
                    m=[m for m in rt["Methods"] if method in m["Name"]];assert len(m)==1,(method,m)
                    for target in targets:assert any(target in str(i["Arg"]) for i in m[0]["IL"]),(method,target)
                    proofrows.extend(m)
                    print("CLASS_FRAME_RUNTIME_PE",method,[(i["Offset"],i["Arg"]) for i in m[0]["IL"] if any(t in str(i["Arg"]) for t in targets)],flush=True)
                (evidence/"runtime-boundary-pe.json").write_text(json.dumps(proofrows,ensure_ascii=False))
            b,exe=native.build(cli,src,[],root/"out",evidence,env);assert exe is not None,b
            row,streams=native.relocate(exe,root,evidence)
            assert row["failure"] is None and (row["exit"],*streams)==result,(case,row,streams)
            print("CLASS_FRAME_BOUNDARY_MOVED",case,"CP_match",result==(0,cp[0].stdout,b""),repr(result),flush=True)
    failures=[]
    for case in ("finish","metadata"):
        try:test(case)
        except Exception:
            traceback.print_exc()
            failures.append(case)
    print("CLASS_FRAME_BOUNDARY_DIAGNOSTIC_FAILURES",failures,flush=True)
    assert not failures


if __name__=="__main__":main()
