"""Original AnyIO file loaded as a standalone leaf, not package or scheduler acceptance."""
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile

HERE=Path(__file__).resolve().parent
previous=runpy.run_path(str(HERE.parent/'version_branch_probe/run.py'))
N,run,sha,save,clean=[previous[k] for k in ('N','run','sha','save','clean')]
ENTRY=HERE/'consumer.py'
OWNER=previous['OWNER']


def reference():
    assert len(cp)==2
    driver="""import hashlib,pathlib,runpy,sys
assert sys.version.split()[0]==sys.argv[1]
owner=pathlib.Path(sys.argv[2])
sys.path.insert(0,str(owner.parent))
runpy.run_path(sys.argv[3],run_name="__main__")
assert pathlib.Path(sys.modules["_resources"].__file__).resolve()==owner
assert not {"anyio","typing_extensions"}.intersection(sys.modules)
assert hashlib.sha256(owner.read_bytes()).hexdigest()==sys.argv[4]
"""
    for py,version in zip(cp,('3.12.13','3.13.3'),strict=True):
        p=run(out,version+'-consumer',[py,'-IBS','-c',driver,version,owner,ENTRY,OWNER])
        assert (p.returncode,p.stdout,p.stderr)==(0,"True True\nTrue True True\nabstract\nTrue True True True\nsuspend [True, 'begin']\nresult 3 [True, 'begin', 7, 'end']\nsuspend [True, 'begin']\nraised True [True, 'begin', 7, 'end']\n".encode(),b'')


def check(dst):
    with tempfile.TemporaryDirectory(dir=work) as td:
        root=Path(td)
        deps,build=root/'deps',root/'build'
        deps.mkdir()
        src=root/'main.py'
        original=deps/'_resources.py'
        shutil.copyfile(ENTRY,src)
        shutil.copyfile(owner,original)
        src.chmod(0o444)
        original.chmod(0o444)
        save(dst/'scope.json',dict(entry=sha(src.read_bytes()),dependencies={'_resources.py':OWNER}))
        p=N['compile_case'](tool,src,deps,build,dst,[])
        assert src.read_bytes()==ENTRY.read_bytes() and N['snapshot'](deps)=={'_resources.py':OWNER}
        plans=list(build.rglob('*.source-plan.json'))
        if plans:
            plan,=plans
            shutil.copyfile(plan,dst/'plan.json')
        if p.returncode:
            return 'BUILD_FAILURE'
        mods=json.loads(plan.read_bytes())['modules']
        for key,path in [('__main__',src),('_resources',original)]:
            assert mods[key]['provider']=='user_source' and mods[key]['registration']=='active'
            assert Path(mods[key]['source']).resolve(strict=True)==path
        assert mods['typing_extensions']['status']=='dependency_missing'
        assert mods['typing_extensions']['provider'] is None
        assert all(v['provider']=='csharp_runtime' for k,v in mods.items()
                   if k not in ('__main__','_resources','typing_extensions'))
        assert set(('typing','types','abc','sys')).issubset(mods)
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
    save(dst/'result.json',dict(pe=sha(dll.read_bytes()),runtime=runtime,full_package=False))
    return 'MOVED_MATCH' if rows[0]==(0,(out/'3.12.13-consumer.stdout').read_bytes(),b'') else 'DIVERGENCE'


if __name__=='__main__':
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    _,target,workspace,*cp=sys.argv
    out,work=Path(target),Path(workspace)
    locked=work/'locked'
    owner=locked/'anyio/abc/_resources.py'
    assert sha(owner.read_bytes())==OWNER
    reference()
    tool=work/'target-diagnostic/debug/ryupy'
    embedded,=tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    runtime=sha(embedded.read_bytes())
    assert json.loads((out/'tools.json').read_bytes())==dict(compiler=sha(tool.read_bytes()),runtime=runtime)
    dst=out/'consumer'
    dst.mkdir()
    result=check(dst)
    save(out/'consumer-result.json',dict(consumer=result,scheduler=False,package=False))
    assert N['snapshot'](locked)==json.loads((out/'wheel-sources.json').read_bytes())
    assert result=='MOVED_MATCH'
    assert json.loads((out/'results.json').read_bytes())==dict(
        guard='CONTROL_MATCH',hook='CONTROL_MATCH',self='SELF_SURFACE_ONLY',
        without='DEFINITION_ONLY',**{'with':'EXTENSION_BUILD_FRONTIER'})
