import sys,os,hashlib,zipfile,json,shutil,subprocess,re,tempfile
from pathlib import Path
env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','RYUPY','LD_','COMPlus_','CORECLR_'))}
sha=lambda b:hashlib.sha256(b).hexdigest()
assert __debug__
wheel,audit,cp9,cp12,a,ar,b,br,o,obs=map(Path,sys.argv[1:])
assert all(p.is_absolute() and p.is_file() for p in (wheel,audit,cp9,cp12,a,ar,b,br,o,obs))
env.update(CP9=str(cp9),CP12=str(cp12),LC_ALL='C.UTF-8',NO_COLOR='1')
for ver,cp in [('3.9.25',cp9),('3.12.13',cp12)]:
 assert subprocess.check_output([cp,'-V'],env=env).strip()==b'Python '+ver.encode()
identities={str(p):sha(p.read_bytes()) for p in (a,ar,b,br,o,obs,audit)}
assert len(set(identities.values()))==7
assert sha(wheel.read_bytes())=='850ba148bd908d7e2411587e247a1e4f0327839c40e2e5e6d05a007ecc69911d'
with zipfile.ZipFile(wheel) as z:
 files={k:z.read(k) for k in z.namelist() if k.startswith('pyparsing/') and not k.endswith('/')}
assert sha(files['pyparsing/__init__.py'])=='08c1cce44cc9489825cfe3c2012bff9395b5e2d46486b09fe86488e0aacf2f6e'
assert sha(files['pyparsing/warnings.py'])=='c1058d33b29a975d0e4011c7706f5281dc1a05e15b51eddf0c41777dc1c11c21'
assert sha(files['pyparsing/util.py'])=='54b22b72a221e70ea7f7eb760b3c11008b3f8f4750eff0166e7d9e688c851f15'
print('identities',identities)
def run(cmd,wd,config=env):
 return subprocess.run(cmd,cwd=wd,capture_output=True,env=config,timeout=120)
def deploy(d,n):
 for name,data in files.items():
  p=d/name;p.parent.mkdir(parents=True,exist_ok=True)
  if name=='pyparsing/__init__.py':data=b''.join(data.splitlines(True)[:n])
  p.write_bytes(data)
 print("prefix",n,sha((d/'pyparsing/__init__.py').read_bytes()))
def inspect(pe,n):
 res=run(['dotnet',audit,pe],pe.parent)
 assert not res.returncode and not res.stderr,res.stderr
 doc=json.loads(res.stdout)
 assert doc['Sha256'].lower()==sha(pe.read_bytes())
 seen=[]
 for m in doc['Methods']:
  for i,op in enumerate(m['IL']):
   if op['Op']=='call' and any(v in op['Arg'] for v in ('::ImportStar[','::PrepareOrdinaryMiClass[','::RegisterModule','::ImportAttr[','::Import[','::PrepareNamedTuple[')):
    seen.append((m['Name'],op['Arg'],op['Raw']))
 stars=[a for a in seen if '::ImportStar[' in a[1]]
 assert len(stars)==n-143 and len({a[0] for a in stars})==1 and all('___module_main[' in a[0] and a[2].startswith('28') for a in stars)
 assert len([a for a in seen if '::PrepareOrdinaryMiClass[' in a[1]])==1
 if n==145:assert len([a for a in seen if '_check[' in a[0] and '::ImportAttr[' in a[1]])>=3
 print('witness',n,len(seen))
 Path('witness-'+sha(pe.read_bytes())[:12]+'-'+str(n)+'.json').write_text(json.dumps(seen,indent=1))
def program(n):
 main="""import sys
import pyparsing as p
w=sys.modules['pyparsing.warnings']
D=p.PyparsingDeprecationWarning
print(p.__version__,str(p.__version_info__),repr(p.__version_info__))
print(w is p.warnings,D is w.PyparsingDeprecationWarning, p.PyparsingWarning is w.PyparsingWarning, issubclass(D,DeprecationWarning))
print(p.version_info(3,3,2,'candidate',4).__version__)
"""
 if n>=145:
  main+="""import warnings
import pyparsing.walker as walker
u=sys.modules['pyparsing.util']
print(u is p.util,u.warnings is warnings,p.warnings is warnings)
print(p.col is u.col,p.lineno is u.lineno,p.line is u.line)
for i in [0,1,3,5,3]:
    print(i,p.col(i,'ab\\ncd'),p.lineno(i,'ab\\ncd'),p.line(i,'ab\\ncd'))
    print(walker.check(w,D,u,warnings))
print(walker.missing())
p.warnings=None
print(walker.check(w,D,u,None))
p.warnings=warnings
print(walker.missing())
"""
 return main
callback="""def missing():
    try:
        from .warnings import no_such_warning
    except ImportError:
        return 'missing'
    return 'unexpected'
def check(w,D,u,standard):
    from .warnings import PyparsingDeprecationWarning as selected
    from . import warnings as parent
    import pyparsing.warnings
    import sys
    from .util import col
    return selected is D,parent is standard,sys.modules['pyparsing.warnings'] is w,pyparsing.warnings is standard,col is u.col
"""
def trial(n,observe=False):
 with tempfile.TemporaryDirectory() as temp:
  root=Path(temp);d=root/'src';deploy(d,n)
  entry=d/'entry.py';entry.write_text(program(n))
  if n>=145:(d/'pyparsing/walker.py').write_text(callback)
  cp=[]
  for tag in ('CP9','CP12'):
   p=run([env[tag],'-ESB',entry],d)
   assert not p.returncode and not p.stderr,p
   cp.append(p.stdout)
  assert cp[0]==cp[1]
  print('CP',cp[0])
  assert n in (144,145,146)
  if n==145:assert cp[0].count(b'(True, True, True, True, True)')==6
  paths=[]
  for tag,cli,rt in ([('O',o,obs)] if observe else [('A',a,ar),('B',b,br)]):
   out=root/tag
   p=run([cli,'--native','build',entry,'--diagnostic-stages','-o',out],root,env)
   if p.returncode:
    print('COMPILE',tag,p.returncode,[s for s in p.stderr.decode().splitlines() if 'Error:' in s or '╭─' in s][:14])
    assert n==146 and b'E0100' in p.stderr and not out.exists() and b'pyparsing/__init__.py:146:25' in p.stderr
    continue
   inside=out/'internal'
   assert n!=146
   plan=json.loads((inside/'entry.source-plan.json').read_bytes())['modules']
   mods=json.loads((inside/'module-environment.json').read_bytes())['modules']
   print('modules',tag,[(m['module'],m['execution'])for m in mods])
   names={'__main__','pyparsing','pyparsing.warnings'}|({'pyparsing.util','pyparsing.walker'} if n==145 else set())
   assert {m['module'] for m in mods}==names
   for m in mods:
    name=m['module']; row=plan[name]; source=Path(row['source'])
    assert m['compiled'] and m['execution']=='LegacySingleton' and row['provider']=='user_source' and row['registration']=='active' and not row['provenance_authorized']
    assert source.resolve().is_relative_to(d)
    if name not in ('__main__','pyparsing','pyparsing.walker'):assert source.read_bytes()==files[str(source.relative_to(d))]
   pe=inside/'entry.dll'; runtime=inside/'RyuPy.Runtime.dll'
   assert runtime.read_bytes()==rt.read_bytes()
   print('built',tag,sha(pe.read_bytes()),sha(runtime.read_bytes()))
   if tag in ('B','O'):inspect(pe,n)
   assert not any(f.suffix in ('.py','.pyc') or 'python' in f.name.lower()for f in out.rglob('*'))
   paths.append((tag,out.rename(root/('移动 目录 '+tag))))
  assert len(paths)==(0 if n==146 else 1 if observe else 2)
  shutil.rmtree(d)
  for tag,path in paths:
   p=run([path/'entry'],path,dict(env,PATH='',PYTHONHOME='/invalid',PYTHONPATH='/invalid'))
   print('run',tag,p.returncode,p.stdout,p.stderr)
   if tag=='A':
    assert p.returncode and not p.stdout and b'NamedTuple class slot __version__ is not supported' in p.stderr
   else:
    assert not p.returncode and p.stdout==cp[0]
    if not observe:assert not p.stderr
    else:
     lines=p.stderr.decode().splitlines()
     for name in names:
      for state in ('begin','end'):assert lines.count('observe:'+state+':'+name+':1:True')==1
     transfers=[s for s in lines if s.startswith('observe:star:')]
     assert transfers==['observe:star:pyparsing:pyparsing.warnings:2:True','observe:star:pyparsing:pyparsing.util:2:True']
     assert lines.index('observe:end:pyparsing.warnings:1:True') < lines.index(transfers[0]) < lines.index('observe:begin:pyparsing.util:1:True') < lines.index('observe:end:pyparsing.util:1:True') < lines.index(transfers[1]) < lines.index('observe:begin:pyparsing.walker:1:True')
 print('gate',n,'EXPECTED_REFUSAL' if n==146 else 'PASS',observe)

for n in [144,145,146]:trial(n)
trial(145,True)
def control(title,body,main,expect,foreign=None):
 with tempfile.TemporaryDirectory() as temp:
  w=Path(temp);d=w/'src';d.mkdir();p=d/'records.py';entry=d/'entry.py'
  if body is None:deploy(d,145)
  else:p.write_text(body)
  entry.write_text(main)
  if foreign is not None:(d/('peer.py' if body is not None else 'pyparsing/walker.py')).write_text(foreign)
  cp=[]
  for cpname in ['CP9','CP12']:
   ref=run([env[cpname],'-ESB',entry],d)
   assert not ref.returncode and not ref.stderr,ref
   cp.append(ref.stdout)
  assert cp[0]==cp[1]
  print(title,'CP',cp[0])
  out=w/'out'
  proc=run([b,'--native','build',entry,'-o',out],w,env)
  if proc.returncode:
   assert expect=='frontier' and not out.exists() and b'pyparsing/core.py:100:18' in proc.stderr
   print(title,'compile',proc.returncode,[s for s in proc.stderr.decode().splitlines()if 'Error:'in s or '╭─' in s][:12])
   return
  assert (out/'internal/RyuPy.Runtime.dll').read_bytes()==br.read_bytes()
  moved=out.rename(w/'迁移');shutil.rmtree(d)
  r=run([moved/'entry'],moved,dict(env,PATH='',PYTHONHOME='/invalid',PYTHONPATH='/invalid'))
  if expect=='pass':assert not r.returncode and r.stdout==cp[0] and not r.stderr
  elif expect=='reject':assert r.returncode and not r.stdout and b'NamedTuple class slot' in r.stderr
  elif title=='deletion':assert r.returncode and b'module attribute deletion requires global-slot synchronization' in r.stderr
  else:raise AssertionError(title)
  print(title,'out',r.returncode,r.stdout,r.stderr[:300],r.stdout==cp[0] and not r.stderr and not r.returncode)
record="""from typing import NamedTuple
events=[]
class Card(NamedTuple):
    key: int
    @property
    def __version__(self):
        events.append(self.key)
        return marker
    def __str__(self):
        return self.__version__
    def __repr__(self):
        return 'Card:' + str(self.key)
marker='A'
"""
control('generic',record,"""import records as r
c=r.Card(3)
print(str(c),repr(c),r.events)
r.marker='B'
print(c.__version__,str(c),r.events)
""",'pass')
peer="""class Card:
    @property
    def __version__(self):
        print('UNTRUSTED')
        return 'peer'
"""
control('foreign',"""from typing import NamedTuple
import peer
class Card(NamedTuple):
    key:int
    __version__=peer.Card.__version__
""","import records\nprint(records.Card(1).__version__)\n",'reject',peer)
control('spoof',"""from typing import NamedTuple
def fn(self):
    print('UNTRUSTED')
    return 'foreign'
fn.__qualname__='Card.__version__'
class Card(NamedTuple):
    key:int
    __version__=property(fn)
""","import records\nprint(records.Card(1).__version__)\n",'reject')
control('other-slot',"""from typing import NamedTuple
class Card(NamedTuple):
    key:int
    def __add__(self,other):
        return self.key
""","import records\nprint(records.Card(3)+1)\n",'reject')
control('live-pyparsing',None,"""import pyparsing as p
import sys
import warnings
v=p.__version_info__
print(v.__version__,p.version_info.__module__,p.version_info.__name__)
p.__version_time__='Later'
print(str(v))
p.__name__='Updated'
print(str(v),repr(v))
print(sys.modules['pyparsing.warnings'].PyparsingWarning is p.PyparsingWarning,p.warnings is warnings)
""",'pass')
control('exceptions',None,"""from pyparsing import exceptions as e
print(e.ParseException.__name__)
""",'frontier')

walker="""def check(w):
    from .warnings import PyparsingWarning as selected
    from . import warnings as parent
    import pyparsing
    return selected is w.PyparsingWarning, parent is w, hasattr(pyparsing,'warnings')
"""
control('deletion',None,"""import pyparsing as p
import pyparsing.walker as walker
import sys
w=sys.modules['pyparsing.warnings']
print(p.warnings is w)
del p.warnings
print(walker.check(w))
""",'separate',walker)
control('fake-child',None,"""import pyparsing as p
import pyparsing.walker as walker
import sys
w=sys.modules['pyparsing.warnings']
class Counterfeit:
    __name__='pyparsing.warnings'
    PyparsingWarning=3
p.warnings=Counterfeit()
print(walker.check(w),p.warnings.PyparsingWarning)
""",'pass',walker)
print("PASS Legacy JIT prefixes 144/145 only. 146, direct dependency and parent deletion rejected.")
