"""真实字节前缀、独立闭包、同名新模块和惰性访问；不加载任何 provider。"""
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
def run(cmd,cwd,**env):
 return subprocess.run(cmd,cwd=cwd,env=dict(os.environ,**env),capture_output=True,timeout=150)
def audit(root,moved,tag):
 import json
 path=moved.parent/'internal'/'main.dll'
 doc=json.loads(run(['dotnet',Path(os.environ['RECORD_AUDIT']),path],root).stdout)
 assert sha(path.read_bytes())==doc['Sha256'].lower()
 ctor='[RyuPy.Runtime]RyuPy.Runtime.PyGenerator::.ctor[32;0;5]([RyuPy.Runtime]RyuPy.Runtime.PyResume,Object[],String,String,Object)->Void'
 factories=[m for m in doc['Methods'] if any(i['Op']=='newobj' and i['Arg']==ctor for i in m['IL'])]
 assert len(factories)==(2 if tag=='adverse' else 1)
 links=set()
 for m in factories:
  assert '<genexpr>[' in m['Name']
  (target,)=[i['Arg'] for i in m['IL'] if i['Op']=='ldftn']
  assert target not in links and '<genexpr>$resume' in target
  links.add(target)
  (resume,)=[n for n in doc['Methods'] if n['Name']==target]
  def ops(method):
   return [str(i['Arg']).split('::')[-1].split('[')[0] for i in method['IL'] if i['Op'] in ('call','ldstr')]
  # 对齐真实 PE 的 .0、定义环境、模块状态与所有者，不能仅凭生成器名字判断。
  emit=m['IL']
  q=resume['IL']
  def first_call(il,op):
   return next(j for j,i in enumerate(il) if i['Op']=='call' and ('::'+op+'[') in str(i['Arg']))
  def expect_arg(slot,arg):
   seq=['dup','ldc.i4.'+str(slot),'ldarg.'+str(arg),'stelem']
   assert any([t['Op'] for t in emit[j:j+4]]==seq for j in range(len(emit)))
  expect_arg(4,0)
  k=first_call(q,'ArrayGet')
  assert [i['Op'] for i in q[k-2:k+2]]==['ldarg.0','ldc.i8','call','stloc.0'] and int(q[k-1]['Arg'])==4
  assert q[first_call(q,'IterStart')-1]['Op']=='ldloc.0'
  if tag in ('generic','failed_import'):
   expect_arg(6,1)
   expect_arg(7,2)
   assert any(i['Op']=='ldarg.3' and emit[j+1]['Arg']==ctor for j,i in enumerate(emit))
   load=first_call(q,'LoadName')
   assert q[load-2]['Op']=='ldloc.3' and q[load-1]['Arg']=='factor'
   assert int(q[k+11]['Arg'])==7 and q[k+13]['Op']=='stloc.3'
   prefix=m['Name'].split('_<genexpr>')[0]
   (init,)=[n for n in doc['Methods'] if n['Name'].startswith(prefix+'___module_main[')]
   assert 'CreateModuleExecutionSourceWithCode' in ops(init)
   if tag=='failed_import': assert 'CallDirectGlobals' in ops(init)
   print('owner',init['Name'],emit[next(j for j,i in enumerate(emit) if i['Op']=='ldftn')]['Raw'],q[load]['Raw'])
  calls=ops(resume)
  assert calls.index('IterStart')<calls.index('IterNextOk')<calls.index('IterValue')<calls.index('GeneratorInput')
  assert 'IterNextOk' not in ops(m)
  if tag==122: assert 'StarArg' in calls and 'format' in calls
  if tag in ('generic','failed_import'): assert 'LoadName' in calls and 'factor' in calls and calls.count('CellGetFree')==2
  print('PE',tag,doc['Sha256'],target,sha((moved.parent/'internal'/'RyuPy.Runtime.dll').read_bytes()))
 name='___repr__[' if tag==122 else '_make['
 (outer,)=[ops(m) for m in doc['Methods'] if name in m['Name']]
 assert outer.index('CaptureDefinitionContext')<outer.index('CreateOwnedFunction')<outer.index('iter')
 i=outer.index('iter')
 assert outer[i:i+5]==['iter','EmptyArray','EmptyArray','CallBuiltin','CallValue1']
 if tag==122: assert outer.index('zip')<i and 'join' in outer[i+5:]
def check(tag,raw,main,mode='pass'):
 with tempfile.TemporaryDirectory() as d:
  root=Path(d)
  pkg='pyparsing' if isinstance(tag,int) else 'labels'
  p=root/'src'/pkg if tag!='direct' else root/'src'
  p.mkdir(parents=True)
  src=p/('__init__.py' if tag!='direct' else 'labels.py'); src.write_bytes(raw)
  entry=root/'src'/'main.py';entry.write_text(main)
  if tag=='failed_import': (p.parent/'holder.py').write_text('history=[]\n')
  ref=run([sys.executable,'-EBS',entry],root)
  print('ref',tag,sha(raw),sha(entry.read_bytes()),ref.returncode,ref.stdout,ref.stderr[:420],flush=True)
  assert ref.returncode==0 and not ref.stderr
  assert cli
  dest=root/'out'
  profile='--experimental-package-globals' if tag!='direct' else '--instance-direct-globals'
  r=run([cli,'--native',profile,'--instance-module',pkg,'build',entry,'-o',dest],root)
  print('build',tag,r.returncode,r.stderr[:1600].decode(),flush=True)
  exe=dest/'main'
  if base or mode=='reject':
   assert '直接globals能力域的生成器表达式'.encode() in r.stderr
   return r.returncode==1 and not exe.exists() and b'E0100' in r.stderr
  if r.returncode!=0 or not exe.is_file():return False
  assert src.read_bytes()==raw and entry.read_text()==main
  moved=dest.rename(root/'中文 搬迁')/'main'
  shutil.rmtree(root/'src')
  assert not any(x.suffix in ('.py','.pyc') or 'libpython' in x.name.lower() or x.name=='ryupy-cpython.json' for x in moved.parent.rglob('*'))
  audit(root,moved,tag)
  got=run([moved],root,PATH='',PYTHONPATH='/missing',PYTHONHOME='/missing')
  print('run',tag,got.returncode,got.stdout,got.stderr[:1100],flush=True)
  return (got.returncode,got.stdout,got.stderr)==(0,ref.stdout,b'')
generic=b"""factor=2
def make(source, op):
    local=1
    g=(op(n, factor, local) for n in source() if n%2==0)
    local=7
    return g
"""
events="""seen=[]
class Trace:
    def __init__(self):
        self.it=iter(range(6))
    def __iter__(self):
        seen.append('iter')
        return self
    def __next__(self):
        seen.append('next')
        return next(self.it)
def source():
    seen.append('source')
    return Trace()
def op(n, factor, local):
    seen.append(n)
    return (n,factor,local)
"""
first="""import labels as p
g=p.make(source,op)
print(seen)
p.factor=9
print(next(g),seen)
p.factor=12
print(g.send(None),seen)
g.close()
print(next(g,'closed'),seen)
g=p.make(source,op)
del p.factor
try:
    next(g)
except NameError:
    print('missing')
print(next(g,'closed'),seen)
p.factor=42
g=p.make(source,op)
print(next(g))
err=RuntimeError('stop')
try:
    g.throw(err)
except RuntimeError as exc:
    print(exc is err,next(g,'closed'),seen)
"""
retry=generic+b"""import holder
if not holder.history:
    holder.history.append((globals(),make(holder.source,holder.op)))
    [][0]
"""
repeat="""import holder
import sys
holder.source=source
holder.op=op
try:
    import labels
except IndexError:
    print('labels' in sys.modules,seen)
old,g=holder.history[0]
import labels as p
h=p.make(source,op)
old['factor']=4
p.factor=5
print(next(g),next(h),seen)
old['factor']=7
p.factor=9
print(next(g),next(h),seen)
old['factor']=old
p.factor=p.__dict__
print(old is not p.__dict__,next(g)[1] is old,next(h)[1] is p.__dict__)
g.close()
h.close()
"""
real="""import pyparsing as p
c=p.version_info
x=c(3,1,2,'candidate',4)
print(repr(x),x.__repr__(),c.__repr__(x))
seen=[]
class Scanner:
    def __init__(self, fields, row):
        self.it=zip(fields,row)
    def __iter__(self):
        seen.append('iter')
        return self
    def __next__(self):
        seen.append('next')
        return next(self.it)
def z(fields,row):
    seen.append(('zip',fields is c._fields,row is x))
    return Scanner(fields,row)
p.zip=z
print(repr(x),seen)
del p.zip
print(repr(x),seen)
"""
checks=[('generic',generic,events+first,'pass'),('failed_import',retry,events+repeat,'pass'),(122,b''.join(body.splitlines(True)[:122]),real,'pass')]
assert sha(checks[2][1])==locks[122]
ext="""import labels as p
def bad_iter():
    raise err
err=ValueError('test')
try:
    p.make(bad_iter,op)
except ValueError as exc:
    print(exc is err,seen)
class Broken:
    def __iter__(self):
        raise err
try:
    p.make(Broken,op)
except ValueError as exc:
    print(exc is err,seen)
def bad_op(n,f,l):
    raise err
g=p.make(source,bad_op)
print(seen)
try:
    next(g)
except ValueError as exc:
    print(exc is err,next(g,'closed'),seen)
g=p.make(source,bad_op)
g.close()
print(next(g,'closed'),seen)
def trap(x):
    raise RuntimeError('iter shadow')
p.iter=trap
def other():
    return [10,11,12]
a=p.make(source,op)
b=p.make(other,op)
p.factor=75
print(next(a),next(b),next(a),next(b),seen)
b.close()
print(next(a),next(b,'closed'),next(a,'done'),seen)
print('n' in p.__dict__,'.0' in p.__dict__)
"""
extra=generic+b"""def pair(xs):
    ref=[]
    return ref,(ref for n in xs)
"""
ext+="""ref,c=p.pair([1,2])
ref.append('late')
print(next(c) is ref,next(c))
"""
checks.append(('adverse',extra,events+ext,'pass'))
for tag,expr in [('nested','((n for n in xs) for m in xs)'),('multi','(n for n in xs for m in xs)'),('walrus','((m:=n) for n in xs)'),('async','(n async for n in xs)'),('globals','(globals() for n in xs)'),('locals','(locals() for n in xs)'),('import','(__import__("z") for n in xs)'),('unpack','(n for n,m in xs)')]:
 checks.append((tag,('def gen(xs):\n    return '+expr+'\n').encode(),'import labels\n','reject'))
checks.append(('module',b'gen=(n for n in [1,2])\n','import labels\n','reject'))

def cold_controls():
 # CP 的故意急切反例只供比对。实际产品输入始终保持普通生成器表达式。
 import types
 env={}
 exec(events+generic.decode(),env)
 g=env['make'](env['source'],env['op'])
 assert isinstance(g,types.GeneratorType)
 assert g.gi_code.co_varnames[0]=='.0' and g.gi_code.co_argcount==1
 assert g.gi_frame.f_locals['.0'].__class__ is env['Trace']
 assert env['seen']==['source','iter']
 env['factor']=9
 assert next(g)==(0,9,7)
 g.close()
 assert g.gi_frame is None
 eager={}
 exec(events+generic.decode().replace('g=(op','g=[op').replace('==0)','==0]'),eager)
 result=eager['make'](eager['source'],eager['op'])
 assert result==[(0,2,1),(2,2,1),(4,2,1)] and eager['seen'].count('next')==7
 print('CP-only',sys.version.split()[0],env['seen'],result,eager['seen'])
cold_controls()
checks.append(('direct',generic,events+first,'reject'))
checks.sort(key=lambda row: row[0]!='failed_import')
results=[check(*args) for args in checks]
print(results)
assert all(results)
