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



# E828 两原业务实际AOT托管输入 PE 字节差异定位；不修改/归一化产物、不据此复用缓存。
import email,collections
receipts=top.parent/'receipts';receipts.mkdir()
def dump(name,v):(receipts/(name+'.json')).write_text(json.dumps(v,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def pe_meta(data):
    def n(o,size=4):
        assert 0<=o<=len(data)-size
        return int.from_bytes(data[o:o+size],'little')
    assert data[:2]==b'MZ';pe=n(60);assert data[pe:pe+4]==b'PE\0\0'
    opt=pe+24;magic=n(opt,2);assert magic in (0x10b,0x20b)
    dirs=opt+(96 if magic==0x10b else 112);sections=opt+n(pe+20,2)
    sect=[]
    for i in range(n(pe+6,2)):
        o=sections+i*40;name=data[o:o+8].split(b'\0',1)[0].decode('ascii')
        vs,va,raw_size,raw_off=n(o+8),n(o+12),n(o+16),n(o+20)
        assert raw_off+raw_size<=len(data)
        sect.append({'name':name,'va':va,'virtual_size':vs,'raw_offset':raw_off,'raw_size':raw_size,'raw_sha256':H(data[raw_off:raw_off+raw_size])})
    def offset(rva):
        matches=[s['raw_offset']+rva-s['va'] for s in sect if s['va']<=rva<s['va']+max(s['virtual_size'],s['raw_size']) and rva-s['va']<s['raw_size']]
        assert len(matches)==1;return matches[0]
    cli=offset(n(dirs+14*8));metadata=offset(n(cli+8));assert data[metadata:metadata+4]==b'BSJB'
    pos=metadata+16+n(metadata+12);pos=metadata+((pos-metadata+3)&~3);count=n(pos+2,2);pos+=4
    streams={}
    for _ in range(count):
        start,size=n(pos),n(pos+4);end=data.index(0,pos+8);name=data[pos+8:end].decode('ascii')
        assert name not in streams and metadata+start+size<=len(data)
        streams[name]={'offset':metadata+start,'size':size,'sha256':H(data[metadata+start:metadata+start+size])}
        pos=metadata+((end-metadata+4)&~3)
    table=streams.get('#~') or streams.get('#-');assert table
    t=table['offset'];heap=n(t+6,1);valid=n(t+8,8);assert valid&1
    pos=t+24;rows={}
    for i in range(64):
        if valid>>i&1:rows[i]=n(pos);pos+=4
    assert rows[0]==1
    sw,gw=(4 if heap&1 else 2),(4 if heap&2 else 2)
    mvid=n(pos+2+sw,gw);guid=streams.get('#GUID')
    mv=None;gpos=None
    if mvid:
        assert guid and ((mvid-1)*16+16)<=guid['size'];gpos=guid['offset']+(mvid-1)*16;mv=data[gpos:gpos+16].hex()
    dbg_rva=n(dirs+6*8);dbg_size=n(dirs+6*8+4)
    return {'coff_timestamp_offset':pe+8,'coff_timestamp_value':n(pe+8),'mvid_index':mvid,'mvid_offset':gpos,'mvid_raw':mv,'streams':streams,'sections':sect,'debug_rva':dbg_rva,'debug_size':dbg_size}
def diff(a,b):
    am,bm=pe_meta(a),pe_meta(b)
    changed=[i for i,(x,y) in enumerate(zip(a,b)) if x!=y]
    rr=[]
    for n in changed:
        if rr and n==rr[-1][1]:rr[-1][1]+=1
        else:rr.append([n,n+1])
    timestamp=set(range(am['coff_timestamp_offset'],am['coff_timestamp_offset']+4))
    same_streams=set(am['streams'])==set(bm['streams']) and all(am['streams'][k]['sha256']==bm['streams'][k]['sha256'] for k in am['streams'])
    return {'left_sha':H(a),'right_sha':H(b),'left_size':len(a),'right_size':len(b),'same_len':len(a)==len(b),'raw_changed_bytes':len(changed)+abs(len(a)-len(b)),'raw_diff_ranges_total':len(rr),'raw_diff_ranges':rr,'raw_only_coff_timestamp_changed':bool(changed) and len(a)==len(b) and am['coff_timestamp_offset']==bm['coff_timestamp_offset'] and set(changed)<=timestamp,'all_metadata_stream_sha_equal':same_streams,'left_pe':am,'right_pe':bm}
for caseid,entryname in [('markdown','markdown_sample.py'),('pyfiglet','pyfiglet_sample.py')]:
    case=top/caseid;case.mkdir();src=case/'src';src.mkdir();cwd=case/'cwd';cwd.mkdir();neutral=case/'neutral';neutral.mkdir()
    installed=src/'installed';files=wheel(caseid,installed);entry=src/entryname;shutil.copyfile(root/'tests/projects/entries'/entryname,entry)
    clean=worker_env(neutral,False);extra=[];opts=[]
    if caseid=='markdown':
        for dep in ('importlib-metadata','zipp'):
            d=src/('cp39-'+dep);wheel(dep,d);extra.append(d)
    else:
        recipe=src/'recipe.json';shutil.copyfile(root/'tests/aot/pyfiglet_ci/pyfiglet-standard.resources.json',recipe)
        opts=['--include-module','pyfiglet.fonts','--resources',recipe]
    refs={ver:invoke([p,'-SB',entry],cwd,dict(clean,PYTHONPATH=os.pathsep.join(map(str,[installed,*(extra if ver=='3.9.25' else [])]))),90) for ver,p in cpbins.items()}
    assert eq(*refs.values()) and all(r.returncode==0 and not r.stderr for r in refs.values())
    records=[]
    for arm in ('a','b'):
        out=src/arm;r=invoke([cli,'--native','build',entry,'--aot','-I',installed,*opts,'-o',out],cwd,env,900)
        assert r.returncode==0,receipt(r)
        attempt,=[p for p in (out/(entry.stem+'.build')).iterdir() if p.is_dir() and p.name.startswith('attempt-')]
        actual=attempt/(entry.stem+'.dll');assert actual.is_file();rsp,=attempt.rglob('*.ilc.rsp')
        actual_inputs=[]
        for line in rsp.read_text(encoding='utf-8-sig').splitlines():
            if line.strip().startswith('-r:'):
                path=P(line.strip()[3:].strip('"'))
                if path.name==actual.name:actual_inputs.append(path)
        used,=actual_inputs;assert used.is_file() and H(used.read_bytes())==H(actual.read_bytes())
        dest=case/('moved-'+arm);shutil.copytree(out/(entry.stem+'.dist'),dest);image_header(dest/entry.stem,rid)
        records.append((actual.read_bytes(),dest/entry.stem))
    info=diff(records[0][0],records[1][0]);dump(caseid,info)
    print('ACTUAL_APP_PE_DIFF',caseid,json.dumps({k:v for k,v in info.items() if k not in ('left_pe','right_pe','raw_diff_ranges')},sort_keys=True),'first_ranges',info['raw_diff_ranges'][:16],'timestamp',info['left_pe']['coff_timestamp_offset'],info['left_pe']['coff_timestamp_value'],info['right_pe']['coff_timestamp_value'],'mvid',info['left_pe']['mvid_raw'],info['right_pe']['mvid_raw'],flush=True)
    shutil.rmtree(src)
    for _,target in records:
        r=invoke([target],cwd,clean,120);assert eq(r,refs['3.12.13'])
        print('ACTUAL_PE_RELOCATED',caseid,receipt(r),flush=True)
