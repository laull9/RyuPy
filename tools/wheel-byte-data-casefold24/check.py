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
    for tail in declared:
        portable(tail)
        candidates=[dist+'/licenses/'+tail,dist+'/'+tail]
        if float(meta.get('Metadata-Version','0'))>=2.4:candidates=candidates[:1]
        found=[x for x in candidates if x in data]
        require(len(found)==1,'declared license missing/ambiguous')
        licenses.add(found[0])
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


# Diagnostic only, same exact product. The second owner is another real wheel
# installed with its full RECORD, then the copy's RECORD is made to claim the
# selected real file. Canonical and noncanonical spellings are actual FS paths.
case=top/'casefold-owner';case.mkdir();src=case/'src';src.mkdir()
archives={};wheels={}
for name,config in WHEELS.items():
    wheels[name]=get_archive(src,name,*config[:4]);archives[name]=verify_archive(wheels[name],config[2])
site=src/'site';install_same_root(site,*wheels.values())
anchor='pyfiglet.fonts';files=['standard.flf']
a=archives['pyfiglet'];other=archives['tzdata'];selected='pyfiglet/fonts/standard.flf'
for arc in archives.values():verify_installed(site,arc)
entry=src/'pyfiglet_sample.py';entry.write_bytes((root/'tests/projects/entries/pyfiglet_sample.py').read_bytes())
refs={}
for ver,cp in cpbins.items():
    cwd=case/('cp-'+ver);cwd.mkdir();refs[ver]=invoke([cp,'-SB',entry],cwd,dict(clean(cwd/'home',cwd/'tmp'),PYTHONPATH=str(site)),180)
assert eq(*refs.values()) and refs['3.12.13'].returncode==0
ref=refs['3.12.13']
request=write_request(src/'wheel.json',wheels['pyfiglet'],a,anchor,files)
other_record=site/other['record'];before=rows(other_record.read_bytes())
assert selected not in before
before[selected]=a['records'][selected]
def write_record(file,records):
    raw=io.StringIO(newline='');csv.writer(raw,lineterminator='\n').writerows((k,*v) for k,v in records.items());file.write_text(raw.getvalue())
write_record(other_record,before)
canonical_out=src/'canonical-out'
canonical=invoke(wheel_cli(entry,site,anchor,request,canonical_out),src)
print('WHEEL_CASEFOLD_CANONICAL_DUPLICATE',receipt(canonical),flush=True)
assert canonical.returncode!=0 and '多重文件归属' in canonical.stderr.decode('utf-8','backslashreplace')
assert not list(canonical_out.glob('*.dist'))
assert rows(other_record.read_bytes())[selected]==a['records'][selected]
old_dist=other['dist'];noncanonical=old_dist[:-len('.dist-info')]+'.DIST-INFO'
(site/old_dist).rename(site/noncanonical)
changed={(noncanonical+k[len(old_dist):] if k.startswith(old_dist+'/') else k):v for k,v in before.items()}
moved_record=site/noncanonical/'RECORD'
write_record(moved_record,changed)
assert not (site/old_dist).exists() and moved_record.is_file()
# Check the actual second owner byte claim without granting approval.
assert rows(moved_record.read_bytes())[selected]==a['records'][selected] and sha(site/selected)==H(a['data'][selected])
out=src/'mixedcase-out'
r=invoke(wheel_cli(entry,site,anchor,request,out),src,env,1200)
print('WHEEL_CASEFOLD_ACTUAL',receipt(r),flush=True)
report={'canonical_duplicate':receipt(canonical),'uppercase':receipt(r),'actual_second_record_sha256':sha(moved_record),'second_path':noncanonical,'selected_path':selected,'selected_sha256':sha(site/selected),'actual_archive_sha256':a['sha256'],'old_schema1':{}}
moved=[]
if r.returncode==0:
    dist,m,inventory,ilc=verify_aot(out,entry.stem)
    rc=verify_wheel_manifest(dist,m,inventory,a,site,anchor,files)
    assert rc['installation']['dist_info']==a['dist']
    dest=case/'moved uppercase';shutil.move(dist,dest);moved.append(('uppercase',dest,m,inventory,rc,ilc))
    report['new_proof_incorrectly_minted']=True
else:
    assert not list(out.glob('*.dist'))
    report['new_proof_incorrectly_minted']=False
# Old schema1 actual behavior must remain independent of this metadata authority.
old=src/'old.json';old.write_text(json.dumps({'schema_version':1,'modules':[{'module':'pyfiglet','files':[]},{'module':anchor,'files':files}]}))
oldout=src/'old-out'
p=invoke([cli,'--native','build',entry,'--aot','-I',site,'--include-module',anchor,'--resources',old,'-o',oldout],src,env,1200)
assert p.returncode==0,receipt(p)
dist,m,inventory,ilc=verify_aot(oldout,entry.stem)
assert not any(n.startswith('internal/wheel-inventory/') for n in inventory)
assert all(row['sha256']=='' for row in m['resources'])
dest=case/'moved legacy';shutil.move(dist,dest);moved.append(('legacy',dest,m,inventory,None,ilc))
shutil.rmtree(src);assert not src.exists()
for label,dest,m,inventory,rc,ilc in moved:
    assert strict_inventory(dest,entry.stem)==(m,inventory)
    run,loader=run_direct(dest/entry.stem,case/('run-'+label),case/('tmp-'+label),case/('loader-'+label))
    assert eq(run,ref)
    report[label+'_moved']={'run':receipt(run),'loader':loader,'actual_ILC_rsp_sha':ilc,'wheel_receipt':rc,'inventory':inventory}
    print('WHEEL_CASEFOLD_MOVED',label,receipt(run),loader,flush=True)
dump('casefold-actual',report)
print('WHEEL_CASEFOLD_COMPLETE',report['new_proof_incorrectly_minted'],flush=True)
