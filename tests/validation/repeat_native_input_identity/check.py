# 跨平台真实项目：固定 git 入口和锁定 sdist，两个独立 CP 与实际 ILC 产物逐字对比。
# 不屏蔽 SyntaxWarning，不以按行或换行归一化比较替代原始流；无包专用适配。
import hashlib,json,os,pathlib,platform,shutil,subprocess as sp,sys,base64,csv,io,re,stat,urllib.request,zipfile
from urllib.parse import urlparse
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests'));sys.path.insert(0,str(root/'tests/aot'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
import fetch_projects
from manifest_verify import image_header
win=False;rid='osx-arm64' if sys.platform=='darwin' else 'linux-x64';assert (sys.platform=='darwin' and platform.machine()=='arm64') or (sys.platform=='linux' and platform.machine()=='x86_64')
top=P(os.environ['WORKROOT'])/'p';top.mkdir();cli=root/'target/release'/('ryupy.exe' if win else 'ryupy')
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','DOTNET_EventPipe','PYTHONWARNINGS','PYTHONPATH'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1')
cpbins={'3.12.13':sys.executable,'3.9.25':os.environ['CP39']}
H=lambda b:hashlib.sha256(b).hexdigest()
def invoke(cmd,cwd,e,limit):return sp.run(cmd,cwd=cwd,env=e,capture_output=True,timeout=limit)
for ver,path in cpbins.items():
    r=invoke([path,'-IS','-c','import platform; print(platform.python_version())'],top,env,30)
    assert (r.returncode,r.stdout.strip().decode(),r.stderr)==(0,ver,b'')
_,rows=load_inputs(root);lock={}
for line in (root/'tests/projects/lock.tsv').read_text(encoding='utf-8').splitlines():
    if line and not line.startswith('#'):
        name,ver,file,digest,url=line.split('\t');lock[name,ver]=(file,digest,url)

# Test-only evidence from official pinned immutable wheel archives. No product changes, install hooks or setup code.
pins={
 "markdown":("3.5.2","Markdown-3.5.2-py3-none-any.whl","d43323865d89fc0cb9b20c75fc8ad313af307cc087e84b657d9eec768eddeadd"),
 "importlib-metadata":("8.7.0","importlib_metadata-8.7.0-py3-none-any.whl","e5dd1551894c77868a30651cef00984d50e1002d06942a7101d34870c5f02afd"),
 "zipp":("3.23.0","zipp-3.23.0-py3-none-any.whl","071652d6115ed432f5ce1d34c336c0adfd6a884660d1e9712a256d3d3bd4b14e"),
 "pyfiglet":("1.0.2","pyfiglet-1.0.2-py3-none-any.whl","889b351d79c99e50a3f619c8f8e6ffdb27fd8c939fc43ecbd7559bd57d5f93ea"),
 "certifi":("2024.8.30","certifi-2024.8.30-py3-none-any.whl","922820b53db7a7257ffbda3f597266d435245903d80737e34f8a45ff3e3230d8"),
 "tzdata":("2025.2","tzdata-2025.2-py2.py3-none-any.whl","1a403fada01ff9221ca8044d701868fa132215d84beb92242d9acd2147f667a8")}
def portable(s):
    assert s and len(s)<=1024 and s.isascii()
    for c in s.split('/'):
        assert c not in ('','.','..') and len(c)<=255 and not c.endswith(('.',' ')) and all(ord(ch)>=32 and ord(ch)!=127 and ch not in '\\:<>\"|?*' for ch in c),s
        assert not re.fullmatch(r'CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|CLOCK\$|COM[1-9]|LPT[1-9]',c.split('.')[0].rstrip(' ').upper()),s
def validate_record(files,record):
    listed=set()
    for row in csv.reader(io.StringIO(files[record].decode('utf-8'),newline='')):
        assert len(row)==3
        p,d,n=row;portable(p);assert p not in listed and p in files;listed.add(p)
        if p==record: assert not d and not n;continue
        assert d=='sha256='+base64.urlsafe_b64encode(hashlib.sha256(files[p]).digest()).rstrip(b'=').decode() and n==str(len(files[p])),p
    assert listed==files.keys()
def wheel(name,dest):
    version,filename,digest=pins[name]
    with urllib.request.urlopen(f'https://pypi.org/pypi/{name}/{version}/json',timeout=40) as r: m=json.load(r)
    a,=[a for a in m['urls'] if a['filename']==filename]
    assert urlparse(a['url']).hostname=='files.pythonhosted.org' and a['digests']['sha256']==digest and a['size']<4*1024*1024
    p=dest.parent/filename;assert fetch_projects.download(a['url'],p)==digest
    files={};keys={};total=0
    with zipfile.ZipFile(p) as z:
        assert len(z.infolist())<=4096
        for i in z.infolist():
            path=i.filename.rstrip('/') if i.is_dir() else i.filename
            portable(path)
            # Archive entries must be a regular file/dir with no unsafe aliases.
            k=stat.S_IFMT(i.external_attr>>16)
            assert k in ((0,stat.S_IFDIR) if i.is_dir() else (0,stat.S_IFREG)),path
            assert i.file_size<=16*1024*1024;total+=i.file_size;assert total<=64*1024*1024
            for n in range(1,len(path.split('/'))+1):
                prefix='/'.join(path.split('/')[:n]);old=keys.setdefault(prefix.lower(),prefix);assert old==prefix
            if not i.is_dir():
                assert path not in files;files[path]=z.read(i);assert len(files[path])==i.file_size
    record,=[n for n in files if n.endswith('.dist-info/RECORD') and n.count('/')==1]
    assert all('/' in n for n in files);validate_record(files,record)
    # Negative integrity controls only on own known synthetic bytes in memory.
    other=next(n for n in files if n!=record and files[n])
    for wrong in (dict(files,**{other:bytes([files[other][0]^1])+files[other][1:]}),dict(files,**{'unlisted-control.txt':b'control'})):
        try:validate_record(wrong,record)
        except AssertionError:pass
        else:raise AssertionError('RECORD accepted changed/extra bytes')
    dest.mkdir();assert not list(dest.iterdir())
    for n,content in files.items():
        path=dest.joinpath(*n.split('/'));path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as f:f.write(content)
    print('WHEEL_INVENTORY',name,len(files),total,digest,record,flush=True)
    return files
def receipt(r):
    return dict(exit=r.returncode,stdout_B=len(r.stdout),stdout_sha=H(r.stdout),stderr_B=len(r.stderr),stderr_sha=H(r.stderr),error=r.stderr.decode('utf-8','backslashreplace')[-1000:])
def eq(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def worker_env(home,allow_path):
    home.mkdir(exist_ok=True);td=home/'tmp';td.mkdir(exist_ok=True)
    e={'PATH':os.environ['PATH'] if allow_path else '','HOME':str(home),'TMPDIR':str(td),'TEMP':str(td),'TMP':str(td),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1','PYTHONHASHSEED':'0','PYTHON_COLORS':'0'}
    if win:
        for k in ['COMSPEC','WINDIR','SystemRoot']:
            if k in os.environ:e[k]=os.environ[k]
        for key,leaf in [('APPDATA','roaming'),('LOCALAPPDATA','local'),('USERPROFILE','profile')]:
            fd=home/leaf;fd.mkdir(exist_ok=True);e[key]=str(fd)
    return e


# 不测时；原始真实ILC输入/引用/flags和输出身份，不归一化、不引入缓存。
import collections,xml.etree.ElementTree as ET,email
receipts=top.parent/'receipts';receipts.mkdir()
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        while b:=f.read(1<<20):h.update(b)
    return h.hexdigest()
def dump(name,v):(receipts/(name+'.json')).write_text(json.dumps(v,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def file(p):
    assert p.is_file() and not p.is_symlink(),p
    return {'path':str(p),'sha256':sha(p),'size':p.stat().st_size}
def tree(root):return {p.relative_to(root).as_posix():{'sha256':sha(p),'size':p.stat().st_size,'mode':p.stat().st_mode&511} for p in sorted(root.rglob('*')) if p.is_file()}
def command(cmd):
    r=invoke(cmd,top,env,60);assert r.returncode==0,receipt(r);return r.stdout.decode('utf-8','replace').strip()
dump('host',{'product':os.environ['PRODUCT'],'rid':rid,'uname':command(['uname','-a']),'dotnet':command(['dotnet','--version']),'clang':command(['clang','--version']),'ld':command(['ld','--version']),'rust':command(['rustc','--version']),'cli_sha256':sha(cli),'CPs':cpbins})
def rsp_rows(p,project_root):
    raw=p.read_bytes();rows=[];flags=[]
    for line in raw.decode('utf-8-sig').splitlines():
        v=line.strip()
        if not v:continue
        role='input'
        if v.startswith('-r:'):role='reference';v=v[3:]
        elif v.startswith('-'):flags.append(v);continue
        path=P(v.strip('"'))
        if not path.is_absolute():path=project_root/path
        assert path.is_file() and not path.is_symlink(),(p,line,path)
        v=file(path);v.update(role=role,name=path.name);rows.append(v)
    assert any(x['role']=='input' for x in rows) and any(x['role']=='reference' for x in rows)
    return {'rsp_path':str(p),'rsp_sha256':H(raw),'raw_response':raw.decode('utf-8-sig'),'direct_inputs':rows,'flags':flags}
def assets(root):
    out=[]
    for p in root.rglob('project.assets.json'):
        a=json.loads(p.read_bytes());keys=[x for x in a.get('libraries',{}) if 'ilcompiler' in x.lower() or 'runtime.aot' in x.lower()]
        out.append({'file':file(p),'ilc_restore_libraries':sorted(keys)})
    return out
def inspect(label,entry,out,ref_font=None):
    stem=entry.stem;attempt,=[p for p in (out/(stem+'.build')).iterdir() if p.is_dir() and p.name.startswith('attempt-')]
    project,=attempt.rglob('Host.csproj');assembly=ET.parse(project).find('./PropertyGroup/AssemblyName').text
    assert assembly.startswith('RyuPyAotHost_') and assembly not in (stem,'RyuPy.Runtime')
    sdk=project.with_name('sdk.version');assert sdk.read_text(encoding='utf-8-sig').strip()=='10.0.403'
    rp,=attempt.rglob('*.ilc.rsp');core=rsp_rows(rp,project.parent)
    expected={stem+'.dll':'reference','RyuPy.Runtime.dll':'reference',assembly+'.dll':'input'}
    for name,role in expected.items():
        f,=[r for r in core['direct_inputs'] if r['name']==name and r['role']==role];assert f['size']>0
    app=attempt/(stem+'.dll');assert app.is_file() and sha(app)==next(x['sha256'] for x in core['direct_inputs'] if x['name']==stem+'.dll')
    dist=out/(stem+'.dist');inner=dist/stem;shell=out/(stem+'.onefile')/stem
    assert dist.is_dir() and list(shell.parent.iterdir())==[shell]
    image_header(inner,rid);image_header(shell,rid)
    assert not any(p.suffix in('.py','.pyc','.pyd') or p.name.lower().startswith(('libpython','ryupy.cpython')) for p in dist.rglob('*'))
    mf,=dist.rglob('ryupy-artifact.json');manifest=json.loads(mf.read_bytes());assert manifest['target']['rid']==rid
    if ref_font is not None:
        resource,=[x for x in manifest['artifacts'] if x['role']=='declared_resource']
        assert resource['relative_path'].endswith('/pyfiglet/fonts/standard.flf') and (dist/resource['relative_path']).read_bytes()==ref_font
    launcher=out/(stem+'.onefile.build')
    launch=[]
    if launcher.exists():
        for q in launcher.rglob('*.ilc.rsp'):
            launch.append(rsp_rows(q,q.parent))
    value={'label':label,'entry':file(entry),'core_host_assembly':assembly,'core_host_project':file(project),'core_host_program':file(project.with_name('Program.cs')),'sdk_record':file(sdk),'core_rsp':core,'core_assets':assets(attempt),'launcher_rsp':launch,'inner':file(inner),'shell':file(shell),'dist_files':tree(dist)}
    dump(label,value)
    print('REPEAT_BUILD_INPUT_IDENTITY',label,'assembly',assembly,'managed',[(x['name'],x['sha256'],x['size']) for x in core['direct_inputs'] if x['name'] in expected],'rsp',core['rsp_sha256'],'refs',len(core['direct_inputs']),'flags',len(core['flags']),'launcher_responses',len(launch),'inner',value['inner']['sha256'],'shell',value['shell']['sha256'],flush=True)
    return value,dist,shell
def compare(left,right,label):
    a=left['core_rsp'];b=right['core_rsp']
    def items(r):return collections.Counter((x['role'],x['name'],x['sha256'],x['size']) for x in r['direct_inputs'])
    ai,bi=items(a),items(b);common=ai&bi
    ds=lambda c:[list(x)+[n] for x,n in sorted(c.items())]
    def td(a,b):return {'equal_paths':sorted(p for p in a.keys()&b.keys() if a[p]==b[p]),'different_paths':sorted(p for p in a.keys()&b.keys() if a[p]!=b[p]),'left_only':sorted(a.keys()-b.keys()),'right_only':sorted(b.keys()-a.keys())}
    result={'label':label,'actual_rsp_bytes_equal':a['rsp_sha256']==b['rsp_sha256'],'actual_direct_file_byte_multisets_equal':ai==bi,'direct_common_exact_role_name_hash_size_count':sum(common.values()),'direct_left_only':ds(ai-bi),'direct_right_only':ds(bi-ai),'actual_raw_flags_equal':a['flags']==b['flags'],'host_assembly_names_equal':left['core_host_assembly']==right['core_host_assembly'],'host_program_bytes_equal':left['core_host_program']['sha256']==right['core_host_program']['sha256'],'host_project_bytes_equal':left['core_host_project']['sha256']==right['core_host_project']['sha256'],'inner_bytes_equal':left['inner']['sha256']==right['inner']['sha256'],'onefile_bytes_equal':left['shell']['sha256']==right['shell']['sha256'],'dist_tree':td(left['dist_files'],right['dist_files']),'launcher_rsp_exact_hashes_equal':[x['rsp_sha256'] for x in left['launcher_rsp']]==[x['rsp_sha256'] for x in right['launcher_rsp']]}
    dump(label+'-comparison',result);print('REPEAT_RAW_COMPARE',json.dumps(result,ensure_ascii=False,sort_keys=True),flush=True)
def case_build(caseid,entry_name,package,cp_extra,recipe_path=None,negative=False):
    c=top/caseid;c.mkdir();src=c/'src';src.mkdir();cwd=c/'cwd';cwd.mkdir();move=c/'moved';move.mkdir();neutral=c/'neutral';neutral.mkdir()
    installed=src/'installed';allfiles=wheel(package,installed);entry=src/entry_name;shutil.copyfile(root/'tests/projects/entries'/entry_name,entry)
    clean=worker_env(neutral,False);extra=[];opts=[];font=None
    if cp_extra:
        for name in ('importlib-metadata','zipp'):
            dest=src/('cp39-'+name);wheel(name,dest);extra.append(dest)
        n,=[p for p in allfiles if p.endswith('.dist-info/METADATA')]
        req=[''.join(x.split()).replace("'",'"').lower() for x in email.message_from_bytes(allfiles[n]).get_all('Requires-Dist',[])]
        assert 'importlib-metadata>=4.4;python_version<"3.10"' in req
    if recipe_path:
        recipe=src/'recipe.json';shutil.copyfile(root/recipe_path,recipe);spec=json.loads(recipe.read_bytes())
        assert len(spec['modules'])==1
        for row in spec['modules']:opts+=['--include-module',row['module']]
        opts+=['--resources',recipe];font=allfiles['pyfiglet/fonts/standard.flf']
    def oracle():
        refs={ver:invoke([p,'-SB',entry],cwd,dict(clean,PYTHONPATH=os.pathsep.join(str(x) for x in [installed,*(extra if ver=='3.9.25' else [])])),90) for ver,p in cpbins.items()}
        assert eq(*refs.values()) and all(r.returncode==0 and not r.stderr for r in refs.values())
        return refs['3.12.13']
    ref=oracle();print('REPEAT_ORIGINAL_CP',caseid,receipt(ref),flush=True)
    baseline=tree(src);dump(caseid+'-source-tree',baseline);results=[]
    def build(n,expected):
        out=c/('out-'+n);r=invoke([cli,'--native','build',entry,'--onefile','-I',installed,*opts,'-o',out],cwd,env,900)
        print('REPEAT_BUILD',caseid,n,receipt(r),flush=True);assert r.returncode==0
        record,d,s=inspect(caseid+'-'+n,entry,out,font);loc=move/n;loc.mkdir();shutil.copytree(d,loc/'dir');(loc/'solo').mkdir();shutil.copy2(s,loc/'solo'/entry.stem);results.append((record,loc,expected))
    for n in ('first','second'):
        build(n,ref);assert tree(src)==baseline
    compare(results[0][0],results[1][0],caseid+'-repeat')
    if negative:
        old=entry.read_bytes();meta=entry.stat();assert old.count(b'Title')==1
        changed=old.replace(b'Title',b'TITle');assert len(changed)==len(old) and H(changed)!=H(old)
        entry.write_bytes(changed);os.utime(entry,ns=(meta.st_atime_ns,meta.st_mtime_ns))
        assert entry.stat().st_size==meta.st_size and entry.stat().st_mtime_ns==meta.st_mtime_ns
        newref=oracle();assert not eq(ref,newref) and ref.stdout.replace(b'Title',b'TITle')==newref.stdout
        print('REPEAT_SAME_SIZE_MTIME_NEGATIVE',caseid,meta.st_size,meta.st_mtime_ns,H(old),H(changed),flush=True);build('negative',newref)
        def inputsha(r):return next(x['sha256'] for x in r['core_rsp']['direct_inputs'] if x['role']=='reference' and x['name']==entry.stem+'.dll')
        assert inputsha(results[-1][0])!=inputsha(results[0][0])
        compare(results[0][0],results[-1][0],caseid+'-same-size-mtime-negative')
    # 删除专用scratch实验输入/副本，不碰仓库或用户历史，真实只移动目录和单文件。
    shutil.rmtree(src)
    for p in c.glob('out-*'):shutil.rmtree(p)
    for record,loc,expected in results:
        for mode,exe in [('dir',loc/'dir'/entry.stem),('onefile',loc/'solo'/entry.stem)]:
            r=invoke([exe],cwd,clean,120);print('REPEAT_RELOCATED',record['label'],mode,receipt(r),flush=True);assert eq(r,expected)
case_build('markdown','markdown_sample.py','markdown',True,negative=True)
case_build('pyfiglet','pyfiglet_sample.py','pyfiglet',False,'tests/aot/pyfiglet_ci/pyfiglet-standard.resources.json')
print('REPEAT_IDENTITY_RECEIPT',str(receipts),len(list(receipts.glob('*.json'))),flush=True)
