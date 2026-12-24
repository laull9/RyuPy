"""显式 frozen-forward 实际来源边界：原真代码模板与新增独立控制类，不授予新发布合同。"""
import hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import run_projects_onefile as native
from benchlib.artifact import verified_native

ORIGIN = HERE.parent / "frozen_forward"
APPEND = '''
def forward_peek():
    try:
        return type(ForwardMarker).__name__
    except NameError:
        return "unbound"

if True:
    class ForwardMarker:
        during = forward_peek()
print("forward class", ForwardMarker.during)
'''


def norm(data):
    return {
        r["Name"]:[r["Signature"],r["MaxStack"],r["InitLocals"],r["Locals"],r["EH"],[(i["Offset"],i["Op"],i["Arg"]) for i in r["IL"]]]
        for r in data["Methods"]
    }


def inspect_actual(data):
    return [
        (m["Name"],i["Offset"],i["Arg"])
        for m in data["Methods"] for i in m["IL"]
        if i["Op"]=="call" and "PyOps::RegisterForwardSignature[" in str(i["Arg"])
    ]


def main():
    old,new,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:5])
    assert sys.version_info[:3]==(3,12,13) and subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    tool=proof/"tool";tool.mkdir(parents=True)
    base=HERE.parents[1]/"validation/foreach_pe_audit"
    for f in ("PeAudit.csproj","Program.cs"):shutil.copyfile(base/f,tool/f)
    subprocess.run(["dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin"],check=True,capture_output=True)
    reader=tool/"bin/PeAudit.dll"
    for variant in ("original","control_class"):
        evidence=proof/variant/"evidence";evidence.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for f in ("dispatch.py","sample.py","bank.json"):shutil.copyfile(ORIGIN/f,root/f)
            dispatch=root/"dispatch.py";bank=root/"bank.json";src=root/"sample.py"
            raw=dispatch.read_bytes()
            request=json.loads(bank.read_text())
            assert hashlib.sha256(raw).hexdigest()==request["source_sha256"]
            if variant=="control_class":
                dispatch.write_bytes(raw+APPEND.encode())
                request["source_sha256"]=hashlib.sha256(dispatch.read_bytes()).hexdigest()
                bank.write_text(json.dumps(request))
                assert dispatch.read_bytes().startswith(raw)
            for key,token in (("compile_offset",b"compile("),("exec_offset",b"exec("),("merge_offset",b"func.__globals__.update(")):
                assert dispatch.read_bytes()[request[key]:].startswith(token),(key,request[key])
            print("FORWARD_ACTUAL_ORIGIN",variant,request["source_sha256"],request["compile_offset"],request["exec_offset"],request["merge_offset"],flush=True)
            cp=[subprocess.run([exe,"-BS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert all(c.returncode==0 and not c.stderr for c in cp),cp
            for tag,c in zip(("cp312","cp39"),cp):
                (evidence/(tag+".stdout")).write_bytes(c.stdout)
                print("FORWARD_CP",variant,tag,repr(c.stdout),flush=True)
            def cmd(cli,*args):
                return [cli,"--native","--frozen-forward-plan",bank,*args]
            def run(tag,command,timeout=120):
                row=native.run_process(command,root,env,evidence/tag,timeout,evidence,check=False)
                out,err=native.streams(evidence,tag)
                assert row["failure"] is None,(variant,tag,row)
                print("FORWARD_NATIVE",variant,tag,row["exit"],repr(out),repr(err),flush=True)
                return row["exit"],out,err
            old_result=run("old",cmd(old,"run",src))
            new_result=run("new",cmd(new,"run",src))
            if variant=="control_class" and old_result[0] and b"[E0100]" in old_result[2]:
                assert new_result[0] and b"[E0100]" in new_result[2]
                print("FORWARD_OLD_CONTROL_CLASS_REFUSAL",flush=True)
                continue
            assert old_result==new_result and new_result[0]==0 and not new_result[2],(variant,old_result,new_result)
            if variant=="original":
                assert new_result[1]==cp[0].stdout
            else:
                assert cp[0].stdout.startswith(b"forward class unbound\n")
                assert new_result[1].splitlines()[0]==old_result[1].splitlines()[0]
            methods={}
            for tag,cli in (("old",old),("new",new)):
                out=root/(tag+"PE")
                assert run(tag+"build",cmd(cli,"build",src,"-o",out))[0]==0
                pe=out/"internal"/"sample.dll";assert pe.read_bytes()[:2]==b"MZ"
                actual=run(tag+"pe",["dotnet",pe]);assert actual==new_result
                data=json.loads(subprocess.check_output(["dotnet",reader,pe]))
                (evidence/(tag+"-pe.json")).write_text(json.dumps(data,ensure_ascii=False))
                refs=inspect_actual(data)
                assert len(refs)==1,refs
                print("FORWARD_PHYSICAL_REGISTRATION",variant,tag,refs,flush=True)
                methods[tag]=norm(data)
            assert methods["new"]==methods["old"],variant
            # 错误来源摘要不能获得已有显式计划权限。
            good=bank.read_bytes()
            invalid=dict(request,source_sha256="0"*64)
            bank.write_text(json.dumps(invalid))
            for tag,cli in (("old",old),("new",new)):
                bad=run(tag+"bad",cmd(cli,"run",src))
                assert bad[0]==1 and b"frozen-forward owner digest mismatch" in bad[2],bad
            bank.write_bytes(good)
            dest=root/"out"
            status,out,err=run("onefile-build",cmd(new,"build",src,"--onefile","-o",dest),900)
            assert status==0,(out,err)
            exe=verified_native(dest,SimpleNamespace(name="sample"),err,mode="onefile")
            row,streams=native.relocate(exe,root,evidence)
            assert row["failure"] is None and (row["exit"],*streams)==new_result,(variant,row,streams)
            print("FORWARD_PRESERVED_ACTUAL",variant,"cp39_same",cp[0].stdout==cp[1].stdout,"new_cp312_same",new_result[1]==cp[0].stdout,"old_new_PE_equal",True,flush=True)


if __name__=="__main__":main()
