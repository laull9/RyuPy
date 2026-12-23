# Deliberate refusals, not successful Python executions. A failed class must
# not be usable through a leaked type wrapper. Imported, duplicate and
# unrelated classes cannot obtain a fresh definition site's authority.
from pathlib import Path
import os, subprocess, sys, tempfile

cases={
"escaped":"""leaked=[]
class M(type):
    def __init__(cls,name,bases,attrs):
        leaked.append(super(M,cls).__call__)
        raise ValueError("stop")
try:
    M("X", (), {"__module__": __name__, "__slots__": ()})
except ValueError:
    print(type(leaked[0]()).__name__)
""",
"foreign_product":"""class M(type):
    def owner(cls):
        return __class__
class A(metaclass=M):
    __slots__=()
class B(metaclass=M):
    __slots__=()
A.value=B()
print(type(A.value) is B)
""",
"same_metaclass":"""class M(type):
    def owner(cls):return __class__
class A(metaclass=M):
    __slots__=()
class M(type):
    def owner(cls):return __class__
class B(metaclass=M):
    __slots__=()
print(A.owner() is not B.owner(), B.owner() is M)
""",
"imported":"""from owner import M
class X(metaclass=M):
    __slots__=()
print(X.owner() is M)
""",
"unbound":"""class M(type):
    def __call__(cls):
        return super(M,cls).__call__()
class X(metaclass=M):
    __slots__=()
print(super(M,M).__call__.__name__)
"""}

expected={
    'escaped':(b'X\n','unpublished or foreign class'),
    'foreign_product':(b'True\n','post-definition protocol or descriptor mutation'),
    'same_metaclass':(b'True True\n','E0102'),
    'imported':(b'True\n','E0100'),
    'unbound':(b'__call__\n','explicit super class receivers'),
}
cli=Path(sys.argv[1])
for name,code in cases.items():
    with tempfile.TemporaryDirectory() as td:
        work=Path(td)
        app=work/'app.py'
        app.write_text(code)
        if name=='imported':
            (work/'owner.py').write_text('class M(type):\n    def owner(cls): return __class__\n')
        reference, marker=expected[name]
        for cp in ('CP9','CP12'):
            p=subprocess.run([os.environ[cp],'-BS',app],capture_output=True,cwd=work,timeout=60)
            assert (p.returncode,p.stdout,p.stderr)==(0,reference,b''),(name,p)
        out=work/'dist'
        p=subprocess.run([cli,'--native','build',app,'-o',out],capture_output=True,cwd=work,timeout=90)
        if marker.startswith('E01'):
            assert not (out/'app').exists()
        else:
            assert p.returncode==0,(name,p.stderr)
            app.unlink()
            assert not any(f.suffix in ('.py','.pyc') or 'python' in f.name.lower() for f in out.rglob('*'))
            env=dict(os.environ,PATH='',PYTHONHOME='/missing',PYTHONPATH='/missing')
            env.pop('PYTHON',None)
            p=subprocess.run([out/'app'],capture_output=True,cwd=work,env=env,timeout=60)
        assert p.returncode==1 and not p.stdout and marker in p.stderr.decode(),(name,p)
        print('explicit refusal',name,marker)
