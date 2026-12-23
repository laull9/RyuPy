"""固定 v11.1→v12 的互斥/交叉控制；不把保守旧错算 CP 支持。"""
import argparse,hashlib,importlib.util,json,os,shutil,subprocess,tempfile
from pathlib import Path
def run(cmd,cwd,env=None):
 p=subprocess.run(list(map(str,cmd)),cwd=cwd,env=env,capture_output=True,timeout=900)
 return (p.returncode,p.stdout,p.stderr)
def load(repo):
 f=repo/'tests/aot/ordinary_mi/package_member_controls.py'
 s=importlib.util.spec_from_file_location('c3source',f);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
cases=('plain','owner','cold_explicit','cold_auto','cold_none','warm','warm_package')
def files(repo,s,c):
 fixture='native_resolved_fromlist_retry' if c=='warm' else 'native_default_warm_package' if c=='warm_package' else 'native_default_fromlist_order'
 shutil.copytree(repo/'tests/fixtures'/fixture,s,ignore=shutil.ignore_patterns('__pycache__'))
 entry=s/'entry.py';program=entry.read_text()
 if c.startswith('warm'):
  owner,key=('tundra','ice') if c=='warm' else ('cairn','node')
  (s/owner/'probe.py').write_text(f"import {owner}\n{owner}.{key}='changed'\n")
  entry.write_text(program+f"from {owner} import {key} as first,probe as loaded\nprint('cross',first=='changed',{owner}.{key}=='changed',loaded is sys.modules['{owner}.probe'])\n")
 elif c.startswith('cold'):
  data=load(repo).graph('plain' if c=='cold_auto' else 'no_location')
  for n,x in data.items():
   p=s/n;p.parent.mkdir(exist_ok=True,parents=True);p.write_text(x)
  entry.write_text(data['entry.py']+program)
 else:
  expr="globals()['__name__']" if c=='owner' else "'keeper'"
  (s/'keeper.py').write_text("def label(): return "+expr+"\n")
  entry.write_text("import keeper\nprint(keeper.label())\n"+program)
def main():
 p=argparse.ArgumentParser()
 for key in ('repo','cli','cp39','cp312','pe'):p.add_argument(key,type=Path)
 p.add_argument('--baseline',action='store_true');p.add_argument('--case',choices=cases,action='append');p.add_argument('--cp-only',action='store_true');a=p.parse_args()
 repo=a.repo.resolve();cli=a.cli.resolve()
 for case in a.case or cases:
  with tempfile.TemporaryDirectory(prefix='ryu-v12-integrate-') as tmp:
   w=Path(tmp);src=w/'src';files(repo,src,case);entry=src/'entry.py'
   oracles=[run([cp.resolve(),'-BS',entry],w) for cp in (a.cp39,a.cp312)]
   assert oracles[0]==oracles[1] and oracles[0][0]==0 and not oracles[0][2],(case,oracles)
   cp=oracles[0]
   print('CP',case,cp,flush=True)
   if a.cp_only:continue
   def expected(hard):
    if hard:return cp
    if case.startswith('warm'):return (0,cp[1].replace(b'cross True True True',b'cross False True True'),b'')
    return (0,cp[1].replace(b'False True True True',b'True False False True'),b'')
   def verify(pe,jit):
    c=run(['dotnet',a.pe.resolve(),pe],w);assert c[0]==0 and not c[2],(case,c)
    rows=c[1].decode().splitlines();ins=[x.split()[1] for x in rows if x.startswith('INSTANCE ')];ops=[x for x in rows if x.startswith('OP ')]
    hard=not a.baseline and case not in ('owner','cold_auto') and not(case=='cold_explicit' and not jit)
    prep=[x for x in ops if x.startswith('OP PrepareHardNamedFromList ')]
    read=[x for x in ops if x.startswith('OP ReadHardNamedFromList ')]
    seals=[x for x in rows if x.startswith('SEAL ')]
    assert bool(prep)==hard and len(read)==2*len(prep) and bool(seals)==hard,(case,jit,hard,rows)
    want='keeper' if case=='owner' else 'demand' if case=='cold_auto' else None
    assert ins==([want] if want else []),(case,jit,ins,rows)
    cold=[x for x in ops if x.startswith('OP ReadLinkedPackageMember ')]
    if not jit and case in ('cold_explicit','cold_auto'):
     assert len(cold)==1 and cold[0].endswith(' door Public'),(case,jit,rows)
    else: assert not cold,(case,jit,rows)
    if case.startswith('warm'):
     pkg,key=('tundra','ice') if case=='warm' else ('cairn','node')
     assert any(x.startswith('VERIFIED '+pkg+' ') and ' '+pkg+'.'+key+' ' in x for x in rows),(case,rows)
    print('PE',case,'JIT' if jit else 'ILC',rows,flush=True)
    return hard
   # 显式资源只是 build 参数；该 case 的同源无资源 JIT 已在 cold_none 对照。
   if case!='cold_explicit':
    got=run([cli,'--native','run',entry],w)
    assert got[0]==0,(case,'JIT',got)
    hard=verify(src/'__pycache__/entry/internal/entry.dll',True)
    assert got==expected(hard),(case,'JIT',cp,got)
    print('JIT',case,got,flush=True)
   b=w/'out';cmd=[cli,'--native','build',entry,'--onefile','-o',b]
   if case=='cold_explicit':
    mf=w/'old-manifest.json';mf.write_text(json.dumps({'schema_version':1,'modules':[{'module':'door','files':[]}]}));cmd+=['--resources',mf]
   built=run(cmd,w)
   if case=='cold_none':
    assert built[0]==1 and b'E0100' in built[2] and '多继承C3'.encode() in built[2] and not list(b.rglob('*.ilc.rsp')) and not list(b.rglob('*.dll')),(case,built)
    print('STATIC_REJECTION',case,built[2].splitlines()[0],flush=True);continue
   assert built[0]==0 and list(b.rglob('*.ilc.rsp')),(case,'build',built)
   pe,=[p for p in (b/'entry.build').rglob('entry.dll') if p.parent.name.startswith('attempt-')]
   hard=verify(pe,False);dist=b/'entry.dist'; assert not [p for p in dist.rglob('*') if p.is_file() and (p.suffix in ('.py','.pyc') or 'libpython' in p.name.lower())]
   moved=w/'异地';moved.mkdir();exe=moved/'app';shutil.move(b/'entry.onefile/entry',exe);shutil.rmtree(src);shutil.rmtree(b)
   if case=='cold_explicit':mf.unlink()
   empty=w/'empty';empty.mkdir();env=dict(PATH='',HOME=str(empty),TMPDIR=str(empty),DOTNET_ROOT='/missing',PYTHONHOME='/missing',PYTHONPATH='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace'))
   got=run([exe],empty,env);assert got==expected(hard),(case,'OneFile',cp,got)
   traces=[p.read_bytes().lower() for p in w.glob('trace.*')]
   assert sum(b'transferring control:' in t for t in traces)>=2 and not any(q in t for t in traces for q in (b'libpython',b'ryupy.cpython',b'libcoreclr',b'libhostfxr')) and not list(empty.iterdir())
   print('MOVED',case,got,hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':main()
