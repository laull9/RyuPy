"""同类 import/gen 后 vars 的历史对照，原fixture保持完全相同，不为布局缺口新增权限。"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native

def main():
    old,standalone,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:5])
    assert sys.version_info[:3]==(3,12,13)
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    tool=proof/"tool";tool.mkdir(parents=True)
    base=HERE.parents[1]/"validation/foreach_pe_audit"
    for f in ("PeAudit.csproj","Program.cs"):shutil.copyfile(base/f,tool/f)
    subprocess.run(["dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin"],check=True,capture_output=True)
    reader=tool/"bin/PeAudit.dll"
    for label,cli in (("v14",old),("standalone3fe",standalone)):
        evidence=proof/label/"evidence";evidence.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py"
            shutil.copyfile(HERE/"main.py",src)
            cp=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert cp[0].returncode==cp[1].returncode==0 and not(cp[0].stderr or cp[1].stderr) and cp[0].stdout==cp[1].stdout,cp
            target=(0,cp[0].stdout,b"")
            for tag,c in zip(("cp312","cp39"),cp):(evidence/(tag+".stdout")).write_bytes(c.stdout)
            def run(tag,cmd,e=env):
                row=native.run_process(cmd,root,e,evidence/tag,120,evidence,check=False)
                out,err=native.streams(evidence,tag)
                assert row["failure"] is None,(label,tag,row)
                print("SAME_LAYOUT_ACTUAL",label,tag,row["exit"],repr(out),repr(err),flush=True)
                return row["exit"],out,err
            observations=[run("default",[cli,"run",src])]
            for mode in ("0","1"):
                observations.append(run("pic"+mode,[cli,"--native","run",src],dict(env,RYUPY_PIC=mode)))
            if all(x[0]==1 and b"[E0100]" in x[2] for x in observations):
                diag=run("pemade",[cli,"--native","build",src,"-o",root/"PE"])
                assert diag[0]==1 and b"[E0100]" in diag[2]
                decision,exe=native.build(cli,src,[],root/"out",evidence,env)
                assert exe is None and decision["status"]=="unsupported",decision
                print("SAME_LAYOUT_PREEXISTING_COMPILE_REFUSAL",label,flush=True)
                continue
            assert all(o==observations[0] for o in observations),observations
            assert run("pemade",[cli,"--native","build",src,"-o",root/"PE"])[0]==0
            pe=root/"PE"/"internal"/"main.dll";assert pe.read_bytes()[:2]==b"MZ"
            assert run("pe",["dotnet",pe])==observations[0]
            data=json.loads(subprocess.check_output(["dotnet",reader,pe]))
            (evidence/"physical-pe.json").write_text(json.dumps(data,ensure_ascii=False))
            selected=[
                (m["Name"],i["Offset"],i["Arg"]) for m in data["Methods"] for i in m["IL"] if i["Op"]=="call" and ("FinalizeOrdinaryClass[" in str(i["Arg"]) or "FinalizeReflectedOrdinaryClass[" in str(i["Arg"]) or "ClassCellGuard[" in str(i["Arg"]))
            ]
            print("SAME_LAYOUT_ACTUAL_PE",label,selected,flush=True)
            decision,exe=native.build(cli,src,[],root/"out",evidence,env);assert exe is not None,decision
            row,streams=native.relocate(exe,root,evidence)
            assert row["failure"] is None and (row["exit"],*streams)==observations[0],(label,row,streams)
            print("SAME_LAYOUT_MOVED_ACTUAL",label,"CP equal",observations[0]==target,"CP",repr(target),"actual",repr(observations[0]),flush=True)

if __name__=="__main__":main()
