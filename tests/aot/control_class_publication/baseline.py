"""Actual old ordinary control-block class publication, callback/default, repeated site and scope controls."""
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
    compiled=[]
    for name in ("success_default","prior_identity","prior_identity_reverse","loop_repeat","cell_control","family_control","typed_control","direct_control","metadata_control"):
        receipt=proof/name/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/(name+".py"),src)
            a,b=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert a.returncode==b.returncode==0 and not(a.stderr or b.stderr) and a.stdout==b.stdout,(name,a,b)
            for tag,c in (("cp312",a),("cp39",b)): (receipt/(tag+".stdout")).write_bytes(c.stdout)
            print("CP_PUBLICATION",name,repr(a.stdout),flush=True)
            def run(tag,cmd):return native.run_process(cmd,root,env,receipt/tag,120,receipt,check=False)
            outputs=[]
            bad=False
            for tag,cmd in [("default",[cli,"run",src]),("jit-native",[cli,"--native","run",src])]:
                row=run(tag,cmd);out,err=native.streams(receipt,tag)
                print("OLD_PUBLICATION",name,tag,row,repr(out),repr(err),flush=True)
                assert row["failure"] is None,(name,tag,row,out,err)
                if row["exit"]!=0 and any(code in err for code in (b"E0100",b"E0101",b"E0102")):
                    bad=True
                else:
                    outputs.append((row["exit"],out,err))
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
            assert row["failure"] is None and (row["exit"],out,err)==outputs[0],(name,row,out,err)
            data=json.loads(subprocess.check_output(["dotnet",reader,pe]))
            (receipt/"physical-pe.json").write_text(json.dumps(data,ensure_ascii=False))
            for m in data["Methods"]:
                il=m["IL"]
                if any(i["Op"]=="ldstr" and i["Arg"] in ("Future","Saved","Again","Cell","Root","Derived","Candidate") for i in il):
                    print("PHYSICAL_PUBLICATION",name,m["Name"],[(i["Offset"],i["Op"],i["Arg"]) for i in il],flush=True)
            build,exe=native.build(cli,src,[],root/"out",receipt,env);assert exe is not None,(name,build)
            row,streams=native.relocate(exe,root,receipt)
            assert row["failure"] is None and (row["exit"],*streams)==outputs[0],(name,row,streams)
            print("OLD_ACTUAL_PUBLICATION",name,"match",outputs[0]==(0,a.stdout,b""),row["exit"],repr(out),repr(err),flush=True)
    print("ORDINARY_PUBLICATION_DIAGNOSIS_ONLY_COMPILED",compiled,flush=True)
if __name__=="__main__":main()
