"""CI-only actual linked graph observations. No candidate trim, executable or deployment proof."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,sys
from urllib.parse import urlparse
P=Path;root=P.cwd();here=P(__file__).resolve().parent
work=P(os.environ['RUNNER_TEMP'])/'multigraph-evidence'
def ssha(b):return hashlib.sha256(b).hexdigest()
def sha(p):return ssha(p.read_bytes())
def git(*argv):return subprocess.check_output(['git',*argv],cwd=root).decode().strip()
base='92dbd5930d6fa88e9c51559b790b2f17c1c1fb05'
if len(sys.argv)>1:
    assert sys.argv[1:] == ['--instrument']
    assert git('rev-parse','HEAD^') == base
    p=root/'crates/ryupy-driver/src/linked_compile.rs'
    old=p.read_text();assert old.encode()==subprocess.check_output(['git','show',base+':'+str(p.relative_to(root))])
    key='    trace.mark("end", "export-check", "-");'
    assert old.count(key)==1
    new=old.replace(key,(here/'link_hook.rs.txt').read_text()+key)
    p.write_text(new)
    assert git('diff','--name-only')==str(p.relative_to(root))
    print('ACTUAL_BASELINE_INSTRUMENTED_ONLY',base,ssha(old.encode()),sha(p))
    raise SystemExit(0)
work.mkdir();receipts=work/'receipts';receipts.mkdir()
sys.path.insert(0,str(root/'tests'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
import fetch_projects
_,rows=load_inputs(root);locks={}
for line in (root/'tests/projects/lock.tsv').read_text().splitlines():
    if line and not line.startswith('#'):
        n,v,file,digest,url=line.split('\t');locks[n,v]=(file,digest,url)
def save(name,value):(receipts/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
inputs={}
for ident in ('tomli','wcwidth'):
    row,=[r for r in rows if r['id']==ident]
    locked=work/ident;dist=locked/'_dist';dist.mkdir(parents=True)
    name,version=row['pypi'],row['version'];filename,digest,url=locks[name,version]
    assert row['deps']=='-' and urlparse(url).hostname=='files.pythonhosted.org'
    archive=dist/filename;assert fetch_projects.download(url,archive)==digest
    fetch_projects.extract(archive,locked/(name+'-'+version));audit_sources(root,locked,[row])
    roots=[P(p) for p in source_dirs([row],locked)]
    assert len(roots)==1 and roots[0].is_relative_to(locked)
    entry=locked/'entry';entry.mkdir();main=entry/P(row['entry']).name
    main.write_bytes((root/'tests/projects'/row['entry']).read_bytes())
    inputs[ident]=(main,roots)
# Real full pinned original colorsys source (local source selected, never catalog permission);
# retain original broad API consumer separately from direct known numeric-call experiment.
colorsrc=root/'crates/ryupy-driver/catalog/cpython-3.12.13/colorsys.py'
for name in ('colorsys_original_api','colorsys_direct'):
    w=work/name;w.mkdir();shutil.copy2(colorsrc,w/'colorsys.py')
    assert sha(w/'colorsys.py')==sha(colorsrc)
    if name.endswith('original_api'):
        shutil.copy2(root/'tests/e2e/phase3/fixtures/catalog_colorsys_api.py',w/'main.py')
    else:
        (w/'main.py').write_text('import colorsys\nfor r, g, b in [(0.0,0.0,0.0),(1.0,1.0,1.0),(0.5,0.5,0.5),(1.0,0.0,0.0),(0.0,1.0,0.0),(0.0,0.0,1.0)]:\n    print(colorsys.rgb_to_hsv(r,g,b), colorsys.rgb_to_hls(r,g,b), colorsys.rgb_to_yiq(r,g,b))\nfor h in [0.0,0.5,1.0]:\n    print(colorsys.hsv_to_rgb(h,1.0,1.0), colorsys.hls_to_rgb(h,0.5,1.0))\nprint(colorsys.yiq_to_rgb(0.0,0.0,0.0))\n')
    inputs[name]=(w/'main.py',[])
for name in ('sieve','bigint'):
    w=work/('module_'+name);w.mkdir();src=root/'tests/benchmarks'/f'{name}.py'
    shutil.copy2(src,w/src.name);assert sha(w/src.name)==sha(src)
    (w/'main.py').write_text(f'import {name}\n'+('print(sieve.sieve(100000))\n' if name=='sieve' else 'print(bigint.factorial(30))\n'))
    inputs['module_'+name]=(w/'main.py',[])
exe=root/'target/release/ryupy';assert exe.is_file()
for name,(main,search) in inputs.items():
    path=receipts/(name+'.txt')
    env=dict(os.environ,RYUPY_MULTIGRAPH_DIAGNOSTIC_PATH=str(path))
    args=[str(exe),'--native',str(main),'--mode','standalone','--out-dir',str(main.parent/'out')]
    for r in search:args.extend(['-I',str(r)])
    p=subprocess.run(args,env=env,capture_output=True,timeout=180)
    (receipts/(name+'.stderr')).write_bytes(p.stderr);(receipts/(name+'.stdout')).write_bytes(p.stdout)
    d={'args':args,'exit':p.returncode,'stderr_sha':ssha(p.stderr),'stdout_sha':ssha(p.stdout),'entry_sha':sha(main),'actual_linked_diagnostic':path.is_file()}
    if path.is_file():
        assert p.returncode!=0 and b'MULTIGRAPH_LINKED_DIAGNOSTIC_ONLY' in p.stderr
        lines=path.read_text().splitlines()
        print('ACTUAL_MULTIGRAPH',name,d,flush=True)
        for line in lines:
            if line.startswith(('ACTUAL_ENTRY','SOURCE ','MODULE ','EFFECT_COUNTS')):
                print(line[:6000],flush=True)
    else:
        print('ACTUAL_MULTIGRAPH_FIRST_WALL',name,d,p.stderr.decode('utf-8','replace')[:1000],flush=True)
    save(name+'-receipt',d)
print('BASELINE_LINK_ONLY_DONE',len(inputs), 'native_publication=not_attempted',flush=True)
