"""真实v17旧/显式试点静态注册根；不计时、不去除任何生产资产。"""
import binascii,hashlib,json,os,pathlib,platform,re,shutil,subprocess as sp,sys
P=pathlib.Path;candidate=P.cwd();stock=candidate.parent/'stock'
sys.path.insert(0,str(candidate/'tests'));sys.path.insert(0,str(candidate/'tests/aot'))
from application_layout import application_layout
from manifest_files import check_artifacts
from manifest_options import validate_options
from manifest_verify import no_duplicate_keys,image_header
from graph_fixtures import graph_cases, EXPECTED as GRAPH_EXPECTED, check_plan as check_graph_plan, write_tree
base='a2d8d1582d8b7b70895221c136cab08f2a0d49ec';tree='df47e4c178cf658847b89c4adac596459f5cbf41'
assert sys.platform=='linux' and platform.machine()=='x86_64'
top=P(os.environ['WORKROOT'])/'closed';top.mkdir();receipts=top.parent/'receipts';receipts.mkdir()
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','PYTHONPATH','PYTHONWARNINGS','DOTNET_EventPipe','LD_DEBUG','LD_LIBRARY_PATH'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1')
def invoke(cmd,cwd,e=env,limit=300):return sp.run(cmd,cwd=cwd,env=e,capture_output=True,timeout=limit)
def good(cmd,cwd,e=env,limit=300):
    r=invoke(cmd,cwd,e,limit);assert r.returncode==0,(cmd,r.stderr[-2000:],r.stdout[-2000:]);return r.stdout
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def H(b):return hashlib.sha256(b).hexdigest()
def receipt(r):return {'exit':r.returncode,'stdout_B':len(r.stdout),'stdout_sha':H(r.stdout),'stderr_B':len(r.stderr),'stderr_sha':H(r.stderr),'error':r.stderr.decode('utf-8','backslashreplace')[-1500:]}
def eq(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def dump(name,data):(receipts/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert good(['git','rev-parse','HEAD'],stock).strip().decode()==base and good(['git','rev-parse','HEAD^{tree}'],stock).strip().decode()==tree
assert not good(['git','status','--porcelain','--untracked-files=no'],candidate).strip()
assert good(['dotnet','--version'],candidate).strip()==b'10.0.403'
cpbins={'3.12.13':P(sys.executable).resolve(),'3.9.25':P(os.environ['CP39']).resolve()}
for ver,p in cpbins.items():assert good([p,'-IS','-c','import platform,sys;print(sys.implementation.name,platform.python_version())'],top).strip().decode()=='cpython '+ver
def clean(home,tmp):
    home.mkdir(exist_ok=True);tmp.mkdir(exist_ok=True)
    return {'PATH':'','HOME':str(home),'TMPDIR':str(tmp),'TEMP':str(tmp),'TMP':str(tmp),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONHASHSEED':'0','PYTHON_COLORS':'0','PYTHONHOME':'/absent','PYTHONPATH':'/absent','DOTNET_ROOT':'/absent'}
helper=top/'inspect';helper.mkdir()
for src in ('Inspect.csproj','Program.cs'):shutil.copyfile(P(__file__).resolve().parent/src,helper/src)
good(['dotnet','build',helper/'Inspect.csproj','-c','Release','-v','minimal'],helper,limit=180)
inspect=helper/'bin/Release/net10.0/Inspect.dll';assert inspect.is_file()
def buildid(p):
    a,=re.findall(rb'Build ID: ([0-9a-f]+)',good(['readelf','-nW',p],top));return a.decode()
def debuglink(exe,debug):
    raw=good(['readelf','-x','.gnu_debuglink',exe],top).decode()
    payload=bytearray()
    for line in raw.splitlines():
        words=line.strip().split()
        if not words or not words[0].startswith('0x'):continue
        for w in words[1:5]:
            if not re.fullmatch(r'[0-9a-fA-F]{8}',w):break
            payload.extend(bytes.fromhex(w))
    end=payload.index(0);assert payload[:end].decode()==debug.name
    crc=(end+1+3)&~3;assert len(payload)==crc+4 and int.from_bytes(payload[crc:crc+4],'little')==binascii.crc32(debug.read_bytes())
groups={'sqlite_runtime':r'PySqlite(?:Connection|Cursor|Statement)?[_.$]','sqlite_pcl':r'SQLitePCL',
        'sqlite_resolver':r'PyApplicationLayout.*(?:ResolveSqlite|InstallSqliteResolver)',
        'math':r'PyMathModule[_.$]','resources':r'PyImportlibResources',
        'closed_init':r'InitializeClosedNativeCore|FinishClosedNativeRegistration|__init_closed_native',
        'sqlite_error':r'PySqliteError','exception_match':r'PyExceptionMatch.*cctor','dbapi_taxonomy':r'PyExceptionHierarchy.*DbApi'}
def symbols(raw):
    lines=raw.decode('utf-8','replace').splitlines()
    return {k:{'count':sum(bool(re.search(p,line,re.I)) for line in lines),'examples':[line[:300] for line in lines if re.search(p,line,re.I)][:5]} for k,p in groups.items()}
def runtime_path(repo):
    payload,=list((repo/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
    decl,=[l for l in payload.read_text().splitlines() if l.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
    return P(json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),')))
candidate_only=os.environ.get('CLOSED_CANDIDATE_ONLY')=='1'
runtime_shas={label:sha(runtime_path(repo)) for label,repo in [('stock',stock),('candidate',candidate)] if not candidate_only or label=='candidate'}
if not candidate_only:assert runtime_shas['stock']!=runtime_shas['candidate']
for label,repo in [('stock',stock),('candidate',candidate)]:
    if label not in runtime_shas:continue
    metadata=json.loads(good(['dotnet',inspect,'--matcher',runtime_path(repo)],top))
    refs=metadata['references']
    if label=='stock':assert any(x['owner']=='PySqlite' and x['name']=='Errors' and x['opcode']=='ldsfld' for x in refs),metadata
    else:
        assert not any(x['owner']=='PySqlite' for x in refs),metadata
        assert any(x['owner']=='PyExceptionHierarchy' and x['name']=='get_DbApiExceptionNames' and x['opcode']=='call' for x in refs),metadata
    dump('actual-managed-matcher-'+label,metadata);print('CLOSED_MANAGED_MATCHER',label,json.dumps(metadata,ensure_ascii=False),flush=True)
# 独立进程实际候选Runtime ABI：原升级顺序与窄根Fresh/封口/混合拒绝，非默认状态模拟。
host=top/'startup-host';host.mkdir()
for name in ('Program.cs','Startup.csproj'):
    shutil.copyfile(candidate/'tests/runtime_hosts/compiled_startup'/name,host/name)
good(['dotnet','build',host/'Startup.csproj','-c','Release','-p:RuntimeDir='+str(runtime_path(candidate).parent)],host,limit=180)
hostout=host/'bin/Release/net10.0';assert sha(hostout/'RyuPy.Runtime.dll')==runtime_shas['candidate']
for mode in ('legacy-initialize','legacy-register','initialize','register','order-initialize','order-register','closed-core','closed-math','closed-after-legacy','closed-after-existing','closed-after-provider'):
    output=good(['dotnet',hostout/'Startup.dll',mode],host).strip()
    assert output==(b'closed-registration-ok' if mode.startswith('closed-') else b'startup-upgrade-ok'),(mode,output)
    print('CLOSED_STARTUP_ABI',mode,output.decode(),flush=True)
cli={n:repo/'target/release/ryupy' for n,repo in [('stock',stock),('candidate',candidate)]}
flag='--experimental-closed-native-registration'
controls={
    'alias':'import math as m\nprint(m.sqrt(4))\n',
    'saved-native':'import math\nf = math.sqrt\nprint(f(4))\n',
    'module-write':'import math\nmath.sqrt = 3\nprint(math.sqrt)\n',
    'local-shadow':'import math\nprint(math.sqrt(4))\n',
    'dynamic-import':'import importlib\nprint(importlib.import_module("math"))\n',
    'builtin-escape':'runner = __import__\nprint(runner("math"))\n',
    'module-observation':'import sys\nprint(sys.modules)\n',
    'reflect':'import math\nprint(getattr(math,"sqrt")(4))\n',
    'open-file':'print(open("only-own-fixture.txt").read())\n',
    'sqlite':'import sqlite3\nprint(sqlite3.connect(":memory:"))\n',
    'module-resource':'from importlib.resources import files\nprint(files("foo").joinpath("data"))\n',
    'unknown-call':'print(unproved(1))\n',
    'builtin-shadow':'print = 2\n',
    'function-escape':'def f():\n    return 1\nsaved = f\nprint(saved())\n',
    'nested-unknown':'def f():\n    import sqlite3\nprint(1)\n',
    'manifest-resource':'print(1)\n',
    'include-module':'print(1)\n',
    'onefile':'print(1)\n',
    'provider':'print(1)\n',
    'from-import':'from math import sqrt\nprint(sqrt(4))\n',
    'annotation':'def f(a: int):\n    return a\nprint(f(1))\n',
    'explicit-none-default':'def f(a=None):\n    return a\nprint(f())\n',
    'closure':'def f(a):\n    def inner():\n        return a\n    return inner()\nprint(f(2))\n',
    'ordinary-file-root':'print(1)\n',
}
negative=[]
for name,source in controls.items():
    work=top/('negative-'+name);work.mkdir();entry=work/'main.py';entry.write_text(source,encoding='utf-8');out=work/'out'
    if name=='local-shadow':(work/'math.py').write_text('def sqrt(x):\n    return 999\n')
    if name=='open-file':(work/'only-own-fixture.txt').write_text('private test fixture')
    if name=='include-module':(work/'extra.py').write_text('value=1\n')
    if name=='manifest-resource':(work/'resources.json').write_text('{"schema_version":1,"modules":[]}')
    args=[cli['candidate'],flag,'--native',entry,'--mode','standalone','-o',out]
    if name=='include-module':args+=['--include-module','extra']
    elif name=='ordinary-file-root':args+=['-I',work]
    elif name=='manifest-resource':
        args=[cli['candidate'],flag,'--native','build',entry,'--aot','--resources',work/'resources.json','-o',out]
    elif name=='onefile':args[args.index('standalone')]='onefile'
    elif name=='provider':args.remove('--native');args+=['--cpython-provider','auto']
    actual=invoke(args,work,env,180)
    assert actual.returncode!=0 and not (out/'main.dist').exists() and not (out/'main.onefile').exists(),(name,receipt(actual))
    if name=='provider':
        assert actual.stderr.decode('utf-8','strict').strip()=='error: 静态原生注册根仅支持显式 --native --mode standalone 的单硬源入口',(name,receipt(actual))
    else:
        assert '静态原生注册根' in actual.stderr.decode('utf-8','replace'),(name,receipt(actual))
    negative.append({'control':name,'receipt':receipt(actual)})
    dump('negative',negative)
dump('negative',negative);print('CLOSED_NEGATIVE',len(negative),flush=True)
# Independently frozen real flat graph cases. Optional older modes retain prior exact contracts.
multigraph=os.environ.get('CLOSED_VERIFY_MULTIGRAPH')=='1'
graph_inputs=graph_cases(stock) if multigraph else {}
complex_inputs={}
complex_entry_names={}
if multigraph:
    from urllib.parse import urlparse
    from project_gate_contract import audit_sources,load_inputs
    from run_projects_baseline import source_dirs
    import fetch_projects
    shutil.copy2(stock/'crates/ryupy-driver/catalog/LICENSE.txt',receipts/'colorsys-source-LICENSE.txt')
    _,project_rows=load_inputs(stock);locks={}
    for line in (stock/'tests/projects/lock.tsv').read_text().splitlines():
        if line and not line.startswith('#'):
            n,v,file,digest,url=line.split('\t');locks[n,v]=(file,digest,url)
    for pkg in ('tomli','wcwidth'):
        row,=[r for r in project_rows if r['id']==pkg]
        locked=top/('locked-original-'+pkg);dist=locked/'_dist';dist.mkdir(parents=True)
        name,version=row['pypi'],row['version'];filename,digest,url=locks[name,version]
        assert row['deps']=='-' and urlparse(url).hostname=='files.pythonhosted.org'
        archive=dist/filename;assert fetch_projects.download(url,archive)==digest
        fetch_projects.extract(archive,locked/(name+'-'+version));audit_sources(stock,locked,[row])
        roots=[P(p) for p in source_dirs([row],locked)];assert len(roots)==1 and roots[0].is_relative_to(locked)
        package=roots[0]/name;assert package.is_dir()
        paths=list(package.rglob('*'));assert all(not p.is_symlink() for p in paths)
        files={p.relative_to(roots[0]).as_posix():p.read_bytes() for p in paths if p.is_file()}
        entry_name=P(row['entry']).name;files[entry_name]=(stock/'tests/projects'/row['entry']).read_bytes()
        complex_inputs['original_'+pkg]=files;complex_entry_names['original_'+pkg]=entry_name
        lic=[p for p in (locked/(name+'-'+version)).rglob('*') if p.is_file() and p.name.upper().startswith(('LICENSE','COPYING'))]
        assert lic,(pkg,'original license missing')
        for i,p in enumerate(lic):shutil.copy2(p,receipts/(pkg+'-source-license-'+str(i)+'.txt'))
        print('CLOSED_ORIGINAL_PACKAGE_SOURCE',pkg,digest,len(files),flush=True)
        shutil.rmtree(locked)
    graph_controls={
        'graph_unknown_native':{'main.py':b'import helper\nprint(helper.f())\n','helper.py':b'import os\ndef f():\n    return os.getcwd()\n'},
        'graph_module_alias':{'main.py':b'import helper as h\nprint(h.f())\n','helper.py':b'def f():\n    return 1\n'},
        'graph_module_escape':{'main.py':b'import helper\nx=helper\nprint(x)\n','helper.py':b'def f():\n    return 1\n'},
        'graph_callable_escape':{'main.py':b'import helper\nf=helper.f\nprint(f())\n','helper.py':b'def f():\n    return 1\n'},
        'graph_rebind':{'main.py':b'import helper\nhelper=1\nprint(helper)\n','helper.py':b'def f():\n    return 1\n'},
        'graph_cycle':{'main.py':b'import helper\nprint(helper.f())\n','helper.py':b'import other\ndef f():\n    return 1\n','other.py':b'import helper\n'},
        'graph_dynamic_import':{'main.py':b'import helper\nprint(helper.f())\n','helper.py':b'def f():\n    return __import__("os")\n'},
        'graph_unknown_file':{'main.py':b'import helper\nprint(helper.f())\n','helper.py':b'def f():\n    return open("only-local.txt").read()\n','only-local.txt':b'own test fixture'},
        'graph_from_import':{'main.py':b'from helper import f\nprint(f())\n','helper.py':b'def f():\n    return 1\n'},
        'graph_original_colorsys':{'main.py':(stock/'tests/e2e/phase3/fixtures/catalog_colorsys_api.py').read_bytes(),'colorsys.py':(stock/'crates/ryupy-driver/catalog/cpython-3.12.13/colorsys.py').read_bytes()},
        **complex_inputs,
    }
    for ident,files in graph_controls.items():
        work=top/('negative-'+ident);work.mkdir();write_tree(work,files);out=work/'out'
        entry=work/complex_entry_names.get(ident,'main.py')
        actual=invoke([cli['candidate'],flag,'--native',entry,'--mode','standalone','-o',out],work,env,180)
        assert actual.returncode!=0 and '静态原生注册根' in actual.stderr.decode('utf-8','replace') and not (out/(entry.stem+'.dist')).exists(),(ident,receipt(actual))
        negative.append({'control':ident,'receipt':receipt(actual)})
        dump('negative',negative)
        print('CLOSED_MULTIGRAPH_NEGATIVE',ident,receipt(actual),flush=True)
        shutil.rmtree(work)
entries={'sieve':stock/'tests/benchmarks/sieve.py','bigint':stock/'tests/benchmarks/bigint.py',
         'math_control':P(__file__).resolve().parent/'math_control.py',
         'sqlite_taxonomy':P(__file__).resolve().parent/'sqlite_taxonomy.py',
         'sqlite_dbapi':stock/'tests/e2e/phase3/m3_sqlite3_dbapi.py'}
default_sqlite={'sqlite_taxonomy','sqlite_dbapi'}
ordinary_only=default_sqlite | set(complex_inputs)
if multigraph:
    entries.update({ident:None for ident in (*graph_inputs,*complex_inputs)})
minimal=os.environ.get('CLOSED_VERIFY_MINIMAL')=='1'
if minimal:entries={k:v for k,v in entries.items() if k in ('sieve','sqlite_dbapi')}
results={}
problems=[]
for ident,source in entries.items():
    try:
        case=top/ident;case.mkdir();refs={}
        multi_files=graph_inputs.get(ident) or complex_inputs.get(ident)
        if multi_files is not None:
            oracle_src=case/'reference_source';oracle_src.mkdir();write_tree(oracle_src,multi_files);source=oracle_src/complex_entry_names.get(ident,'main.py')
        source_sha=sha(source)
        for ver,cp in cpbins.items():
            c=case/('cp-'+ver);c.mkdir()
            refs[ver]=invoke([cp,'-SB',source],c,env,300)
        ref=refs['3.12.13'];assert ref.returncode==0 and ref.stdout and not ref.stderr,(ident,receipt(ref))
        if ident=='sqlite_dbapi':
            # 本原版按项目3.12合同；已独立确证3.9对多SQL语句抛未捕获Warning（51499893197）。
            old=refs['3.9.25'];assert old.returncode==1 and len(old.stdout)==296 and H(old.stdout)=='77b79def576e87a17a6700bef81f2adda8ffa4ba05adab564e237589e9af67cf'
            assert old.stderr.endswith(b'sqlite3.Warning: You can only execute one statement at a time.\n') and b'line 46' in old.stderr
            assert len(ref.stdout)==364 and H(ref.stdout)=='748d52bc5df4e0d5de468bc9cca3139e2194772482f2a39565f576c1699753b6'
            print('CLOSED_VERSION_SPECIFIC_CP',ident,receipt(old),receipt(ref),flush=True)
        else:
            assert eq(*refs.values()),(ident,{k:receipt(v) for k,v in refs.items()})
            print('CLOSED_DUAL_CP',ident,receipt(ref),flush=True)
        if ident in graph_inputs:
            size,digest=GRAPH_EXPECTED[ident];assert len(ref.stdout)==size and H(ref.stdout)==digest
        if multi_files is not None:
            shutil.rmtree(oracle_src);assert not oracle_src.exists()
        dump(ident+'-cp',{k:receipt(v) for k,v in refs.items()})
        for ver,p in refs.items():
            (receipts/(ident+'-cp-'+ver+'.stdout')).write_bytes(p.stdout);(receipts/(ident+'-cp-'+ver+'.stderr')).write_bytes(p.stderr)
        arms={}
        arm_names=(['closed'] if candidate_only else (['stock','default'] if ident in ordinary_only else ['stock','closed','default']))
        for arm in arm_names:
            try:
                repo_label='stock' if arm=='stock' else 'candidate'
                work=case/arm;work.mkdir();src=work/'src';src.mkdir()
                if multi_files is not None:
                    write_tree(src,multi_files);entry=src/complex_entry_names.get(ident,'main.py')
                else:
                    entry=src/source.name;entry.write_bytes(source.read_bytes())
                out=src/'out';stem=entry.stem
                cmd=[cli[repo_label],'--native',entry,'--mode','standalone','-o',out]
                if arm=='closed':cmd.insert(1,flag)
                built=invoke(cmd,src,env,1200);print('CLOSED_ACTUAL_BUILD',ident,arm,receipt(built),flush=True);assert built.returncode==0
                dist=out/(stem+'.dist');exe=dist/stem;outer=out/(stem+'.build')
                layout=application_layout(dist,require_canonical=True);layout.check_public_root(exe)
                manifest=json.loads(layout.manifest.read_text(),object_pairs_hook=no_duplicate_keys);validate_options(manifest['compiler']['options'])
                assert not manifest['scope']['dynamic_dependency_closure_complete'] and not manifest['scope']['native_retention_proven']
                plan=manifest['compiler']['options'].get('closed_native_registration')
                expected_roots=['core','math'] if ident in ('math_control','nested_math') else ['core']
                if arm=='closed' and ident in graph_inputs:
                    check_graph_plan(ident,plan,graph_inputs[ident])
                elif arm=='closed':
                    assert plan=={'schema_version':1,'entry_module':0,'source_domain':'single-hard-numeric-v1','registrars':expected_roots,'runtime_dependency_closure_proven':False}
                else:assert plan is None
                files=check_artifacts(dist,manifest['artifacts'],layout.relative_manifest,allow_omitted=True)
                roles={a['relative_path']:a['role'] for a in manifest['artifacts']};roles[layout.relative_manifest]='artifact_manifest_self'
                inventory={k:{'sha256':sha(v),'size':v.stat().st_size,'role':roles[k]} for k,v in files.items()}
                assert {p.relative_to(dist).as_posix() for p in dist.rglob('*') if p.is_file()}==set(files)
                assert inventory['internal/libe_sqlite3.so']['role']=='runtime_native_dependency'
                assert inventory['internal/ThirdPartyNotices.sqlite3.txt']['role']=='runtime_dependency_license'
                assert inventory['internal/ThirdPartyNotices.sqlite3.txt']['sha256']==sha(stock/'runtime/RyuPy.Runtime/ThirdPartyNotices.sqlite3.txt')
                rsp,=list(outer.rglob('*.ilc.rsp'));raw=rsp.read_text(encoding='utf-8-sig')
                refdll,=[P(l.strip()[3:].strip('"')) for l in raw.splitlines() if l.strip().startswith('-r:') and P(l.strip()[3:].strip('"')).name=='RyuPy.Runtime.dll']
                assert sha(refdll)==runtime_shas[repo_label]
                managed,=[p for p in outer.rglob(stem+'.dll') if p.parent.name.startswith('attempt-')]
                pe=json.loads(good(['dotnet',inspect,managed],top))
                assert pe['protectedInit']
                if arm=='closed':
                    want=['InitializeClosedNativeCore']+(['RegisterClosedNativeMath'] if ident in ('math_control','nested_math') else [])+['FinishClosedNativeRegistration']
                    assert pe['init']=='__init_closed_native' and pe['directCalls']==want,pe
                elif ident in complex_inputs:assert pe['init'] in ('InitializeCompiledBase','Initialize') and not pe['directCalls'],pe
                else:assert pe['init']=='InitializeCompiledBase' and not pe['directCalls'],pe
                objopt,=[l.strip().split(':',1)[1].strip('"') for l in raw.splitlines() if l.strip().startswith(('-o:','--out:'))]
                host,=list(outer.rglob('Host.csproj'));obj=P(objopt);obj=(obj if obj.is_absolute() else host.parent/obj).resolve()
                assert obj.is_file() and obj.is_relative_to(outer)
                debug,=[p for p in files.values() if p.suffix=='.dbg']
                b_id=buildid(exe);assert b_id==buildid(debug);debuglink(exe,debug)
                obj_nm=good(['nm','--defined-only','--format=posix',obj],top,limit=120)
                objsymbols=symbols(obj_nm)
                linked=symbols(good(['nm','--defined-only','--format=posix',debug],top,limit=120))
                (matcher,match_start,match_size),=re.findall(rb'(?m)^(\S*PyExceptionMatch___cctor) [Tt] ([0-9a-fA-F]+) ([0-9a-fA-F]+)$',obj_nm)
                matcher=matcher.decode('ascii');match_start=int(match_start,16);match_size=int(match_size,16)
                assert match_size>0
                matcher_dis=good(['objdump','-dr','--disassemble='+matcher,obj],top,limit=120).decode('utf-8','replace')
                assert '<'+matcher+'>:' in matcher_dis
                # 实际matcher对象指令及其已知相关重定位；不能用未命中的名字推定整个闭包。
                matcher_rel=[]
                for line in matcher_dis.splitlines():
                    rel=re.search(r'^\s*([0-9a-fA-F]+):?\s+R_X86_64_',line)
                    if rel and match_start<=int(rel.group(1),16)<match_start+match_size:matcher_rel.append(line.strip())
                matcher_provider=[l for l in matcher_rel if re.search(groups['sqlite_runtime'],l,re.I)]
                # 独立补充裸类型/静态基座末尾名字（不改全对象预注册分组或阈值）。
                matcher_provider_type=[l for l in matcher_rel if re.search(r'PySqlite(?:Connection|Cursor|Statement)?(?=[_.$>\-+\s]|$)',l,re.I)]
                matcher_evidence={'symbol':matcher,'disassembly_sha256':H(matcher_dis.encode()),'relocation_count':len(matcher_rel),
                    'provider_references':matcher_provider[:20], 'provider_type_references':matcher_provider_type[:20], 'start':match_start,'size':match_size,
                    'taxonomy_references':[l for l in matcher_rel if re.search(r'PyExceptionHierarchy|PySqliteError|PyExceptionMatch',l)][:20]}
                reloc=symbols(good(['objdump','-rw',obj],top,limit=120))
                info={'product':good(['git','rev-parse','HEAD'],stock if repo_label=='stock' else candidate).strip().decode(),'managed_pe':pe,'manifest_scope':manifest['scope'],'plan':plan,'inventory':inventory,
                      'runtime_sha':sha(refdll),'object_sha':sha(obj),'build_id':b_id,'object_symbols':objsymbols,'linked_symbols':linked,'relocations':reloc,'actual_exception_matcher':matcher_evidence}
                if arm=='closed' and ident=='module_sieve':
                    # 真实已有有效dist：新strict未知导入拒绝，不替换上一有效产物。
                    entry.write_bytes(b'import sieve\nimport os\nprint(sieve.sieve(100000))\n')
                    failed=invoke(cmd,src,env,180)
                    assert failed.returncode!=0 and '静态原生注册根' in failed.stderr.decode('utf-8','replace')
                    unchanged=check_artifacts(dist,manifest['artifacts'],layout.relative_manifest,allow_omitted=True)
                    assert {k:sha(v) for k,v in unchanged.items()}=={k:v['sha256'] for k,v in inventory.items()}
                    dump('graph-rollback',{'failure':receipt(failed),'old_valid_dist_unchanged':True})
                    print('CLOSED_MULTIGRAPH_ROLLBACK',receipt(failed),flush=True)
                # 先保存链接/PE/库存真实观察，不让后置失败掩盖。
                dump(ident+'-'+arm+'-link',info)
                print('CLOSED_LINK',ident,arm,json.dumps({'pe':pe,'obj':{k:v['count'] for k,v in objsymbols.items()},'linked':{k:v['count'] for k,v in linked.items()},'reloc':{k:v['count'] for k,v in reloc.items()},'matcher':matcher_evidence},ensure_ascii=False),flush=True)
                moved=work/'搬迁 & app';shutil.copytree(dist,moved);shutil.rmtree(src);assert not src.exists()
                moved_layout=application_layout(moved,require_canonical=True);moved_layout.check_public_root(moved/stem)
                moved_files=check_artifacts(moved,manifest['artifacts'],moved_layout.relative_manifest,allow_omitted=True)
                assert {k:sha(v) for k,v in moved_files.items()}=={k:v['sha256'] for k,v in inventory.items()}
                runs=[];loader_receipts=[]
                for repeat in (1,2):
                    cwd=work/('run-'+str(repeat));cwd.mkdir();tmp=work/('tmp-'+str(repeat));audit=work/('loader-'+str(repeat));audit.mkdir()
                    runenv=clean(cwd/'home',tmp);runenv.update(LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(audit/'ld'))
                    actual=invoke([moved/stem],cwd,runenv,300);ld,=list(audit.glob('ld.*'));trace=ld.read_bytes()
                    assert trace and not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',trace,re.I)
                    assert eq(ref,actual),(ident,arm,repeat,receipt(actual))
                    if ident in default_sqlite:
                        real_library=str(moved/'internal/libe_sqlite3.so').encode()
                        assert any(b'calling init:' in line and real_library in line for line in trace.splitlines())
                    assert not list(tmp.iterdir())
                    runs.append(actual);loader_receipts.append({'repeat':repeat,'sha256':sha(ld),'bytes':len(trace),'empty_tmp':True})
                    (receipts/(ident+'-'+arm+'-ldr-'+str(repeat)+'.txt')).write_bytes(trace)
                    (receipts/(ident+'-'+arm+'-actual-'+str(repeat)+'.stdout')).write_bytes(actual.stdout)
                    (receipts/(ident+'-'+arm+'-actual-'+str(repeat)+'.stderr')).write_bytes(actual.stderr)
                actual=runs[0]
                info['moved_output_second']=receipt(runs[1]);info['loader_receipts']=loader_receipts
                info['moved_output']=receipt(actual);info['matches_cp39']=eq(refs['3.9.25'],actual);dump(ident+'-'+arm,info)
                print('CLOSED_MOVED',ident,arm,receipt(actual),'matches_cp39',info['matches_cp39'],'second',info['moved_output_second'],'loader',loader_receipts,flush=True)
                assert matcher_evidence['relocation_count']>0
                if arm!='stock':assert not matcher_provider and not matcher_provider_type,(ident,arm,matcher_provider,matcher_provider_type)
                if ident=='sqlite_dbapi':assert not info['matches_cp39']
                arms[arm]=info
            except Exception as error:
                failure={'project':ident,'arm':arm,'error':str(error)[:4000]}
                problems.append(failure);dump('candidate-failures',problems)
                print('CLOSED_PHYSICAL_ARM_REFUSED',ident,arm,json.dumps(failure,ensure_ascii=False),flush=True)
        assert set(arms)==set(arm_names),(ident,'incomplete real arms',sorted(arms),arm_names)

        if candidate_only:
            selected=arms['closed']
            for key in ('sqlite_runtime','sqlite_pcl','sqlite_resolver'):
                for field in ('object_symbols','linked_symbols','relocations'):
                    assert selected[field][key]['count']==0,(ident,field,key,'retained root not removed')
            assert selected['linked_symbols']['closed_init']['count']>0
            if ident in ('math_control','nested_math'):assert selected['linked_symbols']['math']['count']>0
            else:assert selected['linked_symbols']['math']['count']==0
            results[ident]=arms
            dump(ident+'-candidate-qualified',{'actual_source_sha256':source_sha,'arms':arms,'paired_stock_pending':True})
            continue
        old=arms['stock'];selected=arms['default'] if ident in ordinary_only else arms['closed']
        # 只允许实际生成的入口、调试符号和清单变化；所有生产sidecar逐字保留。
        def sidecars(row):
            return {k:v for k,v in row['inventory'].items() if v['role']!='native_executable' and not k.endswith('.dbg') and v['role']!='artifact_manifest_self'}
        assert sidecars(old)==sidecars(selected),(ident,'SDK assets changed')
        if 'default' in arms:assert sidecars(old)==sidecars(arms['default'])
        if ident in ordinary_only:
            if ident in complex_inputs:assert arms['stock']['managed_pe']['init']==arms['default']['managed_pe']['init']
            for row in arms.values():
                for key in ('sqlite_runtime','sqlite_pcl','sqlite_resolver','sqlite_error','exception_match'):
                    assert row['linked_symbols'][key]['count']>0,(ident,key,'ordinary provider or exception root absent')
            results[ident]=arms;dump(ident+'-accepted',{'actual_source_sha256':source_sha,'arms':arms});continue
        for k in ('sqlite_runtime','sqlite_pcl','sqlite_resolver','resources'):
            for field in ('object_symbols','linked_symbols','relocations'):
                assert old[field][k]['count']>0,(ident,field,k,'baseline root unavailable')
                assert selected[field][k]['count']==0,(ident,field,k,'retained root not removed')
                if 'default' in arms:assert arms['default'][field][k]['count']>0
        assert selected['linked_symbols']['closed_init']['count']>0 and old['linked_symbols']['closed_init']['count']==0
        for row in arms.values():
            assert row['linked_symbols']['sqlite_error']['count']>0 and row['linked_symbols']['exception_match']['count']>0
        assert not selected['actual_exception_matcher']['provider_references'] and not arms['default']['actual_exception_matcher']['provider_references']
        if ident in ('math_control','nested_math'):assert selected['linked_symbols']['math']['count']>0
        else:assert selected['linked_symbols']['math']['count']==0
        results[ident]=arms
        dump(ident+'-accepted',{'actual_source_sha256':source_sha,'arms':arms})
    except Exception as error:
        failure={'project':ident,'error':str(error)[:4000]}
        problems.append(failure);dump('candidate-failures',problems)
        print('CLOSED_CANDIDATE_REFUSED',ident,json.dumps(failure,ensure_ascii=False),flush=True)

dump('overall',{'stock':base,'candidate':good(['git','rev-parse','HEAD'],candidate).strip().decode(),'projects':list(results),'negative_count':len(negative),'strict_single_admitted':0,'sdk_assets_removed':False,'paired_stock_pending':candidate_only,'minimal_followup':minimal,'multigraph':multigraph,'problems':problems})
assert not problems,problems
