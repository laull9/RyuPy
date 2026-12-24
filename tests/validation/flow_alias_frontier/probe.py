"""旧普通alias星号覆盖与静态consumer界线，只诊断；实际旧同源静态控制单独真搬迁。"""
from pathlib import Path
import hashlib,shutil,subprocess,sys,tempfile,traceback
from fixtures import CASES

ORDINARY={"module_alias","value_alias","ordinary_flow_alias","same_actual_module","failure_retry"}
def run(args,wd,env=None):
 r=subprocess.run(list(map(str,args)),cwd=wd,env=env,capture_output=True,timeout=600)
 return r.returncode,r.stdout,r.stderr
def check_pe(inspector,pe,w):
 r=run(['dotnet',inspector,pe],w)
 assert r[0]==0 and not r[2],r
 rows=[x.split() for x in r[1].decode().splitlines()]
 print('OLD_ACTUAL_PE',rows,flush=True)
 assert len(rows)==1 and rows[0][:5]==['IMPORT','static','p.consumer','p.origin','value'],rows

def exercise(cli,cp39,cp312,inspector,name,files):
 with tempfile.TemporaryDirectory(prefix='ryu-flow-alias-frontier-') as td:
  w=Path(td);src=w/'src';src.mkdir()
  for n,s in files.items():
   p=src/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s)
  entry=src/'entry.py';cp=[run([x,'-BS',entry],w) for x in (cp39,cp312)]
  assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],(name,cp)
  print('CP_RAW',name,cp[0],{n:hashlib.sha256((src/n).read_bytes()).hexdigest() for n in files},flush=True)
  jit=run([cli,'--native','run',entry],w);print('OLD_JIT',name,jit,'matches_cp',jit==cp[0],flush=True)
  b=w/'build';built=run([cli,'--native','build',entry,'--onefile','-o',b],w);print('OLD_BUILD',name,built[0],built[2].decode(errors='replace'),flush=True)
  if name!='old_static_sibling':
   assert jit[0]!=0 and built[0]!=0 and b'E0100' in jit[2] and b'E0100' in built[2] and not list(b.rglob('*.ilc.rsp')) and not list(b.rglob('entry.dll')),(name,jit,built)
   if name in ORDINARY:
    assert b'from ... import *' in jit[2] and b'from ... import *' in built[2],(name,jit,built)
   print('OLD_STATIC_REFUSAL',name,'no PE or ILC; not CP-compatible',flush=True)
   return
  assert jit==cp[0] and built[0]==0 and list(b.rglob('*.ilc.rsp')),(name,jit,built)
  check_pe(inspector,src/'__pycache__/entry/internal/entry.dll',w)
  pe,=[v for v in (b/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
  check_pe(inspector,pe,w)
  assert pe.read_bytes()[:2]==b'MZ'
  assert not [v for v in (b/'entry.dist').rglob('*') if v.is_file() and (v.suffix in('.py','.pyc') or 'libpython' in v.name.lower())]
  folder=w/'搬迁';folder.mkdir();exe=folder/'app';shutil.move(b/'entry.onefile/entry',exe);shutil.rmtree(b);shutil.rmtree(src)
  empty=w/'empty';empty.mkdir();env=dict(PATH='',HOME=str(empty),TMPDIR=str(empty),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace'))
  moved=run([exe],empty,env);assert moved==cp[0],(moved,cp)
  trace=[p.read_bytes().lower() for p in w.glob('trace.*')]
  assert sum(b'transferring control:' in p for p in trace)>=2 and not any(q in p for p in trace for q in (b'libpython',b'libcoreclr',b'libhostfxr',b'ryupy.cpython')) and not list(empty.iterdir())
  print('OLD_MOVED',name,moved,hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)

def main():
 cli,cp39,cp312,inspector=map(lambda x:Path(x).resolve(),sys.argv[1:])
 assert subprocess.check_output([cp39,'-V']).strip()==b'Python 3.9.25' and subprocess.check_output([cp312,'-V']).strip()==b'Python 3.12.13'
 failed=[]
 for name,files in CASES.items():
  try:exercise(cli,cp39,cp312,inspector,name,files)
  except Exception:
   traceback.print_exc();failed.append(name)
 print('ALIAS_FRONTIER_FAILURES',failed,flush=True)
 assert not failed
if __name__=='__main__':main()
