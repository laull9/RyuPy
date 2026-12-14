"""Declared root JIT only. Original owner is an unscored definition probe, not package acceptance."""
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
MARK = ["direct","asyncmark","snap","spoof","foreignfn","dictcopy","raw","wrapproperty","outsideproperty","wrapclassmethod","outsideclassmethod","wrapstaticmethod","outsidestaticmethod","fresh"]
META = HERE.parent/'signed_abc_meta'
BASE = HERE.parent/'native_abc_audit'
EXTRA = ('contract','shadow','plain','construct')
CASES = ('ordinary','dual','marker','snapshot','message','reflection','user','identity',
         'meta','decorator','context','resource','original') + EXTRA
PREVIOUS = CASES + tuple(MARK)
MARKDIR = HERE.parent/'signed_abstractmethod'
KW = ["basic","replace","rebound","failure","deco","aliasroot","attrroot","decfail","attrfake","builtintype","conflict","extra"]
ACTIVE = PREVIOUS + tuple(KW)
VERSIONS = ('3.9.25','3.12.13','3.13.3')
ORIGINAL = '86b6f42d75201d2a778bc1ba5bc249721773297820d66d13f8beee7579afdb2d'


def source(case):
    if case=='original':
        raw = (work/'locked/anyio/abc/_resources.py').read_bytes()
        assert sha(raw)==ORIGINAL
        return raw
    return ((HERE if case in KW else MARKDIR if case in MARK else META if case in EXTRA else BASE)/(case+'.py')).read_bytes()


def reference():
    assert len(cp)==3
    files = N['unpack'](work/'wheels',work/'locked')
    save(out/'wheel-sources.json',files)
    driver = ('import sys,runpy;assert sys.version.split()[0]==sys.argv[1];'
              'runpy.run_path(sys.argv[2],run_name="__main__")')
    for case in ACTIVE:
        streams = []
        for py,version in zip(cp,VERSIONS,strict=True):
            if case=='original' and version=='3.9.25':
                continue
            p = work/'locked/anyio/abc/_resources.py' if case=='original' else (HERE if case in KW else MARKDIR if case in MARK else META if case in EXTRA else BASE)/(case+'.py')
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
            if case in ('conflict','extra'):
                assert b'stage=hir' in p.stderr and b'[E0100]' in p.stderr and b'metaclass=' in p.stderr
                return 'HIR_HELD'
            if case=='original' and stage=='trial':
                assert b'stage=hir' in p.stderr and b'[E0100]' in p.stderr
                assert b'metaclass=ABCMeta' not in p.stderr
                return 'NEW_HIR_FRONTIER'
            if case in ('original','resource'):
                span = b'main.py:16:1' if case=='original' else b'main.py:2:1'
                assert p.stderr.count(b'[E0100]')==1 and span in p.stderr
                assert b'metaclass=ABCMeta' in p.stderr and b'stage=hir' in p.stderr
                return 'HIR_HELD'
            return 'BUILD_FAILURE'
        plan, = build.rglob('main.source-plan.json')
        shutil.copyfile(plan,dst/'plan.json')
        mods=json.loads(plan.read_bytes())['modules']
        assert mods['__main__']['provider']=='user_source'
        assert Path(mods['__main__']['source']).resolve(strict=True)==src
        if case=='original' and stage=='trial':
            missing=[k for k,v in mods.items() if v.get('provider') is None]
            if missing:
                assert set(missing) <= {'typing_extensions','types','typing','sys'}
                save(dst/'missing.json',missing)
                return 'DEPENDENCY_MISSING'
        assert all(v['provider']=='csharp_runtime' for k,v in mods.items() if k!='__main__')
        if case in KW or case in MARK or case in ('meta','decorator','contract','shadow','construct'):
            assert mods['abc']['status']=='runtime_registered' and mods['abc']['provider']=='csharp_runtime'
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
    if case in ('rebound','attrfake','builtintype'):
        assert p.returncode==1 and not p.stdout and b'NotImplementedError: unverified ABC metaclass' in p.stderr
        return 'METACLASS_HELD'
    if case=='resource' and stage=='trial':
        assert rows[0]==(0,b"root True True True True\nabstract Can't instantiate abstract class Resource with abstract methods finish\n",b'')
        assert not any(cp_match.values())
        return 'MESSAGE_DIVERGENCE'
    if case=='original' and stage=='trial':
        if all(cp_match.values()):
            return 'DEFINITION_ONLY'
        if p.returncode==1 and not p.stdout and any(x in p.stderr for x in (b'ModuleNotFoundError:',b'ImportError:',b'NotImplementedError:')):
            return 'RUNTIME_FRONTIER'
        return 'ORIGINAL_FAILURE'
    if p.returncode:
        if case=='user':
            assert b'NotImplementedError: custom abstract method markers are not supported' in p.stderr
        if case=='context':
            assert b'NotImplementedError: ABCMeta reflection is not supported' in p.stderr
        if case.startswith('wrap'):
            assert b'NotImplementedError: abstractmethod descriptor composition is not supported' in p.stderr
        if case=='dictcopy':
            assert b'NotImplementedError: custom abstract method markers are not supported' in p.stderr
        if case=='raw':
            assert b'NotImplementedError: abstractmethod marker must be a bool or deleted' in p.stderr
        if p.returncode!=1:
            return 'PROCESS_ERROR'
        for err in ('NotImplementedError','ImportError','ModuleNotFoundError','AttributeError'):
            if (err+':').encode() in p.stderr:
                return 'RUNTIME_'+err
        return 'RUNTIME_ERROR'
    if case in ('spoof','foreignfn') or case.startswith('outside'):
        assert p.stdout==b'held abstractmethod requires a compiled function\n' and not p.stderr
        assert not any(cp_match.values())
        return 'TARGET_HELD'
    if case=='construct':
        assert p.stdout==b'held construction of abc.ABCMeta is not supported\n' and not p.stderr
        assert not any(cp_match.values())
        return 'CONSTRUCTION_HELD'
    if case=='message':
        assert p.stdout==b"Can't instantiate abstract class Pending with abstract methods __len__\n" and not p.stderr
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
    assert stage in ('stock','trial')
    tool=work/('target-'+stage)/'debug/ryupy'
    embedded, = tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    runtime=sha(embedded.read_bytes())
    tools=dict(compiler=sha(tool.read_bytes()),runtime=runtime)
    save(out/(stage+'-tools.json'),tools)
    if stage=='trial':
        stock=json.loads((out/'stock-tools.json').read_bytes())
        assert all(stock[k]!=tools[k] for k in tools)
    results={}
    roster=PREVIOUS if stage=='stock' else ACTIVE
    for case in roster:
        dst=out/(stage+'-'+case)
        dst.mkdir()
        try:
            result=check(case,dst)
        except Exception:
            result='HARNESS_ERROR'
            (dst/'failure.txt').write_text(traceback.format_exc())
        results[case]=result
        save(out/(stage+'-results.json'),results)
        print(case,result,flush=True)
    assert N['snapshot'](work/'locked')==json.loads((out/'wheel-sources.json').read_bytes())
    expected = dict.fromkeys(roster,'MOVED_MATCH')
    expected.update(resource='HIR_HELD', original='HIR_HELD', message='DIVERGENCE',
                    user='RUNTIME_NotImplementedError')
    expected['construct']='CONSTRUCTION_HELD'
    if stage=='trial':
        expected.update(resource='MESSAGE_DIVERGENCE',conflict='HIR_HELD',extra='HIR_HELD',
                        rebound='METACLASS_HELD',attrfake='METACLASS_HELD',builtintype='METACLASS_HELD')
        if results['original'] in ('DEFINITION_ONLY','DEPENDENCY_MISSING','NEW_HIR_FRONTIER','RUNTIME_FRONTIER'):
            expected['original']=results['original']
        else:
            expected['original']='UNEXPECTED_ORIGINAL'
    for name in MARK:
        if name.startswith('wrap') or name in ('dictcopy','raw'):
            expected[name]='RUNTIME_NotImplementedError'
        if name.startswith('outside') or name in ('spoof','foreignfn'):
            expected[name]='TARGET_HELD'
    save(out/(stage+'-coverage.json'),dict(matches=[k for k,v in results.items() if v=='MOVED_MATCH'],
         unresolved={k:v for k,v in results.items() if v!='MOVED_MATCH'},complete=False))
    if results!=expected:
        raise RuntimeError(('signed root regression',results,expected))
