"""Independent native ordinary behavior evidence, not effect or strict registrar admission."""
import hashlib,json,os,pathlib,re,shutil,subprocess,sys
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests/aot'))
from application_layout import application_layout
from manifest_files import check_artifacts
from manifest_verify import no_duplicate_keys
work=P(os.environ['RUNNER_TEMP'])/'import-effect-context';cases=work/'cases';receipts=work/'receipts'
def H(b):return hashlib.sha256(b).hexdigest()
def save(name,val):(receipts/(name+'.json')).write_text(json.dumps(val,ensure_ascii=False,indent=2)+'\n')
def rec(p):return {'exit':p.returncode,'stdout_bytes':len(p.stdout),'stderr_bytes':len(p.stderr),'stdout_sha':H(p.stdout),'stderr_sha':H(p.stderr),'stderr_excerpt':p.stderr.decode('utf-8','replace')[:1500]}
def run(args,cwd,env,limit=300):return subprocess.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True,timeout=limit)
def equal(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def store_result(name,p):
    (receipts/(name+'.stdout')).write_bytes(p.stdout);(receipts/(name+'.stderr')).write_bytes(p.stderr)
    return rec(p)
def put(where,files):
    where.mkdir(parents=True)
    for path,data in files.items():(where/path).write_bytes(data)
MATH_MAIN=b'''try:
    try:
        from math import sqrt
        picked = "selected"
    except ImportError:
        from backup import sqrt
        picked = "fallback"
    print(picked, sqrt(4))
except ValueError:
    print("value-error propagated")
'''
MATH_BACKUP=b'print("backup init")\ndef sqrt(x):\n    return 123\n'
FUN_MAIN=b'''try:
    from functools import lru_cache
    picked = "selected"
except ImportError:
    from backup import lru_cache
    picked = "fallback"
calls = []
def raw(x=3):
    calls.append(x)
    return x*2
memo = lru_cache(maxsize=2)(raw)
print(picked, memo is raw)
if memo is not raw:
    print(memo.__wrapped__ is raw)
print(memo(), memo(), memo(5), memo(), raw())
print(calls)
'''
FUN_BACKUP=b'print("backup init")\ndef lru_cache(maxsize=128, typed=False):\n    def decorator(f):\n        return f\n    return decorator\n'
SOURCES={
 'math_selected':{'main.py':MATH_MAIN,'backup.py':MATH_BACKUP},
 'math_shadow':{'main.py':MATH_MAIN,'backup.py':MATH_BACKUP,'math.py':b'print("local math init")\nmarker=1\n'},
 'math_value_error':{'main.py':MATH_MAIN,'backup.py':MATH_BACKUP,'math.py':b'print("local math init")\nraise ValueError("init")\n'},
 'math_missing_native_attr':{'main.py':b'try:\n    from math import not_a_math_member\nexcept ImportError:\n    from backup import not_a_math_member\nprint(not_a_math_member(4))\n','backup.py':b'print("backup init")\ndef not_a_math_member(x):\n    return 211\n'},
 'functools_selected':{'main.py':FUN_MAIN,'backup.py':FUN_BACKUP},
 'functools_shadow':{'main.py':FUN_MAIN,'backup.py':FUN_BACKUP,'functools.py':b'print("local functools init")\nmarker=1\n'},
 'math_rebound_export':{'main.py':b'import math\ndef replacement(x):\n    return 17\nmath.sqrt = replacement\nfrom math import sqrt\nprint(sqrt is replacement,sqrt(4))\n'},
 'functools_rebound_export':{'main.py':b'import functools\nfrom backup import lru_cache as replacement\nfunctools.lru_cache=replacement\nfrom functools import lru_cache\nprint(lru_cache is replacement)\ndef raw(x=3):\n    return x*2\nmemo=lru_cache(maxsize=2)(raw)\nprint(memo is raw,memo())\n','backup.py':FUN_BACKUP},
 'math_cache_alias':{'main.py':b'import sys\nimport math\nimport types\ndef fake(x):\n    return 88\nshadow=types.ModuleType("math")\nshadow.sqrt=fake\nsys.modules["math"]=shadow\nfrom math import sqrt\nprint(sqrt is fake,sqrt(4))\n'},
}
SOURCES={'functools_value_error':{
 'main.py':b'try:\n    try:\n        from functools import lru_cache\n        print("selected")\n    except ImportError:\n        from backup import lru_cache\n        print("fallback")\nexcept ValueError:\n    print("value-error propagated")\n',
 'backup.py':FUN_BACKUP,
 'functools.py':b'print("local functools init")\nraise ValueError("init")\n',
}}
def cp_identity_probe():
    """Actual pinned distributions; use same -BS and local script directory as prior controls."""
    env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHONPATH','PYTHONHOME','PYTHONWARNINGS','LD_DEBUG','LD_LIBRARY_PATH','RYUPY_'))}
    env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1')
    for mod in ('math','functools'):
        local=work/('cp-identity-'+mod);local.mkdir()
        (local/(mod+'.py')).write_text("marker='LOCAL_SOURCE'\n")
        (local/'main.py').write_text(
            'import sys\nprint("before", "'+mod+'" in sys.modules, "'+mod+'" in sys.builtin_module_names, sys.flags.safe_path if hasattr(sys.flags,"safe_path") else None, sys.path[0])\n'
            'import '+mod+'\nprint("after",'+mod+'.__spec__.origin,getattr('+mod+',"__file__",None),getattr('+mod+',"marker",None))\n')
        for tag in ('39',''):
            cp=P(os.environ['RUNNER_TEMP'])/f'import-effect-cp{tag}'/'bin/python'
            result=run([cp,'-BS',local/'main.py'],local,env)
            assert result.returncode==0 and not result.stderr
            print('CP_ACTUAL_MODULE_ORIGIN',mod,tag or '312',result.stdout.decode('utf-8','strict'),flush=True)
            store_result('cp-origin-'+mod+(tag or '312'),result)
if len(sys.argv)>1:
    assert sys.argv[1:]==['--prepare']
    cases.mkdir(parents=True);receipts.mkdir()
    for key,files in SOURCES.items():put(cases/key,files)
    save("source-lock",{key:{p:H(b) for p,b in files.items()} for key,files in SOURCES.items()})
    cp_identity_probe()
    raise SystemExit(0)
assert json.loads((receipts/'source-lock.json').read_text())=={key:{p:H(b) for p,b in files.items()} for key,files in SOURCES.items()}
env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHONPATH','PYTHONHOME','PYTHONWARNINGS','LD_DEBUG','LD_LIBRARY_PATH','RYUPY_'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1')
cli=root/'target/release/ryupy';assert cli.is_file()
cpbins=[P(os.environ['RUNNER_TEMP'])/f'import-effect-cp{x}'/'bin/python' for x in ('39','')]
assert [run([c,'-BS','-c','import sys;print(".".join(map(str,sys.version_info[:3])))'],work,env).stdout.strip() for c in cpbins]==[b'3.9.25',b'3.12.13']
results={}
for key,files in SOURCES.items():
    record={'case':key}
    try:
        original=cases/key
        assert {n:(original/n).read_bytes() for n in files}==files
        refs=[run([cp,'-BS',original/'main.py'],original,env) for cp in cpbins]
        record['cp']=[store_result(key+'-cp'+str(i),r) for i,r in enumerate(refs)]
        record['dual_cp']=equal(*refs)
        if not record['dual_cp'] or refs[0].returncode!=0 or refs[0].stderr:
            print('EFFECT_CP_NOT_COMMON',key,record['cp'],flush=True);results[key]=record;continue
        print('EFFECT_CP',key,refs[0].stdout.decode('utf-8','replace'),flush=True)
        probe=run([cli,'--native','probe',original/'main.py','--aot','-o',original/'probe'],original,env)
        record['probe']=store_result(key+'-probe',probe)
        if probe.returncode==0:
            parsed=json.loads(probe.stdout);save(key+'-probe-json',parsed)
            record['probe_owners']={k:{'provider':v.get('provider'),'status':v.get('status'),'source':v.get('source')} for k,v in parsed['modules'].items()}
        jit=run([cli,'--native','run',original/'main.py'],original,env)
        record['jit']=store_result(key+'-jit',jit);record['jit_equal']=equal(jit,refs[0])
        # AOT build from identical original source tree; no CPython runtime in its loader, no input/build remaining.
        awork=work/('aot-'+key);put(awork,files);out=awork/'out'
        build=run([cli,'--native',awork/'main.py','--mode','standalone','-o',out],awork,env,900)
        record['aot_build']=store_result(key+'-aot-build',build)
        if build.returncode==0:
            dist=out/'main.dist';layout=application_layout(dist,require_canonical=True);layout.check_public_root(dist/'main')
            manifest=json.loads(layout.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
            inv=check_artifacts(dist,manifest['artifacts'],layout.relative_manifest,allow_omitted=True)
            record['inventory']={k:{'sha':H(v.read_bytes()),'bytes':v.stat().st_size} for k,v in inv.items()}
            assert 'internal/ThirdPartyNotices.sqlite3.txt' in inv and 'internal/libe_sqlite3.so' in inv
            assert not any(re.search(r'libpython|RyuPy[.]CPython',k,re.I) for k in inv)
            moved=work/('moved-'+key);shutil.copytree(dist,moved);shutil.rmtree(awork);assert not awork.exists()
            # Source graph and original JIT outputs are kept only as independent observations; the moved native
            # executable has no access to its actual AOT input/build directory.
            cwd=work/('run-'+key);cwd.mkdir();tmp=cwd/'tmp';tmp.mkdir();home=cwd/'home';home.mkdir()
            clean={'PATH':'','HOME':str(home),'TMPDIR':str(tmp),'TMP':str(tmp),'TEMP':str(tmp),'LC_ALL':'C.UTF-8','PYTHONHOME':'/absent','PYTHONPATH':'/absent','DOTNET_ROOT':'/absent','LD_DEBUG':'libs','LD_DEBUG_OUTPUT':str(cwd/'ld')}
            actual=run([moved/'main'],cwd,clean);ld,=list(cwd.glob('ld.*'));trace=ld.read_bytes()
            record['loader_no_cp']=bool(trace) and not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',trace,re.I)
            record['loader_no_cp']=bool(record['loader_no_cp']);record['empty_tmp']=not list(tmp.iterdir())
            record['aot']=store_result(key+'-aot',actual);record['aot_equal']=equal(actual,refs[0])
            (receipts/(key+'-loader.txt')).write_bytes(trace)
        print('EFFECT_ACTUAL',key,json.dumps({k:v for k,v in record.items() if k!='inventory'},ensure_ascii=False),flush=True)
    except Exception as e:
        record['harness_error']=f'{type(e).__name__}: {e}';print('EFFECT_HARNESS_ERROR',key,record['harness_error'],flush=True)
    results[key]=record;save('results',results)
assert len(results)==len(SOURCES)
assert all('harness_error' not in v for v in results.values()),[(k,v.get('harness_error')) for k,v in results.items() if 'harness_error' in v]
print('EFFECT_OBSERVATION_COMPLETE',json.dumps({k:{a:v.get(a) for a in ('dual_cp','jit_equal','aot_equal','loader_no_cp','empty_tmp')} for k,v in results.items()}),flush=True)
