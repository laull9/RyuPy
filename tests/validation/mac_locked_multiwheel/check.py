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

entries={
 'certifi':b'from certifi import contents\ntext=contents()\nprint(len(text),text.count("-----BEGIN CERTIFICATE-----"),text.count("-----END CERTIFICATE-----"))\n',
 'tzdata':b'from importlib.resources import files\nimport tzdata\nb=files("tzdata.zoneinfo").joinpath("UTC").read_bytes()\nprint(len(b),b[:4],b[-7:])\n'}

anchors={'pyfiglet':'pyfiglet.fonts','certifi':'certifi','tzdata':'tzdata.zoneinfo'}
def exact_native(exe,rid):
    image_header(exe,rid)
def invoke_build(entry,lock,out,cwd,opts=[]):
    return invoke([cli,'--native','build',entry,'--onefile','--wheel-resources',lock,'-o',out,*opts],cwd,env,900)

case=top/'multi';case.mkdir();src=case/'s';src.mkdir();cwd=case/'cwd';cwd.mkdir();neutral=case/'neutral';neutral.mkdir()
roots=[];inventory={}
for name in ('pyfiglet','certifi','tzdata'):
    install=src/('installed-'+name);files=wheel(name,install);roots.append(str(install))
    anchor={'pyfiglet':'pyfiglet/fonts/','certifi':'certifi/','tzdata':'tzdata/zoneinfo/Europe/'}[name]
    resources={p:b for p,b in files.items() if p.startswith(anchor) and not p.lower().endswith(('.py','.pyi'))}
    assert resources
    inventory[name]=(len(resources),sum(len(b) for b in resources.values()))
    if name=='tzdata':assert 'tzdata/zoneinfo/Europe/London' in resources and 'tzdata/zoneinfo/Europe/__init__.py' in files
print('MULTI_WHEEL_NOMINATED_ROOTS',inventory,'aggregate',sum(v[0] for v in inventory.values()),flush=True)
assert sum(v[0] for v in inventory.values())<=1024
entry=src/'app.py';entry.write_bytes(b'from pyfiglet import Figlet\nfrom certifi import contents\nimport tzdata.zoneinfo\nfrom importlib.resources import files\nart=Figlet(font="standard").renderText("hi").splitlines()\ntext=contents()\nzone=files("tzdata.zoneinfo.Europe").joinpath("London").read_bytes()\nprint(len(art),art[0].rstrip())\nprint(len(text),text.count("-----BEGIN CERTIFICATE-----"),text.count("-----END CERTIFICATE-----"))\nprint(len(zone),zone[:4],zone[-7:])\n')
clean=worker_env(neutral,False);refs={ver:invoke([p,'-SB',entry],cwd,dict(clean,PYTHONPATH=os.pathsep.join(roots)),90) for ver,p in cpbins.items()}
print('MULTI_WHEEL_CP',{v:receipt(r) for v,r in refs.items()},flush=True);assert eq(*refs.values()) and all(r.returncode==0 and not r.stderr for r in refs.values())
opts=[a for root in roots for a in ('-I',root)]
r=invoke([cli,'--native','run',entry,*opts],cwd,env,180);print('MULTI_WHEEL_JIT',eq(r,refs['3.12.13']),receipt(r),flush=True)
assert all(eq(r,cp) for cp in refs.values())

def build(entry,lock,out):return invoke([cli,'--native','build',entry,'--onefile','--wheel-resources',lock,'-o',out],cwd,env,900)
def tree_receipt(path):
    return {p.relative_to(path).as_posix():H(p.read_bytes()) for p in path.rglob('*') if p.is_file()}
def wheel_spec(name,anchor):
    _,filename,digest=pins[name]
    return {'wheel':filename,'sha256':digest,'packages':[{'anchor':anchor,'roots':['.']}]}
anchors={'pyfiglet':'pyfiglet.fonts','certifi':'certifi','tzdata':'tzdata.zoneinfo.Europe'}
specs=[wheel_spec(name,anchors[name]) for name in ('pyfiglet','certifi','tzdata')]
data={'schema_version':2,'wheels':specs}
lock=src/'lock.json';lock.write_text(json.dumps(data))
out=src/'out';r=build(entry,lock,out)
print('MULTI_WHEEL_BUILD',r.returncode,repr(r.stderr[-1800:]),flush=True)
assert r.returncode==0
dist=out/'app.dist';shell=out/'app.onefile/app';inner=dist/'app'
for p in (shell,inner):
    image_header(p,rid)
    if sys.platform=='darwin':sp.run(['/usr/bin/codesign','--verify',p],check=True,capture_output=True)
assert not any(p.suffix in('.py','.pyc','.pyd') or p.name.lower().startswith(('libpython','ryupy.cpython')) for p in dist.rglob('*'))
assert any(b'RyuPy.Runtime.dll' in p.read_bytes() for p in out.rglob('*.ilc.rsp'))
manifest,=dist.rglob('ryupy-artifact.json');mf=json.loads(manifest.read_bytes())
published={a['relative_path'] for a in mf['artifacts'] if a['role']=='declared_resource'}
expected={};declared={}
for name in ('pyfiglet','certifi','tzdata'):
    _,filename,hash=pins[name];prefix=anchors[name].replace('.','/')+'/'
    with zipfile.ZipFile(src/filename) as z:
        allfiles={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}
    declared[name]={'entry_count':len(allfiles),'decoded':sum(len(b) for b in allfiles.values()),'compressed':(src/filename).stat().st_size}
    for n,b in allfiles.items():
        if n.startswith(prefix) and not n.lower().endswith(('.py','.pyi')):
            target,=[p for p in published if p.endswith('/'+n)]
            assert target not in expected;expected[target]=H(b)
            assert (dist/target).read_bytes()==b
assert set(expected)==published and len(published)==sum(v[0] for v in inventory.values())
report,=out.rglob('wheel-resource-snapshot.json')
audit=json.loads(report.read_bytes());assert audit['schema_version']==2 and audit['source_authority']=='locked_archive_bytes'
assert {row['top_level']:row['wheel_sha256'] for row in audit['wheels']}=={name:pins[name][2] for name in pins}
assert audit['entries']==sum(row['entry_count'] for row in declared.values()) and audit['decoded_bytes']==sum(row['decoded'] for row in declared.values()) and audit['compressed_bytes']==sum(row['compressed'] for row in declared.values())
print('MULTI_WHEEL_ARTIFACTS',len(published),audit['entries'],audit['decoded_bytes'],audit['compressed_bytes'],repr(audit['wheels'])[:400],flush=True)
before=(H(shell.read_bytes()),tree_receipt(dist))
stages=set(out.rglob('ryupy-wheel-0'))
def negative(label,spec,reason,early=True):
    lock.write_text(json.dumps(spec));r=build(entry,lock,out)
    err=r.stderr.decode('utf-8','backslashreplace')
    reasons=(reason,) if isinstance(reason,str) else reason
    assert r.returncode!=0 and any(x in err for x in reasons) and (H(shell.read_bytes()),tree_receipt(dist))==before,(label,receipt(r))
    if early:assert set(out.rglob('ryupy-wheel-0'))==stages
    print('MULTI_WHEEL_NEGATIVE',label,reason,'old unchanged',flush=True)
negative('invalid-middle-wheel',{'schema_version':2,'wheels':[specs[0],dict(specs[1],sha256='0'*64),specs[2]]},'摘要')
# 本机自有普通素材链接控制；不访问任何外部路径。
archive_link=src/'leaf-link.whl';archive_link.symlink_to(src/specs[0]['wheel'])
negative('leaf-symlink',{'schema_version':2,'wheels':[dict(specs[0],wheel=archive_link.name),specs[1],specs[2]]},'普通文件')
parent_dir=src/'archive-owned';parent_dir.mkdir();shutil.copy2(src/specs[0]['wheel'],parent_dir/specs[0]['wheel'])
parent_link=src/'parent-link';parent_link.symlink_to(parent_dir,target_is_directory=True)
negative('parent-symlink',{'schema_version':2,'wheels':[dict(specs[0],wheel=parent_link.name+'/'+specs[0]['wheel']),specs[1],specs[2]]},('Not a directory','Too many levels of symbolic links'))
lock.write_text(json.dumps(data));lock_alias=src/'lock-link.json';lock_alias.symlink_to(lock)
locked=build(entry,lock_alias,out)
assert locked.returncode!=0 and (H(shell.read_bytes()),tree_receipt(dist))==before and set(out.rglob('ryupy-wheel-0'))==stages
print('MULTI_WHEEL_NEGATIVE lock-symlink old unchanged',flush=True)
negative('same-top-level',{'schema_version':2,'wheels':[specs[0],specs[0]]},'顶级包根重复')
negative('wheel-count',{'schema_version':2,'wheels':specs*3},'数量超限')
over=[specs[0],specs[1],wheel_spec('tzdata','tzdata.zoneinfo')]
negative('real-aggregate-resource-budget',{'schema_version':2,'wheels':over},'资源限额')
# Benign case-only collision between independently valid owned wheel headers/ordinary source.
def small_case_wheel(top,modules=0):
    path=src/(top+'-1.0-py3-none-any.whl')
    meta=top+'-1.0.dist-info'
    files={top+'/__init__.py':b'pass\n',top+'/data.txt':b'owned\n',meta+'/WHEEL':b'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n',meta+'/METADATA':b'Name: sample\nVersion: 1.0\n'}
    for idx in range(modules):files[f'{top}/m{idx:04d}.py']=b'pass\n'
    buf=io.StringIO(newline='');writer=csv.writer(buf,lineterminator='\n')
    import base64
    for n,v in sorted(files.items()):writer.writerow([n,'sha256='+base64.urlsafe_b64encode(hashlib.sha256(v).digest()).rstrip(b'=').decode(),len(v)])
    writer.writerow([meta+'/RECORD','','']);files[meta+'/RECORD']=buf.getvalue().encode()
    with zipfile.ZipFile(path,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for n,v in files.items():z.writestr(n,v)
    return {'wheel':path.name,'sha256':H(path.read_bytes()),'packages':[{'anchor':top,'roots':['.']}]}
upper=small_case_wheel('Pyfiglet')
negative('case-only-wheel-root',{'schema_version':2,'wheels':[specs[0],upper]},'大小写碰撞')
# 仅普通小源文件，实际跨轮目数量>4096；每轮都远低于单轮限制且只声明一个数据文件。
entry_limited=[small_case_wheel('budget'+str(i),1030) for i in range(4)]
negative('aggregate-entry-budget',{'schema_version':2,'wheels':entry_limited},'文件数量超限')
negative('mixed-schema',dict(data,wheel=specs[0]['wheel']),'data did not match any variant')
shadow=src/'certifi';shadow.mkdir();(shadow/'__init__.py').write_bytes(b'pass\n')
negative('second-real-root-shadow',data,'遮蔽',early=False);shutil.rmtree(shadow)
local_case=src/'Certifi.py';local_case.write_bytes(b'pass\n')
original_entry=entry.read_bytes();entry.write_bytes(original_entry+b'import Certifi\n')
negative('case-alias-source',data,'大小写遮蔽',early=False)
entry.write_bytes(original_entry);local_case.unlink()
assert (H(shell.read_bytes()),tree_receipt(dist))==before
# Schema1 remains actually usable, with its original audit shape.
single=src/'single.py';single.write_bytes(b'from certifi import contents\ntext=contents()\nprint(len(text),text.count("-----BEGIN CERTIFICATE-----"),text.count("-----END CERTIFICATE-----"))\n')
single_refs={ver:invoke([cp,'-SB',single],cwd,dict(clean,PYTHONPATH=roots[1]),90) for ver,cp in cpbins.items()}
assert eq(*single_refs.values()) and single_refs['3.12.13'].returncode==0 and not single_refs['3.12.13'].stderr
single_lock=src/'single-lock.json';single_lock.write_text(json.dumps(dict(specs[1],schema_version=1)))
single_out=src/'single-out';single_r=build(single,single_lock,single_out);assert single_r.returncode==0,repr(single_r.stderr[-1000:])
single_report,=single_out.rglob('wheel-resource-snapshot.json');sr=json.loads(single_report.read_bytes())
assert sr['schema_version']==1 and sr['top_level']=='certifi' and sr['wheel_sha256']==pins['certifi'][2] and 'wheels' not in sr
moved=case/'dist';shutil.copytree(dist,moved);alone=case/'alone';alone.mkdir();target=alone/'app';shutil.copy2(shell,target)
single_alone=case/'single-alone';single_alone.mkdir();single_exe=single_alone/'single';shutil.copy2(single_out/'single.onefile/single',single_exe)
for binary in (moved/'app',target,single_exe):
    if sys.platform=='darwin':sp.run(['/usr/bin/codesign','--verify',binary],check=True,capture_output=True)
shutil.rmtree(src);assert not src.exists() and list(alone.iterdir())==[target] and list(single_alone.iterdir())==[single_exe] and not list(cwd.iterdir())
for mode,exe in [('directory',moved/'app'),('onefile',target)]:
    r=invoke([exe],cwd,clean,120);assert all(eq(r,v) for v in refs.values()),receipt(r)
    print('MULTI_WHEEL_RELOCATED',mode,receipt(r),flush=True)
single_r=invoke([single_exe],cwd,clean,90);assert all(eq(single_r,v) for v in single_refs.values())
print('MULTI_WHEEL_SCHEMA1_COMPAT',receipt(single_r),flush=True)
missing=case/'missing';shutil.copytree(moved,missing);london,=[p for p in expected if p.endswith('/tzdata/zoneinfo/Europe/London')];(missing/london).unlink()
r=invoke([missing/'app'],cwd,clean,90);assert r.returncode!=0 and r.stderr
print('MULTI_WHEEL_MISSING_PAYLOAD',receipt(r),flush=True)
