"""One exact locked attrs entry; default vs experimental layout diagnostic only."""
import argparse,ast,hashlib,json,os,re,runpy,shutil,sys,tarfile,tempfile
from pathlib import Path
from types import SimpleNamespace
assert sys.version_info[:3]==(3,12,13) and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
root=Path.cwd();g=runpy.run_path(str(root/"tests/aot/int_layout/gate.py"));gate=g["gate"]
parser=argparse.ArgumentParser()
for f in ("archive","cp39","cli","runtime","evidence"):parser.add_argument("--"+f,type=lambda v:Path(v).resolve(),required=True)
parser.add_argument("--baseline",action="store_true")
o=parser.parse_args();o.evidence.mkdir()
o.runtime_sha=gate.sha256(o.runtime/"RyuPy.Runtime.dll");o.onefile=not o.baseline
o.env={k:os.environ[k] for k in ("HOME","PATH","DOTNET_ROOT","TMPDIR","RestoreSources","NuGetAudit","CppCompilerAndLinker") if k in os.environ}
o.env.update(LC_ALL="C.UTF-8",NO_COLOR="1",MSBUILDDISABLENODEREUSE="1",DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1",UseSharedCompilation="false")
mode="default" if o.baseline else "explicit-native-int-subclass"
print("ATTRS_EXACT_ACTUAL_TOOL",mode,gate.sha256(o.cli),o.runtime_sha,flush=True)
project,store,roots,cp=g["prepare"](o)
with tarfile.open(o.archive) as tf:
    path="attrs-23.2.0/src/attr/_make.py";source=tf.extractfile(path).read();node,=[s for s in ast.parse(source).body if isinstance(s,ast.ClassDef) and s.name=="_CacheHashWrapper"]
    cls=ast.get_source_segment(source.decode(),node);print("ATTRS_LOCKED_SOURCE",path,hashlib.sha256(source).hexdigest(),(node.lineno,node.end_lineno),hashlib.sha256(cls.encode()).hexdigest(),ast.dump(node,include_attributes=False),flush=True)
    assert (node.lineno,node.end_lineno)==(82,95) and len(node.bases)==1 and isinstance(node.bases[0],ast.Name) and node.bases[0].id=="int"
    (o.evidence/"actual-class.txt").write_text(cls)
print("ATTRS_DUAL_CP_STDOUT",repr(cp),hashlib.sha256(cp).hexdigest(),flush=True)
proof=o.evidence/"original";proof.mkdir()
with tempfile.TemporaryDirectory() as tmp:
    src=Path(tmp);entry=src/g["ENTRY"].name;shutil.copyfile(g["ENTRY"],entry)
    r=gate.run_process([o.cli,"--native","run","-I",*roots,entry],src,o.env,proof/"jit",120,proof,check=False)
    assert not r["failure"] and entry.read_bytes()==g["ENTRY"].read_bytes(),r
    jit=gate.streams(proof,"jit")
    print("ATTRS_ACTUAL_JIT",mode,r,repr(jit),flush=True)
    if r["exit"]==0:assert jit==(cp,b"")
    else:assert r["exit"]==1 and gate.DIAGNOSTIC.findall(jit[1]),r
row=gate.run_case(o.cli,sys.executable,store,o.env,project,{("attrs","23.2.0"):"attrs-23.2.0.tar.gz"},proof/"whole")
aot=proof/"whole/evidence";assert gate.streams(aot,"cp")== (cp,b"")
assert row["status"] in ("unsupported","native"),row
build=gate.streams(aot,"build")
print("ATTRS_ACTUAL_ONEFILE",mode,row,repr(build),flush=True)
if row["status"]=="unsupported":assert gate.DIAGNOSTIC.findall(build[1])
for label,data in (("JIT",jit[1]),("ONEFILE",build[1])):
    text=data.decode("utf8","replace")
    # Preserve every raw compiler error and actual location; do not assume the old set of walls.
    records=re.findall(r"(?m)^\[E(\d{4})\] Error: (.+)\n[^\n]*?/(?:attr|attrs)/([^:\n]+):(\d+:\d+)",text)
    print("ATTRS_PROJECT_DIAGNOSTICS",mode,label,json.dumps(records,ensure_ascii=False),"total",len(gate.DIAGNOSTIC.findall(data)),flush=True)
    if row["status"]=="unsupported" and label=="ONEFILE":assert records,repr(data)
    if label=="JIT" and r["exit"]==1:assert records,repr(data)
    if o.baseline and (label=="JIT" and r["exit"]==1 or label=="ONEFILE" and row["status"]=="unsupported"):
        assert any(msg=="未知基类 `int`" and path=="_make.py" and pos=="82:25" for _,msg,path,pos in records),records
gate.audit_sources(gate.ROOT,store,[project])
# An isolated byte-extracted class is an actual capability control, never package score.
locked=o.evidence/"cases312/locked.py"
print("ATTRS_CLASS_CONTROL",mode,gate.sha256(locked),flush=True)
g["check"](o,locked)
print("ATTRS_LAYOUT_DIAGNOSTIC_FINISHED",mode,row["status"],"NOT_FIXED20_PROMOTION",flush=True)
