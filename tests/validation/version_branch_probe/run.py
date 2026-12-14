"""Diagnostic only: static import inventory versus the branch actually reached.
No provider or Python execution allowed in the native arm. No package score.
"""
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import traceback

HERE=Path(__file__).resolve().parent
N=runpy.run_path(str(HERE.parent/'anyio_native_frontier/probe.py'))
run,save,sha=[N[k] for k in ('run','save','sha')]
clean=runpy.run_path(str(HERE.parent/'dataclass_no_eq/verify.py'))['clean']
VERSIONS=('3.9.25','3.12.13','3.13.3')
OWNER='86b6f42d75201d2a778bc1ba5bc249721773297820d66d13f8beee7579afdb2d'
EXT='4040ca1a1ecbee00d1385c12a93084d1c5bd46f0b774f07e5ae7e91c4f55e696'
CONTROLS=('guard','hook','self')
OBSERVATIONS=('without','with')


def reference(acquire=True):
    assert len(cp)==3
    if acquire:
        N['acquire'](work/'wheels',out)
        save(out/'wheel-sources.json',N['unpack'](work/'wheels',locked))
    for py,version in zip(cp,VERSIONS,strict=True):
        check=run(out,'py-'+version,[py,'-IBS','-c','import sys;print(sys.version.split()[0])'])
        assert not check.returncode and check.stdout.decode().strip()==version
        for case in CONTROLS:
            p=run(out,version+'-'+case,[py,'-IBS',HERE/(case+'.py')])
            if version=='3.9.25' and case!='hook':
                assert p.returncode==1 and not p.stdout
                assert (b'ImportError:' if case=='self' else b'ModuleNotFoundError:') in p.stderr
            else:
                assert not p.returncode and not p.stderr and p.stdout
        for mode in OBSERVATIONS:
            for variant in ('clean','trace','rebound'):
                p=run(out,version+'-'+mode+'-'+variant,[py,'-IBS',HERE/'owner.py',locked,mode,variant])
                assert not p.returncode and not p.stderr
                fallback=version=='3.9.25' or variant=='rebound'
                absent=fallback and mode=='without'
                prefix=('MISSING typing_extensions' if absent else
                        'DEFINED typing_extensions extension-loaded True' if fallback else
                        'DEFINED typing extension-loaded False')
                path=[] if variant=='clean' else [8,11] if absent else [8,11 if fallback else 9,13,16,16]
                assert p.stdout.decode()==prefix+' '+str(path)+'\n',(mode,variant,p.stdout)
    for case in CONTROLS:
        assert (out/('3.12.13-'+case+'.stdout')).read_bytes()==(out/('3.13.3-'+case+'.stdout')).read_bytes()


def check(case,dst):
    original=case in OBSERVATIONS
    with tempfile.TemporaryDirectory(dir=work) as td:
        root=Path(td)
        deps,build=root/'deps',root/'build'
        deps.mkdir()
        if case=='with':
            shutil.copyfile(locked/'typing_extensions.py',deps/'typing_extensions.py')
            info='typing_extensions-4.16.0.dist-info'
            shutil.copytree(locked/info,deps/info)
            assert sha((deps/'typing_extensions.py').read_bytes())==EXT
            for p in deps.rglob('*'):
                if p.is_file():
                    assert p.read_bytes()==(locked/p.relative_to(deps)).read_bytes()
                    p.chmod(0o444)
        deps_before=N['snapshot'](deps)
        src=root/('_resources.py' if original else 'main.py')
        raw=(locked/'anyio/abc/_resources.py' if original else HERE/(case+'.py')).read_bytes()
        if original:
            assert sha(raw)==OWNER
        src.write_bytes(raw)
        src.chmod(0o444)
        save(dst/'scope.json',dict(entry=sha(raw),dependencies=deps_before,original=original))
        p=N['compile_case'](tool,src,deps,build,dst,[])
        assert src.read_bytes()==raw and N['snapshot'](deps)==deps_before
        plans=list(build.rglob('*.source-plan.json'))
        if plans:
            plan,=plans
            shutil.copyfile(plan,dst/'plan.json')
        if p.returncode:
            info=N['classification'](p.returncode,p.stderr)
            if case=='with' and info['status']=='BUILD_BLOCKED' and p.returncode==1 and b'typing_extensions' in p.stderr:
                return 'EXTENSION_BUILD_FRONTIER'
            return 'BUILD_FAILURE'
        mods=json.loads((dst/'plan.json').read_bytes())['modules']
        assert mods['__main__']['provider']=='user_source'
        assert Path(mods['__main__']['source']).resolve(strict=True)==src
        missing={k for k,v in mods.items() if v['provider'] is None}
        if case=='without':
            assert missing=={'typing_extensions'}
        if case in ('hook','guard'):
            assert missing=={'unavailable_auxiliary_638'}
        if case=='self':
            assert not missing
        if case=='with':
            assert mods['typing_extensions']['provider']=='user_source'
            assert Path(mods['typing_extensions']['source']).resolve(strict=True)==deps/'typing_extensions.py'
        for k,v in mods.items():
            if k=='__main__' or case=='with' and k=='typing_extensions':
                continue
            assert v['provider']=='csharp_runtime' or (k in missing and v['status']=='dependency_missing')
        save(dst/'static.json',dict(missing=sorted(missing),complete=False))
        assert not any(x.is_symlink() or x.name.lower().startswith('libpython') or
                       x.name in ('RyuPy.CPython.dll','cpython-provider.json') or
                       x.suffix.lower() in ('.py','.pyc','.pyo','.pyz') for x in build.rglob('*'))
        app=dst/'moved 异地'
        shutil.copytree(build,app)
    assert not root.exists()
    dll=app/'internal'/(src.stem+'.dll')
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
    save(dst/'result.json',dict(pe=sha(dll.read_bytes()),runtime=runtime,original=original,complete=False))
    if case in ('guard','hook'):
        assert rows[0]==(0,(out/('3.12.13-'+case+'.stdout')).read_bytes(),b'')
        return 'CONTROL_MATCH'
    if p.returncode==1 and not p.stdout and b"ImportError: cannot import name 'Self' from 'typing'" in p.stderr:
        return 'MISSING_TYPING_SELF'
    if original and rows[0]==(0,b'',b''):
        return 'DEFINITION_ONLY'
    if case=='self' and rows[0]==(0,(out/'3.12.13-self.stdout').read_bytes(),b''):
        return 'SELF_SURFACE_ONLY'
    return 'UNCLASSIFIED_RUNTIME'


if __name__=='__main__':
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    _,stage,target,workspace,*cp=sys.argv
    out,work=Path(target),Path(workspace)
    locked=work/'locked'
    if stage=='reference':
        reference()
    else:
        assert stage=='diagnostic'
        tool=work/'target-diagnostic/debug/ryupy'
        embedded,=tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
        runtime=sha(embedded.read_bytes())
        save(out/'tools.json',dict(compiler=sha(tool.read_bytes()),runtime=runtime))
        results={}
        for case in CONTROLS+OBSERVATIONS:
            dst=out/case
            dst.mkdir()
            try:
                results[case]=check(case,dst)
            except Exception:
                results[case]='HARNESS_ERROR'
                (dst/'failure.txt').write_text(traceback.format_exc())
            save(out/'results.json',results)
            print(case,results[case],flush=True)
        assert results['guard']==results['hook']=='CONTROL_MATCH'
        assert results['self'] in ('SELF_SURFACE_ONLY','MISSING_TYPING_SELF')
        assert results['without'] in ('DEFINITION_ONLY','MISSING_TYPING_SELF')
        assert results['with'] in ('EXTENSION_BUILD_FRONTIER','DEFINITION_ONLY','MISSING_TYPING_SELF')
    assert N['snapshot'](locked)==json.loads((out/'wheel-sources.json').read_bytes())
