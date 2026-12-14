import hashlib,os,sys,shutil,tarfile,json,tempfile,subprocess
from pathlib import Path
from collections import Counter
import resource
from types import SimpleNamespace
from xml.etree import ElementTree
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
e=Path.cwd()
d=Path(__file__).resolve().parent
a=Path(os.environ['ARCHIVE'])
cli=Path(sys.argv[1])
runtime=Path(sys.argv[2])
phase=sys.argv[3]
mode=sys.argv[4]
assert phase in ('stock','managed','diagnostic','unique') and mode in ('jit','standalone','onefile')
assert mode=='jit' or phase in ('diagnostic','unique')
sys.path[:0]=[str(e/'tests/aot/owned_type'),str(e/'tests')]
from publish import refs_ok,verify_manifest,FORBIDDEN,STATIC,read_sdk_version
sys.path.append(str(d))
from sites_check import measure,projection,compare,negatives
from application_layout import application_layout
from benchlib.artifact import verified_native
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert h(a)=='ca9853ad459e787e2192211578cc907e7594e294c7ccc834310722b41b9ca6de'
controls=sys.argv[5:]==['--controls']
assert not controls or (phase,mode)==('unique','jit')
out=Path(os.environ['CLICK_EVIDENCE'])/('controls' if controls else phase+'-'+mode)
out.mkdir()
print(phase,mode,h(cli),h(runtime),flush=True)
env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','RYUPY_','LD_'))}
env.update(LC_ALL='C.UTF-8')
def run(args,cwd,scope=env):return subprocess.run(args,cwd=cwd,capture_output=True,timeout=900,env=scope)
def oracle(root,entry):
    truth=[]
    for label in ('CP9','CP12'):
        py=Path(os.environ[label])
        p=run([py,'-EBS',entry],root)
        assert (p.returncode,p.stderr)==(0,b''),p
        (out/(entry.stem+'.'+label+'.out')).write_bytes(p.stdout)
        truth.append(p.stdout)
        if entry.name=='click_sample.py':
            proof=out/(label+'.json')
            code="""import sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
sys.path.insert(1,sys.argv[1])
from codec_lookup_witness import observe
observe(Path.cwd(),Path(sys.argv[2]),sys.argv[3],sys.stdout.errors)"""
            witness=run([py,'-IBS','-c',code,e/'tests/projects/probes',proof,{'CP9':'3.9.25','CP12':'3.12.13'}[label]],root)
            assert (witness.returncode,witness.stderr,witness.stdout)==(0,b'',p.stdout),witness
            print(label,json.loads(proof.read_bytes())['events'])
    assert truth[0]==truth[1]
    return truth[0]
def save(name,value):
    (out/name).write_text(json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
def abi(pe,key):
    decoder=e/'tests/validation/source_provenance/ci/read_pe_decoder.py'
    p=run([sys.executable,'-IBS',decoder,pe,'old' if phase=='stock' else 'new',key],pe.parent)
    assert not p.returncode and not p.stderr,(p.returncode,p.stderr[-700:],p.stdout[-900:])
    data=json.loads(p.stdout)
    assert data['sha256']==h(pe)
    calls=[(m['method']['name'],i['target'])for m in data['methods']if m['body']
           for i in m['body']['instructions']if i['opcode']=='0x28']
    assert not any('RyuPy.CPython' in x['owner'] for _,x in calls)
    found=[(f,x)for f,x in calls if x['owner']=='RyuPy.Runtime.PyRuntimeBases']
    assert len(found)==7 and all(x['name']==('Validate' if phase=='stock' else 'ForDeclaration') and x['signature_hex']=='00011c1c' for _,x in found),found
    save(key+'.abi.json',dict(sha=h(pe),direct_calls=len(calls),guards=found,metadata=data['finite_checks'],source_calls=Counter(x['name'] for _,x in calls if x['name'] in ('CreateLegacyCodeSourceV1','FunctionDefinitionWithSource','CreateModuleExecutionSourceWithCode'))))
    witness=measure(data,pe,decoder.with_name('pe_metadata.py'))
    save('sites.json',witness)
    projection(witness,phase=='unique')
    if phase=='unique':
        old=json.loads((out.parent/('diagnostic-'+mode)/'sites.json').read_bytes())
        compare(old,witness)
    print(key,'PE',h(pe),len(found),flush=True)
def old_native(dist, key, out):
    # Keep all old rows. Match its ambiguous projection with multiplicity and
    # both targets, then require the unchanged published verifier to reject it.
    from manifest_verify import ManifestError, no_duplicate_keys, check_artifacts, image_header
    layout=application_layout(dist)
    data=json.loads((out/'artifact.raw.json').read_bytes(),object_pairs_hook=no_duplicate_keys)
    assert layout.manifest.read_bytes()==(out/'artifact.raw.json').read_bytes()
    assert layout.canonical==(mode=='standalone')
    layout.check_artifact_paths(data['artifacts'])
    actual=check_artifacts(dist,data['artifacts'],layout.relative_manifest,windows=False,
                           allow_omitted=data['schema_version']==1 or layout.canonical)
    entry,=[i for i in data['artifacts'] if i['role']=='native_executable']
    assert actual[entry['relative_path']].samefile(dist/key)
    image_header(dist/key,'linux-x64')
    if layout.canonical:layout.check_public_root(dist/key)
    assert data['compiler']['codegen_report_version']==2
    obj=json.loads((out/'sites.json').read_bytes())
    def desc(item):
        return item['owner'],item['name'],item['signature']
    info=obj['methods']
    expected=Counter((desc(info[r['source']]),r['instruction'],desc(info[r['target']])) for r in obj['refs'])
    observed=Counter((desc(r['site']['source_method']),r['site']['instruction'],desc(r['target']))
                     for r in data['emitted_delegate_references'])
    assert sum(expected.values())==629 and expected==observed
    sites=Counter()
    for (source,instruction,target),n in observed.items():sites[source,instruction]+=n
    assert Counter(sites.values())==Counter({1:622,2:1,5:1})
    try:verify_manifest(dist,dist/key,'linux-x64','10.0.404',expected_instance_modules=())
    except ManifestError as exc:
        assert str(exc)=='重复发射引用位置'
        print('original native manifest rejected: 629 real ldftn -> 624 projected sites',flush=True)
    else:raise AssertionError('original manifest accepted')
    return data
def inspect(dest,app,key,log):
    jit=mode=='jit'
    shell=mode=='onefile'
    dist=dest if jit else dest/(key+'.dist')
    package=dest/(key+'.onefile') if shell else dist
    if jit:
        pe,=dist.rglob(key+'.dll')
        dll,=dist.rglob('RyuPy.Runtime.dll')
        plan,=dist.rglob(key+'.source-plan.json')
    else:
        attempt,=(dest/(key+'.build')).glob('attempt-*')
        pe=attempt/(key+'.dll')
        dll=attempt/'RyuPy.Runtime.dll'
        plan=attempt/(key+'.source-plan.json')
        raw=application_layout(dist).manifest
        shutil.copyfile(raw,out/'artifact.raw.json')
        host,=attempt.glob("ryupy-aot-*/host")
        rsp,=host.glob("obj/Release/net10.0/linux-x64/native/*.ilc.rsp")
        shutil.copyfile(rsp,out/'ilc.raw.rsp')
        save('preverify.json',{str(f.relative_to(dest)):h(f) for f in (pe,dll,raw,rsp)})
    assert h(runtime)==h(dll)
    if key=='click_sample':
        abi(pe,key)
    forbidden=(b"libpython",b"ryupy.cpython",b"ryupy-cpython",b"cpython-provider")
    for f in dist.rglob('*'):
        assert not f.is_symlink() and f.suffix.lower() not in ('.py','.pyc','.pyo','.pyz','.zip')
        assert not any(tag in f.name.lower().encode() for tag in forbidden),f.name
    if key in ('click_sample','wrapped','realmeta'):
        modules=json.loads(plan.read_bytes())['modules']
        selected={k:Path(v['source'])for k,v in modules.items() if v['provider']=='user_source'}
        assert len(selected)==16 and all(p.is_relative_to(app) for p in selected.values()),selected
        assert all(modules[k]['provider']=='csharp_runtime' for k in ('codecs','io','typing','sys'))
        assert selected['__main__']==app/(key+'.py')
        sources={k:h(v)for k,v in selected.items()}
        save(key+'.sources',sources)
        shutil.copyfile(plan,out/(key+'.plan'))
        if key=='click_sample':
            assert sources==json.loads((d/'owners.json').read_bytes())
        if jit:
            table=json.loads((dist/'internal/module-environment.json').read_bytes())
            save(key+'.modules',table)
            assert set(selected)=={r['module'] for r in table['modules'] if r['compiled'] and r['execution']=='LegacySingleton'}
    if not jit:
        target=verified_native(dest,SimpleNamespace(name=key),log,mode=mode)
        assert target==package/key
        host,=attempt.glob("ryupy-aot-*/host")
        project=host/'Host.csproj'
        xml=ElementTree.parse(project)
        assert xml.findtext('./PropertyGroup/PublishAot')=='true' and (host/'Program.cs').read_text()==STATIC
        refs_ok([Path(ref.text) for ref in xml.findall('./ItemGroup/Reference/HintPath')],(pe,dll))
        rsp,=host.glob("obj/Release/net10.0/linux-x64/native/*.ilc.rsp")
        lines=rsp.read_text(encoding='utf-8-sig').splitlines()
        refs_ok([Path(s[3:].strip('"')) for s in lines if s.startswith('-r:')],(pe,dll))
        assert not any(word in rsp.read_bytes().lower() for word in forbidden)
        name=xml.findtext('./PropertyGroup/AssemblyName')
        main,=[host/s.strip('"') for s in lines if not s.startswith('-') and s.strip('"').endswith('.dll')]
        assert name.startswith('RyuPyAotHost_') and main.name==name+'.dll' and main.resolve().is_relative_to(host.resolve())
        assert read_sdk_version(host/'sdk.version')=='10.0.404'
        if phase=='diagnostic':
            data=old_native(dist,key,out)
        else:
            assert phase=='unique'
            data=verify_manifest(dist,dist/key,'linux-x64','10.0.404',expected_instance_modules=())
            assert data==json.loads((out/'artifact.raw.json').read_bytes())
            negatives(data,json.loads((out/'sites.json').read_bytes()))
        assert len(data['sources'])==len(data['modules'])==16
        assert {s['module_name'] for s in data['sources']}==set(sources)=={m['name']for m in data['modules']}
        for role,path in [('compiled_managed_input',pe),('runtime_managed_input',dll)]:
            row,=[i for i in data['build_inputs'] if i['role']==role]
            assert row['size']==path.stat().st_size and row['sha256'] in ('',h(path))
        assert not list(dist.rglob('*.dll'))
        for path in (project,host/'Program.cs',rsp,host/'sdk.version'):
            shutil.copyfile(path,out/path.name)
        save('artifact.json',data)
        save('digests.json',{str(f.relative_to(dest)):h(f)for f in [pe,dll,project,main,rsp,dist/key,target]})
        if shell:assert list(package.iterdir())==[target] and h(target)!=h(dist/key)
    return package
def events(key,pic,rows,probe):
    hit=Counter((r['module'],r['qualname'],r['first_line'])for r in rows if r['kind']=='function')
    if key=='wrapped':
        assert rows[-1]['qualname']=='check' and not any('_NonClosingTextIOWrapper.' in str(r['qualname'])for r in rows)
    if key!='click_sample':return
    assert len(rows)==180 and sum(r['kind']=='module'for r in rows)==12
    assert hit['__main__','greet',5]==1 and hit['click.utils','echo',219]==2
    assert hit['click._compat','is_ascii_encoding',36]==1 and hit['click._compat','_force_correct_text_stream',234]==1
    if phase in ('diagnostic','unique'):
        assert hit['click.parser','OptionParser.add_option.<locals>.<listcomp>',308]==2
        assert hit['click.parser','OptionParser._process_args_for_args.<locals>.<listcomp>',346]==1
        assert sum(hit.values())==168 and h(probe)=='0ed7ecbe30223b34200bff9db18d3488c48989a328ae33981c7d9fb9168d4b3b'
    else:
        assert sum(hit.values())==165 and h(probe)=='d130cd7d2a63dcebd89da4c6a59daf29527762e5b9a312b8c842c5ed6c4ecbff'
    print(key,pic,'CIL',sum(hit.values()),h(probe),flush=True)
def stage(key,src):
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);app=root/'src';app.mkdir()
        if key in ('click_sample','wrapped','realmeta'):
            with tarfile.open(a) as tar:
                for info in tar:
                    if not info.isfile() or not info.name.startswith('click-8.1.7/src/click/') or not info.name.endswith('.py'):continue
                    leaf=app/info.name[len('click-8.1.7/src/'):]
                    assert leaf.resolve().is_relative_to(app)
                    leaf.parent.mkdir(parents=True,exist_ok=True)
                    leaf.write_bytes(tar.extractfile(info).read())
        if key=='cyclic':
            (app/'writer.py').write_text("""import io
class Writer(io.TextIOWrapper):
    pass
import addon
def current():return addon.Alias
""")
            (app/'addon.py').write_text('import writer\nAlias = writer.Writer\n')
        entry=app/(key+'.py')
        entry.write_bytes(src.read_bytes())
        if key=='click_sample':assert h(entry)=='24188f49ee6c51fc3fec0e9e0eb295ba5163005fcb9c46f61d9df6bea1667eb9'
        truth=(b"constructor False b''\nnew\nallocate\nborrow\ninit\n" if key=='text_reject' else b'' if key=='borrow' else oracle(app,entry))
        if key=='click_sample':assert hashlib.sha256(truth).hexdigest()=='dce030fec84918a0e07d8e99e89faf7fceb1961f46974095fe3630869ff9332e'
        print(key,'reference',len(truth),flush=True)
        (out/(key+'.ref')).write_bytes(truth)
        dest=root/'dist'
        options={'jit':['--diagnostic-stages'],'onefile':['--onefile'],'standalone':['--aot']}[mode]
        expected={str(p.relative_to(app)):h(p) for p in app.rglob('*.py')}
        got=run([cli,'--native','build',entry,*options,'-o',dest],app)
        (out/(key+'.build')).write_bytes(got.stdout+got.stderr)
        assert got.returncode==0,got.stderr[-900:]
        assert expected=={str(p.relative_to(app)):h(p) for p in app.rglob('*.py')}
        package=inspect(dest,app,key,got.stderr)
        if phase=='diagnostic' and mode!='jit':
            assert key=='click_sample'
            save('expected-red.json',dict(mode=mode,reason='重复发射引用位置',executed=False,physical=629,legacy_projection=624))
            return
        moved=package.rename(root/'分离 成品')
        shutil.rmtree(app)
        if dest.exists():shutil.rmtree(dest)
        assert not app.exists() and not dest.exists()
        predir={str(p.relative_to(moved)):h(p)for p in moved.rglob('*')if p.is_file()}
        save(key+'.payload',predir)
        for pic in ['plain','0','1']:
            if pic=='plain' and key!='click_sample':continue
            prefix=key+'-'+pic
            probe=out/(prefix+'.jsonl')
            home=root/prefix
            home.mkdir()
            attrs=dict(PATH='',LC_ALL='C.UTF-8',HOME=str(home),TMPDIR=str(home),TEMP=str(home),TMP=str(home),
                       DOTNET_ROOT=os.environ['DOTNET_ROOT'] if mode=='jit' else '/missing',
                       PYTHONHOME='/missing',PYTHONPATH='/missing')
            if pic!='plain':
                attrs.update(RYUPY_PIC=pic,RYUPY_TEST_CIL_ENTRIES=str(probe),LD_DEBUG='libs,files',LD_DEBUG_OUTPUT=str(out/prefix))
            p=run([moved/key],home,attrs)
            (out/(prefix+'.out')).write_bytes(p.stdout)
            (out/(prefix+'.err')).write_bytes(p.stderr)
            (out/(prefix+'.exit')).write_text(str(p.returncode))
            if pic!='plain':
                logs=[f for f in out.glob(prefix+'.*')if f.suffix[1:].isdigit()]
                assert len(logs)==(2 if mode=='onefile' else 1),logs
                for ld in logs:
                    trace=ld.read_bytes().lower()
                    assert b'transferring control:' in trace and b'libc.so' in trace
                    assert b'libpython' not in trace and b'ryupy.cpython' not in trace and b'libryupy_cpython' not in trace
                    assert (b'libcoreclr.so' in trace)==(mode=='jit')
                    if mode!='jit':assert not any(f in trace for f in FORBIDDEN)
                if mode=='onefile':
                    starts=[r for f in logs for r in f.read_bytes().splitlines()if b'transferring control:'in r]
                    assert len(starts)==2 and sum(b'ryupy-onefile-'in r for r in starts)==1
            if phase=='stock':
                assert p.returncode==1 and not p.stdout and b'File "_compat.py", line 52,' in p.stderr and b'runtime bases currently require an ordinary user class' in p.stderr,p
                print(key,pic,'stock refused :52')
                continue
            if key=='wrapped':
                assert len(truth)==104 and p.returncode==1 and not p.stdout
                assert p.stderr==b'NotImplementedError: text declaration only: no native stream operations\n',p
            elif key in ('warm','utf8_exclusions','borrow'):
                assert p.returncode==0 and not p.stderr and p.stdout!=truth and p.stdout==(d/(key+'.refused')).read_bytes(),p
            else:
                assert (p.returncode,p.stdout,p.stderr)==(0,truth,b''),p
            if pic!='plain':
                rows=[json.loads(b) for b in probe.read_bytes().splitlines()]
                events(key,pic,rows,probe)
            assert predir=={str(q.relative_to(moved)):h(q) for q in moved.rglob('*')if q.is_file()}
            if mode!='jit':assert not list(home.iterdir()),list(home.iterdir())
            print(key,pic,'observed',p.returncode,flush=True)
        if key=='click_sample' and mode=='jit' and phase!='stock':
            # Missing runtime must not switch to a Python executable or module loader.
            dll,=moved.rglob('RyuPy.Runtime.dll')
            dll.unlink()
            attrs.update(LD_DEBUG_OUTPUT=str(out/'startup'),RYUPY_TEST_CIL_ENTRIES=str(out/'startup.jsonl'))
            failed=run([moved/key],home,attrs)
            (out/'startup.err').write_bytes(failed.stderr)
            assert failed.returncode and not failed.stdout and b'RyuPy.Runtime' in failed.stderr,failed
            logs=[f for f in out.glob('startup.*') if f.suffix[1:].isdigit()]
            assert logs and all(b'libpython' not in f.read_bytes().lower() for f in logs) and not (out/'startup.jsonl').exists()
            print('missing runtime refused',failed.returncode,flush=True)
def metadata():
    sample=d/'metadata.py'
    with tempfile.TemporaryDirectory() as place:
        root=Path(place)
        source=root/'metadata.py'
        source.write_bytes(sample.read_bytes())
        truth=oracle(root,source)
        got=run([cli,'--native','build',source,'-o',root/'build'],root)
        assert (got.returncode,got.stdout)==(0,b''),got
        source.unlink()
        moved=(root/'build').rename(root/'复核 名称')
        probe=out/'metadata.jsonl'
        observed=run([moved/'metadata'],root,dict(PATH='',HOME=str(root),LC_ALL='C.UTF-8',
                     DOTNET_ROOT=env['DOTNET_ROOT'],PYTHONHOME='/missing',PYTHONPATH='/missing',
                     RYUPY_TEST_CIL_ENTRIES=str(probe)))
        assert not observed.returncode and not observed.stderr,observed
        (out/'metadata.out').write_bytes(observed.stdout)
        # The first four lines are CP-equivalent; do not count missing reflection as success.
        assert len(truth.splitlines())==10 and observed.stdout==b''.join(truth.splitlines(True)[:4])+b'code not implemented\n'*4+b'gen unsupported\n'*2
        assert h(probe)=='244ac465b7e4627a68d77feb6bbec74a65efaf4d3e7f5149f3be17974195d65b'
        if phase=='unique':
            for name in ['metadata.out','metadata.jsonl']:
                assert (out/name).read_bytes()==(out.parent/'diagnostic-jit'/name).read_bytes()
        print('metadata callable identities/names ok; existing co_name and generator reflection unsupported',flush=True)
def cases():
    path=e/'tests/projects'
    if not controls:
        stage('click_sample',path/'entries/click_sample.py')
        if phase in ('diagnostic','unique') and mode=='jit':metadata()
        return
    for case in ['realmeta','text_ancestry','text_reject','honest','cyclic','warm','borrow','utf8_calls','utf8_exclusions','wrapped']:
        target=d/(case+'.py')
        if case.startswith('text_'):target=path/'probes'/(case+'.py')
        if case.startswith('utf8_'):target=e/'tests/validation/codec_utf8_object/cli'/(case+'.py')
        if case=='wrapped':target=e/'tests/validation/typed_io_layout/wrapped.py'
        stage(case,target)
cases()
