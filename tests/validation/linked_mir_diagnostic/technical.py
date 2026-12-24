"""私有新报告的实际 CLI 技术门；不执行用户源码，不输出诊断正文。"""
from pathlib import Path as P
import os,sys,subprocess as sp,hashlib,json,shutil
root=P(os.environ["WORKROOT"]);source=root/"source_PRIVATE_PATH_SENTINEL";source.mkdir()
reportdir=root/"reports";reportdir.mkdir(mode=0o700)
output=root/"out";repo=P(os.environ["GITHUB_WORKSPACE"])/"candidate"
cli=repo/"target/release/ryupy"
entry=source/"entry_PRIVATE_MODULE_SENTINEL.py"
entry.write_text('from helper_PRIVATE_IDENTIFIER_SENTINEL import f\nprint(f(7))\n',encoding="utf-8")
helper=source/"helper_PRIVATE_IDENTIFIER_SENTINEL.py"
helper.write_text('def f(x):\n    secret = "PRIVATE_LITERAL_SENTINEL_8c5b2"\n    if x > 0:\n        return x + len(secret)\n    return x\n',encoding="utf-8")
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHONPATH","PYTHONHOME","RYUPY_","LD_DEBUG","DOTNET_EventPipe"))}
env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONHASHSEED="0",NO_COLOR="1")
def run(args,cwd=source,e=env,timeout=180):return sp.run(list(map(str,args)),cwd=cwd,env=e,capture_output=True,timeout=timeout)
def trip(r):return r.returncode,r.stdout,r.stderr
def sha(p):return hashlib.sha256(P(p).read_bytes()).hexdigest()
def fail(path,*args):
    r=run([cli,"--native","build",entry,"-o",output,"--diagnostic-linked-mir",path,*args])
    assert r.returncode!=0,(path,r.stdout,r.stderr)
    return hashlib.sha256(r.stderr).hexdigest()
# Existing target, existing symlink, parent symlink, public parent, source/output ancestry and relative path.
existing=reportdir/"existing";existing.write_bytes(b"old")
assert fail(existing) and existing.read_bytes()==b"old"
link=reportdir/"link";link.symlink_to(existing)
assert fail(link) and link.is_symlink() and existing.read_bytes()==b"old"
alias=root/"linked-parent";alias.symlink_to(reportdir,target_is_directory=True)
assert fail(alias/"new") and not (reportdir/"new").exists()
public=root/"public";public.mkdir(mode=0o755)
assert fail(public/"report") and not (public/"report").exists()
assert fail(source/"report") and not (source/"report").exists()
output.mkdir(mode=0o700)
assert fail(output/"report") and not (output/"report").exists()
assert fail("relative-report") and not (source/"relative-report").exists()
fresh=reportdir/"bad-mode"
for args in (["--native","dump",entry],["--native","run",entry],["build",entry],["--native","build",entry,"--onefile"]):
    r=run([cli,*args,"--diagnostic-linked-mir",fresh]);assert r.returncode!=0 and not fresh.exists(),(args,r.stderr)
bad=source/"compile_error.py";bad.write_text("def :\n")
r=run([cli,"--native","build",bad,"-o",output,"--diagnostic-linked-mir",fresh])
assert r.returncode!=0 and not fresh.exists()
assert not any(p.name.startswith(".ryupy-linked-mir-") for p in reportdir.iterdir())
print("LINKED_MIR_DIAGNOSTIC_PATH_NEGATIVES_OK",flush=True)
# Default remains unchanged and diagnostic uses the actual emitted JIT managed PE.
dump=run([cli,"--native","dump",entry,"--emit","mir"])
assert dump.returncode==0 and not fresh.exists()
report=reportdir/"graph.jsonl"
r=run([cli,"--native","build",entry,"-o",output,"--diagnostic-linked-mir",report])
assert r.returncode==0 and report.is_file(),r.stderr.decode("utf-8","replace")[-3000:]
assert b"linked MIR diagnostic complete" in r.stderr
data=report.read_bytes()
for forbidden in (b"PRIVATE_LITERAL_SENTINEL_8c5b2",b"PRIVATE_MODULE_SENTINEL",b"PRIVATE_IDENTIFIER_SENTINEL",b"PRIVATE_PATH_SENTINEL",str(root).encode()):
    assert forbidden not in data,forbidden
records=[json.loads(line) for line in data.splitlines()]
h=records[0];f=records[-1]
assert h["record"]=="header" and h["schema"]==1 and h["mode"]=="jit" and f["record"]=="footer" and f["complete_structural_graph"]
assert f["record_count_before_footer"]==len(records)-1
assert report.stat().st_mode&0o077==0
dll,=output.rglob(entry.stem+".dll");assert sha(dll)==h["managed_sha256"] and dll.stat().st_size==h["managed_bytes"]
modules=[x for x in records if x["record"]=="module"];funcs=[x for x in records if x["record"]=="function"]
assert len(modules)==h["modules"]>=2 and len(funcs)==h["functions"]
assert {sha(entry),sha(helper)}<={x["source_sha256"] for x in modules}
assert not any(p.name==report.name for p in output.rglob("*")),list(output.rglob("*"))
cp=run([sys.executable,"-SB",entry]);assert cp.returncode==0 and not cp.stderr
moved=root/"relocated";shutil.copytree(output,moved)
exe=moved/entry.stem;assert exe.is_file()
shutil.rmtree(source)
e=dict(PATH="",HOME=str(root),TMPDIR=str(root),LC_ALL="C.UTF-8",DOTNET_ROOT=str(P(shutil.which("dotnet")).resolve().parent),PYTHONHOME="/absent",PYTHONPATH="/absent")
actual=run([exe],root,e)
assert trip(actual)==trip(cp),(actual.returncode,actual.stdout,actual.stderr)
print("LINKED_MIR_DIAGNOSTIC_TECHNICAL_OK",json.dumps({"report_bytes":len(data),"managed_sha256":h["managed_sha256"],"record_count":len(records),"modules":len(modules),"functions":len(funcs),"source_removed":True,"output_sha256":hashlib.sha256(actual.stdout).hexdigest(),"no_raw_literals_or_paths":True}),flush=True)
