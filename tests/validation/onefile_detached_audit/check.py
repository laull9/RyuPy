"""Read-only actual OneFile composition audit, exact fully accepted v15 Linux x64.
Existing explicit Linux detached symbol kit option only; no timer, defaults, or deleted required bytes.
"""
import collections,hashlib,json,os,pathlib,platform,re,shutil,stat,struct,subprocess as sp,sys,zlib
from urllib.parse import urlparse
P=pathlib.Path;root=P.cwd();harness=P(__file__).resolve().parent
sys.path.insert(0,str(root/'tests'));sys.path.insert(0,str(root/'tests/aot'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
from manifest_verify import image_header,no_duplicate_keys
from manifest_files import check_artifacts
from benchlib.artifact import application_layout
from project_cost import product
import fetch_projects
BASE='c1e8d85892e79cfb02b8fee825aa9915e8143b66';TREE='337e41fbf7a6980f1ab90246415d0babe7171528'
assert sys.platform=='linux' and platform.machine()=='x86_64';rid='linux-x64'
top=P(os.environ['WORKROOT'])/'size';top.mkdir();receipts=top.parent/'receipts';receipts.mkdir()
cli=root/'target/release/ryupy';real=P(shutil.which('dotnet')).resolve(strict=True)
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','DOTNET_EventPipe','PYTHONWARNINGS','PYTHONPATH'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1')
def invoke(cmd,cwd,e=env,limit=300):return sp.run(cmd,cwd=cwd,env=e,capture_output=True,timeout=limit)
def good(cmd,cwd,e=env,limit=300):
    r=invoke(cmd,cwd,e,limit);assert r.returncode==0,(cmd,r.stderr[-2000:]);return r.stdout
def H(b):return hashlib.sha256(b).hexdigest()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def receipt(r):return {'exit':r.returncode,'stdout_B':len(r.stdout),'stdout_sha':H(r.stdout),'stderr_B':len(r.stderr),'stderr_sha':H(r.stderr),'error':r.stderr.decode('utf-8','backslashreplace')[-1500:]}
def eq(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def dump(name,value):(receipts/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
assert good(['git','rev-parse','HEAD'],root).strip().decode()==BASE and good(['git','rev-parse','HEAD^{tree}'],root).strip().decode()==TREE
assert not good(['git','status','--porcelain','--untracked-files=no'],root).strip()
assert good([real,'--version'],root).strip()==b'10.0.403'
cpbins={'3.12.13':P(sys.executable).resolve(),'3.9.25':P(os.environ['CP39']).resolve()}
for ver,p in cpbins.items():
    s=good([p,'-IS','-c','import platform,sys;print(sys.implementation.name,platform.python_version())'],top)
    assert s.strip().decode()=='cpython '+ver
def worker_env(home,allow_path=False):
    home.mkdir(exist_ok=True);tmp=home/'tmp';tmp.mkdir(exist_ok=True)
    return {'PATH':env['PATH'] if allow_path else '','HOME':str(home),'TMPDIR':str(tmp),'TEMP':str(tmp),'TMP':str(tmp),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONHASHSEED':'0','PYTHON_COLORS':'0','PYTHONDONTWRITEBYTECODE':'1'}
_,rows=load_inputs(root)
lock={}
for line in (root/'tests/projects/lock.tsv').read_text(encoding='utf-8').splitlines():
    if line and not line.startswith('#'):
        name,ver,file,digest,url=line.split('\t');lock[name,ver]=(file,digest,url)
def locked_sdist(row,src):
    locked=src/'locked';(locked/'_dist').mkdir(parents=True)
    name,ver=row['pypi'],row['version'];filename,digest,url=lock[name,ver]
    assert row['deps']=='-' and filename.endswith('.tar.gz') and urlparse(url).hostname=='files.pythonhosted.org'
    archive=locked/'_dist'/filename;assert fetch_projects.download(url,archive)==digest
    fetch_projects.extract(archive,locked/f'{name}-{ver}')
    audit_sources(root,locked,[row])
    return source_dirs([row],locked),digest
def footprint(p):
    blocks={};logical=0;paths=0;blocks_paths=0
    for f in p.rglob('*'):
        st=f.lstat()
        if not stat.S_ISREG(st.st_mode):continue
        paths+=1;logical+=st.st_size;blocks[st.st_dev,st.st_ino]=st.st_blocks*512;blocks_paths+=st.st_blocks*512
    return {'regular_file_paths':paths,'logical_file_bytes':logical,'allocated_file_blocks_by_unique_inode':sum(blocks.values()),'allocated_path_sum':blocks_paths}
# Actual Cargo embedded assets (the SDK-built reference bytes, not managed code attribution to the final ELF).
payload_index,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
cargo_assets={}
for line in payload_index.read_text(encoding='utf-8').splitlines():
    match=re.fullmatch(r'\(("(?:[^"\\]|\\.)*"), include_bytes!\(("(?:[^"\\]|\\.)*")\)\),',line)
    if not match:continue
    name,path=map(json.loads,match.groups());file=P(path).resolve(strict=True)
    assert file.is_relative_to(payload_index.parent.resolve()) and file.is_file() and name not in cargo_assets
    cargo_assets[name]={'size':file.stat().st_size,'sha256':sha(file),'path':str(file.relative_to(root))}
assert 'RyuPy.Runtime.dll' in cargo_assets and len(cargo_assets)>=2
runtime_sha=cargo_assets['RyuPy.Runtime.dll']['sha256']
print('ACTUAL_EMBEDDED_RUNTIME_INPUT',runtime_sha,cargo_assets['RyuPy.Runtime.dll']['size'],flush=True)
dump('fixed-provenance',{'product':BASE,'tree':TREE,'cli_sha':sha(cli),'sdk':str(real),'sdk_host_sha':sha(real),'cp':{v:sha(p) for v,p in cpbins.items()},'cargo_embedded_asset_inputs':cargo_assets})
# Decode actual captured compressed bytes with the exact strict product decoder; no synthesized payload.
decode_dir=top/'decode';decode_dir.mkdir()
decoder_src=(root/'runtime/RyuPy.OneFile/DecodedPayloadStream.cs').read_bytes()
(decode_dir/'DecodedPayloadStream.cs').write_bytes(decoder_src)
(decode_dir/'Program.cs').write_text('using var source = File.OpenRead(args[0]);\nusing var decoded = new DecodedPayloadStream(source);\nusing var output = Console.OpenStandardOutput();\ndecoded.CopyTo(output);\n')
(decode_dir/'Decode.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework><ImplicitUsings>enable</ImplicitUsings></PropertyGroup></Project>')
good([real,'build','-c','Release','-o','bin-out'],decode_dir,env,300)
decode=decode_dir/'bin-out/Decode';assert decode.is_file()
def actual_archive(packed):
    proc=sp.Popen([decode,packed],cwd=top,env=env,stdout=sp.PIPE,stderr=sp.PIPE)
    count=0;raw_hash=hashlib.sha256()
    def take(n):
        nonlocal count
        out=proc.stdout.read(n)
        assert len(out)==n,('raw archive EOF',count,n)
        count+=n;raw_hash.update(out);return out
    def path():
        length,=struct.unpack('<I',take(4));assert 0<length<=4096
        name=take(length).decode('utf-8','strict')
        assert all(part not in ('','.','..') for part in name.split('/'))
        return name
    try:
        assert take(8)==b'RYUPYOF1'
        entry=path();n,=struct.unpack('<I',take(4));assert 0<n<=100000
        nodes={};data_bytes=0;previous=''
        for _ in range(n):
            name=path();assert previous<name and name not in nodes;previous=name
            kind,mode,size=struct.unpack('<BIQ',take(13))
            assert kind in (0,1) and mode<=0x1ff and size<=4*1024**3 and (kind or size==0)
            data_bytes+=size;assert data_bytes<=16*1024**3
            digest=hashlib.sha256();remaining=size
            while remaining:
                block=take(min(remaining,128*1024));digest.update(block);remaining-=len(block)
            nodes[name]={'kind':'file' if kind else 'dir','mode':mode,'size':size,'sha256':digest.hexdigest() if kind else None}
        assert take(8)==b'ENDOF001' and not proc.stdout.read(1)
        error=proc.stderr.read();assert proc.wait(timeout=120)==0 and not error,error
        assert nodes[entry]['kind']=='file' and nodes[entry]['mode']&0o111
        return {'entry':entry,'nodes':nodes,'raw_bytes':count,'file_bytes':data_bytes,'archive_metadata_bytes':count-data_bytes,'raw_sha256':raw_hash.hexdigest()}
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
def disk_nodes(dist):
    nodes={};sidecars=[]
    for p in sorted(dist.rglob('*')):
        st=p.lstat();assert not stat.S_ISLNK(st.st_mode)
        name=p.relative_to(dist).as_posix()
        if stat.S_ISREG(st.st_mode):
            if p.name in ('.DS_Store','Thumbs.db'):sidecars.append(name);continue
            nodes[name]={'kind':'file','mode':st.st_mode&0o777,'size':st.st_size,'sha256':sha(p)}
        else:
            assert stat.S_ISDIR(st.st_mode),name
            nodes[name]={'kind':'dir','mode':st.st_mode&0o777,'size':0,'sha256':None}
    return nodes,sidecars
def union_len(ranges):
    total=0;end=0
    for lo,hi in sorted(ranges):
        assert 0<=lo<=hi
        if hi>end:
            total+=hi-max(lo,end);end=hi
    return total
# Actual ELF64 disk sections and load segments. NOBITS is not a stored file byte.
def elf(path,payload_span=None):
    raw=path.read_bytes();assert len(raw)<=512*1024**2
    ident,typ,machine,version,entry,phoff,shoff,flags,ehsize,phentsize,phnum,shentsize,shnum,shstrndx=struct.unpack_from('<16sHHIQQQIHHHHHH',raw)
    assert ident[:6]==b'\x7fELF\x02\x01' and machine==62 and ehsize==64 and shentsize==64 and shnum>0 and 0<shstrndx<shnum and shoff+shnum*shentsize<=len(raw)
    headers=[struct.unpack_from('<IIQQQQIIQQ',raw,shoff+i*shentsize) for i in range(shnum)]
    st=headers[shstrndx];strings=raw[st[4]:st[4]+st[5]];assert len(strings)==st[5]
    def cstr(offset):return strings[offset:strings.index(b'\0',offset)].decode('ascii','strict')
    sections=[]
    for i,(name,kind,flags,addr,offset,size,link,info,align,entsize) in enumerate(headers):
        title=cstr(name);stored=kind!=8
        if stored:assert offset+size<=len(raw)
        sections.append({'index':i,'name':title,'type':kind,'flags':flags,'addr':addr,'offset':offset,'size':size,'stored':stored})
    file_ranges=[(s['offset'],s['offset']+s['size']) for s in sections if s['stored'] and s['size']]
    load=[]
    if phnum:
        assert phentsize==56 and phoff+phnum*phentsize<=len(raw)
        for i in range(phnum):
            kind,flags,offset,vaddr,paddr,filesz,memsz,align=struct.unpack_from('<IIQQQQQQ',raw,phoff+i*phentsize)
            if kind==1:
                assert (filesz==0 or offset+filesz<=len(raw)) and memsz>=filesz
                load.append({'offset':offset,'file_bytes':filesz,'mem_bytes':memsz,'flags':flags})
    section_union=union_len(file_ranges)
    result={'file_bytes':len(raw),'section_file_union':section_union,'non_section_file_bytes':len(raw)-section_union,'section_overlap_bytes':sum(hi-lo for lo,hi in file_ranges)-section_union,'mapped_file_range_union':union_len([(x['offset'],x['offset']+x['file_bytes']) for x in load if x['file_bytes']]),'load_segments':load,'sections':sections}
    if payload_span:
        lo,hi=payload_span
        assert 0<=lo<hi<=len(raw)
        result['payload_containing_sections']=[s['name'] for s in sections if s['stored'] and s['offset']<=lo and hi<=s['offset']+s['size']]
        result['payload_in_load_segment']=any(x['offset']<=lo and hi<=x['offset']+x['file_bytes'] for x in load)
    def section_data(name):
        found=[s for s in sections if s['name']==name and s['stored']]
        if not found:return None
        s,=found;return raw[s['offset']:s['offset']+s['size']]
    note=section_data('.note.gnu.build-id')
    if note is not None:
        namesz,descsz,kind=struct.unpack_from('<III',note);off=12+((namesz+3)&~3)
        if kind==3 and note[12:12+namesz]==b'GNU\0' and off+descsz<=len(note):result['GNU_build_id']=note[off:off+descsz].hex()
    dl=section_data('.gnu_debuglink')
    if dl is not None:
        end=dl.index(b'\0');off=(end+1+3)&~3
        assert off+4<=len(dl);result['debuglink']={'name':dl[:end].decode('utf-8'),'crc32':struct.unpack_from('<I',dl,off)[0]}
    return result
def build_response(p):
    data={'path':str(p),'sha256':sha(p),'size':p.stat().st_size,'references':[],'direct_inputs':[],'output_objects':[]}
    for line in p.read_text(encoding='utf-8-sig').splitlines():
        line=line.strip()
        for prefix,key in [('-r:','references'),('-o:','output_objects')]:
            if line.startswith(prefix):
                v=P(line[len(prefix):].strip('"'))
                row={'path':str(v),'basename':v.name,'exists':v.is_absolute() and v.is_file(),'absolute':v.is_absolute()}
                if row['exists']:row.update(size=v.stat().st_size,sha256=sha(v))
                data[key].append(row)
        if line and not line.startswith('-') and line.strip('"').endswith('.dll'):
            v=P(line.strip('"'));row={'path':str(v),'basename':v.name,'exists':v.is_absolute() and v.is_file(),'absolute':v.is_absolute()}
            if row['exists']:row.update(size=v.stat().st_size,sha256=sha(v))
            data['direct_inputs'].append(row)
    return data
def source_inventory(incs,mod):
    files={}
    for p in incs:
        for candidate in [P(p)/mod,P(p)/(mod+'.py')]:
            candidates=[candidate] if candidate.is_file() else list(candidate.rglob('*')) if candidate.is_dir() else []
            for f in candidates:
                if not f.is_file():continue
                assert not f.is_symlink()
                key=(f.stat().st_size,sha(f));files.setdefault(key,[]).append(str(f.relative_to(P(p))))
    return files
def duplicate_groups(nodes):
    by=collections.defaultdict(list)
    for name,record in nodes.items():
        if record['kind']=='file' and record['size']>0:by[(record['size'],record['sha256'])].append(name)
    groups=[{'size':size,'sha256':h,'paths':names,'extra_logical_copy_bytes':size*(len(names)-1)} for (size,h),names in by.items() if len(names)>1]
    return {'groups':groups,'extra_logical_copy_bytes':sum(g['extra_logical_copy_bytes'] for g in groups)}
def native_link_needed(path):
    lines=good(['readelf','-dW',path],top).decode('utf-8','replace').splitlines()
    return [re.search(r'\[(.*?)\]',line).group(1) for line in lines if '(NEEDED)' in line and re.search(r'\[(.*?)\]',line)]
shim=top/'dotnet-observer';shim.write_bytes(('#!'+sys.executable+'\n').encode()+(harness/'observe_dotnet.py').read_bytes());shim.chmod(0o755)
selected=('sortedcontainers','tomli','click','pyfiglet')
results={}
for ident in selected:
    row,=[r for r in rows if r['id']==ident];case=top/ident;case.mkdir();src=case/'src';src.mkdir();cwd=case/'cwd';cwd.mkdir();neutral=case/'neutral';clean=worker_env(neutral)
    incs,archive_sha=locked_sdist(row,src)
    entry=root/'tests/projects'/row['entry'];actual=entry.read_bytes();target=src/entry.name;target.write_bytes(actual);stem=target.stem
    src_hashes=source_inventory(incs,row['import'])
    refs={ver:invoke([p,'-SB',target],cwd,dict(clean,PYTHONPATH=os.pathsep.join(map(str,incs))),180) for ver,p in cpbins.items()}
    assert eq(*refs.values()) and all(r.returncode==0 and not r.stderr and r.stdout for r in refs.values()),(ident,{v:receipt(r) for v,r in refs.items()})
    ref=refs['3.12.13'];print('SIZE_REAL_ORIGINAL_CP',ident,receipt(ref),flush=True)
    audit=case/'audit';audit.mkdir();buildtmp=src/'tmp';buildtmp.mkdir();out=src/'out'
    build_env=dict(env,DOTNET=str(shim),AUDIT_REAL_DOTNET=str(real),AUDIT_CAPTURE=str(audit),TMPDIR=str(buildtmp))
    args=[cli,'--native',target,'--onefile','--onefile-symbols','detached','-o',out,*[x for p in incs for x in ('-I',p)]]
    built=invoke(args,src,build_env,1200);print('SIZE_REAL_BUILD',ident,receipt(built),flush=True);assert built.returncode==0
    assert not (audit/'observer-errors.jsonl').exists(),(audit/'observer-errors.jsonl').read_text() if (audit/'observer-errors.jsonl').exists() else None
    pack=json.loads((audit/'pack.json').read_bytes());launcher=json.loads((audit/'launcher.json').read_bytes());compressed=audit/'payload.br';assert compressed.is_file()
    assert pack['cwd_name']==launcher['cwd_name'] and pack['payload']==launcher['payload']=={'size':compressed.stat().st_size,'sha256':sha(compressed)}
    # The successful product must clean the private OneFile work tree; separate observation copy only.
    assert not list(buildtmp.glob('ryupy-onefile-*'))
    work,=list(out.glob('.ryupy-symbols-*.build'));dist=work/(stem+'.dist')
    public=out/(stem+'.detached');kit=public/'symbols';shell=public/'onefile'/stem;inner=dist/stem
    assert set(shell.parent.iterdir())=={shell} and {p.name for p in public.iterdir()}=={'symbols','onefile'}
    pair=json.loads((kit/'pair.json').read_bytes());original_bytes=(kit/'original.json').read_bytes();embedded_bytes=(kit/'embedded.json').read_bytes()
    assert pair['sdk']=='10.0.403' and pair['entry']==stem and pair['schema']==2
    assert not (work/'payload').exists()
    assert pair['sha256']['original']==H(original_bytes) and pair['sha256']['embedded']==H(embedded_bytes) and pair['sha256']['onefile']==sha(shell)
    detached_name=pair['detached']['relative_path'];assert pair['detached']['role']=='unclassified_sidecar'
    debug_file=dist/detached_name;kit_debug=kit/'image'/P(detached_name).name
    assert sha(debug_file)==sha(kit_debug)==pair['sha256']['debug'] and sha(inner)==sha(kit/'image'/stem)==pair['sha256']['image']
    assert {p.name for p in kit.iterdir()}=={'image','Program.cs','original.json','embedded.json','pair.json'}
    assert {p.name for p in (kit/'image').iterdir()}=={stem,P(detached_name).name}
    image_header(inner,rid);image_header(shell,rid)
    assert launcher['actual_sdk_published_shell']=={'size':shell.stat().st_size,'sha256':sha(shell)}
    owners=product(dist,stem,[row['import']]);layout=application_layout(dist)
    assert layout.manifest.read_bytes()==original_bytes
    original_manifest=json.loads(original_bytes,object_pairs_hook=no_duplicate_keys)
    manifest=json.loads(embedded_bytes,object_pairs_hook=no_duplicate_keys)
    original_rows=original_manifest['artifacts'];removed=[a for a in original_rows if a['relative_path']==detached_name]
    assert removed==[pair['detached']]
    assert dict(original_manifest,artifacts=[a for a in original_rows if a['relative_path']!=detached_name])==manifest
    actual_files=check_artifacts(dist,original_rows,layout.relative_manifest,allow_omitted=True)
    assert not any(p.name=='cpython-provider.json' or 'libpython' in p.name.lower() or p.suffix in ('.py','.pyc') for p in actual_files.values())
    arch=actual_archive(compressed);expected,omitted=disk_nodes(dist)
    original_file_bytes=sum(x['size'] for x in expected.values() if x['kind']=='file')
    assert owners['standalone_bytes']==sum(p.stat().st_size for p in actual_files.values())==original_file_bytes
    original_debug=expected.pop(detached_name);assert original_debug['size']==debug_file.stat().st_size
    prior_manifest=expected[layout.relative_manifest]
    assert prior_manifest['sha256']==H(original_bytes)
    expected[layout.relative_manifest]=dict(prior_manifest,size=len(embedded_bytes),sha256=H(embedded_bytes))
    assert arch['entry']==stem and arch['nodes']==expected,(ident,set(arch['nodes'])^set(expected))
    assert original_file_bytes-original_debug['size']-len(original_bytes)+len(embedded_bytes)==arch['file_bytes']
    cbytes=compressed.read_bytes();outer=shell.read_bytes();start=outer.find(cbytes)
    assert start>=0 and outer.find(cbytes,start+1)==-1 and len(cbytes)==pack['payload']['size']
    outer_elf=elf(shell,(start,start+len(cbytes)));inner_elf=elf(inner)
    roles={a['relative_path']:a['role'] for a in manifest['artifacts']};roles[layout.relative_manifest]='artifact_manifest_self'
    node_rows=[];role_sizes=collections.Counter();source_bytes=0;asset_bytes=0
    for name,record in arch['nodes'].items():
        if record['kind']!='file':continue
        role=roles[name];role_sizes[role]+=record['size'];key=(record['size'],record['sha256'])
        srcmatch=src_hashes.get(key,[]);assets=[asset for asset,v in cargo_assets.items() if (v['size'],v['sha256'])==key]
        if srcmatch:source_bytes+=record['size']
        if assets:asset_bytes+=record['size']
        node_rows.append({'name':name,'role':role,**record,'original_package_content_matches':srcmatch,'cargo_asset_content_matches':assets})
    assert set(roles)=={v['name'] for v in node_rows} and sum(role_sizes.values())==arch['file_bytes']
    debug_elf=elf(kit_debug)
    assert inner_elf.get('GNU_build_id') and inner_elf['GNU_build_id']==debug_elf.get('GNU_build_id')==pair['elf']['build_id']
    assert re.fullmatch(r'[0-9a-f]{8}',pair['elf']['crc32']) and pair['elf']['debuglink']==P(detached_name).name
    assert inner_elf['debuglink']['name']==P(detached_name).name and (zlib.crc32(kit_debug.read_bytes())&0xffffffff)==inner_elf['debuglink']['crc32']==int(pair['elf']['crc32'],16)
    dbg={'name':detached_name,'role':pair['detached']['role'],'bytes':kit_debug.stat().st_size,'sha256':sha(kit_debug),'GNU_build_id':inner_elf['GNU_build_id'],'debuglink':inner_elf['debuglink'],'validated_same_debug_pair':True,'in_separate_retained_kit':True}
    inner_rsp,=list((work/(stem+'.build')).rglob('*.ilc.rsp'))
    inner_inputs=build_response(inner_rsp)
    rr,=[r for r in inner_inputs['references'] if r['basename']=='RyuPy.Runtime.dll'];assert rr['exists'] and rr['sha256']==runtime_sha
    assert not any('RyuPy.CPython' in r['basename'] for r in inner_inputs['references'])
    assert stem.encode()+b'.dll' in inner_rsp.read_bytes()
    actual_native_build_files=[]
    for p in sorted((work/(stem+'.build')).rglob('*')):
        if p.is_file() and (p.name.endswith(('.ilc.rsp','.link.rsp','.o','.a','.dbg')) or p.name==stem+'.dll'):
            actual_native_build_files.append({'path':str(p.relative_to(out)),'size':p.stat().st_size,'sha256':sha(p)})
    storage={'native_build_owned_tree':footprint(work/(stem+'.build')),'dist':footprint(dist),'onefile':footprint(shell.parent),'retained_symbol_kit':footprint(kit),'combined_public_detached_set':footprint(public)}
    record={'project':ident,'entry_sha':H(actual),'sdist_sha':archive_sha,'stdout_sha':H(ref.stdout),'stdout_bytes':len(ref.stdout),'shell_sha':sha(shell),'shell_bytes':len(outer),'compressed_payload_bytes':len(cbytes),'compressed_payload_sha':H(cbytes),'payload_offset':start,'non_payload_shell_bytes':len(outer)-len(cbytes),'raw_archive_bytes':arch['raw_bytes'],'raw_archive_sha':arch['raw_sha256'],'archive_metadata_bytes':arch['archive_metadata_bytes'],'raw_file_bytes':arch['file_bytes'],'archive_nodes':len(arch['nodes']),'archive_files':len(node_rows),'omitted_OS_sidecars':omitted,'inner_bytes':inner.stat().st_size,'inner_sha':sha(inner),'roles':dict(role_sizes),'decoded_files':node_rows,'original_package_content_bytes':source_bytes,'cargo_asset_content_bytes':asset_bytes,'manifest_scope':manifest['scope'],'manifest_schema':manifest['schema_version'],'compiled_module_count':len(owners['emitted']),'duplicate_uncompressed_files':duplicate_groups(arch['nodes']),'validated_inner_debug_pair':dbg,'outer_elf':outer_elf,'inner_elf':inner_elf,'outer_needed':native_link_needed(shell),'inner_needed':native_link_needed(inner),'actual_inner_ilc_inputs':inner_inputs,'actual_inner_build_files':actual_native_build_files,'pack_observation':pack,'launcher_observation':launcher,'storage_snapshot_not_peak':storage}
    moved=case/'moved';moved.mkdir();exe=moved/stem;shutil.copy2(shell,exe)
    kit_copy=case/'retained-symbols';shutil.copytree(kit,kit_copy)
    kit_inventory={p.relative_to(kit).as_posix():sha(p) for p in kit.rglob('*') if p.is_file()}
    assert {p.relative_to(kit_copy).as_posix():sha(p) for p in kit_copy.rglob('*') if p.is_file()}==kit_inventory
    record['retained_symbol_kit_bytes']=storage['retained_symbol_kit']['logical_file_bytes']
    record['complete_public_set_bytes']=storage['combined_public_detached_set']['logical_file_bytes']
    record['original_same_build_full_dist_file_bytes']=original_file_bytes
    defaults={'sortedcontainers':18002360,'tomli':17686968,'click':19452344,'pyfiglet':18686392}
    record['prior_independent_default_shell_bytes']=defaults[ident]
    record['independent_default_minus_detached_shell_bytes']=defaults[ident]-record['shell_bytes']
    shutil.rmtree(src);assert not src.exists() and list(moved.iterdir())==[exe]
    assert {p.relative_to(kit_copy).as_posix():sha(p) for p in kit_copy.rglob('*') if p.is_file()}==kit_inventory
    r=invoke([exe],cwd,dict(clean,PYTHONHOME='/absent',PYTHONPATH='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(case/'ld')),180)
    assert eq(r,ref),(ident,receipt(r),receipt(ref))
    ld=list(case.glob('ld.*'));assert len(ld)>=2 and all(p.stat().st_size>0 for p in ld)
    assert not any(re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',p.read_bytes(),re.I) for p in ld)
    assert not list((neutral/'tmp').iterdir())
    record['source_deleted_moved_native']=receipt(r);record['loader_process_count']=len(ld)
    assert sha(exe)==record['shell_sha'];results[ident]=record;dump(ident,record)
    print('SIZE_ACTUAL_SUMMARY',ident,json.dumps({k:record[k] for k in ('shell_bytes','compressed_payload_bytes','non_payload_shell_bytes','raw_archive_bytes','archive_metadata_bytes','raw_file_bytes','archive_files','inner_bytes','roles','original_package_content_bytes','cargo_asset_content_bytes','validated_inner_debug_pair','retained_symbol_kit_bytes','complete_public_set_bytes','original_same_build_full_dist_file_bytes','prior_independent_default_shell_bytes','independent_default_minus_detached_shell_bytes','loader_process_count')},ensure_ascii=False),flush=True)
    # Measured bytes only. The observer copy isn't part of production storage or distribution.
    compressed.unlink()
assert set(results)==set(selected)
common=collections.defaultdict(dict)
for name,row in results.items():
    for f in row['decoded_files']:
        if f['size']>0:common[f['size'],f['sha256']].setdefault(name,[]).append({'path':f['name'],'role':f['role']})
common_rows=[{'size':size,'sha256':h,'occurrences':entries} for (size,h),entries in common.items() if len(entries)==len(selected)]
summary={'projects':selected,'common_exact_content_files':common_rows,'common_exact_content_unique_bytes':sum(r['size'] for r in common_rows),'per_project':{k:{x:v[x] for x in ('shell_bytes','compressed_payload_bytes','non_payload_shell_bytes','raw_archive_bytes','archive_metadata_bytes','raw_file_bytes','inner_bytes','roles','validated_inner_debug_pair','original_package_content_bytes','cargo_asset_content_bytes','retained_symbol_kit_bytes','complete_public_set_bytes','original_same_build_full_dist_file_bytes','prior_independent_default_shell_bytes','independent_default_minus_detached_shell_bytes')}|{'duplicate_extra_logical_bytes':v['duplicate_uncompressed_files']['extra_logical_copy_bytes'],'launcher_ilc_response_count':len(v['launcher_observation']['responses']),'inner_ilc_reference_count':len(v['actual_inner_ilc_inputs']['references'])} for k,v in results.items()},'notes':'Exact measured file bytes/identity; joint Brotli stream has no per-file compressed attribution; IL refs are input bytes, not native code ownership; no timing/peak RSS/cache/other platform claims.'}
dump('overall',summary)
print('SIZE_COMMON_SUMMARY',json.dumps(summary,ensure_ascii=False),flush=True)
