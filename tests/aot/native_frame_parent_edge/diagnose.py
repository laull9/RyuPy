"""A native synthetic stdlib callback may omit a CP Python frame even when all visible active sources are ordinary."""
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
    proof.mkdir()
    tool=proof/"pe-tool";tool.mkdir()
    reader_source=HERE.parents[1]/"validation/foreach_pe_audit"
    for name in ("PeAudit.csproj","Program.cs"):shutil.copyfile(reader_source/name,tool/name)
    subprocess.run(["dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin"],check=True,capture_output=True)
    reader=tool/"bin/PeAudit.dll"
    receipt=proof/"evidence";receipt.mkdir()
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);src=root/"entry.py"
        for name in ("entry.py","model.py"):shutil.copyfile(HERE/name,root/name)
        a,b=[subprocess.run([exe,"-BS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
        assert a.returncode==b.returncode==0 and not(a.stderr or b.stderr) and a.stdout==b.stdout,(a,b)
        assert b"post parent __post_init__ __init__ frame_runner" in a.stdout and b"'trace_runner', '__init__', '__post_init__'" in a.stdout,a.stdout
        for tag,result in (("cp312",a),("cp39",b)): (receipt/(tag+".stdout")).write_bytes(result.stdout)
        print("REAL_CP_PARENT_AND_EXCEPTION_CHAIN",repr(a.stdout),flush=True)
        def run(tag,cmd):return native.run_process(cmd,root,env,receipt/tag,120,receipt,check=False)
        native_outputs=[]
        for tag,cmd in [("default",[cli,"run",src]),("native",[cli,"--native","run",src])]:
            row=run(tag,cmd);out,err=native.streams(receipt,tag)
            print("REAL_NATIVE_PARENT_AND_EXCEPTION_CHAIN",tag,row,repr(out),repr(err),flush=True)
            assert row["exit"]==0 and row["failure"] is None and not err and b"actual traceback" in out and b"AttributeError module 'sys' has no attribute '_getframe'" in out,(tag,row,out,err)
            native_outputs.append(out)
        row=run("pemade",[cli,"--native","build",src,"-o",root/"PE"])
        assert row["exit"]==0 and row["failure"] is None,(row,native.streams(receipt,"pemade"))
        pe=root/"PE"/"internal"/"entry.dll"
        assert pe.read_bytes()[:2]==b"MZ"
        row=run("pe",["dotnet",pe]);out,err=native.streams(receipt,"pe")
        assert row["exit"]==0 and not err and out==native_outputs[0]==native_outputs[1]
        image=json.loads(subprocess.check_output(["dotnet",reader,pe]))
        (receipt/"physical-pe.json").write_text(json.dumps(image,ensure_ascii=False))
        for m in image["Methods"]:
            trace=[(i["Offset"],i["Op"],i["Arg"]) for i in m["IL"] if "PyTraceback::PushFrame" in str(i["Arg"]) or "PyTraceback::PopTo" in str(i["Arg"])]
            if trace: print("PHYSICAL_TRACE_HOOKS",m["Name"],trace,flush=True)
        build,exe=native.build(cli,src,[],root/"out",receipt,env)
        assert exe is not None,(build,exe)
        row,streams=native.relocate(exe,root,receipt)
        assert row["exit"]==0 and streams==(out,err),(row,streams)
        expected=a.stdout.splitlines()[-1];actual=out.splitlines()[-1]
        print("ACTUAL_TRACE_EDGE", "equal" if actual==expected else "different",repr(expected),repr(actual),flush=True)
        print("NO_PRODUCT_OR_PACKAGE_COMPATIBILITY_CLAIM",flush=True)
if __name__=="__main__":main()
