"""Prototype only: untouched original library/module source, physical moved CLI, no root/ILC/full final claim."""
import hashlib,json,os,shutil,subprocess,sys
from pathlib import Path
P=Path;root=P.cwd();sys.path.insert(0,str(root/'tests/aot'))
from manifest_options import validate_options
from application_layout import application_layout
from manifest_verify import no_duplicate_keys
work=P(os.environ['RUNNER_TEMP'])/'multi-prototype';work.mkdir();receipts=work/'receipts';receipts.mkdir()
def H(b):return hashlib.sha256(b).hexdigest()
def save(name,d):(receipts/(name+'.json')).write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def run(args,cwd,env=None):return subprocess.run([str(x) for x in args],cwd=cwd,env=env,capture_output=True,timeout=900)
def rec(p):return {'exit':p.returncode,'stdout_B':len(p.stdout),'stdout_sha':H(p.stdout),'stderr_B':len(p.stderr),'stderr_sha':H(p.stderr),'err':p.stderr.decode('utf-8','replace')[:3000]}
def same(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
env=dict(os.environ);cli=root/'target/release/ryupy';cp=[P(os.environ['RUNNER_TEMP'])/('multigraph-cp'+x)/'bin/python' for x in ('39','')]
inputs={}
colorsrc=root/'crates/ryupy-driver/catalog/cpython-3.12.13/colorsys.py'
shutil.copy2(root/'crates/ryupy-driver/catalog/LICENSE.txt',receipts/'colorsys-source-LICENSE.txt')
entries={
 'module_sieve':{'main.py':b'import sieve\nprint(sieve.sieve(100000))\n','sieve.py':(root/'tests/benchmarks/sieve.py').read_bytes()},
 'module_bigint':{'main.py':b'import bigint\nprint(bigint.factorial(30))\n','bigint.py':(root/'tests/benchmarks/bigint.py').read_bytes()},
 'colorsys_direct':{'main.py':b'import colorsys\nfor r, g, b in [(0.0,0.0,0.0),(1.0,1.0,1.0),(0.5,0.5,0.5),(1.0,0.0,0.0),(0.0,1.0,0.0),(0.0,0.0,1.0)]:\n    print(colorsys.rgb_to_hsv(r,g,b), colorsys.rgb_to_hls(r,g,b), colorsys.rgb_to_yiq(r,g,b))\nfor h in [0.0,0.5,1.0]:\n    print(colorsys.hsv_to_rgb(h,1.0,1.0), colorsys.hls_to_rgb(h,0.5,1.0))\nprint(colorsys.yiq_to_rgb(0.0,0.0,0.0))\n','colorsys.py':colorsrc.read_bytes()},
 'nested_math':{'main.py':b'import bridge\nprint(bridge.tally(10000))\n','bridge.py':b'import sieve\nimport math\ndef tally(n):\n    return math.sqrt(float(sieve.sieve(n)))\n','sieve.py':(root/'tests/benchmarks/sieve.py').read_bytes()},
}
problems=[]
for case,files in entries.items():
    try:
        src=work/case;src.mkdir()
        for name,data in files.items():(src/name).write_bytes(data)
        refs=[run([x,'-SB','main.py'],src) for x in cp]
        common=same(*refs) and refs[0].returncode==0 and not refs[0].stderr
        print('MULTIGRAPH_CP',case,common,rec(refs[0]),rec(refs[1]),flush=True)
        if not common:problems.append((case,'cp disagreement'));continue
        out=src/'out';build=run([cli,'--native','--experimental-closed-native-registration',src/'main.py','--mode','standalone','-o',out],src)
        print('MULTIGRAPH_PROTOTYPE_BUILD',case,rec(build),flush=True)
        save(case+'-build',rec(build))
        if build.returncode:problems.append((case,'build'));continue
        dist=out/'main.dist';layout=application_layout(dist,require_canonical=True)
        layout.check_public_root(dist/'main')
        r=json.loads(layout.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
        validate_options(r['compiler']['options']);plan=r['compiler']['options']['closed_native_registration']
        assert plan['schema_version']==2 and len(plan['source_graph'])==len(files)
        want={('main' if f=='main.py' else f[:-3]):H(b) for f,b in files.items()}
        got={('main' if n['name']=='__main__' else n['name']):n['source_sha256'] for n in plan['source_graph']}
        assert got==want
        moved=work/(case+' moved');shutil.copytree(dist,moved);shutil.rmtree(src);assert not src.exists()
        cwd=work/(case+' cwd');cwd.mkdir();actual=run([moved/'main'],cwd)
        (receipts/(case+'-cp.stdout')).write_bytes(refs[0].stdout)
        (receipts/(case+'-native.stdout')).write_bytes(actual.stdout)
        (receipts/(case+'-native.stderr')).write_bytes(actual.stderr)
        okay=same(actual,refs[0]);print('MULTIGRAPH_PROTOTYPE_MOVED',case,okay,rec(actual),plan,flush=True)
        save(case+'-moved',{'actual':rec(actual),'plan':plan,'cp':rec(refs[0]),'equal':okay})
        if not okay:problems.append((case,'moved divergence'))
    except Exception as error:
        print('MULTIGRAPH_PROTOTYPE_HARNESS_ERROR',case,type(error).__name__,str(error)[:1200],flush=True)
        save(case+'-harness-error',{'type':type(error).__name__,'error':str(error)[:2000]})
        problems.append((case,'harness',str(error)[:500]))
# Representative generalized refusal controls; production-wide old24 + actual full native pair qualification deferred.
negative={
 'local_shadow':{'main.py':b'import math\nprint(math.sqrt(4))\n','math.py':b'def sqrt(x):\n    return 99\n'},
 'unknown_native':{'main.py':b'import helper\nprint(helper.f())\n','helper.py':b'import os\ndef f():\n    return os.getcwd()\n'},
 'module_alias':{'main.py':b'import helper as h\nprint(h.f())\n','helper.py':b'def f():\n    return 1\n'},
 'module_escape':{'main.py':b'import helper\nx=helper\nprint(x)\n','helper.py':b'def f():\n    return 1\n'},
 'callable_escape':{'main.py':b'import helper\nf=helper.f\nprint(f())\n','helper.py':b'def f():\n    return 1\n'},
 'module_rebind':{'main.py':b'import helper\nhelper=1\nprint(helper)\n','helper.py':b'def f():\n    return 1\n'},
 'cycle':{'main.py':b'import helper\nprint(helper.f())\n','helper.py':b'import other\ndef f():\n    return 1\n','other.py':b'import helper\n'},
 'dynamic_import':{'main.py':b'import helper\nprint(helper.f())\n','helper.py':b'def f():\n    return __import__("os")\n'},
 'original_colorsys_api':{'main.py':(root/'tests/e2e/phase3/fixtures/catalog_colorsys_api.py').read_bytes(),'colorsys.py':colorsrc.read_bytes()},
}
for case,files in negative.items():
    src=work/('neg-'+case);src.mkdir()
    for name,data in files.items():(src/name).write_bytes(data)
    out=src/'out';p=run([cli,'--native','--experimental-closed-native-registration',src/'main.py','--mode','standalone','-o',out],src)
    okay=p.returncode!=0 and '静态原生注册根' in p.stderr.decode('utf-8','replace') and not (out/'main.dist').exists()
    print('MULTIGRAPH_PROTOTYPE_NEGATIVE',case,okay,rec(p),flush=True)
    save('negative-'+case,{'okay':okay,'receipt':rec(p)})
    if not okay:problems.append((case,'negative'))
save('overall',{'problems':problems,'mode':'prototype formatted scratch build, not final product'})
assert not problems,problems
