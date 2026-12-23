"""显式普通根类命名冷生命周期的版本化真实 CLI/PE/OneFile 对照；默认不晋升。"""
import os,shutil,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import run_projects_onefile as native

def main():
    cli,cp39,proof=map(lambda p:Path(p).resolve(),sys.argv[1:4]);mode=sys.argv[4];named=mode=="named"
    assert mode in ("old","default","named")
    assert sys.version_info[:3]==(3,12,13) and subprocess.check_output([cp39,"-V"]).strip()==b"Python 3.9.25"
    env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR") if k in os.environ}
    env.update(LC_ALL="C.UTF-8",NO_COLOR="1")
    failure_cases=("failure","bad_notes","override_note")
    rejected=("refuse","mixed","mixed_property","cell_guard")
    for name in ("main","mutation",*failure_cases,"control","literal","ordinary_property",*rejected):
        receipt=proof/name/"evidence";receipt.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"main.py";shutil.copyfile(HERE/(name+".py"),src)
            a,b=[subprocess.run([exe,"-IBS",src],cwd=root,env=env,capture_output=True) for exe in (sys.executable,cp39)]
            assert a.returncode==b.returncode==0 and not(a.stderr or b.stderr)
            for tag,obj in (("cp312",a),("cp39",b)): (receipt/(tag+".stdout")).write_bytes(obj.stdout)
            if name in failure_cases:
                assert b"RuntimeError" in b.stdout and a.stdout!=b.stdout,(name,a.stdout,b.stdout)
                print(name,"CP3.9 真实包装异常，与3.12 note 协议分列",flush=True)
            elif name=="mixed_property":
                assert b"property of 'Owner' object has no setter" in a.stdout and b"property 'alias' of 'Owner' object has no setter" in a.stdout
                assert b"can't set attribute" in b.stdout and a.stdout!=b.stdout
                print(name,"CP3.12 native property 自身命名先后明确，3.9文案不同",flush=True)
            else: assert a.stdout==b.stdout,(name,a.stdout,b.stdout)
            def check(tag,row,streams):
                out,err=streams
                assert row["failure"] is None,(tag,row)
                if named and name in rejected:
                    reason={
                        "refuse":b"ordinary __set_name__ requires a local compiled descriptor function",
                        "mixed":b"ordinary __set_name__ cannot mix unverified descriptor or slot layouts",
                        "mixed_property":b"ordinary __set_name__ cannot mix unverified descriptor or slot layouts",
                        "cell_guard":b"name '__class__' is not defined",
                    }[name]
                    assert row["exit"]==1 and not out and reason in err,(name,tag,row,out,err)
                elif not named and name=="cell_guard":
                    assert row["exit"]==1 and not out and b"name '__class__' is not defined" in err,(tag,out,err)
                elif not named and name not in ("control","literal","ordinary_property"):
                    old_mark={"main":b"('body', 'Owner')","mutation":b"[]","failure":b"binding False []","bad_notes":b"old False 5","override_note":b"False","refuse":b"[]","mixed":b"[] 4","mixed_property":b"during []"}[name]
                    assert row["exit"]==0 and not err and out!=a.stdout and old_mark in out,(name,tag,row,out,err,a.stdout)
                else: assert (row["exit"],out,err)==(0,a.stdout,b""),(name,tag,row,out,err,a.stdout)
            def run(tag,cmd,e):return native.run_process(cmd,root,e,receipt/tag,120,receipt,check=False)
            for tag,cmd,e in [("cli",[cli,"run",src],env)]+[("pic"+m,[cli,"--native","run",src],dict(env,RYUPY_PIC=m)) for m in ("0","1")]:
                row=run(tag,cmd,e);check(tag,row,native.streams(receipt,tag))
            row=run("pemade",[cli,"--native","build",src,"-o",root/"PE"],env)
            pe=root/"PE"/"internal"/"main.dll"
            assert row["failure"] is None and row["exit"]==0 and pe.read_bytes()[:2]==b"MZ"
            row=run("pe",[shutil.which("dotnet"),pe],env);check("PE",row,native.streams(receipt,"pe"))
            build,exe=native.build(cli,src,[],root/"out",receipt,env)
            assert exe is not None,(name,build)
            row,streams=native.relocate(exe,root,receipt);check("OneFile",row,streams)
            label="明确拒绝" if named and name in rejected else "CP3.12/双PIC/PE/删源OneFile对齐" if named or name in ("control","literal","ordinary_property") else "旧路径保持"
            print(mode,name,label,len(a.stdout),"字节",flush=True)
if __name__=="__main__":main()
