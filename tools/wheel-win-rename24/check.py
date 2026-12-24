"""Windows x64 supplementary rename and Rust capability preflight ONLY. The Win32 oracle is independent,
does not modify product, execute a generated console launcher, or emit NativeAOT."""
import ctypes as C, ctypes.wintypes as T, contextlib, base64,csv,hashlib,io,json,os,pathlib,platform,re,shutil,stat,struct,subprocess as sp,sys,time,urllib.request,zipfile
from urllib.parse import urlparse
from email.parser import BytesParser
from email.policy import compat32
from collections import Counter
P=pathlib.Path
root=P.cwd()
top=P(os.environ['WORKROOT'])/'windows-rename-supplement';top.mkdir()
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

FILE=16*1024*1024
class Rejected(ValueError):pass
def require(x,msg):
    if not x:raise Rejected(msg)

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

# Exact release-pinned Rust primitive, no unsafe, no original project execution.
src=top/'rename_only.rs';exe=top/'rename_only.exe'
src.write_text('''#![forbid(unsafe_code)]
fn main() {
 let mut a=std::env::args_os().skip(1);
 let from=a.next().unwrap();let to=a.next().unwrap();assert!(a.next().is_none());
 match std::fs::rename(from,to) {
   Ok(())=>println!("renamed"),
   Err(e)=>{eprintln!("rename_error {:?} {:?}", e.kind(), e.raw_os_error());std::process::exit(1);}
 }
}
''')
good(['rustc','--edition=2024',src,'-o',exe],top)
print('WIN_ACTUAL_RENAME_RUST',good(['rustc','--version'],top).decode().strip(),sha(exe),flush=True)
def rename(a,b):
    return invoke([exe,a,b],top)
def rename_ok(a,b):
    p=rename(a,b);assert p.returncode==0,(str(a),str(b),receipt(p));return p
def snapshot(folder):
    return sorted((p.relative_to(folder).as_posix(),p.stat().st_mtime_ns,p.lstat().st_file_attributes,H(p.read_bytes())) for p in folder.rglob('*') if p.is_file())
def fid(h):
    x=query(h,18,FileId);return (x.volume_serial,bytes(x.identifier).hex())
def identity_at(path):
    with handle(path,READ_ATTR) as h:return fid(h)
tx=top/'transaction';tx.mkdir();dist=tx/'current.dist';dist.mkdir();(dist/'entry.bin').write_bytes(b'old ordinary user-independent bytes')
backup=tx/'previous-dist';old=snapshot(dist);original_id=identity_at(dist)
matrix=[]
def directory_arm(label,held_relative,access,sharing):
    held=dist/held_relative if held_relative else dist
    before_id=identity_at(held)
    with handle(held,access,sharing) as h:
        assert fid(h)==before_id
        r=rename(dist,backup)
        if r.returncode:
            assert dist.is_dir() and not backup.exists() and snapshot(dist)==old and identity_at(dist)==original_id
            outcome='denied-old-intact'
        else:
            assert backup.is_dir() and not dist.exists() and snapshot(backup)==old and identity_at(backup)==original_id
            after=backup/held_relative if held_relative else backup
            assert identity_at(after)==before_id and fid(h)==before_id
            outcome='rename-allowed-same-live-object'
        item={'case':label,'access':hex(access),'share':sharing,'held':'child-file' if held_relative else 'directory','result':outcome,'same_live_id':True,'actual_rename':receipt(r)}
        print('WIN_ACTUAL_DIR_SHARE_MATRIX',json.dumps(item),flush=True);matrix.append(item)
    if not dist.exists():rename_ok(backup,dist)
    assert snapshot(dist)==old and identity_at(dist)==original_id
for label,held,access,share in [
    ('dir-read-attributes-share-read',None,READ_ATTR,SHARE_READ),
    ('dir-list-plus-attributes-share-read',None,READ_ATTR|1,SHARE_READ),
    ('dir-generic-read-share-read',None,READ,SHARE_READ),
    ('dir-generic-read-share-all',None,READ,SHARE_ALL),
    ('child-read-attributes-share-read','entry.bin',READ_ATTR,SHARE_READ),
    ('child-generic-read-share-read','entry.bin',READ,SHARE_READ),
    ('child-generic-read-share-all','entry.bin',READ,SHARE_ALL),
]:directory_arm(label,held,access,share)
# Also test leaf rename itself, not infer its share semantics from parent-directory rename.
for label,access,share in [('leaf-read-attributes',READ_ATTR,SHARE_READ),('leaf-generic-read-no-delete',READ,SHARE_READ),('leaf-generic-read-share-all',READ,SHARE_ALL)]:
    original=dist/'entry.bin';moved=dist/'during-rename.bin';oldid=identity_at(original)
    with handle(original,access,share) as h:
        r=rename(original,moved)
        if r.returncode:assert original.is_file() and not moved.exists() and identity_at(original)==oldid;outcome='denied-old-intact'
        else:assert not original.exists() and moved.is_file() and identity_at(moved)==oldid and fid(h)==oldid;outcome='rename-allowed-same-live-object'
        item={'case':label,'access':hex(access),'share':share,'result':outcome,'actual_rename':receipt(r)}
        matrix.append(item);print('WIN_ACTUAL_LEAF_SHARE_MATRIX',json.dumps(item),flush=True)
    if moved.exists():rename_ok(moved,original)
    assert snapshot(dist)==old
# Late backup collision and actual missing-candidate failure using same Rust primitive.
backup.mkdir();(backup/'reserved.txt').write_bytes(b'competing reservation')
r=rename(dist,backup);assert r.returncode!=0 and snapshot(dist)==old and (backup/'reserved.txt').read_bytes()==b'competing reservation'
roll=[{'case':'late-occupied-backup','result':'old-intact','actual_rename':receipt(r)}];shutil.rmtree(backup)
rename_ok(dist,backup);r=rename(tx/'missing-candidate',dist);assert r.returncode!=0 and not dist.exists() and snapshot(backup)==old
rename_ok(backup,dist);assert snapshot(dist)==old
roll.append({'case':'missing-candidate','result':'restored-original','actual_failed_install':receipt(r)})
# If one actual matrix directory access denied rename, observe the same hold at restore.
block=next((q for q in matrix if q.get('held')=='directory' and q['result']=='denied-old-intact'),None)
if block:
    rename_ok(dist,backup)
    with handle(backup,int(block['access'],16),block['share']) as h:
        r=rename(backup,dist)
        if r.returncode:
            assert snapshot(backup)==old and not dist.exists() and fid(h)==original_id
            outcome='backup-preserved-on-denied-restore'
        else:assert snapshot(dist)==old and fid(h)==original_id;outcome='restore-allowed-under-observed-hold'
        roll.append({'case':'actual-hold-rollback','result':outcome,'actual_rename':receipt(r),'source_matrix':block['case']})
    if backup.exists():rename_ok(backup,dist)
else:roll.append({'case':'actual-hold-rollback','result':'no-directory-share-block-proven'})
# Rollback is not atomic: a competing path can prevent restore, preserving original backup.
rename_ok(dist,backup);dist.mkdir();(dist/'foreign.txt').write_bytes(b'late foreign reservation')
r=rename(backup,dist);assert r.returncode!=0 and snapshot(backup)==old and (dist/'foreign.txt').read_bytes()==b'late foreign reservation'
roll.append({'case':'restore-destination-occupied','result':'both-original-backup-and-foreign-reservation-preserved','actual_rename':receipt(r)})
shutil.rmtree(dist) # synthetic competing fixture only
rename_ok(backup,dist);assert snapshot(dist)==old and identity_at(dist)==original_id
dump('rename-access-share-matrix',matrix);dump('actual-reference-rollback',roll)
print('WIN_ACTUAL_ROLLBACK',json.dumps(roll),flush=True)
# Actual stable compiler capability, no FFI.
rp=top/'std_handle_probe.rs'
rp.write_text('use std::{fs,os::windows::fs::MetadataExt};\nfn main(){let m=fs::metadata(std::env::args_os().nth(1).unwrap()).unwrap();println!("{:?} {:?} {:?}",m.volume_serial_number(),m.file_index(),m.number_of_links());}\n')
r=invoke(['rustc','--edition=2024',rp,'-o',top/'std_handle_probe.exe'],top)
out={'compiler':good(['rustc','--version'],top).decode().strip(),'compile':receipt(r)}
if r.returncode==0:out['actual_run']=receipt(invoke([top/'std_handle_probe.exe',dist/'entry.bin'],top))
else:assert b'windows_by_handle' in r.stderr and b'E0658' in r.stderr,r.stderr
dump('stable-rust-handle-metadata',out);print('WIN_STABLE_HANDLE_METADATA',out,flush=True)
print('WIN_RENAME_PREFLIGHT_FINISHED',len(matrix),len(roll),'NO_PRODUCT_WINDOWS_AUTHORITY',flush=True)
