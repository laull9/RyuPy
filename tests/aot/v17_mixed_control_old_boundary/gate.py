"""新锁mixed_control真实旧边界诊断：对照v16/v17，不把CP不等计产品成功。"""
import json,os,shutil,subprocess,sys,tempfile,importlib.util
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native
spec=importlib.util.spec_from_file_location("control",HERE.parent/"control_class_publication/gate.py")
control=importlib.util.module_from_spec(spec);spec.loader.exec_module(control)
control.CLASS_NAMES["prior_identity"]="Signal"


def main():
    old,new,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:5])
    assert sys.version_info[:3]==(3,12,13)
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    tool=proof/"tool";tool.mkdir(parents=True)
    for f in ("PeAudit.csproj","Program.cs"):shutil.copyfile(HERE.parents[1]/"validation/foreach_pe_audit"/f,tool/f)
    subprocess.run(["dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin"],check=True,capture_output=True)
    reader=tool/"bin/PeAudit.dll"
    cp=[]
    results=[];actual=[]
    for arm,cli in (("v16",old),("v17",new)):
        evidence=proof/arm/"evidence";evidence.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/"main.py",src)
            refs=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert all(r.returncode==0 and not r.stderr for r in refs) and refs[0].stdout==refs[1].stdout
            cp.append(refs[0].stdout)
            for tag,r in zip(("cp312","cp39"),refs):(evidence/(tag+".stdout")).write_bytes(r.stdout)
            print("MIXED_LOCKED_CP",arm,repr(cp[-1]),flush=True)
            def run(tag,cmd,e=env):
                row=native.run_process(cmd,root,e,evidence/tag,120,evidence,check=False)
                out,err=native.streams(evidence,tag)
                assert row["failure"] is None,(arm,tag,row)
                print("MIXED_LOCKED_NATIVE",arm,tag,row["exit"],repr(out),repr(err),flush=True)
                return row["exit"],out,err
            result=run("default",[cli,"run",src]);results.append(result)
            for mode in ("0","1"):
                assert run("pic"+mode,[cli,"--native","run",src],dict(env,RYUPY_PIC=mode))==result
            build=run("pemade",[cli,"--native","build",src,"-o",root/"PE"])
            assert build[0]==0,(arm,build)
            pe=root/"PE"/"internal"/"main.dll";assert pe.read_bytes()[:2]==b"MZ"
            assert run("pe",["dotnet",pe])==result
            data=json.loads(subprocess.check_output(["dotnet",reader,pe]))
            (evidence/"physical-pe.json").write_text(json.dumps(data,ensure_ascii=False))
            plan=control.publication(data,"prior_identity",False)
            actual.append(control.norm(data))
            print("MIXED_LOCKED_ACTUAL_OLD_PUBLICATION",arm,plan,flush=True)
            b,exe=native.build(cli,src,[],root/"out",evidence,env);assert exe is not None,b
            row,streams=native.relocate(exe,root,evidence)
            assert row["failure"] is None and (row["exit"],*streams)==result,(arm,row,streams)
            print("MIXED_LOCKED_MOVED",arm,"CP_match",result==(0,cp[-1],b""),repr(result),flush=True)
    assert cp[0]==cp[1]
    print("MIXED_LOCKED_DIAGNOSIS","same_actual_results",results[0]==results[1],"same_resolved_PE",actual[0]==actual[1],"cp_equivalent",results[1]==(0,cp[1],b""),flush=True)
    # 只验真实旧域未变，不把CP不等算通过原新功能。
    assert results[0]==results[1] and actual[0]==actual[1]
    assert results[1]!=(0,cp[1],b"")

if __name__=="__main__":main()
