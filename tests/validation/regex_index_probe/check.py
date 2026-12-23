import hashlib,os,pathlib,shutil,subprocess as sp,sys
from types import SimpleNamespace
P=pathlib.Path;root=P.cwd();h=P(__file__).resolve().parent
sys.path.insert(0,str(root/'tests'));from benchlib.artifact import verified_native
top=P(os.environ['RUNNER_TEMP'])/'regex-index';top.mkdir();src=top/'source';src.mkdir();entry=src/'entry.py';entry.write_bytes((h/'index.py').read_bytes());cwd=top/'empty';cwd.mkdir()
cli=root/'target/release/ryupy';H=lambda b:hashlib.sha256(b).hexdigest()
def run(cmd,cwd,env=None):
    r=sp.run(cmd,cwd=cwd,env=env,capture_output=True,timeout=750);assert r.returncode==0 and (not r.stderr or ('build' in cmd)),(cmd,r.returncode,r.stdout[-1800:],r.stderr[-2400:]);return r
refs=[run([v,'-BS',entry],cwd).stdout for v in (sys.executable,str(P(os.environ['RUNNER_TEMP'])/'cp39/bin/python'))]
assert refs[0]==refs[1];oracle=refs[0]
assert b'subject pair 2 2 (0, 0) True\nspans pair [(0, 0), (1, 1), (2, 2)]' in oracle
assert b'subject scalar 1 1 (0, 0) True\nspans scalar [(0, 0), (1, 1)]' in oracle
assert b'module-split pair [[], [55296], [56320], []]' in oracle and b'module-split scalar [[], [65536], []]' in oracle
for order in ['pair-first','scalar-first']:assert ('cache '+order+' False True True True False False True\n').encode() in oracle
print('DUAL_CP',repr(oracle),H(oracle),flush=True)
jit=run([cli,'--native','run',entry],cwd).stdout
print('NATIVE_JIT',repr(jit),H(jit),jit==oracle,flush=True)
if jit==oracle:sys.exit(0)
assert b'subject scalar 1 1 (0, 0) True' in jit and b'subject pair 2 1 (0, 0) True' in jit,repr(jit)
out=src/'o';build=run([cli,'--native','build',entry,'--onefile','-o',out],cwd)
path=verified_native(out,SimpleNamespace(name='entry'),build.stderr,mode='onefile');assert path.relative_to(out)==P('entry.onefile/entry') and list(path.parent.iterdir())==[path]
assert any(b'entry.dll' in p.read_bytes() and b'RyuPy.Runtime.dll' in p.read_bytes() for p in out.rglob('*.ilc.rsp'))
deliver=top/'only onefile';deliver.mkdir();moved=deliver/'entry';shutil.copy2(path,moved);shutil.rmtree(src)
assert not src.exists() and list(deliver.iterdir())==[moved]
one=run([moved],cwd,{'PATH':'','HOME':str(cwd),'TMPDIR':str(cwd),'LC_ALL':'C.UTF-8'}).stdout
print('MOVED_ONEFILE',repr(one),H(one),H(moved.read_bytes()),one==oracle,flush=True)
assert one==jit
