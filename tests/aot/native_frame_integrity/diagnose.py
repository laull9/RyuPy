"""Freeze actual CP frame coverage (including known missing/extra synthetic scopes); no runtime code changes."""
import json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native
def main():
    cli,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:4])
    assert sys.version_info[:3]==(3,12,13)
    assert subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1",PYTHONHASHSEED="0")
    tool=proof/"pe-tool";tool.mkdir(parents=True)
    audit=HERE.parents[1]/"validation/foreach_pe_audit"
    for f in ("PeAudit.csproj","Program.cs"):shutil.copyfile(audit/f,tool/f)
    subprocess.run(["dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin"],check=True,capture_output=True)
    reader=tool/"bin/PeAudit.dll"
    for name in ("class_body","local_class","comprehensions","typed","leaf_inline"):
        receipt=proof/name/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/(name+".py"),src)
            a,b=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert a.returncode==b.returncode==0 and not(a.stderr or b.stderr),(name,a,b)
            for tag,c in (("cp312",a),("cp39",b)): (receipt/(tag+".stdout")).write_bytes(c.stdout)
            print("CP_FRAME_COVERAGE",name,"equal",a.stdout==b.stdout,"cp39",repr(b.stdout),"cp312",repr(a.stdout),flush=True)
            variants=(("default",[]),("pure-leaf-experiment",["--experimental-leaf-inline"])) if name=="leaf_inline" else (("default",[]),)
            for variant,opts in variants:
                j=receipt/variant;j.mkdir()
                def run(tag,cmd,e):return native.run_process(cmd,root,e,j/tag,120,j,check=False)
                row=run("jit",[cli,*opts,"--native","run",src],env)
                out,err=native.streams(j,"jit")
                print("OLD_JIT",name,variant,row,repr(out),repr(err),flush=True)
                target=root/("PE-"+variant)
                made=run("pemade",[cli,*opts,"--native","build",src,"-o",target],env)
                bo,be=native.streams(j,"pemade")
                if row["exit"]!=0 or made["exit"]!=0:
                    # Preserve actual local-class/other pre-existing compile failure, never fake PE.
                    assert name=="local_class" and row["exit"]!=0 and made["exit"]!=0 and b"E0100" in err and b"E0100" in be,(name,row,made,err,be)
                    print("PREEXISTING_LOCAL_CLASS_COMPILE_REJECTION_NO_PE",repr(err),repr(be),flush=True)
                    continue
                assert row["failure"] is None and not err and made["failure"] is None,(name,row,made)
                if name=="leaf_inline": assert out==a.stdout==b.stdout,(name,variant,out,a.stdout,b.stdout)
                else: assert b"AttributeError module 'sys' has no attribute '_getframe'" in out,(name,out)
                pe=target/"internal"/"main.dll";assert pe.read_bytes()[:2]==b"MZ"
                row=run("pe",["dotnet",pe],env)
                assert row["exit"]==0 and native.streams(j,"pe")== (out,err),(name,variant,row)
                data=json.loads(subprocess.check_output(["dotnet",reader,pe]))
                (j/"physical-pe.json").write_text(json.dumps(data,ensure_ascii=False))
                hits=[]
                for m in data["Methods"]:
                    il=m["IL"]
                    calls=[(i["Offset"],i["Op"],i["Arg"]) for i in il if "PyTraceback::PushFrame" in str(i["Arg"]) or "PyTraceback::PopTo" in str(i["Arg"]) or "PyTraceback::CheckDepth" in str(i["Arg"]) or "PyOps::MakeClass" in str(i["Arg"]) or "PyOps::Prepare" in str(i["Arg"]) and "Class" in str(i["Arg"])]
                    if calls:
                        hits.append((m["Name"],calls))
                    if any(i["Op"]=="ldstr" and i["Arg"] in ("Demo","Local","class body","local body","list","dict","set","genexpr","pure_leaf","typed_observable","observed","<listcomp>","<dictcomp>","<setcomp>","<genexpr>") for i in il):
                        print("PHYSICAL_METHOD",name,variant,m["Name"],[(i["Offset"],i["Op"],i["Arg"]) for i in il],flush=True)
                print("PHYSICAL_TRACE_CALLS",name,variant,hits,flush=True)
                if name=="leaf_inline":
                    checks=[item for _,calls in hits for item in calls if "PyTraceback::CheckDepth" in str(item[2])]
                    assert bool(checks)==(variant=="pure-leaf-experiment"),(variant,checks)
            if name!="leaf_inline":
                # A successful PE only establishes old physical scope behavior. The prior frame
                # diagnosis already froze actual OneFile failure; for these extra shapes prove
                # the same old output in real OneFile when the source compiled.
                if name=="local_class" and not (root/"PE-default"/"internal"/"main.dll").is_file():
                    continue
                build,exe=native.build(cli,src,[],root/"out",receipt,env)
                assert exe is not None,(name,build)
                row,streams=native.relocate(exe,root,receipt);assert row["exit"]==0 and not streams[1],(name,row,streams)
                assert b"AttributeError module 'sys' has no attribute '_getframe'" in streams[0],(name,streams)
    print("FRAME_COMPLETENESS_SOURCE_AND_PE_DIAGNOSIS_ONLY",flush=True)
if __name__=="__main__":main()
