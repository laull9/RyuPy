"""Mac arm64 preflight only: actual exact current CLI refuses new wheel mode.
Old lexical and proposed exact-component proofs are independent file reference models, not product acceptance.
No NativeAOT/ILC here; CPython only runs unchanged oracle inputs."""
import base64,csv,hashlib,io,json,os,pathlib,platform,plistlib,re,shutil,stat,subprocess as sp,sys,tempfile,urllib.request,zipfile
from urllib.parse import urlparse
from collections import Counter
from email.parser import BytesParser
from email.policy import compat32
P=pathlib.Path
root=P(os.environ['WORKROOT']);root.mkdir(exist_ok=True)
receipts=root/'inventory';receipts.mkdir()
WHEELS={
  'pyfiglet':('1.0.2','pyfiglet-1.0.2-py3-none-any.whl','889b351d79c99e50a3f619c8f8e6ffdb27fd8c939fc43ecbd7559bd57d5f93ea','1a03bef6fff907e212d67a0003f8ea4819307bba91b2856074a0763dd483ccc4','pyfiglet.fonts',['standard.flf','slant.flf']),
  'tzdata':('2025.2','tzdata-2025.2-py2.py3-none-any.whl','1a403fada01ff9221ca8044d701868fa132215d84beb92242d9acd2147f667a8','5c23c7abc0ca0a1526a0774eca151daeb8de62ec457e77262b66b359c3c7679e','tzdata.zoneinfo',['UTC','Europe/London','Asia/Shanghai']),
}
FILE=16*1024*1024;TOTAL=64*1024*1024;ROWS=4096;META=1024*1024
def H(b):return hashlib.sha256(b).hexdigest()
def rh(b):return 'sha256='+base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b'=').decode('ascii')
def dump(name,value): (receipts/(name+'.json')).write_text(json.dumps(value,indent=2,ensure_ascii=False,sort_keys=True)+'\n')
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
def download(name):
    _,filename,digest,blake,_,_=WHEELS[name]
    path=root/filename
    url=f'https://files.pythonhosted.org/packages/{blake[:2]}/{blake[2:4]}/{blake[4:]}/{filename}'
    with urllib.request.urlopen(url,timeout=60) as r:raw=r.read(FILE+1)
    require(len(raw)<=FILE and H(raw)==digest,'download lock')
    path.write_bytes(raw);return path
def install(site,*paths):
    site.mkdir()
    r=sp.run(['uv','pip','install','--python',sys.executable,'--target',str(site),'--link-mode','copy','--no-deps','--no-index','--no-cache',*map(str,paths)],capture_output=True)
    require(r.returncode==0,'uv copied installation: '+r.stderr.decode('utf-8','replace'))
    print('INVENTORY_UV_COPY_INSTALL',str(r.stderr.decode('utf-8','replace'))[-400:],flush=True)
def negative(label,fn,token=None):
    try:fn()
    except Rejected as e:
        require(token is None or token in str(e),f'wrong negative {label}: {e}')
        print('INVENTORY_REFERENCE_REJECTION',label,str(e),flush=True)
        return {'case':label,'reason':str(e)}
    raise AssertionError('reference accepted negative '+label)

# Actual local arm64 host and explicit plain root. Never turn a caller path into
# a different spelling via canonicalize. The harness chose /private/tmp itself.
product_root=P.cwd()
cli=product_root/'target/debug/ryupy'
assert sys.platform=='darwin' and platform.machine()=='arm64'
assert root.is_absolute()
def command(args,cwd=root,e=None,timeout=120):
    return sp.run(args,cwd=cwd,env=e,capture_output=True,timeout=timeout)
def good(args,cwd=root,e=None):
    p=command(args,cwd,e);assert p.returncode==0,(str(args),p.stderr.decode('utf-8','replace'));return p.stdout
def receipt(p):
    return {'exit':p.returncode,'stdout_sha256':H(p.stdout),'stdout_B':len(p.stdout),'stderr_sha256':H(p.stderr),'stderr_B':len(p.stderr),'stdout':p.stdout.decode('utf-8','backslashreplace'),'stderr':p.stderr.decode('utf-8','backslashreplace')}
def stat_record(st):
    return {'dev':st.st_dev,'ino':st.st_ino,'nlink':st.st_nlink,'mode':oct(stat.S_IMODE(st.st_mode)),'size':st.st_size,'mtime_ns':st.st_mtime_ns}
def same_identity(a,b):
    return (a.st_dev,a.st_ino,a.st_nlink,a.st_mode,a.st_size,a.st_mtime_ns)==(b.st_dev,b.st_ino,b.st_nlink,b.st_mode,b.st_size,b.st_mtime_ns)
def exact_absolute(path,expect_dir=False):
    # This is a reference of the proposed cold exact-spelling check. Compare
    # actual enumeration entries, do not use normalization/casefold or realpath.
    path=P(path);require(path.is_absolute() and all(x!='..' for x in path.parts),'exact absolute path')
    current=P(path.anchor)
    for idx,part in enumerate(path.parts[1:]):
        with os.scandir(current) as scan:matches=[e.name for e in scan if e.name==part]
        require(matches==[part],f'exact actual component missing: {current}/{part}')
        current=current/part;info=current.lstat()
        last=idx==len(path.parts[1:])-1
        require(not stat.S_ISLNK(info.st_mode),'exact component symlink')
        require(stat.S_ISDIR(info.st_mode) if not last or expect_dir else stat.S_ISREG(info.st_mode),'exact component not ordinary')
    return current.lstat()
def exact_bytes(path,limit=FILE):
    before=exact_absolute(path)
    require(before.st_nlink==1 and before.st_size<=limit,'exact file inode/budget')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        opened=os.fstat(fd);require(same_identity(before,opened),'exact opened file identity')
        with os.fdopen(os.dup(fd),'rb') as f:b=f.read(limit+1)
        require(len(b)==before.st_size and same_identity(opened,os.fstat(fd)),'exact read changed')
        require(same_identity(before,exact_absolute(path)),'exact path changed after read')
        return b,stat_record(opened)
    finally:os.close(fd)
def exact_inventory(site,a,anchor,chosen,archive_path,roots=None):
    roots=roots or [site]
    observed=select_data(site,a,anchor,chosen,roots=roots)
    root_ids={}
    for path in roots:
        st=exact_absolute(path,True);key=(st.st_dev,st.st_ino)
        require(key not in root_ids,'exact physical roots are aliases')
        root_ids[key]=str(path)
    raw,archive_info=exact_bytes(archive_path)
    require(H(raw)==a['sha256'],'exact archive identity')
    owners=dist_inventory(site)
    install=owners[a['dist']]
    live=[]
    for path,row in install.items():
        data,st=exact_bytes(site/path)
        if path!=a['record']:require(record_equal(row,data),'exact output record byte mismatch')
        if path in a['data'] and path!=a['record']:require(data==a['data'][path],'exact source archive byte mismatch')
        if path in observed['selected'] or path in a['license_paths'] or path.endswith('/__init__.py') and path.startswith(anchor.split('.')[0]+'/'):
            live.append({'path':path,'sha256':H(data),'identity':st})
    require(len(live)>0,'exact live evidence empty')
    # Actual ancestor source bytes from this source file and same RECORD.
    ancestors={}
    for i in range(1,len(anchor.split('.'))+1):
        name='/'.join(anchor.split('.')[:i])+'/__init__.py'
        b,st=exact_bytes(site/name);require(b==a['data'][name],'exact live source bytes')
        ancestors[name]={'sha256':H(b),'identity':st}
    return {'old_inventory':observed,'actual_root_id':stat_record(exact_absolute(site,True)),'archive_identity':archive_info,'source_ancestors':ancestors,'selected_and_license_live':live}
def observe(fn):
    try:return {'accepted':True,'result':fn()}
    except (Rejected,OSError) as e:return {'accepted':False,'reason':str(e)}
def compare(label,site,a,anchor,chosen,archive_path,roots=None):
    old=observe(lambda:select_data(site,a,anchor,chosen,roots=roots))
    new=observe(lambda:exact_inventory(site,a,anchor,chosen,archive_path,roots=roots))
    record={'case':label,'old_lexical_reference':old,'exact_component_reference':new}
    print('MAC_WHEEL_COMPONENT_PROBE',label,json.dumps({'old_accept':old['accepted'],'old_reason':old.get('reason'),'exact_accept':new['accepted'],'exact_reason':new.get('reason')},ensure_ascii=False),flush=True)
    return record
# Filesystem probe uses actual DirEntry spellings and live opened file IDs.
df=good(['df','-P',str(root)]).decode()
device=df.splitlines()[-1].split()[0]
disk=command(['diskutil','info','-plist',device])
info=plistlib.loads(disk.stdout) if disk.returncode==0 else {}
filesystem=info.get('FilesystemType') or info.get('FileSystemPersonality') or info.get('TypeBundle')
probe=root/'case-probe';probe.mkdir()
lower=probe/'caseprobe';upper=probe/'CASEPROBE';lower.write_bytes(b'first')
insensitive=upper.exists()
if insensitive:
    same=lower.stat().st_dev==upper.stat().st_dev and lower.stat().st_ino==upper.stat().st_ino
    require(same,'case alias device/inode differs')
else:
    upper.write_bytes(b'second')
    same=lower.stat().st_dev==upper.stat().st_dev and lower.stat().st_ino==upper.stat().st_ino
    require(not same,'case sensitive files share inode')
host={'platform':platform.platform(),'arm64':platform.machine(),'df':df,'diskutil_exit':disk.returncode,
      'filesystem':filesystem,'case_insensitive':insensitive,'actual_entries':[x.name for x in probe.iterdir()],
      'lower':stat_record(lower.stat()),'upper':stat_record(upper.stat()),'same_inode':same,
      'explicit_workroot':str(root),'actual_workroot_id':stat_record(exact_absolute(root,True)),
      'tmp_link':P('/tmp').is_symlink(),'tmp_target':os.readlink('/tmp') if P('/tmp').is_symlink() else None}
print('MAC_WHEEL_HOST',json.dumps(host,ensure_ascii=False),flush=True);dump('host',host)
require(filesystem is not None,'actual filesystem identity unavailable')
cpbins={'3.12.13':P(sys.executable),'3.9.25':P(os.environ['CP39'])}
for version,cp in cpbins.items():
    assert good([cp,'-IS','-c','import platform,sys;print(sys.implementation.name,platform.python_version())']).strip().decode()=='cpython '+version
env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHONPATH','PYTHONHOME','PYTHONWARNINGS','RYUPY_','DYLD_'))}
env.update(PYTHONHASHSEED='0',PYTHONUTF8='1',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1',PYTHONTZPATH='')
def request(path,wheel,a,anchor,chosen,index=0):
    path.write_text(json.dumps({'schema_version':2,'wheel':{'search_root_index':index,
        'archive':wheel.relative_to(path.parent).as_posix(),'archive_sha256':a['sha256'],'dist_info':a['dist']},'anchors':[{'module':anchor,'byte_data_files':chosen}]}))
    return path
def actual_cli_reject(entry,site,anchor,req,out):
    p=command([cli,'--native',entry,'--mode','standalone','-I',site,'--include-module',anchor,'--wheel-resources',req,'-o',out],root,env)
    assert p.returncode!=0 and '--wheel-resources 仅支持 Linux glibc x64' in p.stderr.decode('utf-8','replace'),receipt(p)
    assert not out.exists(),out
    return {'actual_current_product':receipt(p),'no_output':True}
def cp_oracle(entry,site,label):
    result={}
    for version,cp in cpbins.items():
        cwd=root/('oracle-'+label+'-'+version);cwd.mkdir()
        p=command([cp,'-SB',entry],cwd,dict(env,PYTHONPATH=str(site)))
        assert p.returncode==0 and not p.stderr,receipt(p)
        result[version]=p
    first,second=result.values();assert (first.returncode,first.stdout,first.stderr)==(second.returncode,second.stdout,second.stderr)
    return {v:receipt(p) for v,p in result.items()}
paths={name:download(name) for name in WHEELS}
arc={name:verify_archive(paths[name],WHEELS[name][2]) for name in WHEELS}
site=root/'same-root';install(site,*paths.values())
original_entries={}
entry=root/'figlet.py';entry.write_bytes((product_root/'tests/projects/entries/pyfiglet_sample.py').read_bytes());original_entries['pyfiglet']=entry
entry=root/'tz_resource.py';entry.write_text('import tzdata\nfrom importlib.resources import files\ndata = files("tzdata.zoneinfo").joinpath("UTC").read_bytes()\nother = files("tzdata.zoneinfo").joinpath("Europe").joinpath("London").read_bytes()\nprint(tzdata.IANA_VERSION, len(data), data[:5])\nprint(len(other), other[:5])\n');original_entries['tzdata']=entry
positives={}
for name,a in arc.items():
    _,_,_,_,anchor,chosen=WHEELS[name]
    evidence=exact_inventory(site,a,anchor,chosen,paths[name])
    require(len(evidence['old_inventory']['root_dist_owners'])==2,'actual same-root ownership')
    req=request(root/(name+'-wheel.json'),paths[name],a,anchor,chosen)
    positives[name]={'file_reference':evidence,'current_cli_guard':actual_cli_reject(original_entries[name],site,anchor,req,root/(name+'-out')),'cp':cp_oracle(original_entries[name],site,name)}
    print('MAC_WHEEL_ORIGINAL_PRECONDITION',name,json.dumps({'selected':evidence['old_inventory']['selected'],'license':evidence['old_inventory']['license'],'current_cli':positives[name]['current_cli_guard']},ensure_ascii=False),flush=True)
dump('originals',positives)
# Real existing archive and install aliases. On case-sensitive volumes both
# references should reject; no fixture changes the volume's settings.
a=arc['pyfiglet'];_,_,_,_,anchor,chosen=WHEELS['pyfiglet']
tests=[]
def cloned(label,mutate):
    target=root/('probe-'+label);shutil.copytree(site,target)
    actual=mutate(target)
    r=compare(label,target,a,anchor,chosen,paths['pyfiglet'])
    r['actual_mutation']=actual;tests.append(r)
    require(not r['exact_component_reference']['accepted'],'exact reference accepted alias: '+label)
    shutil.rmtree(target)
def case_rename(path,new):
    temp=path.with_name('tmp-exact-rename')
    path.rename(temp);changed=path.with_name(new);temp.rename(changed)
    entries=[e.name for e in changed.parent.iterdir()]
    require(new in entries and path.name not in entries,'case-only rename did not change actual entry spelling')
    actual={'old_lexical_path':str(path),'new_actual_path':str(changed),'actual_entry':new,
        'old_path_still_resolves':path.exists(),'new_stat':stat_record(changed.lstat())}
    if path.exists():actual['old_lookup_stat']=stat_record(path.stat())
    return actual
cloned('package-component-case',lambda t:case_rename(t/'pyfiglet','PyFiGlet'))
cloned('anchor-component-case',lambda t:case_rename(t/'pyfiglet/fonts','Fonts'))
license=a['license_paths'][0]
cloned('license-leaf-case',lambda t:case_rename(t/license,'license'))
root_alias=site.with_name(site.name.upper())
r=compare('root-component-case',root_alias,a,anchor,chosen,paths['pyfiglet']);r['actual_alias_exists']=root_alias.exists()
if root_alias.exists():r['actual_alias_id']=stat_record(root_alias.stat())
tests.append(r);require(not r['exact_component_reference']['accepted'],'root alias passed exact')
archive_alias=paths['pyfiglet'].with_name(paths['pyfiglet'].name.upper())
old_archive=observe(lambda:verify_archive(archive_alias,a['sha256']))
exact_archive=observe(lambda:exact_bytes(archive_alias))
tests.append({'case':'archive-component-case','old_accept':old_archive['accepted'],'old_reason':old_archive.get('reason'),'exact_accept':exact_archive['accepted'],'exact_reason':exact_archive.get('reason'),'alias_exists':archive_alias.exists()})
require(not exact_archive['accepted'],'archive case alias accepted exact')
alias=root/'symlink-root';alias.symlink_to(site,target_is_directory=True)
r=compare('symlink-root',alias,a,anchor,chosen,paths['pyfiglet']);r['actual_symlink']=alias.is_symlink();tests.append(r)
require(not r['exact_component_reference']['accepted'] and not r['old_lexical_reference']['accepted'],'symlink passed')
def ancestor_symlink(t):
    p=t/'pyfiglet/fonts';dest=t/'actual-fonts';p.rename(dest);p.symlink_to(dest,target_is_directory=True)
    return {'actual_symlink':p.is_symlink(),'target':str(dest)}
cloned('ancestor-symlink',ancestor_symlink)
selected='pyfiglet/fonts/standard.flf'
def multiply_link(t):
    p=t/selected;other=t/'alias-payload';os.link(p,other)
    return {'file':stat_record(p.stat()),'alias':stat_record(other.stat())}
cloned('hardlink',multiply_link)
def set_exec(t):
    p=t/selected;p.chmod(0o755);return stat_record(p.stat())
cloned('installed-executable-mode',set_exec)
# Actual same-size/mtime restored mutation on an open file, no app execution.
snapshot=root/'snapshot';snapshot.write_bytes(b'expected data')
before=snapshot.stat();old_digest=H(snapshot.read_bytes())
fd=os.open(snapshot,os.O_RDONLY|os.O_NOFOLLOW)
try:
    opened=os.fstat(fd);snapshot.write_bytes(b'modified data')
    os.utime(snapshot,ns=(before.st_atime_ns,before.st_mtime_ns));os.lseek(fd,0,os.SEEK_SET);after=os.fstat(fd);actual=os.read(fd,FILE)
    mutation={'before':stat_record(opened),'after':stat_record(after),'same_mode_size_mtime':same_identity(opened,after),'old_sha256':old_digest,'new_sha256':H(actual)}
    require(old_digest!=H(actual) and len(actual)==before.st_size,'actual same-size mutation failed')
finally:os.close(fd)
print('MAC_WHEEL_LIVE_MUTATION',json.dumps(mutation),flush=True)
dump('probes',{'host':host,'tests':tests,'live_mutation':mutation})
# Actual same-relative-path version archives; both official wheels remain unmodified.
versions={'2024.2':'a48093786cdcde33cad18c2555e8532f34422074448fbc874186f0abd79565cd','2025.1':'7e127113816800496f027041c570f50bcd464a020098a3b6b199517772303639'}
pair={}
entry=root/'versioned.py';entry.write_text('import tzdata\nfrom importlib.resources import files\ndata = files("tzdata.zoneinfo").joinpath("America").joinpath("Asuncion").read_bytes()\nprint(tzdata.IANA_VERSION, len(data), data[:5], data[-32:])\n')
for version,digest in versions.items():
    filename=f'tzdata-{version}-py2.py3-none-any.whl'
    url=f'https://pypi.org/pypi/tzdata/{version}/json'
    with urllib.request.urlopen(url,timeout=60) as response:release=json.load(response)
    candidates=[i for i in release['urls'] if i['filename']==filename and i['digests']['sha256']==digest]
    require(len(candidates)==1,'official variant lock')
    url=candidates[0]['url'];require(urlparse(url).hostname=='files.pythonhosted.org','official wheel hostname')
    with urllib.request.urlopen(url,timeout=60) as response:raw=response.read(FILE+1)
    require(len(raw)<=FILE and H(raw)==digest,'official variant archive lock')
    path=root/filename;path.write_bytes(raw)
    a=verify_archive(path,digest);version_site=root/('site-'+version);install(version_site,path)
    anchor='tzdata.zoneinfo';chosen=['America/Asuncion']
    evidence=exact_inventory(version_site,a,anchor,chosen,path)
    req=request(root/('version-'+version+'.json'),path,a,anchor,chosen)
    pair[version]={'site':str(version_site),'archive':str(path),'file_reference':evidence,'current_cli_guard':actual_cli_reject(entry,version_site,anchor,req,root/('out-'+version)),'cp':cp_oracle(entry,version_site,version)}
    print('MAC_WHEEL_VERSION_PRECONDITION',version,json.dumps({'official_url':url,'selected':evidence['old_inventory']['selected'],'license':evidence['old_inventory']['license'],'current_cli':pair[version]['current_cli_guard']},ensure_ascii=False),flush=True)
require(pair['2024.2']['file_reference']['old_inventory']['selected']['tzdata/zoneinfo/America/Asuncion']['sha256']!=pair['2025.1']['file_reference']['old_inventory']['selected']['tzdata/zoneinfo/America/Asuncion']['sha256'],'version real bytes same')
for version,result in pair.items():
    vsite=P(result['site']);path=P(result['archive']);a=verify_archive(path,versions[version])
    other=P(pair[next(x for x in versions if x!=version)]['site'])
    for label,roots in [('earlier',[other,vsite]),('later',[vsite,other])]:
        r=compare(version+'-'+label+'-actual-version-shadow',vsite,a,'tzdata.zoneinfo',['America/Asuncion'],path,roots)
        require(not r['old_lexical_reference']['accepted'] and not r['exact_component_reference']['accepted'],'competing actual version accepted')
        tests.append(r)
dump('version-pair',pair);dump('complete',{'host':host,'originals':positives,'version_pair':pair,'actual_probes':tests,'live_mutation':mutation,'note':'Reference only; current exact platform source guard actual CLI rejects. No ILC or application deployment on this runner.'})
assert not list(root.rglob('*.ilc.rsp')), 'preflight unexpectedly invoked application ILC'
print('MAC_WHEEL_PLATFORM_PREFLIGHT_COMPLETE',len(tests),filesystem,insensitive,flush=True)
