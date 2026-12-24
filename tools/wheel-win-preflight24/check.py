"""Windows x64 exact-product preflight ONLY. The Win32 oracle is independent,
does not modify product, execute a generated console launcher, or emit NativeAOT."""
import ctypes as C, ctypes.wintypes as T, contextlib, base64,csv,hashlib,io,json,os,pathlib,platform,re,shutil,stat,struct,subprocess as sp,sys,time,urllib.request,zipfile
from urllib.parse import urlparse
from email.parser import BytesParser
from email.policy import compat32
from collections import Counter
P=pathlib.Path
root=P.cwd()
top=P(os.environ['WORKROOT'])/'windows-preflight';top.mkdir()
receipts=P(os.environ['WORKROOT'])/'receipts';receipts.mkdir()
cli=root/'target/debug/ryupy.exe'
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','PYTHONPATH','PYTHONWARNINGS'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',PYTHONIOENCODING='utf-8',PYTHONTZPATH='')
def invoke(cmd,cwd,e=env,limit=300):return sp.run([str(x) for x in cmd],cwd=cwd,env=e,capture_output=True,timeout=limit)
def good(cmd,cwd,e=env,limit=300):
    p=invoke(cmd,cwd,e,limit)
    assert p.returncode==0,(cmd,p.stderr.decode('utf8','replace')[-2000:])
    return p.stdout
def H(b):return hashlib.sha256(b).hexdigest()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def receipt(r):return {'exit':r.returncode,'stdout_B':len(r.stdout),'stdout_sha':H(r.stdout),'stderr_B':len(r.stderr),'stderr_sha':H(r.stderr),'stdout':r.stdout.decode('utf-8','backslashreplace')[-1500:],'error':r.stderr.decode('utf-8','backslashreplace')[-3000:]}
def eq(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def dump(name,value):
    (receipts/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
assert platform.system()=='Windows' and platform.machine().lower() in ('amd64','x86_64')
BASE=os.environ['BASE'];TREE=os.environ['TREE']
assert good(['git','rev-parse','HEAD'],root).strip().decode()==BASE
assert good(['git','rev-parse','HEAD^{tree}'],root).strip().decode()==TREE
assert good(['dotnet','--version'],root).strip()==b'10.0.404'
cpbins={'3.12.13':P(sys.executable),'3.9.25':P(os.environ['CP39'])}
for v,p in cpbins.items():
    assert good([p,'-IS','-c','import platform,sys; print(sys.implementation.name,platform.python_version())'],top).strip().decode()=='cpython '+v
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

CODE={'.py','.pyw','.pyc','.pyo'}
EXEC={'.so','.dylib','.dll','.exe','.com','.a','.lib','.o','.obj','.sh','.bash','.zsh','.fish','.bat','.cmd','.ps1','.js','.mjs','.cjs','.pl','.rb','.lua','.jar','.class','.wasm','.pth','.pyd'}
def classify(path,b,amode=None):
    suffix=P(path).suffix.lower()
    if suffix in CODE:return 'python-code'
    if (amode is not None and amode&0o7111) or suffix in EXEC:return 'forbidden-executable'
    if b.startswith((b'\x7fELF',b'MZ',b'\x00asm',b'\xca\xfe\xba\xbe',b'\xcf\xfa\xed\xfe',b'\xfe\xed\xfa\xcf',b'\xce\xfa\xed\xfe',b'\xfe\xed\xfa\xce',b'\xca\xfe\xba\xbf',b'\x21\x3carch\x3e\n',b'#!')) or (len(b)>=4 and b[2:4]==b'\r\n'):
        return 'forbidden-executable'
    if b.startswith((b'PK\x03\x04',b'PK\x05\x06',b'\x1f\x8b',b'\xfd7zXZ\x00',b'7z\xbc\xaf\x27\x1c')):return 'unproved-embedded-container'
    try:s=b.decode('utf-8')
    except UnicodeDecodeError:return 'opaque-bytes'
    if any(ord(c)<32 and c not in '\t\r\n' or ord(c)==127 for c in s):return 'opaque-bytes'
    return 'plain-text-bytes'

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


# Win32 oracle: exact documented structures, no product code or runtime fallback.
K=C.WinDLL('kernel32',use_last_error=True)
HANDLE=T.HANDLE;DWORD=T.DWORD;BOOL=T.BOOL
def api(name,args,ret=BOOL):
    f=getattr(K,name);f.argtypes=args;f.restype=ret;return f
Open=api('CreateFileW',[T.LPCWSTR,DWORD,DWORD,C.c_void_p,DWORD,DWORD,HANDLE],HANDLE)
Close=api('CloseHandle',[HANDLE])
Info=api('GetFileInformationByHandleEx',[HANDLE,C.c_int,C.c_void_p,DWORD])
Read=api('ReadFile',[HANDLE,C.c_void_p,DWORD,C.POINTER(DWORD),C.c_void_p])
Volume=api('GetVolumeInformationByHandleW',[HANDLE,T.LPWSTR,DWORD,C.POINTER(DWORD),C.POINTER(DWORD),C.POINTER(DWORD),T.LPWSTR,DWORD])
FinalPath=api('GetFinalPathNameByHandleW',[HANDLE,T.LPWSTR,DWORD,DWORD],DWORD)
DriveType=api('GetDriveTypeW',[T.LPCWSTR],T.UINT)
DosDevice=api('QueryDosDeviceW',[T.LPCWSTR,T.LPWSTR,DWORD],DWORD)
ShortPath=api('GetShortPathNameW',[T.LPCWSTR,T.LPWSTR,DWORD],DWORD)
GetType=api('GetFileType',[HANDLE],DWORD)
Drives=api('GetLogicalDrives',[],DWORD)
BAD=C.c_void_p(-1).value
READ=0x80000000;READ_ATTR=0x80
SHARE_ALL=7;SHARE_READ=1
OPEN_EXISTING=3;BACKUP=0x02000000;NOFOLLOW=0x00200000;REPARSE=0x400
class FileId(C.Structure):
    _fields_=[('volume_serial',C.c_uint64),('identifier',C.c_ubyte*16)]
class Standard(C.Structure):
    _fields_=[('allocation',C.c_int64),('size',C.c_int64),('links',DWORD),('delete_pending',C.c_ubyte),('directory',C.c_ubyte)]
class AttrTag(C.Structure):
    _fields_=[('attributes',DWORD),('tag',DWORD)]
class Basic(C.Structure):
    _fields_=[('created',C.c_int64),('accessed',C.c_int64),('write',C.c_int64),('changed',C.c_int64),('attributes',DWORD)]
assert (C.sizeof(FileId),C.sizeof(Standard),C.sizeof(AttrTag),C.sizeof(Basic))==(24,24,8,40)
def check(r,label):
    if not r:raise OSError(C.get_last_error(),label)
@contextlib.contextmanager
def handle(path,access=READ,sharing=SHARE_ALL):
    h=Open(str(path),access,sharing,None,OPEN_EXISTING,BACKUP|NOFOLLOW,None)
    if h in (None,BAD):raise OSError(C.get_last_error(),'CreateFileW '+str(path))
    try:yield h
    finally:check(Close(h),'CloseHandle')
def query(h,kind,typ):
    v=typ();check(Info(h,kind,C.byref(v),C.sizeof(v)),'GetFileInformationByHandleEx '+str(kind));return v
def final_path(h,flags):
    out=C.create_unicode_buffer(32768);n=FinalPath(h,out,len(out),flags)
    require(n>0 and n<len(out),'unproved final path')
    return out.value
def win_volume(h):
    name=C.create_unicode_buffer(261);fs=C.create_unicode_buffer(261)
    serial=DWORD();maxcomponent=DWORD();flags=DWORD()
    check(Volume(h,name,len(name),C.byref(serial),C.byref(maxcomponent),C.byref(flags),fs,len(fs)),'GetVolumeInformationByHandleW')
    return {'serial':serial.value,'fs':fs.value,'flags':flags.value,'max_component':maxcomponent.value}
def dos_device(drive):
    out=C.create_unicode_buffer(32768);n=DosDevice(drive,out,len(out))
    require(n>0 and n<len(out),'unknown drive mapping')
    return ''.join(out[:n]).rstrip('\0').split('\0')
def streams(h):
    cap=65536;out=C.create_string_buffer(cap)
    ok=Info(h,7,out,cap)
    if not ok:
        err=C.get_last_error()
        if err==38:return [] # actual ERROR_HANDLE_EOF; directory only accepted without default stream
        raise OSError(err,'FileStreamInfo')
    raw=out.raw;result=[];offset=0
    for _ in range(256):
        require(offset+24<=cap,'stream info offset')
        nxt,nbytes,size,alloc=struct.unpack_from('<IIqq',raw,offset)
        require(nbytes%2==0 and 0<nbytes<=cap-offset-24 and size>=0 and alloc>=0,'stream info bounds')
        name=raw[offset+24:offset+24+nbytes].decode('utf-16-le','strict')
        result.append({'name':name,'size':size,'allocation':alloc})
        if nxt==0:return result
        require(nxt%8==0 and nxt>=24+nbytes and nxt<=cap-offset-24,'stream next offset')
        offset+=nxt
    raise Rejected('stream count bound')
def get_proof(h,*,try_streams=False):
    fid=query(h,18,FileId);s=query(h,1,Standard);a=query(h,9,AttrTag);b=query(h,0,Basic)
    stream_error=None
    try:rows=streams(h)
    except OSError as e:
        if not try_streams:raise
        rows=None;stream_error=str(e)
    return {'volume_serial':fid.volume_serial,'file_id':bytes(fid.identifier).hex(),'size':s.size,'links':s.links,'delete_pending':bool(s.delete_pending),
            'directory':bool(s.directory),'attributes':a.attributes,'tag':a.tag,'file_type':GetType(h),'write_time':b.write,'change_time':b.changed,'creation_time':b.created,
            'streams':rows,'stream_error':stream_error,'volume':win_volume(h),'final_dos':final_path(h,0),'final_guid':final_path(h,1)}
def key(p):return (p['volume_serial'],p['file_id'])
def stable(p):
    # Access times deliberately ignored; change time retained as additional actual observation.
    return {k:p[k] for k in ('volume_serial','file_id','size','links','delete_pending','directory','attributes','tag','file_type','write_time','change_time','creation_time','streams','volume','final_dos','final_guid')}
def read_bytes(h,limit):
    out=bytearray();buf=C.create_string_buffer(65536)
    while True:
        n=DWORD()
        check(Read(h,buf,len(buf),C.byref(n),None),'ReadFile')
        if not n.value:break
        out.extend(buf.raw[:n.value]);require(len(out)<=limit,'live byte budget')
    return bytes(out)
def exact_components(path):
    p=P(path)
    # Host physical spelling check, not portable RECORD path rewriting. 
    require(p.is_absolute() and re.fullmatch(r'[A-Z]:',p.drive) is not None,'unsupported host namespace/root')
    require(p.root=='\\' and len(p.parts)>=1 and all(v not in ('.','..') and not v.endswith(('.',' ')) and ':' not in v for v in p.parts[1:]),'host component alias syntax')
    cur=P(p.anchor)
    for comp in p.parts[1:]:
        names=[x.name for x in os.scandir(cur)]
        require(len(names)<=100000 and comp in names,'actual Windows exact spelling')
        cur=cur/comp
        st=cur.lstat()
        require(not st.st_file_attributes&REPARSE,'ancestor/file reparse point')
    return True
def admit_proof(p,*,directory=False):
    require(p['file_type']==1 and not p['delete_pending'] and p['directory']==directory,'non-ordinary handle')
    require(p['volume']['fs']=='NTFS' and p['volume']['flags']&0x40000 and p['volume']['flags']&0x400000,'unproved NTFS volume stream/hardlink capabilities')
    require(not p['attributes']&REPARSE and not p['tag'],'reparse handle')
    # Windows ACL has no POSIX installed +x bit. Do not synthesize one.
    require(not p['attributes']&(0x40|0x1000|0x4000|0x8000|0x40000|0x400000|0x80000),'unproved device/offline/encrypted/recall/integrity attributes')
    require(p['streams'] is not None,'stream enumeration unproved')
    if directory:
        require(all(x['name']=='::$DATA' and x['size']==0 for x in p['streams']),'named directory streams')
    else:
        require(p['links']==1,'nonexclusive hardlinked file')
        require(len(p['streams'])==1 and p['streams'][0]['name']=='::$DATA' and p['streams'][0]['size']==p['size'],'named or unproved data stream')
def live_file(path):
    exact_components(path)
    require(DriveType(P(path).anchor)==3,'not local fixed volume')
    mapping=dos_device(P(path).drive)
    require(len(mapping)>=1 and re.fullmatch(r'\\Device\\HarddiskVolume\d+',mapping[0]) is not None,'nonphysical DOS drive mapping')
    with handle(path,sharing=SHARE_READ) as h:
        before=get_proof(h);admit_proof(before)
        require(before['final_dos']=='\\\\?\\'+str(path),'actual final DOS alias')
        b=read_bytes(h,FILE)
        after=get_proof(h);require(stable(before)==stable(after) and len(b)==before['size'],'live handle changed')
        with handle(path,sharing=SHARE_READ) as h2:
            fresh=get_proof(h2);require(stable(before)==stable(fresh),'fresh path changed identity')
        exact_components(path)
    return b,before
def raw_file(path):
    with handle(path) as h:
        proof=get_proof(h,try_streams=True)
        if proof['directory'] or proof['attributes']&REPARSE:return None,proof
        b=read_bytes(h,FILE)
        return H(b),proof

drive=P(top.anchor)
with handle(drive,READ_ATTR) as h:
    v=win_volume(h);platform_proof={'os':platform.platform(),'machine':platform.machine(),'winversion':str(sys.getwindowsversion()),'drive':str(drive),'drive_type':DriveType(str(drive)),
           'dos_device':dos_device(drive.drive),'volume':v,'root_identity':get_proof(h,try_streams=True)}
dump('windows-host',platform_proof)
print('WIN_PREFLIGHT_HOST',json.dumps(platform_proof,ensure_ascii=False),flush=True)
require(v['fs']=='NTFS','host is not actual NTFS')
# Drive root stream enumeration may have distinct attributes; report the real result, not a fabricated default.

def clean(cwd):
    cwd.mkdir();e=dict(env);e['PYTHONPATH']='';return e
def cp_oracle(entry,site,case):
    refs={}
    for version,cp in cpbins.items():
        cwd=case/('cp-'+version)
        e=clean(cwd);e['PYTHONPATH']=str(site)
        refs[version]=invoke([cp,'-SB',entry],cwd,e)
    assert eq(*refs.values()) and refs['3.12.13'].returncode==0,refs
    return {v:receipt(p) for v,p in refs.items()}
def installed_receipt(site,a,anchor,files):
    installed={}
    owner_index={}
    root_names=[]
    for child in os.scandir(site):
        root_names.append(child.name)
        if not child.name.endswith('.dist-info'):continue
        p=site/child.name/'RECORD'
        rb,proof=live_file(p)
        raw=list(csv.reader(io.StringIO(rb.decode('utf8'),newline=''),strict=True))
        require(all(len(row)==3 for row in raw),'installed record field count')
        require(len({row[0] for row in raw})==len(raw),'installed record duplicate')
        goodrows={};badrows=[]
        for name,digest,size in raw:
            try:portable(name)
            except Rejected as e:
                badrows.append({'name':name,'reason':str(e),'hash':digest,'size':size})
                continue # Don't follow paths outside this explicit installation.
            require(name.lower() not in {v.lower() for v in goodrows},'installed RECORD aliases')
            goodrows[name]=(digest,size);owner_index.setdefault(name.lower(),[]).append(child.name)
        installed[child.name]={'rows':goodrows,'invalid_rows':badrows,'record_sha256':H(rb),'record_identity':proof}
    own=installed[a['dist']]
    rr=own['rows'];require(rr.get(a['record'])==('',''),'self RECORD invalid')
    original=a['data'];missing=set(original)-set(rr);extras={};selected={};licenses={};source_receipts={};total=0;errors=[];identities=set()
    for name,row in rr.items():
        try:b,p=live_file(site/name)
        except (Rejected,OSError) as e:
            errors.append({'file':name,'reason':str(e)});continue
        total+=len(b);require(total<=TOTAL,'installed aggregate budget')
        require(key(p) not in identities,'duplicate physical file in selected RECORD');identities.add(key(p))
        if name!=a['record']:
            require(record_equal(row,b),'installed record bytes/hash mismatch: '+name)
        if name in original and name!=a['record']:
            require(b==original[name] and row==a['records'][name],'installed original archive differs: '+name)
        elif name not in original:
            kind=classify(name,b) # classify bytes only; no synthetic installed or archive mode
            tail=name[len(a['dist'])+1:] if name.startswith(a['dist']+'/') else ''
            known=tail=='INSTALLER' and b in (b'uv',b'uv\n',b'pip',b'pip\n') or tail=='REQUESTED' and not b
            if tail in ('direct_url.json','uv_cache.json'):
                try:known=isinstance(json.loads(b),dict)
                except (ValueError,UnicodeError):known=False
            candidate_role='known-installer-metadata' if known else 'unproved-extra-never-deployed'
            extras[name]={'kind':kind,'role':candidate_role,'size':len(b),'sha256':H(b),'prefix_hex':b[:16].hex(),'attributes':p['attributes'],'file_id':p['file_id'],'streams':p['streams']}
        if name in [anchor.replace('.','/')+'/'+v for v in files]:
            require(name in original and classify(name,b,a['modes'][name]) in ('plain-text-bytes','opaque-bytes'),'selected original archive not ordinary explicit byte data')
            require(owner_index.get(name.lower())==[a['dist']],'actual selected RECORD owner mismatch')
            selected[name]={'sha256':H(b),'size':len(b),'archive_mode':a['modes'][name],'windows_attributes':p['attributes'],'identity':p}
        if name in a['license_paths']:
            require(name in original and classify(name,b,a['modes'][name])=='plain-text-bytes','license not original plain text')
            require(owner_index.get(name.lower())==[a['dist']],'license owner mismatch')
            licenses[name]={'sha256':H(b),'size':len(b),'archive_mode':a['modes'][name],'windows_attributes':p['attributes'],'identity':p}
        prefixes=anchor.split('.')
        required_sources=['/'.join(prefixes[:i])+'/__init__.py' for i in range(1,len(prefixes)+1)]
        if name in required_sources:
            require(owner_index.get(name.lower())==[a['dist']],'source owner mismatch')
            source_receipts[name]={'sha256':H(b),'size':len(b),'identity':p}
    prefix=anchor.replace('.','/')+'/'
    original_members={p for p in original if p.startswith(prefix)}
    disk_members={p.relative_to(site).as_posix() for p in (site/prefix).rglob('*') if p.is_file()}
    require(disk_members==original_members,'actual prefix set mismatch')
    require(not missing and not errors and len(selected)==len(files) and len(licenses)==len(a['license_paths']) and len(source_receipts)==len(anchor.split('.')),'original installed proof incomplete')
    # Valid selected members do not authorize an unproved extra row or launcher.
    scope_possible=not own['invalid_rows'] and all(x['role']=='known-installer-metadata' for x in extras.values())
    return {'distribution':a['dist'],'archive_sha256':a['sha256'],'archive_rows':len(original),'installed_rows':len(rr),'installed_record_sha256':own['record_sha256'],'root_metadata':sorted(installed),
        'root_names':sorted(root_names),'potential_current_extra_scope':scope_possible,'invalid_rows':own['invalid_rows'],'extras':extras,'selected':selected,'license':licenses,'source':source_receipts,'full_original_byte_identity':True,'prefix_members':len(disk_members)}
def cli_reject(entry,site,a,archive,anchor,files,case):
    req=write_request(archive.parent/(case.name+'-request.json'),archive,a,anchor,files)
    out=case/'rejected'
    r=invoke([cli,'--native',entry,'--mode','standalone','-I',site,'--include-module',anchor,'--wheel-resources',req,'-o',out],entry.parent)
    expected='--wheel-resources 仅支持 Linux glibc x64 或 macOS arm64'
    assert r.returncode!=0 and expected in r.stderr.decode('utf8','replace') and not out.exists(),receipt(r)
    print('WIN_V31_ACTUAL_CLI_REJECT',case.name,receipt(r),flush=True)
    return receipt(r)

# Exact two locked original wheels in the same uv copy-installed target.
main=top/'same-root';main.mkdir();source=main/'src';source.mkdir()
wheels={n:get_archive(source,n,*WHEELS[n][:4]) for n in WHEELS}
archives={n:verify_archive(wheels[n],WHEELS[n][2]) for n in WHEELS}
for n,p in wheels.items():assert H(live_file(p)[0])==archives[n]['sha256']
site=source/'site';install_same_root(site,*wheels.values())
reports={}
for ident in WHEELS:
    ver,fn,digest,blake,anchor,files=WHEELS[ident];a=archives[ident];case=main/ident;case.mkdir()
    if ident=='pyfiglet':
        entry=source/'pyfiglet_sample.py';entry.write_bytes((root/'tests/projects/entries/pyfiglet_sample.py').read_bytes())
    else:
        entry=source/'tz_resource.py';entry.write_bytes(TZ_ENTRY.encode())
    r=installed_receipt(site,a,anchor,files)
    r['actual_cli_reject']=cli_reject(entry,site,a,wheels[ident],anchor,files,case)
    r['cp_oracle']=cp_oracle(entry,site,case)
    reports[ident]=r;dump(ident,r)
    print('WIN_WHEEL_INSTALLED',ident,'rows',r['archive_rows'],r['installed_rows'],'scope_possible',r['potential_current_extra_scope'],'extras',json.dumps(r['extras']),'invalid',r['invalid_rows'],'selected',[(n,q['size'],q['sha256']) for n,q in r['selected'].items()],'license',[(n,q['size'],q['sha256']) for n,q in r['license'].items()],flush=True)
pair=top/'versions';pair.mkdir();pair_results={};pair_roots={}
for version,digest in {
    '2024.2':'a48093786cdcde33cad18c2555e8532f34422074448fbc874186f0abd79565cd',
    '2025.1':'7e127113816800496f027041c570f50bcd464a020098a3b6b199517772303639',
}.items():
    folder=pair/version;folder.mkdir()
    wheel=get_archive(folder,'tzdata',version,f'tzdata-{version}-py2.py3-none-any.whl',digest)
    a=verify_archive(wheel,digest);assert H(live_file(wheel)[0])==digest
    p=folder/'site';install_same_root(p,wheel);pair_roots[version]=p
    entry=folder/'versioned.py'
    entry.write_bytes(b'import tzdata\nfrom importlib.resources import files\ndata = files("tzdata.zoneinfo").joinpath("America").joinpath("Asuncion").read_bytes()\nprint(tzdata.IANA_VERSION, len(data), data[:5], data[-32:])\n')
    r=installed_receipt(p,a,'tzdata.zoneinfo',['America/Asuncion'])
    r['actual_cli_reject']=cli_reject(entry,p,a,wheel,'tzdata.zoneinfo',['America/Asuncion'],folder)
    r['cp_oracle']=cp_oracle(entry,p,folder)
    pair_results[version]=r;dump('version-'+version,r)
    print('WIN_WHEEL_VERSION',version,'scope_possible',r['potential_current_extra_scope'],'data',[(n,q['size'],q['sha256']) for n,q in r['selected'].items()],'license',[(n,q['size'],q['sha256']) for n,q in r['license'].items()],flush=True)
path='tzdata/zoneinfo/America/Asuncion'
assert pair_results['2024.2']['selected'][path]['sha256']!=pair_results['2025.1']['selected'][path]['sha256']
assert key(pair_results['2024.2']['selected'][path]['identity'])!=key(pair_results['2025.1']['selected'][path]['identity'])

# Real filesystem probes. A reference rejection is not a product success.
cases=top/'fs-controls';cases.mkdir();control=cases/'Original long data name.txt';control.write_bytes(b'ordinary probe bytes')
b,identity=live_file(control);assert b==b'ordinary probe bytes'
def rejected(label,path,reason=None):
    try:live_file(path)
    except (Rejected,OSError) as e:
        if reason:assert reason in str(e),(label,e)
        print('WIN_REFERENCE_REJECT',label,str(e),flush=True);return {'case':label,'result':'reference-reject','reason':str(e)}
    raise AssertionError((label,'reference unexpectedly admitted'))
probes=[]
# Case-insensitive alias (the runner's actual case behavior, never change volume settings).
variant=control.with_name(control.name.upper())
if variant.exists():
    h,p=raw_file(variant);assert key(p)==key(identity) and h==H(b)
    probes.append(dict(rejected('case-alias',variant,'actual Windows exact spelling'),same_live_id=True,raw=p))
else:probes.append({'case':'case-alias','result':'unavailable-on-this-filesystem'})
# Exact 8.3 alias may not exist; don't pretend it did.
short=C.create_unicode_buffer(32768);n=ShortPath(str(control),short,len(short))
if n and n<len(short) and short.value!=str(control):
    h,p=raw_file(P(short.value));assert key(p)==key(identity)
    probes.append(dict(rejected('short-name-alias',P(short.value)),actual=short.value,same_live_id=True,raw=p))
else:probes.append({'case':'short-name-alias','result':'not-generated-on-host','api_return':n,'actual':short.value})
for label,p in [('verbatim-namespace',P('\\\\?\\'+str(control))),('raw-device-namespace',P('\\\\.\\'+str(control)))]:
    probes.append(rejected(label,p,'unsupported host namespace/root'))
# Hardlink actual file ID same with NumberOfLinks=2, no metadata guess.
link=cases/'hard-alias.txt';os.link(control,link)
h,p=raw_file(link);assert h==H(b) and key(p)==key(identity) and p['links']==2
probes.append(dict(rejected('hardlink',control,'nonexclusive hardlinked file'),raw=p));link.unlink()
assert live_file(control)[1]['links']==1
# Named ADS leaves default hash and file ID unchanged.
ads=str(control)+':proof_probe'
with open(ads,'wb') as f:f.write(b'inert alternate stream')
h,p=raw_file(control);assert h==H(b) and key(p)==key(identity) and any(x['name']==':proof_probe:$DATA' for x in p['streams'])
probes.append(dict(rejected('file-named-ADS',control,'named or unproved data stream'),unchanged_default_hash=h,raw=p))
probes.append(rejected('explicit-ADS-path',P(ads),'host component alias syntax'))
os.remove(ads);assert len(live_file(control)[1]['streams'])==1
# Directory streams are separate; no default file data stream is expected.
directory=cases/'Directory with streams';directory.mkdir()
with handle(directory) as h:base_dir=get_proof(h,try_streams=True)
try:
    with open(str(directory)+':probe_dir','wb') as f:f.write(b'ordinary marker')
except OSError as e:
    probes.append({'case':'dir-named-ADS','result':'unsupported on this host','reason':str(e),'raw':base_dir})
else:
    with handle(directory) as h:p=get_proof(h)
    assert any(x['name']==':probe_dir:$DATA' for x in p['streams'])
    try:admit_proof(p,directory=True)
    except Rejected as e:assert 'named directory streams' in str(e);probes.append({'case':'dir-named-ADS','result':'reference-reject','raw':p,'reason':str(e)})
    else:raise AssertionError('directory ADS admitted')
    os.remove(str(directory)+':probe_dir')
# A same-size restored mtime mutation preserves file identity but changes actual bytes.
st=control.stat();q=control.read_bytes();control.write_bytes(bytes([q[0]^1])+q[1:]);os.utime(control,ns=(st.st_atime_ns,st.st_mtime_ns))
mut,p=live_file(control)
assert len(mut)==len(b) and p['write_time']==identity['write_time'] and key(p)==key(identity) and H(mut)!=H(b)
probes.append({'case':'same-size-mtime','result':'reference-byte-difference','before':H(b),'after':H(mut),'actual_same_id':True,'write_time':p['write_time'],'old_change_time':identity['change_time'],'new_change_time':p['change_time']})
# Actual symlink if runner permits local developer/trusted creation; no system changes.
link=cases/'leaf-symlink.txt'
try:link.symlink_to(control)
except OSError as e:probes.append({'case':'leaf-symlink','result':'host-disallowed','reason':str(e)})
else:
    with handle(link,READ_ATTR) as h:t=query(h,9,AttrTag);assert t.attributes&REPARSE
    probes.append(dict(rejected('leaf-symlink',link),attributes=t.attributes,reparse_tag=t.tag));link.unlink()
# Junction always a real path-reparse probe; never use resolved target as permission.
real=cases/'real-dir';real.mkdir();leaf=real/'leaf.txt';leaf.write_bytes(b'junction target')
junction=cases/'junction'
cmd=P(os.environ['SystemRoot'])/'System32/cmd.exe'
r=invoke([cmd,'/d','/c','mklink','/J',junction,real],cases)
if r.returncode:
    probes.append({'case':'junction','result':'host-disallowed','receipt':receipt(r)})
else:
    with handle(junction,READ_ATTR) as h:t=query(h,9,AttrTag);assert t.attributes&REPARSE
    probes.append(dict(rejected('junction-ancestor',junction/'leaf.txt'),attributes=t.attributes,reparse_tag=t.tag))
    junction.rmdir()
# Actual alternate DOS drive alias, only an isolated mapping, removed immediately.
bits=Drives();letter=next((x+':' for x in 'ZYXWVUTSRQ' if not bits & (1<<(ord(x)-65))),None)
subst=P(os.environ['SystemRoot'])/'System32/subst.exe'
if letter:
    r=invoke([subst,letter,cases],cases)
    if r.returncode:probes.append({'case':'subst-alias','result':'host-disallowed','receipt':receipt(r)})
    else:
        try:
            alternate=P(letter+'\\')/control.name
            h,q=raw_file(alternate);_,canonical=live_file(control);assert key(q)==key(canonical)
            probes.append(dict(rejected('subst-alias',alternate,'nonphysical DOS drive mapping'),same_live_id=True,drive_mapping=dos_device(letter),raw=q))
        finally:
            good([subst,letter,'/D'],cases)
            assert not P(letter+'\\').exists()
else:probes.append({'case':'subst-alias','result':'no-unused-drive-letter'})
# Real prior dist/candidate rollback mechanics with no actual build. No claim of atomic exchange.
tx=top/'transaction-controls';tx.mkdir();dist=tx/'existing.dist';dist.mkdir();(dist/'owned.bin').write_bytes(b'old deployment')
backup=tx/'previous-dist'
def snapshot(folder):
    return sorted((p.relative_to(folder).as_posix(),p.stat().st_mtime_ns,H(p.read_bytes())) for p in folder.rglob('*') if p.is_file())
old=snapshot(dist)
backup.mkdir();(backup/'unowned.txt').write_bytes(b'competing reservation')
try:dist.rename(backup)
except OSError as e:
    assert snapshot(dist)==old and (backup/'unowned.txt').read_bytes()==b'competing reservation'
    probes.append({'case':'late-collision-rename','result':'old-unchanged','error':str(e)})
else:raise AssertionError('rename over occupied backup succeeded')
shutil.rmtree(backup)
with handle(dist,READ_ATTR,SHARE_READ) as h:
    try:dist.rename(backup)
    except OSError as e:
        assert snapshot(dist)==old and not backup.exists()
        probes.append({'case':'held-directory-no-share-delete','result':'old-unchanged','error':str(e)})
    else:raise AssertionError('directory rename ignoring no-share-delete')
dist.rename(backup)
try:(tx/'missing-candidate').rename(dist)
except OSError:
    backup.rename(dist);assert snapshot(dist)==old
    probes.append({'case':'missing-candidate','result':'backup-restored'})
else:raise AssertionError('missing candidate renamed')
# Preserve diagnostic backup under a rejected restoration; no destructive cleanup on actual user files.
dist.rename(backup)
with handle(backup,READ_ATTR,SHARE_READ):
    try:backup.rename(dist)
    except OSError as e:
        assert not dist.exists() and snapshot(backup)==old
        probes.append({'case':'rollback-sharing-denied','result':'backup-retained','error':str(e)})
    else:raise AssertionError('unexpected restore through denied share')
backup.rename(dist);assert snapshot(dist)==old
dump('filesystem-reference-controls',probes)
print('WIN_PREFLIGHT_RESULT',len(reports),len(pair_results),len(probes),'NO_PRODUCT_WINDOWS_AUTHORITY',flush=True)

# Test the exact pinned compiler rather than assuming stable MetadataExt capability.
rp=top/'std_handle_probe.rs'
rp.write_text('use std::{fs,os::windows::fs::MetadataExt};\nfn main(){let m=fs::metadata(std::env::args_os().nth(1).unwrap()).unwrap();println!("{:?} {:?} {:?}",m.volume_serial_number(),m.file_index(),m.number_of_links());}\n')
r=invoke(['rustc','--edition=2024',rp,'-o',top/'std_handle_probe.exe'],top)
out={'compiler':good(['rustc','--version'],top).decode().strip(),'compile':receipt(r)}
if r.returncode==0:out['actual_run']=receipt(invoke([top/'std_handle_probe.exe',control],top))
else:assert b'windows_by_handle' in r.stderr and b'E0658' in r.stderr,r.stderr
dump('stable-rust-handle-metadata',out)
print('WIN_STABLE_HANDLE_METADATA',out,flush=True)
