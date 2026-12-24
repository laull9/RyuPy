"""旧 v15 traceback.format_exc/print_exc 的实际传播链与legacy文本诊断；不改产品。"""
import json,os,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native

def relevant(i, names):
    return any(name in str(i["Arg"]) for name in names)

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
            assert all(c.returncode==0 and not c.stderr for c in cp),(case,cp)
            for tag,c in zip(("cp312","cp39"),cp):
                (evidence/(tag+".stdout")).write_bytes(c.stdout)
                print("FORMAT_OLD_CP",case,tag,repr(c.stdout),flush=True)
            print("FORMAT_OLD_CP_EQUAL",case,cp[0].stdout==cp[1].stdout,flush=True)
            def run(tag,cmd,e=env):
                row=native.run_process(cmd,root,e,evidence/tag,120,evidence,check=False)
                out,err=native.streams(evidence,tag)
                assert row["failure"] is None,(case,tag,row)
                print("FORMAT_OLD_NATIVE",case,tag,row["exit"],repr(out),repr(err),flush=True)
                return row["exit"],out,err
            observations=[run("default",[cli,"run",src])]
            for mode in ("0","1"):
                observations.append(run("pic"+mode,[cli,"--native","run",src],dict(env,RYUPY_PIC=mode)))
            if all(t[0]==1 and any(code in t[2] for code in (b"[E0100]",b"[E0101]",b"[E0102]")) for t in observations):
                result=run("pemade",[cli,"--native","build",src,"-o",root/"PE"])
                assert result[0]==1 and any(code in result[2] for code in (b"[E0100]",b"[E0101]",b"[E0102]"))
                decision,exe=native.build(cli,src,[],root/"out",evidence,env)
                assert exe is None and decision["status"]=="unsupported",decision
                print("FORMAT_OLD_COMPILE_REFUSAL",case,flush=True)
                return
            assert all(x==observations[0] for x in observations),observations
            assert run("pemade",[cli,"--native","build",src,"-o",root/"PE"])[0]==0
            pe=root/"PE"/"internal"/"main.dll";assert pe.read_bytes()[:2]==b"MZ"
            assert run("pe",["dotnet",pe])==observations[0]
            data=json.loads(subprocess.check_output(["dotnet",reader,pe]))
            (evidence/"physical-pe.json").write_text(json.dumps(data,ensure_ascii=False))
            calls=[(m["Name"],i["Offset"],i["Arg"]) for m in data["Methods"] for i in m["IL"] if i["Op"]=="call" and relevant(i,("PyOps::TracebackReceive[","PyErrors::EnterHandler[","PyErrors::EnterHandlerGuard[","PyOps::TracebackHandled["))]
            assert calls,(case,"没有真实源码catch")
            print("FORMAT_OLD_PHYSICAL_RECEIVERS",case,calls,flush=True)
            if case=="limits":
                runtime=root/"PE"/"internal"/"RyuPy.Runtime.dll";assert runtime.read_bytes()[:2]==b"MZ"
                rt=json.loads(subprocess.check_output(["dotnet",reader,runtime]))
                names=("PyTracebackModule::Parts[","PyTraceback::FormatParts[","PyTraceback::AppendSingle[","PyTraceback::ReceiveException[")
                physical=[m for m in rt["Methods"] if any(name in m["Name"] for name in names)]
                assert len(physical)==4,[m["Name"] for m in physical]
                (evidence/"physical-runtime-format.json").write_text(json.dumps(physical,ensure_ascii=False))
                for m in physical:
                    print("FORMAT_OLD_RUNTIME_PE",m["Name"],[(i["Offset"],i["Op"],i["Arg"]) for i in m["IL"] if relevant(i,("FormatParts","AppendSingle","Frames","NativeTraceback","NativeFrameAt","MarkSeen","Attach[","PyNativeTraceback"))],flush=True)
            decision,exe=native.build(cli,src,[],root/"out",evidence,env);assert exe is not None,decision
            row,streams=native.relocate(exe,root,evidence)
            assert row["failure"] is None and (row["exit"],*streams)==observations[0],(case,row,streams)
            print("FORMAT_OLD_MOVED",case,"cp312_match",observations[0]==(0,cp[0].stdout,b""),"cp39_match",observations[0]==(0,cp[1].stdout,b""),repr(observations[0]),flush=True)
    fails=[]
    for case in ("limits","writer","chain","reraise","class_callback","finally"):
        try:test(case)
        except Exception:
            traceback.print_exc()
            fails.append(case)
    print("FORMAT_OLD_DIAGNOSTIC_FAILURES",fails,flush=True)
    assert not fails

if __name__=="__main__":main()
