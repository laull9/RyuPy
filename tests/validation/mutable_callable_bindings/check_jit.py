"""Focused real CLI diagnostic: all process receipts preserved even on one semantic failure."""
import hashlib,pathlib,shutil,subprocess,sys
root,work,cli,cp39,cp312=map(pathlib.Path,sys.argv[1:])
work.mkdir()
fixtures=root/"tests/validation/mutable_callable_bindings"
failures=[]
def run(argv,cwd):
    r=subprocess.run([str(x) for x in argv],cwd=cwd,capture_output=True)
    print("ACTUAL_MUTABLE",list(map(str,argv)),r.returncode,r.stdout,r.stderr,flush=True)
    return r.returncode,r.stdout,r.stderr
for label in ("cross","alias","callback","unknown","zero","getattr_alias","default_mixed"):
    d=work/label;d.mkdir();f=d/(label+".py");shutil.copy2(fixtures/f.name,f)
    for name in ("subject.py","callback_subject.py","default_subject.py"):
        shutil.copy2(fixtures/name,d/name)
    print("EXACT_SOURCE",label,hashlib.sha256(f.read_bytes()).hexdigest(),flush=True)
    a=run([cp39,"-EBS",f],d);b=run([cp312,"-EBS",f],d)
    if a!=b or a[0]!=0 or a[2]:failures.append((label,"oracle",a,b));continue
    old=run([cli,"--native","run",f],d)
    new=run([cli,"--native","--native-mutable-callables","run",f],d)
    if label in ("cross","alias","callback","getattr_alias"):
        if old==a or new!=a:failures.append((label,"expected old red/new exact",old,new,a))
    elif label=="default_mixed":
        if new!=a:failures.append((label,"old guarded defaults/new full coexist",old,new,a))
    elif label=="unknown":
        wanted=(0,b"unknown cold refusal True 10\nknown ('new', 5)\n",b"")
        if a==wanted or new!=wanted:failures.append((label,"known positive/opaque cold non-CP",new,a))
    else:
        if old==a or new!=old:failures.append((label,"entry remains separate",old,new,a))
for name in ("entry","controls_native","guard","boundary"):
    d=work/("frozen-"+name);d.mkdir()
    for p in (root/"tests/validation/frozen_callable_bindings").glob("*.py"):
        if p.name!="check.py":shutil.copy2(p,d/p.name)
    f=d/(name+".py");a=run([cp39,"-EBS",f],d);b=run([cp312,"-EBS",f],d)
    old=run([cli,"--native","run",f],d);frozen=run([cli,"--native","--native-frozen-callables","run",f],d);mutable=run([cli,"--native","--native-mutable-callables","run",f],d)
    if a!=b:failures.append((name,"oracle",a,b))
    if name in ("entry","controls_native") and not (frozen==mutable==old==a):failures.append((name,"unchanged",old,frozen,mutable,a))
    if name=="guard":
        wanted=(0,b"same True True\nstable refused\ndynamic refused\nTrue True 6 ('old', 5) 6\nhost replacement (3, 4)\n",b"")
        if frozen!=wanted or mutable!=a:failures.append((name,"frozen boundary/new exact",frozen,mutable,a))
    if name=="boundary" and not (frozen==mutable==old!=a):failures.append((name,"old unsupported",old,frozen,mutable,a))
print("ACTUAL_MUTABLE_DIAGNOSTIC_FAILURES",failures,flush=True)
assert not failures
print("COMPLETE_REAL_MUTABLE_JIT_DIAGNOSTIC",flush=True)
