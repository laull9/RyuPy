"""同一真实中转图包含四种来源；旧ABI独立保持，新增模式只认证自身与实际relay。"""
from pathlib import Path
import hashlib,shutil,subprocess,sys,tempfile

FILES={
 "straight.py":"plain: int=2\n",
 "classic.py":"if True:\n    ordered=3\nelse:\n    ordered=4\n",
 "hidden.py":"class __carrier__: pass\nif True:\n    hidden_value=5\nelse:\n    hidden_value=6\n",
 "annotated.py":"staged: int\nstaged=7\nnever:int\n",
 "relay.py":"from straight import *\nfrom classic import *\nfrom hidden import *\nfrom annotated import *\nselected=plain+ordered+hidden_value+staged\n",
}
entry="""from relay import *
import annotated,relay
print(plain,ordered,hidden_value,staged,selected,list(annotated.__annotations__),hasattr(relay,'never'))
"""
def run(args,wd,env=None):
 r=subprocess.run(list(map(str,args)),cwd=wd,env=env,capture_output=True,timeout=600)
 return r.returncode,r.stdout,r.stderr
def inspection(inspector,pe,w):
 got=run(['dotnet',inspector,pe],w)
 assert got[0]==0 and not got[2],got
 rows=[x.split() for x in got[1].decode().splitlines()]
 print('MIXED_ACTUAL_PE',rows,flush=True)
 opens=[(r[1],r[2]) for r in rows if r[0]=='OPEN']
 imports=[tuple(r[1:5]) for r in rows if r[0]=='IMPORT']
 assert sorted(opens)==sorted([('flow','classic'),('hidden','hidden'),('annotation','annotated'),('annotation','relay')]),rows
 expected=[('static','relay','straight','plain'),('flow','relay','classic','ordered'),('hidden','relay','hidden','hidden_value'),('annotation','relay','annotated','staged'),('annotation','__main__','relay','plain,ordered,hidden_value,staged,selected')]
 assert sorted(imports)==sorted(expected),rows
 assert not any(r[0]=='RECORD' and (r[1]=='annotated' and r[2]=='never' or r[2].startswith('_')) for r in rows),rows

def main():
 cli,cp39,cp312,inspector=map(lambda p:Path(p).resolve(),sys.argv[1:])
 assert subprocess.check_output([cp39,'-V']).strip()==b'Python 3.9.25' and subprocess.check_output([cp312,'-V']).strip()==b'Python 3.12.13'
 for negative in (False,True):
  with tempfile.TemporaryDirectory(prefix='ryu-ann-mixed-mode-') as td:
   w=Path(td);src=w/'src';src.mkdir()
   for n,s in FILES.items():(src/n).write_text(s)
   script=src/'entry.py'
   script.write_text(("import hidden\nhidden.__dir__=None\nprint('old hidden protocol changed')\n" if negative else '')+entry)
   cp=[run([x,'-BS',script],w) for x in (cp39,cp312)]
   assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],cp
   print('MIXED_CP',negative,cp[0],flush=True)
   if not negative:
    order=src/'inspect_entry.py';order.write_text(entry+"\nprint('ORDER',[k for k in relay.__dict__ if not k.startswith('_')])\n")
    observed=[run([x,'-BS',order],w) for x in (cp39,cp312)]
    expected=cp[0][1]+b"ORDER ['plain', 'ordered', 'hidden_value', 'staged', 'selected']\n"
    assert observed[0]==observed[1]==(0,expected,b''),observed
    print('MIXED_CP_ACTUAL_ORDER',expected,flush=True);order.unlink()
   def check(got):
    if negative:assert got[0]!=0 and got[1]==b'old hidden protocol changed\n' and b'NotImplementedError' in got[2] and b'hidden flow module protocol changed' in got[2],got
    else:assert got==cp[0],(got,cp)
   native=run([cli,'--native','run',script],w);check(native);print('MIXED_JIT',negative,native,'matches_cp',native==cp[0],flush=True)
   if not negative:inspection(inspector,src/'__pycache__/entry/internal/entry.dll',w)
   b=w/'build';built=run([cli,'--native','build',script,'--onefile','-o',b],w);assert built[0]==0 and list(b.rglob('*.ilc.rsp')),built
   pe,=[v for v in (b/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
   assert pe.read_bytes()[:2]==b'MZ';inspection(inspector,pe,w)
   assert not [v for v in (b/'entry.dist').rglob('*') if v.is_file() and (v.suffix in('.py','.pyc') or 'libpython' in v.name.lower())]
   folder=w/'搬迁';folder.mkdir();exe=folder/'app';shutil.move(b/'entry.onefile/entry',exe);shutil.rmtree(b);shutil.rmtree(src)
   empty=w/'empty';empty.mkdir();env=dict(PATH='',HOME=str(empty),TMPDIR=str(empty),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace'))
   moved=run([exe],empty,env);check(moved)
   trace=[p.read_bytes().lower() for p in w.glob('trace.*')]
   assert sum(b'transferring control:' in p for p in trace)>=2 and not any(q in p for p in trace for q in (b'libpython',b'libcoreclr',b'libhostfxr',b'ryupy.cpython')) and not list(empty.iterdir())
   print('MIXED_MOVED',negative,moved,'matches_cp',moved==cp[0],hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':main()
