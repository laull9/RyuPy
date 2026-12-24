"""Read-only specification experiment, not RyuPy implementation.
Check real archive/installed wheel records and generic non-executable byte-data boundaries.
CPython here only drives the evidence checker; no wheel business code is imported."""
import base64,csv,hashlib,io,json,os,pathlib,re,shutil,stat,subprocess as sp,sys,tempfile,urllib.request,zipfile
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
paths={name:download(name) for name in WHEELS}
arc={name:verify_archive(paths[name],WHEELS[name][2]) for name in WHEELS}
site=root/'same-root';install(site,*paths.values())
report={};neg=[]
for name,a in arc.items():
    _,_,_,_,anchor,chosen=WHEELS[name]
    result=select_data(site,a,anchor,chosen)
    require(set(result['root_dist_owners'])=={v['dist'] for v in arc.values()},'same root actual distinct owners')
    dump(name,result);report[name]=result
    print('WHEEL_INVENTORY_REAL',name,json.dumps(result,ensure_ascii=False),flush=True)
    prefix=anchor.replace('.','/')+'/'
    selected=prefix+chosen[0]
    other=next(v for n,v in arc.items() if n!=name)
    def copy_negative(case,mutate,token=None,chosen_override=None,roots=None):
        target=root/(name+'-'+case)
        shutil.copytree(site,target)
        try:
            mutate(target)
            return negative(name+'-'+case,lambda:select_data(target,a,anchor,chosen_override or chosen,roots=roots(target) if roots else None),token)
        finally:shutil.rmtree(target)
    def tamper_same_size(t):
        p=t/selected;st=p.stat();b=p.read_bytes();p.write_bytes(bytes([b[0]^1])+b[1:]);os.utime(p,ns=(st.st_atime_ns,st.st_mtime_ns))
    neg.append(copy_negative('same-size-mtime-tamper',tamper_same_size,'hash/size'))
    neg.append(copy_negative('missing',lambda t:(t/selected).unlink(),'missing'))
    def hardlink(t):
        p=t/selected;outside=t/'external-link-data';outside.write_bytes(p.read_bytes());p.unlink();os.link(outside,p)
    neg.append(copy_negative('hardlink',hardlink,'inode'))
    def symlink(t):
        p=t/selected;outside=t/'external-link-data';outside.write_bytes(p.read_bytes());p.unlink();p.symlink_to(outside)
    neg.append(copy_negative('symlink',symlink,'symlink'))
    def duplicate_owner(t):
        p=t/other['record'];row=a['records'][selected];raw=p.read_bytes();p.write_bytes(raw+(b'' if raw.endswith(b'\n') else b'\n')+f'{selected},{row[0]},{row[1]}\n'.encode())
    neg.append(copy_negative('second-actual-dist-owner',duplicate_owner,'ambiguous recorded owner'))
    def escape(t):
        p=t/a['record'];p.write_bytes(p.read_bytes()+b'../escape,,\n')
    neg.append(copy_negative('record-escape',escape,'path'))
    def drop_row(t):
        p=t/a['record'];r=rows(p.read_bytes());r.pop(selected)
        q=io.StringIO(newline='');csv.writer(q,lineterminator='\n').writerows([k,*v] for k,v in r.items());p.write_text(q.getvalue())
    neg.append(copy_negative('missing-record-row',drop_row,'missing original RECORD'))
    def unrecorded(t):(t/prefix/'extra.data').write_bytes(b'\0\xfeambiguous')
    neg.append(copy_negative('unrecorded-prefix-data',unrecorded,'unrecorded'))
    license=a['license_paths'][0]
    neg.append(copy_negative('license-missing',lambda t:(t/license).unlink(),'missing'))
    neg.append(negative(name+'-archive-pin',lambda:verify_archive(paths[name],'0'*64),'archive lock'))
    neg.append(negative(name+'-source-as-data',lambda:select_data(site,a,anchor,['__init__.py']),'selected code'))
    shadow=root/(name+'-earlier-shadow');p=shadow/prefix/'__init__.py';p.parent.mkdir(parents=True);p.write_bytes(a['data'][prefix+'__init__.py'])
    neg.append(negative(name+'-shadowed-root',lambda:select_data(site,a,anchor,chosen,roots=[shadow,site]),'shadowed'))
    opaque=[p[len(prefix):] for p,row in result['selected'].items() if row['kind']=='opaque-bytes']
    if opaque:neg.append(negative(name+'-unapproved-opaque-discovery',lambda:select_data(site,a,anchor,opaque,explicit_opaque=False),'opaque'))
    # Fresh test wheel with a genuine new full RECORD and selected executable content/mode.
    # Nothing in this wheel is executed; uv performs a copied wheel install only.
    md=root/(name+'-mutant-archive');md.mkdir();mut=md/paths[name].name
    data=dict(a['data'])
    if name=='pyfiglet':data[selected]=P('/usr/bin/true').read_bytes()
    modes=dict(a['modes'])
    if name=='tzdata':modes[selected]=(modes[selected]&~0o777)|0o755
    q=io.StringIO(newline='');csv.writer(q,lineterminator='\n').writerows((p,'','') if p==a['record'] else (p,rh(b),str(len(b))) for p,b in data.items())
    data[a['record']]=q.getvalue().encode()
    with zipfile.ZipFile(mut,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for p,b in data.items():
            zi=zipfile.ZipInfo(p);zi.create_system=3;zi.external_attr=(modes[p] or 0o100644)<<16;zi.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(zi,b)
    ma=verify_archive(mut,H(mut.read_bytes()));mi=root/(name+'-mutant-site');install(mi,mut)
    verify_installed(mi,ma)
    neg.append(negative(name+'-matching-record-native-or-exec-mode',lambda:select_data(mi,ma,anchor,chosen),'selected code/native/container/exec'))
    shutil.rmtree(mi);shutil.rmtree(md)
dump('overall',{'note':'Reference inventory experiment only; not a RyuPy implementation or proof of arbitrary opaque content harmlessness. Exact caller-selected byte-data role is independent of file type; no inferred opaque prefix. Actual source/real native relocation proven by separate 6fa gate.', 'real':report,'negative_reference':neg})
print('INVENTORY_PREFLIGHT_FINISHED',len(neg),flush=True)
