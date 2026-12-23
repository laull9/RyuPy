"""Actual class-body traceback, failure/publication and real old PE diagnosis only."""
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
    tool=proof/"tool";tool.mkdir(parents=True)
    audit=HERE.parents[1]/"validation/foreach_pe_audit"
    for f in ("PeAudit.csproj","Program.cs"):shutil.copyfile(audit/f,tool/f)
    subprocess.run(["dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin"],check=True,capture_output=True)
    reader=tool/"bin/PeAudit.dll"
    expected={"direct":b"'Direct'","callback_binding":b"'Saved'","callback_unique":b"'Callback'","prior_value":b"'Saved'","local_retry":b"'Repeat'","with_capture":b"'Suppressed'"}
    compiled=[]
    for name in ("direct","callback_binding","callback_unique","prior_value","visibility","bare_self","local_retry","base_failure","decorator_failure","inner_caught","with_capture"):
        receipt=proof/name/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/(name+".py"),src)
            a,b=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert a.returncode==b.returncode==0 and not(a.stderr or b.stderr),(name,a,b)
            for tag,c in (("cp312",a),("cp39",b)): (receipt/(tag+".stdout")).write_bytes(c.stdout)
            print("CP_CLASS_TRACE",name,"equal",a.stdout==b.stdout,"cp39",repr(b.stdout),"cp312",repr(a.stdout),flush=True)
            if name in expected: assert expected[name] in a.stdout and expected[name] in b.stdout,(name,a.stdout,b.stdout)
            if name=="direct": assert b"unpublished" in a.stdout and b"unpublished" in b.stdout
            if name=="callback_binding": assert b"previous identity True 41" in a.stdout and b"previous identity True 41" in b.stdout
            if name=="callback_unique": assert b"unpublished" in a.stdout and b"unpublished" in b.stdout
            if name=="prior_value": assert b"previous identity True str" in a.stdout and b"previous identity True str" in b.stdout
            if name=="visibility": assert b"\x27unbound\x27" in a.stdout and b"\x27unbound\x27" in b.stdout
            if name=="bare_self": assert b"class body unbound" in a.stdout and b"after unbound" in a.stdout and b"class body unbound" in b.stdout and b"after unbound" in b.stdout
            if name=="local_retry": assert b"class identity True True True" in a.stdout and b"class identity True True True" in b.stdout
            if name=="with_capture": assert b"exit True" in a.stdout and b"unpublished" in a.stdout and b"exit True" in b.stdout and b"unpublished" in b.stdout
            def run(tag,cmd):return native.run_process(cmd,root,env,receipt/tag,120,receipt,check=False)
            outputs=[]
            bad=False
            for tag,cmd in [("default",[cli,"run",src]),("native",[cli,"--native","run",src])]:
                row=run(tag,cmd);out,err=native.streams(receipt,tag)
                print("OLD_CLASS_TRACE",name,tag,row,repr(out),repr(err),flush=True)
                if row["exit"]!=0:
                    assert any(code in err for code in (b"E0100",b"E0101",b"E0102")),(name,tag,row,out,err)
                    bad=True
                else:
                    assert row["failure"] is None and not err,(name,tag,row,out,err)
                    outputs.append(out)
            made=run("pemade",[cli,"--native","build",src,"-o",root/"PE"])
            mo,me=native.streams(receipt,"pemade")
            if bad or made["exit"]!=0:
                assert bad and made["exit"]!=0 and any(code in me for code in (b"E0100",b"E0101",b"E0102")),(name,made,mo,me)
                print("PREEXISTING_COMPILE_REJECTION_NO_PE",name,repr(me),flush=True)
                continue
            assert len(outputs)==2 and outputs[0]==outputs[1]
            compiled.append(name)
            pe=root/"PE"/"internal"/"main.dll";assert pe.read_bytes()[:2]==b"MZ"
            row=run("pe",["dotnet",pe]);out,err=native.streams(receipt,"pe")
            assert row["exit"]==0 and not err and out==outputs[0],(name,row,out,err)
            data=json.loads(subprocess.check_output(["dotnet",reader,pe]))
            (receipt/"physical-pe.json").write_text(json.dumps(data,ensure_ascii=False))
            for m in data["Methods"]:
                il=m["IL"]
                calls=[(i["Offset"],i["Op"],i["Arg"]) for i in il if i["Op"] in ("call","callvirt") and any(key in str(i["Arg"]) for key in ("PyTraceback::PushFrame","PyTraceback::PopTo","PyTraceback::SetLine","TracebackReceive[","PyOps::MakeClass","PyLexicalClassFactory::Prepare","PyLexicalClassFactory::Finish","FinalizeOrdinaryClass","PyOps::Prepare"))]
                if calls:
                    print("PHYSICAL_CLASS_TRACE",name,m["Name"],calls,flush=True)
                if any(i["Op"]=="ldstr" and i["Arg"] in ("Direct","Saved","Callback","Future","DirectSelf","Repeat","Before","After","Good","Suppressed") for i in il):
                    print("PHYSICAL_CLASS_BODY_METHOD",name,m["Name"],[(i["Offset"],i["Op"],i["Arg"]) for i in il],flush=True)
            build,exe=native.build(cli,src,[],root/"out",receipt,env);assert exe is not None,(name,build)
            row,streams=native.relocate(exe,root,receipt)
            assert row["exit"]==0 and streams==(out,err),(name,row,streams)
            print("OLD_ACTUAL_TRACE",name,"cp312_match",out==a.stdout,"cp39_match",out==b.stdout,repr(out),flush=True)
    print("CLASS_BODY_DIAGNOSIS_ONLY_COMPILED",compiled,flush=True)
if __name__=="__main__":main()
