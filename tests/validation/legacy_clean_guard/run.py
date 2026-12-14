"""Two combined programs. Only ordinary is a CP positive; typed must match pristine stock."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fixtures(typed):
    p = Path(__file__).with_name('cases.json')
    assert sha(p)=='186f5e112b0f33f7b0145b184a7d56c77a28aacd418bc1ab6a27d3681a661175'
    data = json.loads(p.read_bytes())
    keys = ['generic','io'] if typed else ['normal','wrapper','supzero','supins','rebind','aliasstate']
    def source(k):
        code = data[k]['text']
        # Disjoint class names in combined source. No printed name or logic changes.
        if k in ('supzero','supins','io'):
            code = re.sub(r'\b(Parent|Child|Alias|Box)\b',lambda m:k+m.group(),code)
        return code
    return '\n\n'.join(source(k) for k in keys),''.join(data[k]['cp'] for k in keys).encode()


def helper(w, d, typed):
    p = w/'helper.py'
    assert sha(p)=='628fb4230dcb703f944bcaaf527cf4ca4954fc6b8292cdcdfc3880f8089da1fb'
    text = p.read_text()
    old = "modules['contextlib']['provider'] == 'csharp_runtime'"
    new = ("set(modules) == {'__main__','typing'} and modules['typing']['provider'] == 'csharp_runtime'"
           if typed else "set(modules) == {'__main__'}")
    new += " and Path(modules['__main__']['source']).resolve(strict=True) == (root.parent.parent / 'minimal.py').resolve(strict=True)"
    read = "    modules = json.loads(plan.read_bytes())['modules']"
    copy = 'for file in (plan, project, rsp):'
    assert text.count(old)==text.count(read)==text.count(copy)==1
    text = text.replace(read,"    shutil.copyfile(plan, d / plan.name)\n"+read)
    script = d/'helper.py.txt'
    script.write_text(text.replace(old,new).replace(copy,'for file in (project, rsp):'))
    return runpy.run_path(str(script))


def run(d,name,cmd,env=None):
    p = subprocess.run(cmd,capture_output=True,cwd=d,env=env,timeout=180)
    (d/(name+'.stdout')).write_bytes(p.stdout)
    (d/(name+'.stderr')).write_bytes(p.stderr)
    (d/(name+'.exit')).write_text(str(p.returncode))
    assert p.returncode==0, (name,p.stderr[-600:])
    return p


def main():
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    w = Path(sys.argv[1])
    arm, group = sys.argv[2:]
    assert arm in ('stock','guard') and group in ('typed','ordinary')
    typed = group=='typed'
    assert typed or arm=='guard'
    assert Path.cwd()==w/arm
    d = w/'receipt'/(arm+'-'+group)
    d.mkdir()
    target = w/('target-'+arm)
    tool = target/'debug/ryupy'
    embedded, = tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    dotnet = Path(shutil.which('dotnet')).resolve(strict=True)
    source, oracle = fixtures(typed)
    gate = helper(w,d,typed)
    expected = oracle if not typed else b'identity True True True True True\nunbound True True\n'*2
    assert (expected==oracle)==(not typed)
    with tempfile.TemporaryDirectory(dir=w) as tmp:
        src = Path(tmp)/'minimal.py'
        src.write_text(source)
        for k,v in [('cp9','3.9.25'),('cp12','3.12.13')]:
            cp = w/k/'bin/python'
            assert subprocess.check_output([cp,'-IBS','-c','import platform;print(platform.python_version())']).strip()==v.encode()
            p = run(d,k,[cp,'-IBS',src])
            assert not p.stderr and p.stdout==oracle
        out = Path(tmp)/'out'
        run(d,'jit-build',[tool,'--native','build',src,'-o',out])
        plan, = out.rglob('minimal.source-plan.json')
        mods = json.loads(plan.read_bytes())['modules']
        shutil.copyfile(plan,d/'jit-plan.json')
        assert mods['__main__']['provider']=='user_source'
        assert Path(mods['__main__']['source']).resolve(strict=True)==src
        assert set(mods)==({'__main__','typing'} if typed else {'__main__'})
        if typed:
            assert mods['typing']['provider']=='csharp_runtime'
        assert not any(x.is_symlink() or x.name.lower().startswith('libpython') or
                       x.name.lower() in ('ryupy.cpython.dll','cpython-provider.json') or
                       x.suffix.lower() in ('.py','.pyc','.pyo','.pyz') for x in out.rglob('*'))
        trial = d/'trial'/'internal'
        shutil.copytree(out,trial.parent)
        assert sha(trial/'RyuPy.Runtime.dll')==sha(embedded)
    assert not Path(tmp).exists()
    p = run(d,'jit',[dotnet,trial/'minimal.dll'],dict(PATH='/missing',DOTNET_ROOT=str(dotnet.parent),
        HOME=str(d),PYTHONPATH='/missing',PYTHONHOME='/missing',LC_ALL='C.UTF-8'))
    assert p.stdout==expected and not p.stderr
    evidence = dict(arm=arm,typed=typed,cp_exact=not typed,source=hashlib.sha256(source.encode()).hexdigest(),
                    cli=sha(tool),runtime=sha(embedded),pe=sha(trial/'minimal.dll'),promotion=False)
    (d/'scope.json').write_text(json.dumps(evidence,indent=2))
    fixture = {'cases':{'minimal':source},'expected':{'minimal':sha(d/'jit.stdout')}}
    errors=[]
    for mode in ('standalone','onefile'):
        try:
            gate['publish'](target,d,fixture,mode=='onefile')
            info=json.loads((d/mode/'verified.json').read_bytes())
            assert info['source']==evidence['source'] and info['compiler']==evidence['cli']
            for label in ('plain','traced'):
                row = (d/mode/(label+'.stdout')).read_bytes()
                assert row==expected and (row==oracle)==(not typed)
                if typed and arm=='guard':
                    assert row==(w/'receipt/stock-typed'/mode/(label+'.stdout')).read_bytes()
        except Exception as ex:
            errors.append((mode,repr(ex)))
    assert not errors,errors


if __name__=='__main__':
    main()
