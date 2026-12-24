"""Exact direct application declared resource candidate; original wheel baseline retained.
CPython is only the reference, not a RyuPy execution provider."""
from collections import Counter
from email.parser import BytesParser
from email.policy import compat32
import base64,csv,hashlib,io,json,os,pathlib,platform,re,shutil,sqlite3,stat,struct,subprocess as sp,sys,time,urllib.request,zipfile
from urllib.parse import urlparse
P=pathlib.Path
root=P.cwd().resolve()
sys.path[:0]=[str(root/'tests'),str(root/'tests/aot')]
from manifest_verify import image_header,no_duplicate_keys
from manifest_files import check_artifacts
from application_layout import application_layout
BASE=os.environ['BASE'];TREE=os.environ['TREE']
assert sys.platform=='linux' and platform.machine()=='x86_64'
top=P(os.environ['WORKROOT'])/'wheel-byte-data-physical';top.mkdir()
receipts=top.parent/'wheel-byte-data-receipts';receipts.mkdir()
cli=root/'target/release/ryupy'
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','DOTNET_EventPipe','PYTHONWARNINGS','PYTHONPATH','LD_DEBUG','LD_LIBRARY_PATH'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1',PYTHONTZPATH='')
def invoke(cmd,cwd,e=env,limit=300):return sp.run(cmd,cwd=cwd,env=e,capture_output=True,timeout=limit)
def good(cmd,cwd,e=env,limit=300):
    p=invoke(cmd,cwd,e,limit)
    assert p.returncode==0,(str(cmd),p.stderr.decode('utf-8','backslashreplace')[-2000:])
    return p.stdout
def H(b):return hashlib.sha256(b).hexdigest()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def receipt(r):return {'exit':r.returncode,'stdout_B':len(r.stdout),'stdout_sha':H(r.stdout),'stderr_B':len(r.stderr),'stderr_sha':H(r.stderr),'stdout':r.stdout.decode('utf-8','backslashreplace')[-1500:],'error':r.stderr.decode('utf-8','backslashreplace')[-3000:]}
def eq(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def dump(name,value):
    (receipts/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
assert good(['git','rev-parse','HEAD'],root).strip().decode()==BASE
assert good(['git','rev-parse','HEAD^{tree}'],root).strip().decode()==TREE
assert not good(['git','status','--porcelain','--untracked-files=no'],root).strip()
assert good(['dotnet','--version'],root).strip()==b'10.0.404'
cpbins={'3.12.13':P(sys.executable).resolve(),'3.9.25':P(os.environ['CP39']).resolve()}
for v,p in cpbins.items():
    assert good([p,'-IS','-c','import platform,sys;print(sys.implementation.name,platform.python_version())'],top).strip().decode()=='cpython '+v
# The hashes and files.pythonhosted.org archive paths are fixed from the two official PyPI release pages.
WHEELS={
    'pyfiglet':('1.0.2','pyfiglet-1.0.2-py3-none-any.whl','889b351d79c99e50a3f619c8f8e6ffdb27fd8c939fc43ecbd7559bd57d5f93ea','1a03bef6fff907e212d67a0003f8ea4819307bba91b2856074a0763dd483ccc4','pyfiglet.fonts',['standard.flf','slant.flf']),
    'tzdata':('2025.2','tzdata-2025.2-py2.py3-none-any.whl','1a403fada01ff9221ca8044d701868fa132215d84beb92242d9acd2147f667a8','5c23c7abc0ca0a1526a0774eca151daeb8de62ec457e77262b66b359c3c7679e','tzdata.zoneinfo',['UTC','Europe/London','Asia/Shanghai']),
}
TZ_ENTRY="""import tzdata
from importlib.resources import files

data = files("tzdata.zoneinfo").joinpath("UTC").read_bytes()
other = files("tzdata.zoneinfo").joinpath("Europe").joinpath("London").read_bytes()
print(tzdata.IANA_VERSION, len(data), data[:5])
print(len(other), other[:5])
"""
def safe_name(s):
    p=pathlib.PurePosixPath(s)
    assert s and not p.is_absolute() and p.as_posix()==s and all(x not in ('','.','..') for x in s.split('/')) and '\\' not in s, s
    return p
def record_rows(text):
    rows={}
    for row in csv.reader(io.StringIO(text,newline='')):
        assert len(row)==3 and row[0] not in rows,row
        rows[row[0]]=tuple(row[1:])
    return rows
def record_hash(data):return 'sha256='+base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode('ascii')

FILE=16*1024*1024;TOTAL=64*1024*1024;ROWS=4096;META=1024*1024
def H(b):return hashlib.sha256(b).hexdigest()
def rh(b):return 'sha256='+base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b'=').decode('ascii')
class Rejected(ValueError):pass
def require(x,msg):
    if not x:raise Rejected(msg)
def portable(text):
    p=pathlib.PurePosixPath(text)
    require(text and len(text)<=1024 and text.isascii() and not p.is_absolute() and p.as_posix()==text,'noncanonical/path escape')
    for part in text.split('/'):
        require(part not in ('','.','..') and len(part)<=255 and not part.endswith(('.',' ')) and not any(ord(c)<32 or ord(c)==127 or c in '\\:<>\"|?*' for c in part),'nonportable path')
        stem=part.split('.')[0].rstrip(' ').upper()
        require(not re.fullmatch(r'CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|CLOCK\$|COM[1-9]|LPT[1-9]',stem),'reserved path')
    return text
def rows(raw):
    require(len(raw)<=META,'record budget')
    out={};fold=set()
    for row in csv.reader(io.StringIO(raw.decode('utf-8'),newline=''),strict=True):
        require(len(row)==3,'record fields')
        name=portable(row[0]);require(name not in out and name.lower() not in fold,'duplicate record')
        require(len(out)<ROWS,'record rows budget')
        out[name]=tuple(row[1:]);fold.add(name.lower())
    return out
def record_equal(row,b):return row==(rh(b),str(len(b)))
def regular(root,name,*,noexec=False):
    portable(name)
    p=root/name
    for item in [root,*[root/'/'.join(name.split('/')[:i]) for i in range(1,len(name.split('/')))]]:
        require(not item.is_symlink() and item.is_dir(),'path ancestor')
    require(not p.is_symlink() and p.is_file(),'path missing or symlink')
    st=p.stat();require(stat.S_ISREG(st.st_mode) and st.st_nlink==1,'nonexclusive inode')
    require(not noexec or st.st_mode&0o7111==0,'executable mode')
    require(st.st_size<=FILE,'single file cap')
    b=p.read_bytes();require(len(b)==st.st_size and p.stat().st_ino==st.st_ino and p.stat().st_mtime_ns==st.st_mtime_ns,'unstable file')
    return b,stat.S_IMODE(st.st_mode)
def verify_archive(path,digest):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<=FILE,'archive file')
    raw=path.read_bytes();require(H(raw)==digest,'archive lock')
    data={};modes={};fold=set()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for item in z.infolist():
            if item.is_dir():
                portable(item.filename.rstrip('/'));continue
            name=portable(item.filename);require(name not in data and name.lower() not in fold,'duplicate archive entry')
            require(len(data)<ROWS and item.file_size<=FILE and item.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) and not item.flag_bits&1,'archive entry cap or compression')
            mode=item.external_attr>>16
            require(stat.S_IFMT(mode) in (0,stat.S_IFREG) and not mode&0o7000,'archive special entry')
            with z.open(item) as f:b=f.read(FILE+1)
            require(len(b)==item.file_size,'archive entry length')
            data[name]=b;modes[name]=mode;fold.add(name.lower())
        require(sum(map(len,data.values()))<=TOTAL,'archive aggregate cap')
    recs=[p for p in data if p.endswith('.dist-info/RECORD')]
    require(len(recs)==1,'archive record identity')
    record=recs[0];dist=record.rsplit('/',1)[0];r=rows(data[record])
    require(set(r)==set(data) and r[record]==('',''),'archive complete record')
    for p,b in data.items():
        if p!=record:require(record_equal(r[p],b),'archive record mismatch')
    meta=BytesParser(policy=compat32).parsebytes(data[dist+'/METADATA'])
    wheel=BytesParser(policy=compat32).parsebytes(data[dist+'/WHEEL'])
    require(len(meta.get_all('Name',[]))==len(meta.get_all('Version',[]))==1,'metadata identity')
    require(wheel.get_all('Root-Is-Purelib')==['true'] and wheel.get_all('Tag') and all(t.endswith('-none-any') for t in wheel.get_all('Tag')),'wheel not pure candidate')
    require(not any(p.split('/')[0].endswith('.data') for p in data),'relocated wheel scheme')
    licenses=set();declared=meta.get_all('License-File',[])
    for name in data:
        if name.startswith(dist+'/licenses/'):licenses.add(name)
        elif name.startswith(dist+'/'):
            tail=name[len(dist)+1:]
            if '/' not in tail and re.match(r'(?i)^(license|licence|copying|notice)([._-]|$)',tail):licenses.add(name)
    declared_resolved=set()
    for tail in declared:
        portable(tail)
        candidates=[dist+'/licenses/'+tail]
        if float(meta.get('Metadata-Version','0'))<2.4:
            candidates.extend((dist+'/'+tail,dist+'/'+P(tail).name))
        found=sorted(set(x for x in candidates if x in data))
        require(len(found)==1 and found[0] not in declared_resolved,'declared license missing/ambiguous')
        declared_resolved.add(found[0]);licenses.add(found[0])
    require(licenses,'recorded license absent')
    return {'data':data,'modes':modes,'records':r,'record':record,'dist':dist,'sha256':digest,'archive_name':path.name,
            'license_paths':sorted(licenses),'meta':{'Name':meta['Name'],'Version':meta['Version'],'Metadata-Version':meta.get('Metadata-Version'),'License-File':declared,'Root-Is-Purelib':wheel['Root-Is-Purelib'],'Tag':wheel.get_all('Tag')}}
def dist_inventory(site):
    result={}
    for p in sorted(site.iterdir()):
        if p.name.endswith(('.egg-info','.pth','.egg','.zip')):raise Rejected('unsupported ambiguous install environment metadata')
        if not p.name.endswith('.dist-info'):continue
        require(p.is_dir() and not p.is_symlink() and len(result)<256,'dist inventory')
        raw,_=regular(site,p.name+'/RECORD')
        result[p.name]=rows(raw)
    return result
def verify_installed(site,a):
    all_owners=dist_inventory(site);dist=a['dist'];require(dist in all_owners,'selected distribution absent')
    archive=a['data'];rr=all_owners[dist];record=a['record']
    require(rr.get(record)==('','') and set(archive)<=set(rr),'installed missing original RECORD row')
    # Full actual selected installed RECORD must be in-root, ordinary, present, verified.
    sizes=0;extras={};actual_modes={}
    for p,row in rr.items():
        b,mode=regular(site,p);sizes+=len(b)
        require(sizes<=TOTAL,'installed aggregate cap')
        actual_modes[p]=mode
        if p!=record:require(record_equal(row,b),'installed record hash/size mismatch')
        if p in archive and p!=record:require(b==archive[p] and row==a['records'][p],'archive-installed content mismatch')
        elif p not in archive:extras[p]={'mode':oct(mode),'size':len(b),'sha256':H(b)}
    return all_owners,rr,actual_modes,extras
CODE={'.py','.pyw','.pyc','.pyo'}
EXEC={'.so','.dylib','.dll','.exe','.com','.a','.lib','.o','.obj','.sh','.bash','.zsh','.fish','.bat','.cmd','.ps1','.js','.mjs','.cjs','.pl','.rb','.lua','.jar','.class','.wasm','.pth','.pyd'}
def classify(path,b,amode,imode):
    suffix=P(path).suffix.lower()
    if suffix in CODE:return 'python-code'
    if amode&0o7111 or imode&0o7111 or suffix in EXEC:return 'forbidden-executable'
    if b.startswith((b'\x7fELF',b'MZ',b'\x00asm',b'\xca\xfe\xba\xbe',b'\xcf\xfa\xed\xfe',b'\xfe\xed\xfa\xcf',b'\xce\xfa\xed\xfe',b'\xfe\xed\xfa\xce',b'\xca\xfe\xba\xbf',b'\x21\x3carch\x3e\n',b'#!')) or (len(b)>=4 and b[2:4]==b'\r\n'):
        return 'forbidden-executable'
    if b.startswith((b'PK\x03\x04',b'PK\x05\x06',b'\x1f\x8b',b'\xfd7zXZ\x00',b'7z\xbc\xaf\x27\x1c')):return 'unproved-embedded-container'
    try:s=b.decode('utf-8')
    except UnicodeDecodeError:return 'opaque-bytes'
    if any(ord(c)<32 and c not in '\t\r\n' or ord(c)==127 for c in s):return 'opaque-bytes'
    return 'plain-text-bytes'
def select_data(site,a,anchor,chosen,*,roots=None,explicit_opaque=True):
    owners,rr,modes,extras=verify_installed(site,a)
    roots=roots or [site]
    prefix=anchor.replace('.','/')+'/'
    parts=anchor.split('.')
    for i in range(1,len(parts)+1):
        source='/'.join(parts[:i])+'/__init__.py'
        require(source in a['records'] and [x for x,r in owners.items() if source in r]==[a['dist']],'anchor owner/source row')
        require([r for r in roots if (r/source).is_file() or (r/('/'.join(parts[:i])+'.py')).is_file()]==[site],'shadowed actual package prefix')
    entries=[p for p in a['records'] if p.startswith(prefix)]
    present=[p.relative_to(site).as_posix() for p in (site/prefix).rglob('*') if not p.is_dir() or p.is_symlink()]
    require(set(present)==set(entries),'unrecorded/missing prefix member')
    classes=Counter();sizes=Counter();examples={};selected={}
    for p in entries:
        b=a['data'][p];kind=classify(p,b,a['modes'][p],modes[p]);classes[kind]+=1;sizes[kind]+=len(b)
        examples.setdefault(kind,[]);examples[kind].append(p[len(prefix):])
        owners_for=[x for x,r in owners.items() if p in r]
        require(owners_for==[a['dist']],'ambiguous recorded owner')
        if p[len(prefix):] in chosen:
            require(kind in ('plain-text-bytes','opaque-bytes'),'selected code/native/container/exec')
            require(kind!='opaque-bytes' or explicit_opaque,'opaque data lacks exact user byte-data selection')
            selected[p]={'kind':kind,'size':len(b),'sha256':H(b),'mode':oct(modes[p]),'record':rr[p][0]}
    require(set(selected)=={prefix+p for p in chosen} and selected,'selected data missing')
    license_summary={}
    for p in a['license_paths']:
        require([x for x,r in owners.items() if p in r]==[a['dist']],'ambiguous license owner')
        b=a['data'][p]
        require(classify(p,b,a['modes'][p],modes[p])=='plain-text-bytes','license not ordinary text data')
        license_summary[p]={'sha256':H(b),'size':len(b),'mode':oct(modes[p]),'record':rr[p][0]}
    return {'distribution':a['dist'],'archive_sha256':a['sha256'],'archive_files':len(a['data']),'archive_record_sha256':H(a['data'][a['record']]),
      'installed_record_sha256':H((site/a['record']).read_bytes()),'installed_records':len(rr),'installed_extra_rows':extras,
      'root_dist_owners':sorted(owners),'source':prefix+'__init__.py','source_sha256':H(a['data'][prefix+'__init__.py']),
      'metadata':a['meta'],'license':license_summary,'prefix_classes':dict(classes),'prefix_bytes':dict(sizes),'prefix_examples':{k:sorted(v)[:12] for k,v in examples.items()},'selected':selected,
      'opaque_exact_selection_is_data_role_only':True}

def clean(home,tmp):
    home.mkdir(exist_ok=True);tmp.mkdir(exist_ok=True)
    return {'PATH':'','HOME':str(home),'TMPDIR':str(tmp),'TEMP':str(tmp),'TMP':str(tmp),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONHASHSEED':'0','PYTHON_COLORS':'0','PYTHONDONTWRITEBYTECODE':'1','PYTHONTZPATH':''}
def strict_inventory(d,stem):
    lay=application_layout(d,require_canonical=True);lay.check_public_root(d/stem)
    m=json.loads(lay.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
    assert lay.entry_kind=='native_aot' and lay.entry_name==stem
    files=check_artifacts(d,m['artifacts'],lay.relative_manifest,allow_omitted=True)
    disk={}
    for p in d.rglob('*'):
        assert not p.is_symlink(),p
        if p.is_file():disk[p.relative_to(d).as_posix()]=p
        else:assert p.is_dir()
    assert set(disk)==set(files),(set(disk)-set(files),set(files)-set(disk))
    roles={a['relative_path']:a['role'] for a in m['artifacts']};roles[lay.relative_manifest]='artifact_manifest_self'
    result={name:{'size':p.stat().st_size,'sha256':sha(p),'role':roles[name]} for name,p in files.items()}
    assert m['target']['rid']=='linux-x64' and m['toolchain']['sdk_version']=='10.0.404' and m['kind']=='ryupy-native-aot-artifact'
    assert not any(P(n).name=='cpython-provider.json' or 'libpython' in n.lower() or P(n).suffix in ('.py','.pyc','.dll') for n in result)
    assert result['internal/libe_sqlite3.so']['role']=='runtime_native_dependency'
    assert result['internal/ThirdPartyNotices.sqlite3.txt']['role']=='runtime_dependency_license'
    return m,result
def run_direct(exe,cwd,tmp,audit,args=(),loaders=1):
    cwd.mkdir();audit.mkdir();e=clean(cwd/'home',tmp)
    e.update(PYTHONHOME='/absent',PYTHONPATH='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(audit/'ld'))
    r=invoke([exe,*args],cwd,e)
    ld=sorted(audit.glob('ld.*'));assert len(ld)==loaders and all(p.stat().st_size>0 for p in ld),(audit,ld)
    data=b''.join(p.read_bytes() for p in ld)
    assert b'transferring control:' in data and not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',data,re.I)
    assert not list(tmp.iterdir()),'standalone run left temporary data'
    return r,{'loader_sha256':H(data),'loader_count':len(ld),'tmp_empty':True}

def full_snapshot(folder):
    return {p.relative_to(folder).as_posix():(stat.S_IMODE(p.stat().st_mode),p.stat().st_mtime_ns,sha(p) if p.is_file() else None) for p in [folder,*folder.rglob('*')]}

def dbcheck(cwd):
    path=cwd/'portable.sqlite3';assert path.is_file()
    with sqlite3.connect(path) as db:
        assert db.execute('select * from records order by id').fetchall()==[(1,'原目录',b'\x00\xff'),(2,'待搬迁',b'abc')]

def verify_payload(dist,outer,replay,stem):
    assert dist.is_dir() and not dist.is_symlink() and outer.is_file() and not outer.is_symlink()
    nodes=sorted(dist.rglob('*'),key=lambda p:p.relative_to(dist).as_posix().encode())
    assert 1<=len(nodes)<=100 and (dist/stem).is_file()
    replay.mkdir();raw=replay/'payload.raw'
    with raw.open('xb') as stream:
        name=stem.encode()
        stream.write(b'RYUPYOF1'+struct.pack('<I',len(name))+name+struct.pack('<I',len(nodes)))
        for p in nodes:
            assert not p.is_symlink() and (p.is_file() or p.is_dir())
            assert p.suffix.lower() not in {'.py','.pyc','.pyo'} and 'libpython' not in p.name.lower()
            name=p.relative_to(dist).as_posix().encode()
            stream.write(struct.pack('<I',len(name))+name)
            data=p.read_bytes() if p.is_file() else b''
            stream.write(struct.pack('<BIQ',int(p.is_file()),p.stat().st_mode&0o777,len(data)))
            stream.write(data)
        stream.write(b'ENDOF001')
    for name in ('Pack.cs','Pack.csproj'):
        shutil.copyfile(root/'runtime/RyuPy.OneFile'/name,replay/name)
    good(['dotnet','run','--project','Pack.csproj','-c','Release','-p:BaseIntermediateOutputPath=obj-pack/','-p:ImportDirectoryBuildProps=false','-p:ImportDirectoryBuildTargets=false'],replay,env,180)
    br=replay/'payload.br';payload=br.read_bytes()
    assert payload and outer.read_bytes().count(payload)==1
    return {'archive_sha256':sha(raw),'brotli_sha256':sha(br),'launcher_sha256':sha(outer),'nodes':len(nodes)}

def verify_existing_delivery():
    case=top/'ordinary-sqlite';case.mkdir();src=case/'src';src.mkdir()
    source=root/'tests/aot/sqlite3/portable.py';entry=src/source.name;entry.write_bytes(source.read_bytes());stem=entry.stem
    refs={}
    for ver,cp in cpbins.items():
        cwd=case/('cp-'+ver);cwd.mkdir()
        p=invoke([cp,'-SB',entry,'seed'],cwd,clean(cwd/'home',cwd/'tmp'))
        assert p.returncode==0 and not p.stderr;dbcheck(cwd);refs[ver]=p
    assert eq(*refs.values());ref=refs['3.12.13']
    summary={'oracle':receipt(ref),'source_sha256':sha(entry),'arms':{}}
    moved=[]
    for label,flags in [('standalone',['--standalone']),('onefile',['--onefile'])]:
        out=src/('out-'+label)
        p=invoke([cli,'--native',entry,*flags,'-o',out],src,env,1200)
        print('DIRECT_RESOURCE_OLD_SMOKE_BUILD',label,receipt(p),flush=True);assert p.returncode==0
        dist=out/(stem+'.dist');image_header(dist/stem,'linux-x64')
        rsp,=list((out/(stem+'.build')).rglob('*.ilc.rsp'))
        assert stem.encode()+b'.dll' in rsp.read_bytes()
        rr,=[P(line.strip()[3:].strip('"')) for line in rsp.read_text(encoding='utf-8-sig').splitlines() if line.strip().startswith('-r:') and P(line.strip()[3:].strip('"')).name=='RyuPy.Runtime.dll']
        assert sha(rr)==runtime_sha
        rep={'actual_ILC_rsp_sha':sha(rsp),'runtime_sha':runtime_sha}
        dest=case/('搬迁 '+label)
        if label=='standalone':
            m,inventory=strict_inventory(dist,stem)
            assert not m.get('resources') and any(P(n).suffix=='.dbg' for n in inventory)
            rep['inventory']=inventory
            shutil.move(dist,dest)
        else:
            bundle=out/(stem+'.onefile');outer=bundle/stem
            assert list(bundle.iterdir())==[outer]
            image_header(outer,'linux-x64')
            m=json.loads((dist/'ryupy-artifact.json').read_text(),object_pairs_hook=no_duplicate_keys)
            assert m['kind']=='ryupy-native-aot-artifact' and m['target']['rid']=='linux-x64' and not m.get('resources')
            rep['onefile_payload']=verify_payload(dist,outer,src/'replay',stem)
            shutil.move(bundle,dest)
        moved.append((label,dest,rep))
    shutil.rmtree(src);assert not src.exists()
    for label,dest,rep in moved:
        p,loader=run_direct(dest/stem,case/('run-'+label),case/('tmp-'+label),case/('loader-'+label),['seed'],1 if label=='standalone' else 2)
        assert eq(p,ref),(label,receipt(p))
        dbcheck(case/('run-'+label))
        if label=='standalone':
            _,after=strict_inventory(dest,stem);assert after==rep['inventory']
        else:
            assert list(dest.iterdir())==[dest/stem] and sha(dest/stem)==rep['onefile_payload']['launcher_sha256']
        rep.update({'receipt':receipt(p),**loader})
        summary['arms'][label]=rep
        print('DIRECT_RESOURCE_OLD_SMOKE_MOVED',label,receipt(p),loader,flush=True)
    dump('ordinary-delivery',summary)
    return summary


payload_index,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
decl,=[line for line in payload_index.read_text(encoding='utf-8').splitlines() if line.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
runtime=P(json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),')))
assert runtime.resolve()==(payload_index.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve()
runtime_sha=sha(runtime);results={};failures=[]
assert not any((P('/usr/local/share/pyfiglet')/('standard.'+ext)).exists() for ext in ('flf','tlf'))

# Download locked official archives; version pairs are independent official release identities.
def get_archive(work,distribution,version,filename,digest,blake=None):
    if blake is None:
        url=f'https://pypi.org/pypi/{distribution}/{version}/json'
        with urllib.request.urlopen(url,timeout=60) as response:
            release=json.load(response)
        rows=[x for x in release['urls'] if x['filename']==filename and x['digests']['sha256']==digest]
        assert len(rows)==1,rows
        url=rows[0]['url']
    else:
        url=f'https://files.pythonhosted.org/packages/{blake[:2]}/{blake[2:4]}/{blake[4:]}/{filename}'
    assert urlparse(url).hostname=='files.pythonhosted.org'
    with urllib.request.urlopen(url,timeout=60) as response:
        assert urlparse(response.geturl()).hostname=='files.pythonhosted.org'
        raw=response.read(FILE+1)
    assert len(raw)<=FILE and H(raw)==digest,(filename,url)
    path=work/filename;path.write_bytes(raw)
    print('WHEEL_LOCK',filename,url,digest,flush=True)
    return path
def install_same_root(site,*wheels):
    site.mkdir()
    p=invoke(['uv','pip','install','--python',cpbins['3.12.13'],'--target',site,'--link-mode','copy','--no-deps','--no-index','--no-cache',*wheels],site.parent)
    assert p.returncode==0,receipt(p)
def write_request(path,wheel,archive,anchor,files,index=0,**changes):
    data={'schema_version':2,'wheel':{'search_root_index':index,'archive':wheel.relative_to(path.parent).as_posix(),'archive_sha256':archive['sha256'],'dist_info':archive['dist']},'anchors':[{'module':anchor,'byte_data_files':files}]}
    data.update(changes);path.write_text(json.dumps(data));return path
def verify_aot(out,stem):
    dist=out/(stem+'.dist');image_header(dist/stem,'linux-x64')
    m,inventory=strict_inventory(dist,stem)
    rsp,=list((out/(stem+'.build')).rglob('*.ilc.rsp'))
    assert (stem+'.dll').encode() in rsp.read_bytes()
    rr,=[P(line.strip()[3:].strip('"')) for line in rsp.read_text(encoding='utf-8-sig').splitlines() if line.strip().startswith('-r:') and P(line.strip()[3:].strip('"')).name=='RyuPy.Runtime.dll']
    assert sha(rr)==runtime_sha
    if any(n.startswith('internal/wheel-inventory/') for n in inventory):
        dll,=[f for f in (out/(stem+'.build')).rglob(stem+'.dll') if f.parent.name.startswith('attempt-')]
        assert rsp.read_bytes().count(dll.name.encode())>0
        lines=good(['dotnet',P(os.environ['PE_INSPECTOR']),dll],out).splitlines()
        records=[json.loads(line) for line in lines]
        assert len({r['module'] for r in records})==len(records)
        for loc in m['module_locations']:
            q,=[r for r in records if r['module']==loc['module_name']]
            mod,=[row for row in m['modules'] if row['id']==loc['module_id']]
            assert q['abi']=='RegisterSourceLocated'
            method_names={x['text'].split(':',1)[1] for x in q['args'] if x['op']=='ldftn' and x['text'] and ':' in x['text']}
            assert {mod['init']['name'],mod['getter']['name'],mod['setter']['name']}<=method_names,(mod,q)
            logical='_internal/'+loc['relative_file'].removeprefix('internal/')
            assert any(x['op']=='ldstr' and x['text']==logical for x in q['args']),(loc,q)
        dump('actual-pe-'+out.parent.name+'-'+out.name,{'actual_dll_sha256':sha(dll),'registration':records,'actual_ILC_rsp_sha':sha(rsp)})
        print('WHEEL_ACTUAL_PE',out,sha(dll),records,flush=True)
    return dist,m,inventory,sha(rsp)
def verify_wheel_manifest(dist,m,inventory,archive,site,anchor,files,root_index=0):
    assert m['schema_version']==2
    assert m['scope']['declared_resources_complete'] and not m['scope']['dynamic_dependency_closure_complete']
    prefix=f'internal/wheel-inventory/v1/{archive["dist"]}'
    rp=prefix+'/receipt.json';raw=inventory[rp]
    rc=json.loads((dist/rp).read_text(),object_pairs_hook=no_duplicate_keys)
    assert rc['schema_version']==1 and rc['kind']=='ryupy-wheel-byte-data'
    assert rc['archive']=={'filename':archive['archive_name'],'sha256':archive['sha256'],'record_sha256':H(archive['data'][archive['record']]),'record_rows':len(archive['records'])}
    assert rc['installation']=={'search_root_index':root_index,'dist_info':archive['dist'],'record_sha256':sha(site/archive['record']),'record_rows':len(rows((site/archive['record']).read_bytes()))}
    assert rc['distribution']['name']==archive['meta']['Name'] and rc['distribution']['version']==archive['meta']['Version']
    products={item['relative_path']:item for item in rc['files']}
    artifact={item['relative_path']:item for item in m['artifacts']}
    assert artifact[rp]['sha256']==raw['sha256'] and artifact[rp]['role']=='unclassified_sidecar'
    assert len(products)==len(rc['files'])
    selected={f'{anchor.replace(".","/")}/{file}' for file in files}
    assert {p['record_path'] for p in products.values() if p['role']=='byte_data'}==selected
    expected_notices={archive['dist']+'/METADATA',archive['dist']+'/WHEEL',*archive['license_paths']}
    assert {p['record_path'] for p in products.values() if p['role'] in ('wheel_license','wheel_metadata')}==expected_notices
    assert {n for n in inventory if n.startswith('internal/wheel-inventory/')}=={rp,*[n for n,p in products.items() if p['role']!='byte_data']}
    assert len(m['resources'])==len(files)
    for logical,p in products.items():
        record=p['record_path'];content=archive['data'][record]
        assert p['sha256']==H(content)==inventory[logical]['sha256']==artifact[logical]['sha256']
        assert p['size']==len(content)==inventory[logical]['size']==artifact[logical]['size']
        assert (dist/logical).read_bytes()==(site/record).read_bytes()==content
        if p['role']=='byte_data':
            assert logical=='internal/resources/v1/modules/'+record
            assert artifact[logical]['role']=='declared_resource'
            r,=[v for v in m['resources'] if v['relative_path']==logical]
            assert r['sha256']==p['sha256'] and r['size']==p['size'] and r['consumer_module_ids']==p['consumer_module_ids']
            loc,=[v for v in m['module_locations'] if v['module_id'] in r['consumer_module_ids']]
            assert loc['module_name']==anchor
        else:
            assert p['consumer_module_ids']==[] and logical.startswith(prefix+'/files/')
            assert artifact[logical]['role']=='unclassified_sidecar'
    parts=anchor.split('.')
    sources={s['module_name']:s for s in rc['sources']}
    assert set(sources)=={'.'.join(parts[:i]) for i in range(1,len(parts)+1)}
    for name,p in sources.items():
        actual,=[s for s in m['sources'] if s['module_id']==p['module_id']]
        mod,=[s for s in m['modules'] if s['id']==p['module_id']]
        loc,=[s for s in m['module_locations'] if s['module_id']==p['module_id']]
        assert actual['module_name']==mod['name']==loc['module_name']==name
        assert actual['logical_source']==p['logical_source']
        assert p['record_path']==name.replace('.','/')+'/__init__.py'
        assert p['compiled_sha256']==H(archive['data'][p['record_path']])==sha(site/p['record_path'])
        assert mod['getter'] is not None and mod['setter'] is not None
        assert loc['relative_file']=='internal/resources/v1/'+p['logical_source']
    assert not (dist/'internal/resources/v1/modules'/archive['record']).exists()
    return rc
def actual_negative(label,command,cwd,out,old=None):
    p=invoke(command,cwd,env,180)
    assert p.returncode!=0,(label,receipt(p))
    error=p.stderr.decode('utf-8','backslashreplace')
    assert any(t in error.lower() for t in ('wheel','资源','清单','zip','checksum','--native','unexpected argument','cannot be used with','cannot be used with')), (label,receipt(p))
    if old is None: assert not list(out.glob('*.dist')),(label,out)
    else: assert full_snapshot(old[0])==old[1],label
    print('WHEEL_PRODUCT_REJECT',label,receipt(p),flush=True)
    return {'case':label,'receipt':receipt(p),'old_dist_exact':old is not None}
def wheel_cli(entry,site,anchor,request,out,extras=()):
    return [cli,'--native',entry,'--mode','standalone','-I',site,'--include-module',anchor,'--wheel-resources',request,'-o',out,*extras]

# Original two cases share one actual installed root; install/archive trees remain until all products are moved.
main=top/'two-wheel';main.mkdir();src=main/'src';src.mkdir()
wheels={n:get_archive(src,n,*WHEELS[n][:4]) for n in WHEELS}
archives={n:verify_archive(wheels[n],WHEELS[n][2]) for n in WHEELS}
site=src/'same-root';install_same_root(site,*wheels.values())
moved=[];results={};negative=[]
for ident in WHEELS:
    version,filename,digest,blake,anchor,files=WHEELS[ident]
    a=archives[ident];wheel=wheels[ident]
    reference=select_data(site,a,anchor,files)
    assert len(reference['root_dist_owners'])==2
    case=main/ident;case.mkdir()
    if ident=='pyfiglet':
        original=root/'tests/projects/entries/pyfiglet_sample.py';entry=src/original.name;entry.write_bytes(original.read_bytes())
    else:
        entry=src/'tz_resource.py';entry.write_text(TZ_ENTRY)
    stem=entry.stem;refs={}
    for ver,cp in cpbins.items():
        cwd=case/('cp-'+ver);cwd.mkdir();e=clean(cwd/'home',cwd/'tmp')
        refs[ver]=invoke([cp,'-SB',entry],cwd,dict(e,PYTHONPATH=str(site)),180)
    assert eq(*refs.values()) and refs['3.12.13'].returncode==0
    ref=refs['3.12.13'];jit=invoke([cli,'--native','run',entry,'-I',site,'--include-module',anchor],src)
    assert eq(jit,ref),receipt(jit)
    request=write_request(src/(ident+'-wheel.json'),wheel,a,anchor,files)
    result={'reference':reference,'cp':{v:receipt(p) for v,p in refs.items()},'jit':receipt(jit),'source_sha256':sha(entry),'arms':{}}
    out=src/(ident+'-wheel-out')
    p=invoke(wheel_cli(entry,site,anchor,request,out),src,env,1200)
    print('WHEEL_PRODUCT_BUILD',ident,receipt(p),flush=True)
    assert p.returncode==0,receipt(p)
    dist,m,inv,ilc=verify_aot(out,stem)
    rc=verify_wheel_manifest(dist,m,inv,a,site,anchor,files)
    result['arms']['wheel']={'inventory':inv,'receipt':rc,'ILC_sha256':ilc,'build':receipt(p)}
    old=(dist,full_snapshot(dist))
    def reject(label,target=site,chosen=files,archive=a,wheel_path=wheel,index=0,extras=(),mutate_request=None,old_output=False,token=None):
        req=src/(ident+'-reject-'+label+'.json')
        write_request(req,wheel_path,archive,anchor,chosen,index)
        if mutate_request:
            data=json.loads(req.read_text());mutate_request(data);req.write_text(json.dumps(data))
        dest=out if old_output else src/(ident+'-reject-'+label+'-out')
        result=actual_negative(ident+'-'+label,wheel_cli(entry,target,anchor,req,dest,extras),src,dest,old if old_output else None)
        if token:assert token in result['receipt']['error'],(label,result)
        negative.append(result)
    prefix=anchor.replace('.','/')+'/';selected=prefix+files[0]
    other=next(v for k,v in archives.items() if k!=ident)
    def cloned(label,mutate,chosen=files):
        target=src/(ident+'-'+label);shutil.copytree(site,target)
        try:
            mutate(target)
            reject(label,target=target,chosen=chosen,old_output=True)
        finally:shutil.rmtree(target)
    def same_size(t):
        q=t/selected;st=q.stat();b=q.read_bytes();q.write_bytes(bytes([b[0]^1])+b[1:]);os.utime(q,ns=(st.st_atime_ns,st.st_mtime_ns))
    cloned('same-size-restored-mtime',same_size)
    cloned('missing',lambda t:(t/selected).unlink())
    def linked(t,hard):
        q=t/selected;outside=t/'alias-data';outside.write_bytes(q.read_bytes());q.unlink()
        if hard:os.link(outside,q)
        else:q.symlink_to(outside)
    cloned('hardlink',lambda t:linked(t,True))
    cloned('symlink',lambda t:linked(t,False))
    def foreign_owner(t):
        q=t/other['record'];row=a['records'][selected]
        before=q.read_bytes();q.write_bytes(before+(b'' if before.endswith(b'\n') else b'\n')+f'{selected},{row[0]},{row[1]}\n'.encode())
    cloned('second-owner',foreign_owner)
    casefold_site=None
    if ident=='pyfiglet':
        casefold_site=src/'actual-casefold-site';shutil.copytree(site,casefold_site);foreign_owner(casefold_site)
        old_dist=other['dist'];noncanonical=old_dist[:-len('.dist-info')]+'.DIST-INFO'
        before=rows((casefold_site/other['record']).read_bytes())
        (casefold_site/old_dist).rename(casefold_site/noncanonical)
        changed={(noncanonical+k[len(old_dist):] if k.startswith(old_dist+'/') else k):val for k,val in before.items()}
        q=io.StringIO(newline='');csv.writer(q,lineterminator='\n').writerows((k,*v) for k,v in changed.items())
        record=casefold_site/noncanonical/'RECORD';record.write_text(q.getvalue())
        assert rows(record.read_bytes())[selected]==a['records'][selected]
        print('WHEEL_BOUNDARY_CASEFOLD_ACTUAL',noncanonical,sha(record),sha(casefold_site/selected),flush=True)
        reject('noncanonical-second-owner',target=casefold_site,old_output=True,token='非规范大小写')
        shadow_meta=src/'actual-pth-site';shutil.copytree(site,shadow_meta)
        (shadow_meta/'opaque.PTH').write_bytes(b'inert metadata')
        reject('noncanonical-pth',target=shadow_meta,old_output=True,token='无法证明归属的安装元数据')
    def escape_record(t):
        q=t/a['record'];before=q.read_bytes();q.write_bytes(before+(b'' if before.endswith(b'\n') else b'\n')+b'../escape,,\n')
    cloned('escape-record',escape_record)
    def missing_row(t):
        q=t/a['record'];r=rows(q.read_bytes());r.pop(selected);s=io.StringIO(newline='');csv.writer(s,lineterminator='\n').writerows([k,*v] for k,v in r.items());q.write_text(s.getvalue())
    cloned('missing-record-row',missing_row)
    cloned('unrecorded',lambda t:(t/prefix/'extra.data').write_bytes(b'opaque extra'))
    cloned('license-missing',lambda t:(t/a['license_paths'][0]).unlink())
    reject('wrong-archive-sha',mutate_request=lambda d:d['wheel'].update(archive_sha256='0'*64),old_output=True)
    reject('source-as-data',chosen=['__init__.py'],old_output=True)
    reject('relative-escape',chosen=['../escape'],old_output=True)
    reject('unproved-prefix',mutate_request=lambda d:d['anchors'][0].update(prefix='*'),old_output=True)
    reject('duplicate-selection',chosen=[files[0],files[0]],old_output=True)
    # Matching complete archive+installed RECORD mutants for true code/execute guards.
    md=src/(ident+'-mutant');md.mkdir();mut=md/wheel.name
    data=dict(a['data']);modes=dict(a['modes'])
    if ident=='pyfiglet':data[selected]=P('/usr/bin/true').read_bytes()
    else:modes[selected]=(modes[selected]&~0o777)|0o755
    s=io.StringIO(newline='');csv.writer(s,lineterminator='\n').writerows((k,'','') if k==a['record'] else (k,rh(b),str(len(b))) for k,b in data.items())
    data[a['record']]=s.getvalue().encode()
    with zipfile.ZipFile(mut,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for k,b in data.items():
            zi=zipfile.ZipInfo(k);zi.create_system=3;zi.external_attr=(modes[k] or 0o100644)<<16;zi.compress_type=zipfile.ZIP_DEFLATED;z.writestr(zi,b)
    ma=verify_archive(mut,H(mut.read_bytes()));mi=src/(ident+'-mutant-site');install_same_root(mi,mut);verify_installed(mi,ma)
    reject('matching-RECORD-native-or-exec',target=mi,archive=ma,wheel_path=mut,old_output=True)
    if ident=='pyfiglet':
        for which in ('duplicate','escape','local-name','crc'):
            md=src/('broken-'+which);md.mkdir();broken=md/wheel.name
            if which in ('duplicate','escape'):
                shutil.copyfile(wheel,broken)
                with zipfile.ZipFile(broken,'a') as z:
                    z.writestr(selected if which=='duplicate' else '../escape',b'not deployed')
            elif which=='local-name':
                raw=bytearray(wheel.read_bytes())
                with zipfile.ZipFile(wheel) as z:i=z.getinfo(selected)
                off=i.header_offset;assert raw[off:off+4]==b'PK\x03\x04'
                raw[off+30]^=1;broken.write_bytes(raw)
            else:
                with zipfile.ZipFile(broken,'w',compression=zipfile.ZIP_STORED) as z:
                    for k,b in a['data'].items():
                        zi=zipfile.ZipInfo(k);zi.create_system=3;zi.external_attr=(a['modes'][k] or 0o100644)<<16
                        z.writestr(zi,b)
                raw=bytearray(broken.read_bytes())
                with zipfile.ZipFile(broken) as z:i=z.getinfo(selected)
                off=i.header_offset;size,xtra=struct.unpack_from('<HH',raw,off+26)
                raw[off+30+size+xtra]^=1;broken.write_bytes(raw)
            malformed=dict(a,sha256=sha(broken))
            reject('zip-'+which,archive=malformed,wheel_path=broken,old_output=True)
        for label,extra in [
            ('old-mixed',['--resources',src/'dummy.json']),
            ('provider',['--cpython-provider',src/'dummy.json']),
            ('symbols',['--onefile-symbols','detached']),
            ('owner',['--instance-module','ordinary']),
            ('distribution-metadata',['--distribution-metadata',src/'dummy.json']),
        ]:
            dest=src/('guard-'+label)
            negative.append(actual_negative('cli-'+label,wheel_cli(entry,site,anchor,request,dest,extra),src,dest))
            assert not dest.exists()
        for label,cmd in [
            ('onefile',[cli,'--native',entry,'--onefile','--wheel-resources',request]),
            ('legacy',[cli,'--native','build',entry,'--aot','--wheel-resources',request]),
            ('implicit',[cli,'--native',entry,'--wheel-resources',request]),
        ]:
            dest=src/('guard-'+label);negative.append(actual_negative('cli-'+label,[*cmd,'-o',dest],src,dest));assert not dest.exists()
    # Each mutant is a real complete ZIP+RECORD and copied installation of the
    # same selected distribution/source; no setup or payload is executed by installer.
    def rebuilt(label,transform,token,allow_raw_only=False):
        md=src/(ident+'-boundary-'+label);md.mkdir();mut=md/wheel.name
        data=dict(a['data']);modes=dict(a['modes']);transform(data,modes)
        q=io.StringIO(newline='');csv.writer(q,lineterminator='\n').writerows((k,'','') if k==a['record'] else (k,rh(b),str(len(b))) for k,b in data.items())
        data[a['record']]=q.getvalue().encode()
        with zipfile.ZipFile(mut,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for k,b in data.items():
                zi=zipfile.ZipInfo(k);zi.create_system=3;zi.external_attr=(modes.get(k,0o100644) or 0o100644)<<16;zi.compress_type=zipfile.ZIP_DEFLATED;z.writestr(zi,b)
        mi=md/'site';mi.mkdir()
        installer=invoke(['uv','pip','install','--python',cpbins['3.12.13'],'--target',mi,'--link-mode','copy','--no-deps','--no-index','--no-cache',mut],md)
        if installer.returncode:
            assert allow_raw_only,(label,receipt(installer))
            print('WHEEL_BOUNDARY_RAW_ARCHIVE_ONLY_INSTALLER_REFUSED',ident,label,receipt(installer),flush=True)
            target=site;installation=None
        else:
            installed_rec=mi/a['record']
            actual=rows(installed_rec.read_bytes()) if installed_rec.is_file() else {}
            mismatch=[k for k,b in data.items() if k!=a['record'] and (not (mi/k).is_file() or (mi/k).read_bytes()!=b or actual.get(k)!=(rh(b),str(len(b))))]
            if mismatch or not installed_rec.is_file():
                assert allow_raw_only,(label,mismatch)
                print('WHEEL_BOUNDARY_RAW_ARCHIVE_ONLY_INSTALLER_RELOCATED',ident,label,mismatch,flush=True)
                target=site;installation=None
            else:
                target=mi;installation=sha(installed_rec)
        mutant=dict(a,sha256=sha(mut))
        print('WHEEL_BOUNDARY_MUTANT',ident,label,mutant['sha256'],installation,flush=True)
        reject(label,target=target,archive=mutant,wheel_path=mut,old_output=True,token=token)
    if ident=='pyfiglet':
        license,=a['license_paths']
        def opaque_notice(data,modes):
            data[license]=b'\x00\xffopaque-inert-license-bytes\x01'
        rebuilt('opaque-license',opaque_notice,'自动附带许可不是UTF8普通文本')
        def append_license(data,modes):
            name=a['dist']+'/METADATA'
            # Original metadata has a blank-line body separator; insert a real
            # additional declaration into the header, not the body.
            raw=data[name];newline=b'\r\n' if b'\r\n' in raw else b'\n'
            head,sep,body=raw.partition(newline*2)
            assert b'License-File: LICENSE' in head
            data[name]=head.rstrip(b'\r\n')+newline+b'License-File: nested/LICENSE'+(sep or newline)+body
            assert BytesParser(policy=compat32).parsebytes(data[name]).get_all('License-File')==['LICENSE','nested/LICENSE']
        rebuilt('legacy-two-declarations-one-actual-license',append_license,'不同许可声明指向同一实际文件')
        def ambiguous_layout(data,modes):
            target=a['dist']+'/licenses/LICENSE'
            data[target]=data[license];modes[target]=modes[license]
        rebuilt('legacy-two-actual-candidates',ambiguous_layout,'声明许可位置歧义')
        for suffix in ('DIST-INFO','DATA'):
            def special(data,modes):
                target='unexpected.'+suffix+'/inert'
                data[target]=b'inert ordinary text, not authorized';modes[target]=0o100644
            rebuilt('archive-'+suffix,special,'不允许 relocated scheme 或其它dist-info',allow_raw_only=True)
    else:
        def pep639_wrong_layout(data,modes):
            name=next(p for p in a['license_paths'] if '/licenses/licenses/' in p)
            rootpath=a['dist']+'/'+P(name).name
            data[rootpath]=data.pop(name);modes[rootpath]=modes.pop(name)
        rebuilt('pep639-modern-declared-missing',pep639_wrong_layout,'声明的真实许可文件缺失',allow_raw_only=True)
    # Old ordinary declared path and original default/anchor are independent controls.
    legacy=src/(ident+'-legacy.json');legacy.write_text(json.dumps({'schema_version':1,'modules':[{'module':ident,'files':[]},{'module':anchor,'files':files}]}))
    if ident=='pyfiglet':
        controls=[('legacy_casefold',[cli,'--native','build',entry,'--aot','--resources',legacy,'--include-module',anchor]),('default',[cli,'--native',entry,'--standalone'])]
    else:
        controls=[('anchor',[cli,'--native',entry,'--standalone','--include-module',anchor])]
    for label,cmd in controls:
        dest=src/(ident+'-old-'+label)
        control_site=casefold_site if label=='legacy_casefold' else site
        p=invoke([*cmd,'-I',control_site,'-o',dest],src,env,1200);assert p.returncode==0,receipt(p)
        olddist,om,oi,ol=verify_aot(dest,stem)
        assert not any(n.startswith('internal/wheel-inventory/') for n in oi)
        assert all(x['sha256']=='' for x in om.get('resources',[]))
        move=case/('moved '+label);shutil.move(olddist,move)
        result['arms'][label]={'inventory':oi,'ILC_sha256':ol,'build':receipt(p)}
        moved.append((ident,label,move,stem,ref,om,oi,case,result))
    # Real late collision plus staged mutation controls are run only once.
    if ident=='pyfiglet':
        for label in ('late-collision','stage-same-size-mtime'):
            old_attempts=set((out/(stem+'.build')).glob('attempt-*'))
            proc=sp.Popen(wheel_cli(entry,site,anchor,request,out),cwd=src,env=env,stdout=sp.PIPE,stderr=sp.PIPE)
            injected=None
            try:
                deadline=time.monotonic()+120
                while time.monotonic()<deadline and proc.poll() is None:
                    extra=set((out/(stem+'.build')).glob('attempt-*'))-old_attempts
                    if len(extra)==1:
                        attempt,=extra
                        host=attempt/'ryupy-aot-0/host/Host.csproj'
                        if host.is_file():
                            if label=='late-collision':
                                occupied=attempt/'previous-dist';occupied.mkdir();marker=occupied/'unowned.txt';marker.write_bytes(b'competing reservation\n')
                            else:
                                # Actual snapshot held by attempt. Select by real bytes, not stage index.
                                matches=[f for f in (attempt/'ryupy-aot-0/resource-staging').iterdir() if f.is_file() and sha(f)==H(a['data'][selected])]
                                assert len(matches)==1,matches
                                marker,=matches;st=marker.stat();data=marker.read_bytes();marker.write_bytes(bytes([data[0]^1])+data[1:]);os.utime(marker,ns=(st.st_atime_ns,st.st_mtime_ns))
                            injected=(attempt,marker);break
                    time.sleep(.025)
                outb,errb=proc.communicate(timeout=1200)
            finally:
                if proc.poll() is None:proc.terminate();proc.wait(timeout=30)
            p=sp.CompletedProcess(proc.args,proc.returncode,outb,errb)
            assert injected is not None and p.returncode!=0,receipt(p)
            expected='无法暂存旧dist' if label=='late-collision' else 'wheel 冻结/发布文件摘要'
            assert expected in p.stderr.decode('utf-8','backslashreplace'),receipt(p)
            assert full_snapshot(dist)==old[1]
            attempt,marker=injected;rsp,=list(attempt.rglob('*.ilc.rsp'))
            if label=='late-collision':
                assert marker.read_bytes()==b'competing reservation\n'
                cm,ci=strict_inventory(attempt/'dist-candidate',stem)
                verify_wheel_manifest(attempt/'dist-candidate',cm,ci,a,site,anchor,files)
            negative.append({'case':label,'receipt':receipt(p),'actual_ILC_rsp_sha':sha(rsp),'old_dist_exact':True})
    move=case/'moved wheel';shutil.move(dist,move)
    moved.append((ident,'wheel',move,stem,ref,m,inv,case,result))
    results[ident]=result
# No archive, source or installation remains reachable from any moved executable.
shutil.rmtree(src);assert not src.exists()
for ident,label,dest,stem,ref,m,inv,case,result in moved:
    assert strict_inventory(dest,stem)==(m,inv)
    p,ld=run_direct(dest/stem,case/('run-'+label),case/('tmp-'+label),case/('loader-'+label))
    assert strict_inventory(dest,stem)==(m,inv)
    if label in ('wheel','legacy_casefold'):assert eq(p,ref),(label,receipt(p))
    else:
        expected='ModuleNotFoundError' if label=='default' else 'anchor is not a registered file-backed resource package'
        assert not eq(p,ref) and expected in p.stderr.decode('utf-8','backslashreplace'),(label,receipt(p))
    result['arms'][label].update({'moved':True,'run':receipt(p),'equals_CP':eq(p,ref),**ld})
    print('WHEEL_PRODUCT_MOVED',ident,label,receipt(p),ld,flush=True)
for ident,result in results.items():dump(ident,result)
dump('negatives',negative)
print('WHEEL_PRODUCT_MAIN_FINISHED',len(moved),len(negative),flush=True)

# The requested equal-relative-path, different actual IANA versions. No timezone
# calculation by RyuPy is claimed. The identical Python input only reads actual data.
pair=top/'version-pair';pair.mkdir();source=pair/'src';source.mkdir()
versions={
 '2024.2':'a48093786cdcde33cad18c2555e8532f34422074448fbc874186f0abd79565cd',
 '2025.1':'7e127113816800496f027041c570f50bcd464a020098a3b6b199517772303639',
}
entry=source/'versioned.py'
entry.write_text('import tzdata\nfrom importlib.resources import files\ndata = files("tzdata.zoneinfo").joinpath("America").joinpath("Asuncion").read_bytes()\nprint(tzdata.IANA_VERSION, len(data), data[:5], data[-32:])\n')
pair_results={};pair_moves=[];pair_roots={}
for version,digest in versions.items():
    sub=source/version;sub.mkdir();filename=f'tzdata-{version}-py2.py3-none-any.whl'
    wheel=get_archive(sub,'tzdata',version,filename,digest)
    a=verify_archive(wheel,digest);site=sub/'site';install_same_root(site,wheel);pair_roots[version]=site
    print('WHEEL_BOUNDARY_VERSION_LICENSE_LAYOUT',version,a['meta'],{p:(H(a['data'][p]),len(a['data'][p])) for p in a['license_paths']},flush=True)
    anchor='tzdata.zoneinfo';files=['America/Asuncion']
    req=write_request(sub/'wheel.json',wheel,a,anchor,files)
    case=pair/version;case.mkdir();refs={}
    for ver,cp in cpbins.items():
        cwd=case/('cp-'+ver);cwd.mkdir();e=clean(cwd/'home',cwd/'tmp')
        refs[ver]=invoke([cp,'-SB',entry],cwd,dict(e,PYTHONPATH=str(site)),180)
    assert eq(*refs.values()) and refs['3.12.13'].returncode==0
    ref=refs['3.12.13'];jit=invoke([cli,'--native','run',entry,'-I',site,'--include-module',anchor],source);assert eq(jit,ref)
    out=sub/'out'
    r=invoke(wheel_cli(entry,site,anchor,req,out),source,env,1200);assert r.returncode==0,receipt(r)
    dist,m,inv,ilc=verify_aot(out,entry.stem)
    rc=verify_wheel_manifest(dist,m,inv,a,site,anchor,files)
    pair_results[version]={'rc':rc,'inventory':inv,'ILC_sha256':ilc,'cp':{v:receipt(p) for v,p in refs.items()},'jit':receipt(jit),'dist':dist,'snapshot':full_snapshot(dist),'request':req,'site':site,'out':out}
    pair_moves.append((version,case,dist,m,inv,ref))
    print('WHEEL_VERSIONED_REAL_BUILD',version,receipt(r),rc['archive'],rc['files'],flush=True)
assert pair_results['2024.2']['rc']['files'][0]['sha256']!=pair_results['2025.1']['rc']['files'][0]['sha256']
for version,p in pair_results.items():
    other=pair_roots[next(v for v in versions if v!=version)]
    site=p['site'];req=p['request'];out=p['out'];old=(p['dist'],p['snapshot'])
    # Later competing real package and earlier competing real package with matching user root index.
    later=wheel_cli(entry,site,'tzdata.zoneinfo',req,out,['-I',other])
    negative.append(actual_negative(version+'-later-real-version-shadow',later,source,out,old))
    wrong=req.with_name('earlier.json');data=json.loads(req.read_text());data['wheel']['search_root_index']=1;wrong.write_text(json.dumps(data))
    earlier=[cli,'--native',entry,'--mode','standalone','-I',other,'-I',site,'--include-module','tzdata.zoneinfo','--wheel-resources',wrong,'-o',out]
    negative.append(actual_negative(version+'-earlier-real-version-shadow',earlier,source,out,old))
for version,case,dist,m,inv,ref in pair_moves:
    dest=case/'moved version';shutil.move(dist,dest)
    pair_results[version]['moved']=(dest,m,inv,ref,case)
shutil.rmtree(source);assert not source.exists()
for version,p in pair_results.items():
    dest,m,inv,ref,case=p.pop('moved');assert strict_inventory(dest,entry.stem)==(m,inv)
    run,loader=run_direct(dest/entry.stem,case/'run',case/'tmp',case/'loader')
    assert eq(run,ref) and strict_inventory(dest,entry.stem)==(m,inv)
    for k in ('dist','snapshot','request','site','out'):p.pop(k)
    p.update(run=receipt(run),**loader)
    print('WHEEL_VERSIONED_MOVED',version,receipt(run),loader,flush=True)
dump('version-pair',pair_results);dump('negatives',negative)
smoke=verify_existing_delivery()
dump('complete',{'product':BASE,'tree':TREE,'main':results,'version_pair':pair_results,'negative_count':len(negative),'old_delivery':smoke})
print('WHEEL_PRODUCT_PHYSICAL_FINISHED',len(negative),flush=True)
