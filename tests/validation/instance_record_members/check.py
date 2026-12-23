"""真实字节前缀、独立记录、同名新模块和重绑装饰器；不加载任何 provider。"""
from pathlib import Path
from hashlib import sha256
import os,tarfile,sys,tempfile,subprocess,shutil
assert len(sys.argv) in (3,4) and (len(sys.argv)==3 or sys.argv[3]=='base')
assert __debug__ and sys.version_info[:3] in ((3,9,25),(3,12,13))
dist=Path(sys.argv[1])
sha=lambda raw:sha256(raw).hexdigest()
assert sha(dist.read_bytes())=='a1bac0ce561155ecc3ed78ca94d3c9378656ad4c94c1270de543f621420f94ad'
with tarfile.open(dist) as tar: body=tar.extractfile('pyparsing-3.1.2/pyparsing/__init__.py').read()
assert sha(body)=='946049f0c323d415bf58dbec3b41f308dfaf2fcad4cff1e1db06a77098182877'
locks={115:'7371678fc56bc13a47907ef26976577262f0af2ab875a2bb854789134a18a70b',118:'c2cd273f3295e3ea165368d2189a961153f59ce45a7fba766448a3639f627b7b',122:'5a48216e3b55c44dad1f0bb501268d462d8f90c1a48a32d560fa3ef505b49485'}
cli=Path(sys.argv[2]).resolve(strict=True) if len(sys.argv)>2 else None
base=len(sys.argv)>3
a="""import pyparsing as p
c=p.version_info
x=c(3,1,2,'candidate',4)
print(x.__version__,c(3,1,2,'final',1).__version__)
try:
 print(c(3,1,2,'',0).__version__)
except IndexError:
 print('IndexError')
try:
 x.__version__='override'
except AttributeError:
 print('AttributeError')
print(c.__version__.fget.__globals__ is p.__dict__, c.__version__.fget.__qualname__)
"""
b="""bound=x.__str__
try:
 print(str(x))
except NameError:
 print('NameError')
p.__name__='old'
p.__version_time__='t1'
print(bound(),str(x),c.__str__(x))
p.__version_time__='t2'
print(x.__str__(), c.__str__.__module__)
del p.__version_time__
try:
 print(bound())
except NameError:
 print('NameError')
p.__version_time__='t3'
print(str(x))
"""
ind=b"""from typing import NamedTuple as Factory
class Label(Factory):
    value: str
    @property
    def text(row):
        local=row.value
        return prefix+local
    def show(row):
        return row.text+suffix
"""
entry="""import labels as p
p.prefix='A'
p.suffix='.'
x=p.Label('x')
bound=x.show
print(bound(),p.Label.text.fget.__globals__ is p.__dict__,p.Label.show.__globals__ is p.__dict__)
p.prefix='C'
print(bound(),'local' in p.__dict__,'row' in p.__dict__)
del p.prefix
try:
 print(bound())
except NameError:
 print('NameError')
p.prefix='D'
print(bound())
"""
again="""import sys
del sys.modules['labels']
import labels as q
q.prefix='B'
q.suffix='!'
print(q is not p,q.Label is not p.Label,q.Label('x').show(),bound())
"""
fake=b"""real=property
def property(f):
    print('unexpected-decorator')
    return real(other)
def other(row):
    return 'fake'
"""
failbody=ind+b"""import holder
prefix='A'
suffix='.'
if not holder.history:
    holder.history.append((globals(), Label, Label('x').show))
    [][0]
"""
retryentry="""import sys
import holder
try:
    import labels
except IndexError:
    print('discarded','labels' in sys.modules)
old,cls,bound=holder.history[0]
import labels as new
new.prefix='B'
new.suffix='!'
print(new.Label is not cls, new.__dict__ is not old, new.Label('x').show(),bound())
print(cls.show.__globals__ is old,cls.text.fget.__globals__ is old,new.Label.show.__globals__ is new.__dict__)
old['prefix']='C'
print(bound(),new.Label('x').show())
del old['prefix']
try:
    print(bound())
except NameError:
    print('NameError')
old['prefix']='D'
print(bound())
"""
def run(cmd,cwd,**env):
 return subprocess.run(cmd,cwd=cwd,env=dict(os.environ,**env),capture_output=True,timeout=150)
def audit(root,moved,tag):
 import json
 path=moved.parent/'internal'/'main.dll'
 pefile=Path(os.environ['RECORD_AUDIT']).resolve(strict=True)
 doc=json.loads(run(['dotnet',pefile,path],root).stdout)
 assert sha(path.read_bytes())==doc['Sha256'].lower()
 prefix='[RyuPy.Runtime]RyuPy.Runtime.'
 marker=prefix+'PyLexicalClassFactory::RecordMember[0;0;6](Object,String,Object,Object,Int64,Int64)->Void'
 (method,)=[m for m in doc['Methods'] if any(i['Op']=='call' and i['Arg']==marker for i in m['IL'])]
 il=[i for i in method['IL'] if i['Op']=='call']
 pre=next(n for n,i in enumerate(il) if 'PyLexicalClassFactory::PrepareNamedTuple[' in str(i['Arg']))
 end=next(n for n,i in enumerate(il) if 'PyLexicalClassFactory::Finish[' in str(i['Arg']))
 calls=il[pre+1:end]
 assert all('::CallValue[' not in i['Arg'] for i in calls)
 members=[i for i in calls if i['Arg']==marker]
 assert len(members)==(1 if tag==115 else 2)
 for m in members:
  assert m['Raw'].startswith('28') and m['Raw'].endswith('0A') and len(m['Raw'])==10
  j=calls.index(m)
  assert '::FunctionModule[' in calls[j-1]['Arg'] and '::CreateOwnedFunction' in calls[j-2]['Arg']
 print('PE',tag,doc['Sha256'],method['Name'],[(i['Offset'],i['Raw']) for i in members],sha((moved.parent/'internal'/'RyuPy.Runtime.dll').read_bytes()))
def check(tag,raw,main,mode='pass'):
 with tempfile.TemporaryDirectory() as d:
  root=Path(d)
  pkg='pyparsing' if isinstance(tag,int) else 'labels'
  p=root/'src'/pkg
  p.mkdir(parents=True)
  src=p/'__init__.py'; src.write_bytes(raw)
  entry=p.parent/'main.py';entry.write_text(main)
  if tag=='failed_import': (p.parent/'holder.py').write_text('history=[]\n')
  ref=run([sys.executable,'-EBS',entry],root)
  print('ref',tag,sha(raw),sha(entry.read_bytes()),ref.returncode,ref.stdout,ref.stderr[:420],flush=True)
  if mode!='reject':
   if tag=='failed_import':assert ref.stdout==b'discarded False\nTrue True Bx! Ax.\nTrue True True\nCx. Bx!\nNameError\nDx.\n'
   assert ref.returncode==0 and not ref.stderr
   if mode=='fake':assert ref.stdout==b'unexpected-decorator\nfake\n'
  assert cli
  dest=root/'out'
  r=run([cli,'--native','--experimental-package-globals','--instance-module',pkg,'build',entry,'-o',dest],root)
  print('build',tag,r.returncode,r.stderr[:1600].decode(),flush=True)
  exe=dest/'main'
  if base or mode=='reject':
   if tag==122:assert '直接globals能力域的生成器表达式'.encode() in r.stderr
   return r.returncode==1 and not exe.exists() and b'E0100' in r.stderr
  if r.returncode!=0 or not exe.is_file():return False
  assert src.read_bytes()==raw
  moved=dest.rename(root/'中文 搬迁')/'main'
  shutil.rmtree(root/'src')
  assert not any('libpython' in x.name.lower() or x.name=='ryupy-cpython.json' for x in moved.parent.rglob('*'))
  audit(root,moved,tag)
  got=run([moved],root,PATH='',PYTHONPATH='/missing',PYTHONHOME='/missing')
  print('run',tag,got.returncode,got.stdout,got.stderr[:1100],flush=True)
  if mode=='unsupported_alias_deletion':
   assert ref.stdout.endswith(b'True True Bx! Dx.\n')
   print('KNOWN_UNSUPPORTED: explicit sys.modules deletion; not reload coverage')
   return got.returncode==1 and b'sys.modules aliases: deletion is not implemented' in got.stderr and got.stdout==ref.stdout.split(b'True True Bx!')[0]
  if mode=='fake':
   return got.returncode==1 and not got.stdout and b'instance record requires canonical member' in got.stderr
  return (got.returncode,got.stdout,got.stderr)==(0,ref.stdout,b'')
checks=[]
for n in (115,118,122):
 raw=b''.join(body.splitlines(True)[:n]);assert sha(raw)==locks[n]
 checks.append((n,raw,a+(b if n>115 else ''),'reject' if n==122 else 'pass'))
checks.extend([('ordinary',ind,entry),('failed_import',failbody,retryentry),('alias_deletion',ind,entry+again,'unsupported_alias_deletion'),('fake',fake+ind,"import labels as p\nprint(p.Label('x').text)\n",'fake')])
for tag,needle,repl in [('stacked',b'@property',b'@property\n    @property'),('default',b'show(row)',b'show(row=None)'),('duplicate',b'def show(',b'def text('),('field',b'def show(',b'def value('),('annotated',b'show(row)',b'show(row: int)'),('super',b'return row.text+suffix',b'return super()'),('late',b'return row.text+suffix',b'return row.text+suffix\n    other: int')]:
 checks.append((tag,ind.replace(needle,repl),'import labels\n','reject'))
import json
contract=json.loads(Path(__file__).with_name('contract.json').read_text())
assert contract['prefix_sha256']=={str(k):v for k,v in locks.items()}
assert contract['sdist_sha256']==sha(dist.read_bytes()) and contract['initializer_sha256']==sha(body)
assert contract['builtin_identity']=='ReferenceEquals(decorator, PyOps.BuiltinFunction("property"))'
failed=[t[0] for t in checks if not check(*t)]
print('failed',failed)
assert not failed
