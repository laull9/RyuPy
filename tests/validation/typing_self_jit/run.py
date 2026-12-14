"""Single candidate, narrow Self semantics plus exact predecessor diagnostic. No package claim."""
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import traceback

HERE=Path(__file__).resolve().parent
previous=runpy.run_path(str(HERE.parent/'version_branch_probe/run.py'))
N,run,sha,save,clean=[previous[k] for k in ('N','run','sha','save','clean')]
CASES=('noreturn','forms','base','annotations','delself','identity')


def reference():
    for py,ver in zip(cp,previous['VERSIONS'],strict=True):
        for mode in ('with','without'):
            p=run(out,ver+'-'+mode+'-split',[py,'-IBS',HERE/'split.py',locked,mode])
            expected=(b'stdlib typing.Self True\n' if ver!='3.9.25' else
                      b'stdlib-missing\nextension typing_extensions.Self Self\n' if mode=='with' else
                      b'stdlib-missing\nextension-missing\n')
            assert (p.returncode,p.stdout,p.stderr)==(0,expected,b'')
        if ver=='3.9.25':
            continue
        for case in CASES:
            p=run(out,ver+'-'+case,[py,'-IBS',source(case)])
            assert not p.returncode and not p.stderr and p.stdout
            assert p.stdout==(out/('3.12.13-'+case+'.stdout')).read_bytes()


def source(case):
    if case=='noreturn':
        p=work/'code/tests/e2e/phase3/m3_7_typing_noreturn_supported.py'
        assert sha(p.read_bytes())=='52e6eda8542f09371e0c222a64983ab4bff2fd759b3207879bbe829e0e3ca4f1'
        return p
    return HERE/(case+'.py')


def check(case,dst):
    with tempfile.TemporaryDirectory(dir=work) as td:
        root=Path(td)
        deps,build=root/'deps',root/'build'
        deps.mkdir()
        src=root/'main.py'
        raw=source(case).read_bytes()
        src.write_bytes(raw)
        src.chmod(0o444)
        save(dst/'scope.json',dict(entry=sha(raw),original=False,dependencies={}))
        p=N['compile_case'](tool,src,deps,build,dst,[])
        assert src.read_bytes()==raw and not list(deps.iterdir())
        if p.returncode:
            return 'BUILD_FAILURE'
        plan,=build.rglob('main.source-plan.json')
        shutil.copyfile(plan,dst/'plan.json')
        mods=json.loads(plan.read_bytes())['modules']
        assert mods['__main__']['provider']=='user_source'
        assert Path(mods['__main__']['source']).resolve(strict=True)==src
        assert mods['typing']['status']=='runtime_registered'
        assert all(v['provider']=='csharp_runtime' for k,v in mods.items() if k!='__main__')
        assert not any(x.is_symlink() or x.name.lower().startswith('libpython') or
                       x.name in ('RyuPy.CPython.dll','cpython-provider.json') or
                       x.suffix.lower() in ('.py','.pyc','.pyo','.pyz') for x in build.rglob('*'))
        app=dst/'moved 异地'
        shutil.copytree(build,app)
    assert not root.exists()
    dll=app/'internal/main.dll'
    rt=app/'internal/RyuPy.Runtime.dll'
    assert sha(rt.read_bytes())==runtime and dll.read_bytes()[:2]==b'MZ'
    dotnet=Path(shutil.which('dotnet')).resolve(strict=True)
    env=dict(PATH='/missing',HOME=str(dst),DOTNET_ROOT=str(dotnet.parent),
             PYTHONPATH='/missing',PYTHONHOME='/missing',LC_ALL='C.UTF-8')
    trace=dst/'trace.txt'
    rows=[]
    for step,cmd in [('plain',[dotnet,dll]),('traced',[shutil.which('strace'),'-f','-s','4096',
                       '-e','trace=%file,execve,execveat','-o',trace,'--',dotnet,dll])]:
        p=run(dst,step,cmd,cwd=dst,env=env)
        rows.append((p.returncode,p.stdout,p.stderr))
    assert rows[0]==rows[1] and clean(trace.read_bytes())
    save(dst/'result.json',dict(pe=sha(dll.read_bytes()),runtime=runtime,original=False,complete=False))
    return ('MOVED_MATCH' if rows[0]==(0,(out/('3.12.13-'+case+'.stdout')).read_bytes(),b'')
            else 'DIVERGENCE')


if __name__=='__main__':
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    _,target,workspace,*cp=sys.argv
    out,work=Path(target),Path(workspace)
    locked=work/'locked'
    reference()
    assert N['snapshot'](locked)==json.loads((out/'wheel-sources.json').read_bytes())
    tool=work/'target-diagnostic/debug/ryupy'
    embedded,=tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    runtime=sha(embedded.read_bytes())
    assert json.loads((out/'tools.json').read_bytes())==dict(compiler=sha(tool.read_bytes()),runtime=runtime)
    results={}
    for case in CASES:
        dst=out/case
        dst.mkdir()
        try:
            results[case]=check(case,dst)
        except Exception:
            results[case]='HARNESS_ERROR'
            (dst/'failure.txt').write_text(traceback.format_exc())
        save(out/'special-results.json',results)
        print(case,results[case],flush=True)
    assert results==dict.fromkeys(CASES,'MOVED_MATCH')
    assert json.loads((out/'results.json').read_bytes())==dict(
        guard='CONTROL_MATCH',hook='CONTROL_MATCH',self='SELF_SURFACE_ONLY',
        without='DEFINITION_ONLY',**{'with':'EXTENSION_BUILD_FRONTIER'})
