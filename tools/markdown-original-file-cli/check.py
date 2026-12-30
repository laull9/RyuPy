"""Original locked Markdown 3.5.2 file-to-file CLI diagnostic; NO product changes.
Read only tracked archived source; all CPython executions are independent oracles."""
import csv,hashlib,io,json,os,pathlib,re,shutil,stat,subprocess as sp,sys,tarfile,urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
P=pathlib.Path;root=P.cwd().resolve()
sys.path[:0]=[str(root/'tests'),str(root/'tests/aot')]
from manifest_verify import image_header,no_duplicate_keys
from manifest_files import check_artifacts
from application_layout import application_layout
from runtime_dependencies import validate_runtime_dependencies
base=os.environ['BASE'];tree=os.environ['TREE']
work=P(os.environ['WORKROOT']).resolve();work.mkdir(exist_ok=True)
proof=work/'receipts';proof.mkdir()
source=work/'inputs';source.mkdir()
package=source/'markdown';package.mkdir()
launch=work/'console';launch.mkdir()
cli=root/'target/release/ryupy';cp=P(sys.executable)
env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','RYUPY_','LD_','DYLD_','VIRTUAL_ENV','CONDA_PREFIX'))}
env.update(PYTHONUTF8='1',PYTHONIOENCODING='utf-8',PYTHONHASHSEED='0',PYTHONDONTWRITEBYTECODE='1',PYTHON_COLORS='0',TZ='UTC',LC_ALL='C.UTF-8')
def H(b):return hashlib.sha256(b).hexdigest()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(cmd,cwd,e=env,input=b'',timeout=240):
    try:return sp.run(list(map(str,cmd)),cwd=cwd,env=e,input=input,capture_output=True,timeout=timeout)
    except sp.TimeoutExpired as e:raise RuntimeError(('actual timeout',list(map(str,cmd)),e.stdout,e.stderr)) from e
def good(cmd,cwd,e=env,timeout=240):
    r=run(cmd,cwd,e,timeout=timeout);assert r.returncode==0,(cmd,r.returncode,r.stdout,r.stderr);return r.stdout
def dump(name,obj):
    (proof/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def report(label,r):
    (proof/(label+'.stdout.raw')).write_bytes(r.stdout)
    (proof/(label+'.stderr.raw')).write_bytes(r.stderr)
    row={'exit':r.returncode,'stdout_B':len(r.stdout),'stdout_sha256':H(r.stdout),'stderr_B':len(r.stderr),'stderr_sha256':H(r.stderr),
         'stdout':r.stdout.decode('utf-8','backslashreplace')[-1200:],'stderr':r.stderr.decode('utf-8','backslashreplace')[-2200:]}
    print('MARKDOWN_CLI_ACTUAL',label,json.dumps(row,ensure_ascii=False),flush=True)
    return row
def equal(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def source_rows(folder):
    return {p.relative_to(folder).as_posix():sha(p) for p in folder.rglob('*') if p.is_file()}
assert good(['git','rev-parse','HEAD'],root).decode().strip()==base
assert good(['git','rev-parse','HEAD^{tree}'],root).decode().strip()==tree
assert good(['dotnet','--version'],root).strip()==b'10.0.404'
assert good([cp,'-IS','-c','import platform,sys; print(sys.implementation.name,platform.python_version())'],work).strip()==b'cpython 3.12.13'
track=root/'tests/validation/markdown_closure_inputs.tar.gz'
assert good(['git','rev-parse','HEAD:tests/validation/markdown_closure_inputs.tar.gz'],root).strip()==b'b4d45c9bce86558d27829f3001a3c7bcb9caf3c9'
assert track.stat().st_size==117786 and sha(track)=='fcf1782cee6fa881a9f2e26b55b901dd89393857ddfc97735d77ad3515644eea'
with tarfile.open(track,'r:gz') as z:
    members=z.getmembers()
    assert len(members)==54 and len({v.name for v in members})==54 and all(v.isfile() and v.size<=1024*1024 and not P(v.name).is_absolute() and '..' not in P(v.name).parts for v in members)
    data={v.name:z.extractfile(v).read() for v in members}
manifest=json.loads(data['manifest.json'],object_pairs_hook=no_duplicate_keys)
assert manifest['scope']=='NOT-ACCEPTANCE explicit closure inputs; not default stdlib deployment' and manifest['run_id']==42932089715 and manifest['artifact_id']==13817165983
assert set(data)==set(manifest['files'])|{'manifest.json'}
for n,row in manifest['files'].items():assert len(data[n])==row['bytes'] and H(data[n])==row['sha256'],n
original=json.loads(data['reference/source-inputs.json'],object_pairs_hook=no_duplicate_keys)
locked=[l.split('\t') for l in (root/'tests/projects/lock.tsv').read_text().splitlines() if l.startswith('markdown\t')]
assert len(locked)==1 and locked[0][1:4]==['3.5.2','Markdown-3.5.2.tar.gz','e1ac7b3dc550ee80e602e71c1d168002f062e49f1b11e26a36264dafd4df2ef8']
assert original[locked[0][2]]['sha256']==locked[0][3]
for n,b in data.items():
    if n.startswith('inputs/markdown/'):
        p=source/n.removeprefix('inputs/');p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(b)
    elif n=='licenses/Markdown-LICENSE.md':
        (source/'Markdown-LICENSE.md').write_bytes(b)
assert len(list(package.rglob('*.py')))==33
main=package/'markdown/__main__.py';metadata=package/'Markdown.egg-info/entry_points.txt'
assert sha(main)=='8a79c507146ac0f04dc46d7384a92d2638b86e744ab55c9861ddf4203d774dcc'
assert sha(metadata)=='94c1328a203f659c9f3c20650ef88197e4a253471fa1eb842a9c31c37eb5b0a4'
assert metadata.read_text().splitlines()[:2]==['[console_scripts]','markdown_py = markdown.__main__:run']
assert sha(source/'Markdown-LICENSE.md')=='6f1193cb634718e65c3a537d6e25ebd614820ec0ef693cfc12248112638d64da'
# Verify the actual official release archive and original upstream tag, not merely a prior receipt.
tag=P(os.environ["MARKDOWN_TAG"]).resolve()
tagsha="08dacae618775831243f6bbab47d9be590d511f2"
assert good(['git','-C',tag,'rev-parse','HEAD'],work).strip().decode()==tagsha
assert not good(['git','-C',tag,'status','--porcelain','--untracked-files=all'],work)
meta=json.load(urllib.request.urlopen("https://pypi.org/pypi/Markdown/3.5.2/json",timeout=30))
released,=[v for v in meta["urls"] if v["filename"]==locked[0][2]]
assert released["digests"]["sha256"]==locked[0][3] and released["url"].startswith("https://files.pythonhosted.org/")
with urllib.request.urlopen(released["url"],timeout=60) as f:sdist=f.read()
assert H(sdist)==locked[0][3] and len(sdist)==released["size"]
with tarfile.open(fileobj=io.BytesIO(sdist),mode="r:gz") as z:
    sd={}
    for member in z.getmembers():
        n=P(member.name)
        assert not n.is_absolute() and '..' not in n.parts and n.parts[0]=='Markdown-3.5.2'
        if member.isdir():continue
        assert member.isfile() and member.size<=8*1024*1024
        rel=P(*n.parts[1:]).as_posix()
        assert rel not in sd
        sd[rel]=z.extractfile(member).read()
assert sd['LICENSE.md']==(source/'Markdown-LICENSE.md').read_bytes()==(tag/'LICENSE.md').read_bytes()
assert hashlib.sha1(b'blob '+str(len(sd['LICENSE.md'])).encode()+b'\0'+sd['LICENSE.md']).hexdigest()=='2652d97ad1b4686e38b8f4122911bb80e8e16139'
tag_rows={}
for p in package.rglob('*'):
    if not p.is_file():continue
    rel=p.relative_to(package).as_posix()
    assert rel in sd and p.read_bytes()==sd[rel],('archive/sdist mismatch',rel)
    if rel.startswith('markdown/'):
        assert (tag/rel).is_file() and p.read_bytes()==(tag/rel).read_bytes(),('archive/tag mismatch',rel)
        tag_rows[rel]=sha(p)
assert set(tag_rows)>={p.relative_to(package).as_posix() for p in package.rglob('*.py')}
dump('official-release-identity',{'tag':tagsha,'sdist_sha256':H(sdist),'sdist_files':len(sd),'all_archived_package_files':source_rows(package),'tag_package_files':tag_rows,'license_sha256':H(sd['LICENSE.md'])})
print('MARKDOWN_CLI_OFFICIAL_RELEASE',tagsha,H(sdist),'sdist_files',len(sd),'tag_files',len(tag_rows),flush=True)
# Same body as declared upstream console script, no import or business implementation substitute.
entry=launch/'markdown_py.py';entry.write_bytes(b'from markdown.__main__ import run\nrun()\n')
plain_launcher=launch/'markdown_py';plain_launcher.write_bytes(entry.read_bytes())
sample=launch/'markdown_sample.py';sample.write_bytes((root/'tests/projects/entries/markdown_sample.py').read_bytes())
snapshot=source_rows(source)
launcher_snapshot=source_rows(launch)
assert set(launcher_snapshot)=={'markdown_py.py','markdown_py','markdown_sample.py'}
def assert_original_and_inventory(label):
    actual=source_rows(source)
    assert actual==snapshot,('original source altered',sorted(set(actual)^set(snapshot)),[n for n in actual.keys()&snapshot.keys() if actual[n]!=snapshot[n]])
    all_launch=source_rows(launch)
    assert {n:all_launch.get(n) for n in launcher_snapshot}==launcher_snapshot,'original launch bytes altered'
    generated={n:h for n,h in all_launch.items() if n not in launcher_snapshot}
    assert all(n.startswith(('__pycache__/markdown_py/','__pycache__/markdown_sample/')) for n in generated),generated
    assert all(not p.is_symlink() for p in launch.rglob('*'))
    assert any(n.startswith('__pycache__/markdown_py/') for n in generated) and not any(n.startswith('__pycache__/markdown_sample/') for n in generated)
    dump(label,{'source_hashes':actual,'launcher_hashes':launcher_snapshot,'actual_generated_cache':generated})
    print('MARKDOWN_CLI_IMMUTABLE_INPUTS',label,'original',len(actual),'launcher',len(launcher_snapshot),'generated',len(generated),flush=True)
cp_env=dict(env,PYTHONPATH=str(package),PYTHONNOUSERSITE='1')
assert good([cp,'-SB','-c','import importlib.util,markdown,sys;assert importlib.util.find_spec("yaml") is None;assert markdown.__version__=="3.5.2";print(markdown.__file__)'],work,cp_env).strip().decode()==str(package/'markdown/__init__.py')
lock_record={'head':base,'tree':tree,'archive_sha256':sha(track),'archive_bytes':track.stat().st_size,'archived_members_verified':len(manifest['files']),'actual_markdown_py_modules':33,
             'original_sdist_sha256':locked[0][3],'source_hashes':snapshot,'launcher_hashes':launcher_snapshot,'cli_sha256':sha(cli),'CPython':good([cp,'--version'],work).decode().strip(),
             'unsupported_3_9_oracle':'original archive requires importlib-metadata>=4.4 on Python<3.10; not locked here, not run',
             'no_optional_yaml':'CPython -S verified absent'}
dump('source-identity',lock_record)
print('MARKDOWN_CLI_FROZEN_INPUT',json.dumps({'archive_sha256':sha(track),'original_cli_sha256':sha(main),'console_entrypoint_sha256':sha(metadata),'modules':33,'license_sha256':sha(source/'Markdown-LICENSE.md'),'original_dependency':'archive CP3.12 stdlib only'},ensure_ascii=False),flush=True)
# Same stable inputs; no unsafe YAML, external plugins or third-party installations.
MD='# 文档 Café\n\n- a\n- b\n\n**bold**\n'
REPORT='# 项目 Café\n\nReport with [link](https://example.org/) & **strong** and `x < y`.\n\n4. 仪器\n5. Δ result\n\n    print("你好")\n\n---\n\n![图](chart.png "caption")\n'
CASES=[
 ('old-file',['-e','utf-8','-f','result.xhtml','input.md'],b'',{'input.md':MD.encode()},0,'result.xhtml'),
 ('report-xhtml',['-e','utf-8','-o','xhtml','-n','-f','result.xhtml','input.md'],b'',{'input.md':REPORT.encode()},0,'result.xhtml'),
 ('report-html',['-e','utf-8','-o','html','-n','-f','result.html','input.md'],b'',{'input.md':REPORT.encode()},0,'result.html'),
 ('report-verbose',['-e','utf-8','-o','html','-n','--verbose','-f','result.html','input.md'],b'',{'input.md':REPORT.encode()},0,'result.html'),
 ('missing-input',['-e','utf-8','-f','result.html','absent.md'],b'',{},1,'result.html'),
]
def check_data(cwd,files,target):
    rows=source_rows(cwd)
    assert {k:v for k,v in rows.items() if k!=target}=={k:H(v) for k,v in files.items()},(cwd,rows)
    assert not any(p.is_symlink() for p in cwd.iterdir())
def result_matches(p,b,ref,ref_b,expected):
    if expected==0:return equal(p,ref) and b==ref_b
    # Traceback paths and formatting are recorded; compare missing-input behavior separately.
    return p.returncode==ref.returncode and p.stdout==ref.stdout and b is None and b==ref_b and b'FileNotFoundError' in p.stderr and b'absent.md' in p.stderr
def case_dir(label,files):
    p=work/label;p.mkdir()
    for n,b in files.items():(p/n).write_bytes(b)
    return p
def result_file(cwd,target):
    if target is None:return None
    p=cwd/target
    return p.read_bytes() if p.is_file() else None
def output_record(label,cwd,target):
    b=result_file(cwd,target)
    if b is not None:(proof/(label+'.file.raw')).write_bytes(b)
    return {'target':target,'present':b is not None,'size':None if b is None else len(b),'sha256':None if b is None else H(b)}
# Inspect actual CP output structurally without assuming serializer spelling.
class RenderProbe(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags=[];self.active=[];self.texts=[]
    def handle_starttag(self,tag,attrs):
        self.tags.append((tag,dict(attrs)))
        if tag in ('h1','a','code','strong','li'):
            self.active.append((tag,dict(attrs),[]))
    def handle_startendtag(self,tag,attrs):
        self.tags.append((tag,dict(attrs)))
    def handle_data(self,data):
        for _,_,parts in self.active:parts.append(data)
    def handle_endtag(self,tag):
        for i in range(len(self.active)-1,-1,-1):
            if self.active[i][0]==tag:
                t,attrs,parts=self.active.pop(i);self.texts.append((t,attrs,''.join(parts)));break
def cp_semantics(name,b):
    text=b.decode('utf-8')
    p=RenderProbe();p.feed(text);p.close()
    heading='文档 Café' if name=='old-file' else '项目 Café'
    strong='bold' if name=='old-file' else 'strong'
    checks={'heading':any(t=='h1' and v==heading for t,a,v in p.texts),
            'strong':any(t=='strong' and v==strong for t,a,v in p.texts),
            'list_items':sum(t=='li' for t,a,v in p.texts)>=2}
    if name!='old-file':
        checks.update(link=any(t=='a' and a.get('href')=='https://example.org/' and v=='link' for t,a,v in p.texts),
                      inline_code=any(t=='code' and v=='x < y' for t,a,v in p.texts),
                      unicode=all(v in text for v in ('项目','Café','仪器','Δ result','你好')))
    exact_tokens={v:v.encode() in b for v in ('<ol start="4">','<a href="https://example.org/">link</a>','<code>x &lt; y</code>','你好','项目','<strong>strong</strong>','<hr />','<hr>','<pre>')}
    return {'checks':checks,'prior_literal_tokens':exact_tokens,'actual_ordered_list_attributes':[a for t,a in p.tags if t=='ol'],'actual_parsed_texts':p.texts,'actual_file':text}
# CP -m is actual module invocation; CP identical thin launch is executable-console comparison.
oracles={};reports={};semantic_holds={}
for name,args,stdin,files,exitcode,target in CASES:
    refs={}
    for mode,cmd in [('module',[cp,'-SB','-m','markdown']),('console-py',[cp,'-SB',entry]),('console-exe',[cp,'-SB',plain_launcher])]:
        label='cp-'+mode+'-'+name;cwd=case_dir(label,files)
        p=run([*cmd,*args],cwd,cp_env,stdin)
        check_data(cwd,files,target)
        b=result_file(cwd,target)
        refs[mode]=(p,b);reports[label]=dict(report(label,p),file=output_record(label,cwd,target))
        assert p.returncode==exitcode,(label,reports[label])
        if exitcode==0:
            assert b and not p.stdout,(label,reports[label])
            semantic=cp_semantics(name,b)
            reports[label]['semantic']=semantic
            print('MARKDOWN_FILE_CP_SEMANTICS',label,json.dumps(semantic,ensure_ascii=False),flush=True)
            if not all(semantic['checks'].values()):semantic_holds[label]=semantic
        else:assert b is None and not p.stdout and b'FileNotFoundError' in p.stderr and b'absent.md' in p.stderr
    if exitcode==0:
        assert equal(refs['module'][0],refs['console-py'][0]) and refs['module'][1]==refs['console-py'][1]
        assert equal(refs['module'][0],refs['console-exe'][0]) and refs['module'][1]==refs['console-exe'][1]
    oracles[name]=refs
    print('MARKDOWN_FILE_CP_ORACLE',name,reports['cp-console-py-'+name]['file'],{k:H(v) for k,v in files.items()},flush=True)
dump('cp-semantic-holds',semantic_holds)
print('MARKDOWN_FILE_CP_SEMANTIC_HOLDS',sorted(semantic_holds),flush=True)
dump('input-hashes',{name:{k:H(v) for k,v in files.items()} for name,args,stdin,files,exitcode,target in CASES})
# Only the ordinary explicit original package include root; no manual instance/metadata/provider switches. Each CLI argument arm invokes the actual original function.
for pic in ('0','1'):
    for name,args,stdin,files,exitcode,target in CASES:
        label='jit'+pic+'-'+name;cwd=case_dir(label,files)
        p=run([cli,'--native','run',entry,'-I',package,'--',*args],cwd,dict(env,RYUPY_PIC=pic),stdin,480)
        p_ref,b_ref=oracles[name]['console-py']
        check_data(cwd,files,target)
        b=result_file(cwd,target)
        reports[label]=dict(report(label,p),file=output_record(label,cwd,target),cp_equal=equal(p,p_ref) and b==b_ref,workflow_equal=result_matches(p,b,p_ref,b_ref,exitcode),
                           actual_first_static=next((x for x in p.stderr.decode('utf8','replace').splitlines() if re.search(r'\[E\d{4}\]',x)),None))
        print('MARKDOWN_FILE_WORKFLOW',label,reports[label]['file'],reports[label]['workflow_equal'],flush=True)
dump('oracle-and-jit',reports)
assert_original_and_inventory('after-jit-inputs')
# Exactly one actual directory AOT build of the same compiled upstream console.
out=work/'aot-build';build_cwd=case_dir('aot-build-cwd',{})
r=run([cli,'--native',entry,'--mode','standalone','-I',package,'-o',out],build_cwd,env,timeout=1200)
build=report('aot-build',r)
build['physical_dll']=[str(p.relative_to(out)) for p in out.rglob('*.dll')] if out.exists() else []
build['actual_ilc_rsp']=[str(p.relative_to(out)) for p in out.rglob('*.ilc.rsp')] if out.exists() else []
build['first_static']=next((x for x in r.stderr.decode('utf8','replace').splitlines() if re.search(r'\[E\d{4}\]',x)),None)
dump('aot-build-status',build)
assert_original_and_inventory('after-compile-inputs')
if r.returncode:
    assert not (out/'markdown_py.dist/markdown_py').exists()
    print('MARKDOWN_CLI_FINAL_DIAGNOSTIC',json.dumps({'jit_cp_equal':sum(bool(v.get('cp_equal')) for k,v in reports.items() if k.startswith(('jit0-','jit1-')) and k!='jit-sample'),'jit_cli_cases':2*len(CASES),'aot_build_exit':r.returncode,'aot_first_static':build['first_static'],'native_moved_cases':0,'cp_semantic_holds':sorted(semantic_holds),'product_accepted':False},ensure_ascii=False),flush=True)
    sys.exit(0)

# Only reached after true AOT build. Bind actual managed registrations to ILC input,
# then physically remove all private source and compile trees before actual product runs.
dist=out/'markdown_py.dist';stem='markdown_py';exe=dist/stem;image_header(exe,'linux-x64')
def inventory(folder):
    lay=application_layout(folder,require_canonical=True);lay.check_public_root(folder/stem)
    m=json.loads(lay.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
    assert lay.entry_kind=='native_aot' and lay.entry_name==stem
    lay.check_artifact_paths(m['artifacts']);validate_runtime_dependencies(m['artifacts'],'linux-x64')
    a=check_artifacts(folder,m['artifacts'],lay.relative_manifest,allow_omitted=True)
    disk={}
    for p in folder.rglob('*'):
        assert not p.is_symlink(),p
        if p.is_file():disk[p.relative_to(folder).as_posix()]=p
        else:assert p.is_dir(),p
    assert set(a)==set(disk)
    roles={v['relative_path']:v['role'] for v in m['artifacts']};roles[lay.relative_manifest]='artifact_manifest_self'
    i={n:{'size':p.stat().st_size,'sha256':sha(p),'role':roles[n]} for n,p in a.items()}
    assert m['target']['rid']=='linux-x64' and m['toolchain']['sdk_version']=='10.0.404' and m['kind']=='ryupy-native-aot-artifact'
    assert not any(P(n).suffix in ('.py','.pyc','.dll') or 'libpython' in n.lower() or P(n).name=='cpython-provider.json' for n in i)
    return m,i
m,inv=inventory(dist)
mods={v['name']:v for v in m['modules']}
expected={'__main__','markdown','markdown.__main__','markdown.core'}
assert expected<=set(mods)
attempt,=list((out/(stem+'.build')).glob('attempt-*'))
project,=list(attempt.rglob('Host.csproj'));host=project.parent;xml=ET.parse(project)
host_name=xml.findtext('./PropertyGroup/AssemblyName') or ''
assert host_name.startswith('RyuPyAotHost_') and xml.findtext('./PropertyGroup/PublishAot')=='true'
refs=xml.findall('./ItemGroup/Reference/HintPath')
targets={P(v.text).name:(host/P(v.text)).resolve(strict=True) for v in refs}
assert len(refs)==2 and set(targets)=={stem+'.dll','RyuPy.Runtime.dll'} and all(p.is_relative_to(attempt) for p in targets.values())
payload,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
runtime=(payload.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve(strict=True)
assert sha(runtime)==sha(targets['RyuPy.Runtime.dll'])
rsp,=list(attempt.rglob('*.ilc.rsp'));actual={}
for line in rsp.read_text(encoding='utf-8-sig').splitlines():
    s=line.strip();ref=s.startswith('-r:');p=P(s.removeprefix('-r:').strip('"'));n=p.name
    assert n.lower()!='ryupy.cpython.dll' and 'libpython' not in n.lower()
    if n not in targets and n!=host_name+'.dll':continue
    assert n not in actual and ref==(n in targets)
    path=(host/p).resolve(strict=True);assert path.is_relative_to(attempt)
    if n in targets:assert sha(path)==sha(targets[n])
    actual[n]={'relative_path':path.relative_to(attempt).as_posix(),'sha256':sha(path)}
assert set(actual)=={*targets,host_name+'.dll'} and (host/'sdk.version').read_text(encoding='utf-8-sig').strip()=='10.0.404'
pebuild=work/'pe-reader';pebuild.mkdir()
for n in ('PeAudit.csproj','Program.cs'):shutil.copy2(root/'tests/validation/foreach_pe_audit'/n,pebuild/n)
good(['dotnet','build',pebuild/'PeAudit.csproj','-c','Release','-o',pebuild/'binout'],pebuild,env,180)
pepath=targets[stem+'.dll'];data=json.loads(good(['dotnet',pebuild/'binout/PeAudit.dll',pepath],work))
assert data['Sha256'].lower()==sha(pepath)
methods={v['Name']:v for v in data['Methods']}
def call(v,n):return v['Op']=='call' and str(v['Arg']).startswith('[RyuPy.Runtime]RyuPy.Runtime.PyModules::'+n+'[')
def delegate(v):assert v['Op']=='ldftn' and v['Arg'] in methods;return v['Arg']
def ctor(v,n):assert v['Op']=='newobj' and str(v['Arg']).startswith('[RyuPy.Runtime]RyuPy.Runtime.'+n+'::.ctor['),v
regs={};actual_calls=[]
for method in methods.values():
    if '::__init_functions[' not in method['Name']:continue
    il=method['IL']
    for i,x in enumerate(il):
        if x['Op']=='call':
            actual_calls.append(x['Arg'])
            assert not any(n in str(x['Arg']) for n in ('RegisterStock','RegisterProvider','RyuPy.CPython')),x
        kind=next((n for n in ('RegisterSourceLocated','RegisterRetryAwareSourceLocated','RegisterCallableRetrySourceLocated','RegisterInstanceSourceLocated') if call(x,n)),None)
        if not kind:continue
        if kind=='RegisterInstanceSourceLocated':
            t=il[i-9:i];assert len(t)==9 and t[0]['Op']=='ldstr' and t[6]['Op']=='ldnull'
            name=t[0]['Arg'];initializer=delegate(t[7]);ctor(t[8],'PyModuleExecute')
            detail={'registration':kind,'initializer':initializer,'actual_args':t}
        else:
            t=il[i-16:i];assert len(t)==16 and [v['Op'] for v in t[:5]]==['ldstr','ldstr','ldstr','ldc.i8','ldstr']
            name=t[0]['Arg'];assert t[7]['Op']==t[10]['Op']==t[13]['Op']=='ldnull'
            initializer,get,setter=[delegate(t[j]) for j in (8,11,14)]
            for j,n in [(9,'PyModuleInit'),(12,'PyModuleGet'),(15,'PyModuleSet')]:ctor(t[j],n)
            detail={'registration':kind,'initializer':initializer,'getter':get,'setter':setter,'actual_args':t}
        assert name not in regs;regs[name]=detail
assert expected<=set(regs),regs.keys()
assert all(n in mods for n in regs)
# Exact real Init MethodDef exists for each declared business module; no source wrapper stand-in.
for n in expected:
    assert len(methods[regs[n]['initializer']]['IL'])>0
license_sha=sha(source/'Markdown-LICENSE.md')
aot={'ILC_rsp_sha256':sha(rsp),'host_csproj_sha256':sha(project),'real_input_references':actual,'module_registrations':regs,'artifact_inventory':inv,
     'native_entry_sha256':sha(exe),'original_license_present_as_exact_bytes':any(v['sha256']==license_sha for v in inv.values())}
dump('actual-aot',aot);dump('actual-pe',data)
shutil.copy2(project,proof/'actual-Host.csproj');shutil.copy2(rsp,proof/'actual.ilc.rsp')
print('MARKDOWN_CLI_ACTUAL_PE_ILC',json.dumps({'modules':sorted(regs),'required':{k:regs[k]['registration'] for k in expected},'actual_ilc':aot['ILC_rsp_sha256'],'original_license_present':aot['original_license_present_as_exact_bytes']},ensure_ascii=False),flush=True)
dest=work/'搬迁 Markdown Native';shutil.move(dist,dest)
shutil.rmtree(out);shutil.rmtree(source);shutil.rmtree(launch);assert not out.exists() and not source.exists() and not launch.exists()
assert inventory(dest)==(m,inv)
assert not good(['git','-C',tag,'status','--porcelain','--untracked-files=all'],work)
shutil.rmtree(tag);assert not tag.exists()
# The checked-out historical input archive itself is removed from this private exact stock checkout.
# No source/package tree remains; we do not pass PYTHONPATH or use CP for RyuPy business.
harness_archive=P(__file__).resolve().parents[2]/'tests/validation/markdown_closure_inputs.tar.gz'
assert harness_archive.is_file() and sha(harness_archive)==aot.get('archive_sha256',lock_record['archive_sha256'])
harness_archive.unlink();track.unlink();assert not track.exists() and not harness_archive.exists()
for name,args,stdin,files,exitcode,target in CASES:
    label='moved-'+name;cwd=case_dir(label,files)
    home=work/(label+'-home');home.mkdir();tmp=work/(label+'-tmp');tmp.mkdir()
    audit=proof/(label+'-loader');audit.mkdir()
    e=dict(env,PATH='',HOME=str(home),TMPDIR=str(tmp),TEMP=str(tmp),TMP=str(tmp),PYTHONHOME='/absent',PYTHONPATH='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(audit/'ld'))
    p=run([dest/stem,*args],cwd,e,stdin,180)
    ld=sorted(audit.glob('ld.*'))
    assert len(ld)==1 and ld[0].stat().st_size>0
    raw=ld[0].read_bytes();assert b'transferring control:' in raw and not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',raw,re.I)
    assert not list(tmp.iterdir()) and inventory(dest)==(m,inv)
    p_ref,b_ref=oracles[name]['console-exe']
    # Distinct raw console executable argv[0] expectation. A source-stem difference is reported, not erased.
    check_data(cwd,files,target)
    b=result_file(cwd,target)
    reports[label]=dict(report(label,p),file=output_record(label,cwd,target),cp_equal=equal(p,p_ref) and b==b_ref,workflow_equal=result_matches(p,b,p_ref,b_ref,exitcode),actual_loader_sha256=H(raw))
    print('MARKDOWN_FILE_WORKFLOW',label,reports[label]['file'],reports[label]['workflow_equal'],flush=True)
dump('moved-actual-cli',reports)
print('MARKDOWN_CLI_FINAL_DIAGNOSTIC',json.dumps({'jit_cp_equal':sum(bool(v.get('cp_equal')) for k,v in reports.items() if k.startswith(('jit0-','jit1-')) and k!='jit-sample'),'jit_cli_cases':2*len(CASES),'aot_build_exit':0,'native_moved_cases':len(CASES),'moved_cp_equal':sum(bool(v.get('cp_equal')) for k,v in reports.items() if k.startswith('moved-')),'original_license_present':aot['original_license_present_as_exact_bytes'],'jit_workflows_equal':sum(bool(v.get('workflow_equal')) for k,v in reports.items() if k.startswith(('jit0-','jit1-'))),'moved_workflows_equal':sum(bool(v.get('workflow_equal')) for k,v in reports.items() if k.startswith('moved-')),'product_accepted':False},ensure_ascii=False),flush=True)
