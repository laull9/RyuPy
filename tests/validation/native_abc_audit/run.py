"""Measure existing ABC behavior; no compatibility credit for a held or divergent case."""
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import traceback

HERE = Path(__file__).resolve().parent
N = runpy.run_path(str(HERE.parent/'anyio_native_frontier/probe.py'))
run, save, sha = [N[k] for k in ('run','save','sha')]
clean = runpy.run_path(str(HERE.parent/'dataclass_no_eq/verify.py'))['clean']
CASES = ('ordinary','dual','marker','snapshot','message','reflection','user','identity',
         'meta','decorator','context','resource','original')
VERSIONS = ('3.9.25','3.12.13','3.13.3')
ORIGINAL = '86b6f42d75201d2a778bc1ba5bc249721773297820d66d13f8beee7579afdb2d'


def source(case):
    if case=='original':
        raw = (work/'locked/anyio/abc/_resources.py').read_bytes()
        assert sha(raw)==ORIGINAL
        return raw
    return (HERE/(case+'.py')).read_bytes()


def reference():
    assert len(cp)==3
    files = N['unpack'](work/'wheels',work/'locked')
    save(out/'wheel-sources.json',files)
    driver = ('import sys,runpy;assert sys.version.split()[0]==sys.argv[1];'
              'runpy.run_path(sys.argv[2],run_name="__main__")')
    for case in CASES:
        streams = []
        for py,version in zip(cp,VERSIONS,strict=True):
            if case=='original' and version=='3.9.25':
                continue
            p = work/'locked/anyio/abc/_resources.py' if case=='original' else HERE/(case+'.py')
            assert p.read_bytes()==source(case)
            result = run(out,case+'-'+version,[py,'-IBS','-c',driver,version,p])
            assert not result.returncode and not result.stderr and (result.stdout or case=='original')
            streams.append(result.stdout)
        if case in ('message','resource'):
            assert streams[0]!=streams[1]==streams[2]
        else:
            assert all(x==streams[0] for x in streams)
    assert N['snapshot'](work/'locked')==files


def check(case,dst):
    with tempfile.TemporaryDirectory(dir=work) as td:
        root=Path(td)
        src,deps,build=root/'main.py',root/'deps',root/'build'
        deps.mkdir()
        raw=source(case)
        src.write_bytes(raw)
        src.chmod(0o444)
        save(dst/'scope.json',dict(entry=sha(raw),flags=[],original=case=='original'))
        p=N['compile_case'](tool,src,deps,build,dst,[])
        assert src.read_bytes()==raw and not list(deps.iterdir())
        if p.returncode:
            assert p.returncode==1 and not list(build.rglob('main.dll'))
            if b'[E0100]' in p.stderr:
                return 'HIR_HELD' if b'stage=hir' in p.stderr else 'COMPILE_HELD'
            return 'BUILD_FAILURE'
        plan, = build.rglob('main.source-plan.json')
        shutil.copyfile(plan,dst/'plan.json')
        mods=json.loads(plan.read_bytes())['modules']
        assert mods['__main__']['provider']=='user_source'
        assert Path(mods['__main__']['source']).resolve(strict=True)==src
        assert all(v['provider']=='csharp_runtime' for k,v in mods.items() if k!='__main__')
        if case in CASES[:8]:
            assert 'collections.abc' in mods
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
    cp_match={version:rows[0]==(0,(out/(case+'-'+version+'.stdout')).read_bytes(),b'')
              for version in VERSIONS if case!='original' or version!='3.9.25'}
    save(dst/'result.json',dict(pe=sha(dll.read_bytes()),runtime=runtime,cp_match=cp_match))
    if p.returncode:
        if p.returncode!=1:
            return 'PROCESS_ERROR'
        for err in ('NotImplementedError','ImportError','ModuleNotFoundError','AttributeError'):
            if (err+':').encode() in p.stderr:
                return 'RUNTIME_'+err
        return 'RUNTIME_ERROR'
    if case=='original':
        return 'DEFINITION_ONLY'
    if all(cp_match.values()):
        return 'MOVED_MATCH'
    return 'VERSION_SPLIT' if any(cp_match.values()) else 'DIVERGENCE'


if __name__=='__main__':
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    _,stage,target,workspace,*cp=sys.argv
    out,work=Path(target),Path(workspace)
    if stage=='reference':
        N['acquire'](work/'wheels',out)
        reference()
        sys.exit()
    assert stage=='jit'
    tool=work/'target/debug/ryupy'
    embedded, = tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    runtime=sha(embedded.read_bytes())
    save(out/'abc-tools.json',dict(compiler=sha(tool.read_bytes()),runtime=runtime))
    results={}
    for case in CASES:
        dst=out/('abc-'+case)
        dst.mkdir()
        try:
            result=check(case,dst)
        except Exception:
            result='HARNESS_ERROR'
            (dst/'failure.txt').write_text(traceback.format_exc())
        results[case]=result
        save(out/'abc-results.json',results)
        print(case,result,flush=True)
    assert N['snapshot'](work/'locked')==json.loads((out/'wheel-sources.json').read_bytes())
    if any(v!='MOVED_MATCH' for k,v in results.items() if k!='original') or results['original']!='DEFINITION_ONLY':
        raise RuntimeError('ABC contract incomplete; see per-case diagnostics')
