"""Fresh default compiler: layout-only fixtures, dual CP outputs and relocated Linux x64 ILC receipts."""
import sys, os, runpy, shutil, subprocess, hashlib, importlib.util
from pathlib import Path
repo,root,runtime=map(lambda s:Path(s).resolve(strict=True),sys.argv[1:])
proof=root/"results/independent"
proof.mkdir()
spec=importlib.util.spec_from_file_location("native_proof",repo/"tests/validation/native/frozen_disjoint/aot.py")
helper=importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)
cli=root/"results/cargo-target/debug/ryupy"
denied=helper.DENY
def process(args,cwd,env=None):
    return subprocess.run(args,cwd=cwd,capture_output=True,timeout=1500,env=env)
def positive(label,source,extra=None):
    stage=root/(label+"-stage")
    stage.mkdir()
    local=stage/"entry.py"
    shutil.copy2(source,local)
    if extra: shutil.copy2(extra,stage/extra.name)
    files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in stage.iterdir()}
    if extra: assert files["coreviews.py"]=="42eea4ba93955415ca3941419173a1fb861012e3cbe9de953f22446990b96de1"
    launch="import sys; assert sys.version_info[:3]==tuple(map(int,sys.argv[1].split('.'))); sys.path.insert(0,'.'); exec(compile(open('entry.py','rb').read(),'entry.py','exec'))"
    expected=None
    for v,d in (("3.9.25","cp39"),("3.12.13","cp")):
        p=process([root/d/"bin/python","-IBS","-c",launch,v],stage)
        assert p.returncode==0 and p.stdout and not p.stderr,(label,v,p.stderr)
        if expected is None: expected=p.stdout
        else: assert p.stdout==expected,(label,v)
    (proof/(label+".cp")).write_bytes(expected)
    p=process([cli,"--native","run",local],stage)
    (proof/(label+".jit")).write_bytes(p.stdout)
    (proof/(label+".jit.stderr")).write_bytes(p.stderr)
    (proof/(label+".jit.status")).write_text(str(p.returncode))
    if p.returncode==0: assert p.stdout==expected and not p.stderr,label
    # JIT was not widened. An explicit Unsupported is not a new pass.
    else: assert p.returncode==1 and p.stderr,(label,p.returncode)
    out=stage/"out"
    p=process([cli,"--native","build",local,"--onefile","-o",out],stage)
    (proof/(label+".build.stderr")).write_bytes(p.stderr)
    assert p.returncode==0,(label,p.stderr[-2400:])
    helper.STEM="entry"
    d=proof/label;d.mkdir()
    exe=helper.inspect(out,"onefile",p.stderr,runtime,{"__main__","coreviews"} if extra else {"__main__"},d)
    target=root/(label+"-moved");exe.parent.rename(target)
    assert all(hashlib.sha256((stage/k).read_bytes()).hexdigest()==v for k,v in files.items())
    shutil.rmtree(stage)
    assert not stage.exists() and list(target.iterdir())==[target/"entry"]
    empty=root/(label+"-empty");empty.mkdir()
    p=process([target/"entry"],empty,dict(HOME=str(empty),TMPDIR=str(empty),PATH="",PYTHONHOME="/absent",PYTHONPATH="/absent",DOTNET_ROOT="/absent",LC_ALL="C.UTF-8"))
    assert p.returncode==0 and p.stdout==expected and not p.stderr and not list(empty.iterdir()),(label,p.returncode,p.stderr)
    (proof/(label+".onefile")).write_bytes(p.stdout)
    trace=helper.loader(target/"entry",(expected,b""))
    assert not any(x in trace.lower() for x in denied)
    programs=[l.split(b"transferring control: ",1)[1].strip() for l in trace.splitlines() if b"transferring control: " in l]
    assert len(programs)==2 and sum(b"/ryupy-onefile-" in p and p.endswith(b"/entry") for p in programs)==1,programs
    (d/"loader.log").write_bytes(trace)
    print("DEFAULT_VIEW_LAYOUT_ONEFILE",label,hashlib.sha256(expected).hexdigest(),flush=True)
positive("generic",repo/"tests/aot/ordinary_mi/views.py")
[core]=(root/"results/inputs/networkx-3.3").glob("*/networkx/classes/coreviews.py")
positive("original-module",repo/"tests/aot/ordinary_mi/coreviews_entry.py",core)
