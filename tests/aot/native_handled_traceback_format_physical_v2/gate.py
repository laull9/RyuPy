"""原生真实匹配处理态 formatter：双CP及源删搬迁；保留未证finally/缺API边界。"""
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
                print("FORMAT_NEW_CP",case,tag,repr(c.stdout),flush=True)
            assert cp[0].stdout==cp[1].stdout,case
            print("FORMAT_NEW_CP_EQUAL",case,True,flush=True)
            def run(tag,cmd,e=env):
                row=native.run_process(cmd,root,e,evidence/tag,120,evidence,check=False)
                out,err=native.streams(evidence,tag)
                assert row["failure"] is None,(case,tag,row)
                print("FORMAT_NEW_NATIVE",case,tag,row["exit"],repr(out),repr(err),flush=True)
                return row["exit"],out,err
            observations=[run("default",[cli,"run",src])]
            for mode in ("0","1"):
                observations.append(run("pic"+mode,[cli,"--native","run",src],dict(env,RYUPY_PIC=mode)))
            if all(t[0]==1 and any(code in t[2] for code in (b"[E0100]",b"[E0101]",b"[E0102]")) for t in observations):
                result=run("pemade",[cli,"--native","build",src,"-o",root/"PE"])
                assert result[0]==1 and any(code in result[2] for code in (b"[E0100]",b"[E0101]",b"[E0102]"))
                decision,exe=native.build(cli,src,[],root/"out",evidence,env)
                assert exe is None and decision["status"]=="unsupported",decision
                print("FORMAT_NEW_COMPILE_REFUSAL",case,flush=True)
                raise AssertionError((case,"原已编译用例不应新拒绝"))
            assert all(x==observations[0] for x in observations),observations
            assert run("pemade",[cli,"--native","build",src,"-o",root/"PE"])[0]==0
            pe=root/"PE"/"internal"/"main.dll";assert pe.read_bytes()[:2]==b"MZ"
            assert run("pe",["dotnet",pe])==observations[0]
            data=json.loads(subprocess.check_output(["dotnet",reader,pe]))
            (evidence/"physical-pe.json").write_text(json.dumps(data,ensure_ascii=False))
            calls=[(m["Name"],i["Offset"],i["Arg"]) for m in data["Methods"] for i in m["IL"] if i["Op"]=="call" and relevant(i,("PyOps::TracebackReceive[","PyErrors::EnterHandler[","PyErrors::EnterHandlerGuard[","PyOps::TracebackHandled["))]
            assert calls,(case,"没有真实源码catch")
            print("FORMAT_NEW_PHYSICAL_RECEIVERS",case,calls,flush=True)
            if case=="limits":
                runtime=root/"PE"/"internal"/"RyuPy.Runtime.dll";assert runtime.read_bytes()[:2]==b"MZ"
                rt=json.loads(subprocess.check_output(["dotnet",reader,runtime]))
                names=("PyTracebackModule::Parts[","PyTraceback::FormatParts[","PyTraceback::FormatHandledParts[","PyTraceback::TrySnapshotHandledChain[","PyTraceback::AppendHandledChain[","PyBaseException::OwnsLegacyFrameStorage[","PyBaseException::get_Frames[","PyTraceback::AppendSingle[","PyTraceback::ReceiveException[","NativeTracebackState::EnterHandler[","PyTraceback::IsCurrentNativeFrame[","PyNativeFrame::TryLocationAt[")
                physical=[m for m in rt["Methods"] if any(name in m["Name"] for name in names)]
                assert len(physical)==len(names),[m["Name"] for m in physical]
                def has(method,*args):
                    matched=[m for m in physical if method in m["Name"]]
                    assert len(matched)==1,(method,matched)
                    for arg in args:
                        assert any(arg in str(i["Arg"]) for i in matched[0]["IL"]),(method,arg)
                has("PyTracebackModule::Parts[","FormatHandledParts[")
                has("PyTraceback::FormatHandledParts[","TrySnapshotHandledChain[","FormatParts[","AppendHandledChain[")
                has("PyTraceback::TrySnapshotHandledChain[","get_MatchedReceiver[","::Head:","ForeignObject","OwnsLegacyFrameStorage[","get_Frames[","get_Next[","get_Line[","TryLocationAt[")
                has("PyTraceback::AppendSingle[","get_Frames[","PyTraceProduct::Suppress[")
                has("PyTraceback::AppendHandledChain[","get_Item[","AppendSingle[0;0;4]")
                has("PyBaseException::OwnsLegacyFrameStorage[","::_legacyFrames:")
                identity=[m for m in physical if "PyBaseException::OwnsLegacyFrameStorage[" in m["Name"]][0]["IL"]
                print("FORMAT_REAL_LEGACY_IDENTITY_PE",identity,flush=True)
                code=[i for i in identity if i["Op"]!="nop"]
                # Release C# may lower ReferenceEquals to IL ceq. Verify actual two references,
                # nonempty branch to a zero return, and the single equality result.
                assert [i["Op"] for i in code[:2]]==["ldarg.1","ldlen"],code
                branch_index=2
                if code[branch_index]["Op"]=="conv.i4": branch_index+=1
                assert code[branch_index]["Op"] in ("brfalse","brfalse.s"),code
                rest=code[branch_index+1:]
                assert len(rest)==7 and [i["Op"] for i in rest[:3]]==["ldarg.0","ldfld","ldarg.1"],rest
                assert "::_legacyFrames:" in str(rest[1]["Arg"])
                assert rest[3]["Op"]=="ceq" or (rest[3]["Op"]=="call" and "ReferenceEquals[" in str(rest[3]["Arg"])),rest
                assert [i["Op"] for i in rest[4:]]==["ret","ldc.i4.0","ret"],rest
                assert code[branch_index]["Arg"]==rest[5]["Offset"],code
                has("PyBaseException::get_Frames[","::TraceProductBinding:","::_legacyFrames:")
                source=[m for m in physical if "PyTraceback::AppendHandledChain[" in m["Name"]][0]["IL"]
                assert not any("PyTraceProduct::Suppress" in str(i["Arg"]) for i in source)
                render=[index for index,i in enumerate(source) if "AppendSingle[0;0;4]" in str(i["Arg"])]
                assert len(render)==1 and any(i["Op"]=="ldc.i4.0" for i in source[max(0,render[0]-8):render[0]])
                assert any(i["Op"]=="newarr" and "PyStackFrame" in str(i["Arg"]) for m in physical if "PyBaseException::get_Frames[" in m["Name"] for i in m["IL"])
                has("PyTraceback::ReceiveException[","NativeFrameAt[","CompleteReceive[")
                has("NativeTracebackState::EnterHandler[","IsCurrentNativeFrame[")
                has("PyNativeFrame::TryLocationAt[","PyFunctionDefinition::Source[","CompiledCodeSource::","String::Equals[")
                # 同SDK、独立精确已验v15 runtime PE；逐实际解析指令比较旧ABI和普通帧热路径。
                base_rt=Path(os.environ["RYUPY_FORMAT_BASE_RUNTIME"]); assert base_rt.read_bytes()[:2]==b"MZ"
                base=json.loads(subprocess.check_output(["dotnet",reader,base_rt]))
                untouched=("PyTraceback::Format[","PyTraceback::Report[","PyTraceback::FormatSingle[",
                    "PyTraceback::FormatParts[","PyTraceback::AppendChain[","PyTraceback::AppendSingle[",
                    "PyTraceback::PushFrameCore[","PyTraceback::SetLine[","PyTraceback::PopTo[","PyBaseException::get_Frames[")
                same=[]
                for name in untouched:
                    old=[m for m in base["Methods"] if name in m["Name"]]
                    new=[m for m in rt["Methods"] if name in m["Name"]]
                    assert len(old)==len(new)==1,(name,len(old),len(new))
                    def resolved(method):
                        return [{k:v for k,v in i.items() if k!="Raw"} for i in method["IL"]]
                    # Raw metadata token numbers may move after adding internal methods; resolved operand identity must not.
                    assert old[0]["Name"]==new[0]["Name"] and resolved(old[0])==resolved(new[0]),(name,old,new)
                    same.append({"name":name,"old":old[0],"new":new[0]})
                (evidence/"physical-unchanged-v1-and-hot.json").write_text(json.dumps(same,ensure_ascii=False))
                print("FORMAT_REAL_OLD_V1_AND_HOT_PE_UNCHANGED",untouched,flush=True)
                (evidence/"physical-runtime-format.json").write_text(json.dumps(physical,ensure_ascii=False))
                for m in physical:
                    print("FORMAT_NEW_RUNTIME_PE",m["Name"],[(i["Offset"],i["Op"],i["Arg"]) for i in m["IL"] if relevant(i,("FormatParts","FormatHandledParts","TrySnapshotHandledChain","AppendSingle","Frames","NativeTraceback","NativeFrameAt","MarkSeen","Attach[","PyNativeTraceback","IsCurrentNativeFrame","CompleteReceive","TryLocationAt","get_Next","get_Line","get_MatchedReceiver","get_ForeignObject","get_Item","PyFunctionDefinition::Source","String::Equals"))],flush=True)
            decision,exe=native.build(cli,src,[],root/"out",evidence,env);assert exe is not None,decision
            row,streams=native.relocate(exe,root,evidence)
            assert row["failure"] is None and (row["exit"],*streams)==observations[0],(case,row,streams)
            print("FORMAT_NEW_MOVED",case,"cp312_match",observations[0]==(0,cp[0].stdout,b""),"cp39_match",observations[0]==(0,cp[1].stdout,b""),repr(observations[0]),flush=True)
            if case=="finally_known":
                # active finally仍原文本；匹配后的真实handler链才准入。
                assert observations[0]==(0,"during finally [('pending', 21), ('fail', 18)] [('<module>', 29), ('outer', 26), ('pending', 21), ('fail', 18)]\nmatched [('outer', 26), ('pending', 21), ('fail', 18)] [('outer', 26), ('pending', 21), ('fail', 18)]\n".encode(),b""),observations[0]
                assert observations[0][1].splitlines()[1]==cp[0].stdout.splitlines()[1]
                print("FORMAT_EXPLICIT_ACTIVE_FINALLY_BOUNDARY",case,flush=True)
            elif case=="finally":
                # 独立缺失sys.exc_info与终端旧报告不因formatter改变。
                assert observations[0]==(1,b"","Traceback (most recent call last):\n  File \"main.py\", line 29, in <module>\n  File \"main.py\", line 26, in outer\n  File \"main.py\", line 21, in pending\n  File \"main.py\", line 18, in fail\nValueError: pending\n\nDuring handling of the above exception, another exception occurred:\n\nTraceback (most recent call last):\n  File \"main.py\", line 29, in <module>\n  File \"main.py\", line 26, in outer\n  File \"main.py\", line 23, in pending\nAttributeError: module 'sys' has no attribute 'exc_info'\n".encode()),observations[0]
                print("FORMAT_EXISTING_SYS_API_BOUNDARY",case,flush=True)
            else:
                assert observations[0]==(0,cp[0].stdout,b""),(case,observations[0],cp[0].stdout)
    fails=[]
    for case in ("limits",):
        try:test(case)
        except Exception:
            traceback.print_exc()
            fails.append(case)
    print("FORMAT_NEW_DIAGNOSTIC_FAILURES",fails,flush=True)
    assert not fails

if __name__=="__main__":main()
