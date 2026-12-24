"""Reference only: two already selected locked public distribution archives and prior own
manifest receipts. No package import, installation, extraction, build, or production parser proof."""
import base64,csv,hashlib,io,json,pathlib,re,stat,sys,tarfile,urllib.parse,urllib.request,zipfile,zlib
P=pathlib.Path
LIMIT=16*1024*1024;TOTAL=64*1024*1024;ROWS=4096;META=1024*1024
H=lambda b:hashlib.sha256(b).hexdigest()
root=P.cwd()
sorted_name='sortedcontainers';sorted_version='2.4.0'
_,_,sfile,sdigest,surl=next(line.split('\t') for line in (root/'tests/projects/lock.tsv').read_text(encoding='utf-8').splitlines() if line.startswith('sortedcontainers\t2.4.0\t'))
assert sdigest=='25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88' and sfile=='sortedcontainers-2.4.0.tar.gz'
wfile='pyfiglet-1.0.2-py3-none-any.whl';wdigest='889b351d79c99e50a3f619c8f8e6ffdb27fd8c939fc43ecbd7559bd57d5f93ea'
wurl='https://files.pythonhosted.org/packages/1a/03/bef6fff907e212d67a0003f8ea4819307bba91b2856074a0763dd483ccc4/'+wfile
specs={
 'sortedcontainers':('sdist',sorted_version,sfile,sdigest,surl,'sortedcontainers-2.4.0','sortedcontainers-2.4.0/PKG-INFO','sortedcontainers-2.4.0/LICENSE','1db7cae7fce6452e2e608e401a0f953e0133e4c2d75db69fb8ae851d2086f5b6',557),
 'pyfiglet':('wheel','1.0.2',wfile,wdigest,wurl,'pyfiglet-1.0.2.dist-info','pyfiglet-1.0.2.dist-info/METADATA','pyfiglet-1.0.2.dist-info/LICENSE','f38156bc6734858a1263372de28890460f23f1c6d1c0563e79867df182824a9d',1292)}
def portable(s):
    assert isinstance(s,str) and s and len(s.encode('utf-8'))<=4096 and s.isascii()
    assert not s.startswith('/') and not any(c in s for c in '\\:*?"<>|') and not any(ord(c)<32 or ord(c)==127 for c in s)
    for part in s.split('/'):
        assert part not in ('','.','..') and not part.endswith(('.', ' '))
        base=part.split('.')[0].upper()
        assert base not in ('CON','PRN','AUX','NUL','CONIN$','CONOUT$') and not re.fullmatch(r'(COM|LPT)[1-9]',base)
    return s
def download(url,sha):
    assert urllib.parse.urlparse(url).scheme=='https' and urllib.parse.urlparse(url).hostname=='files.pythonhosted.org'
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'RyuPy reference archive metadata proof'}),timeout=60) as f:
        assert urllib.parse.urlparse(f.geturl()).hostname=='files.pythonhosted.org'
        b=f.read(LIMIT+1)
    assert 0<len(b)<=LIMIT and H(b)==sha
    return b
def add_name(name,seen,casefold):
    name=portable(name);fold=name.lower()
    assert name not in seen and fold not in casefold,(name,'duplicate/casefold collision')
    seen.add(name);casefold.add(fold)
    return name
def tar_read(raw):
    z=zlib.decompressobj(16+zlib.MAX_WBITS)
    expanded=z.decompress(raw,TOTAL+1)
    assert len(expanded)<=TOTAL and z.eof and not z.unconsumed_tail and not z.unused_data
    members={};seen=set();fold=set();pax=set();types={};roots=set();declared=0;last=0
    with tarfile.open(fileobj=io.BytesIO(expanded),mode='r:') as t:
        items=t.getmembers();assert 0<len(items)<=ROWS
        for info in items:
            s=add_name(info.name,seen,fold);roots.add(s.split('/',1)[0]);pax.update(info.pax_headers)
            typ=info.type.decode('ascii','backslashreplace');types[typ]=types.get(typ,0)+1
            assert not info.linkname and (info.isdir() or info.isfile()) and not info.issparse(),s
            assert 0<=info.size<=LIMIT
            declared+=info.size;assert declared<=TOTAL
            last=max(last,info.offset_data+((info.size+511)//512)*512)
            if info.isfile():
                f=t.extractfile(info);assert f is not None
                with f:b=f.read(info.size+1)
                assert len(b)==info.size;members[s]=b
            else:assert info.size==0
        assert len(roots)==1 and last<=len(expanded) and not any(expanded[last:])
    return members,{'top_roots':sorted(roots),'pax_header_keys':sorted(pax),'entry_types':types,'compressed_B':len(raw),'expanded_B':len(expanded),'file_bytes':declared,'all_entries':len(seen),'regular_files':len(members),'reference_parser':'stdlib tarfile read-only, no extraction'}
def wheel_read(raw):
    members={};seen=set();fold=set();total=0;methods={};directory_count=0
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist();assert 0<len(infos)<=ROWS
        for info in infos:
            s=add_name(info.filename[:-1] if info.is_dir() else info.filename,seen,fold)
            mode=info.external_attr>>16
            assert not stat.S_ISLNK(mode) and ((not stat.S_IFMT(mode)) or stat.S_ISREG(mode) or (info.is_dir() and stat.S_ISDIR(mode)))
            assert not info.flag_bits&1 and info.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)
            assert 0<=info.file_size<=LIMIT
            if info.is_dir():
                directory_count+=1;assert info.file_size==0;continue
            total+=info.file_size;assert total<=TOTAL
            methods[str(info.compress_type)]=methods.get(str(info.compress_type),0)+1
            with z.open(info) as f:b=f.read(info.file_size+1)
            assert len(b)==info.file_size;members[s]=b
    record,=[p for p in members if p.endswith('.dist-info/RECORD')]
    r=members[record];assert len(r)<=META
    rows={}
    for row in csv.reader(io.StringIO(r.decode('utf-8'),newline='')):
        assert len(row)==3 and row[0] not in rows and portable(row[0])==row[0]
        rows[row[0]]=tuple(row[1:])
    assert set(rows)==set(members) and rows[record]==('','')
    for name,b in members.items():
        if name!=record:
            expected='sha256='+base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b'=').decode()
            assert rows[name]==(expected,str(len(b))),name
    return members,{'archive_B':len(raw),'file_bytes':total,'compression_methods':methods,'all_entries':len(seen),'directory_entries':directory_count,'regular_files':len(members),'record_sha256':H(r),'record_rows':len(rows),'reference_parser':'stdlib zipfile read-only, no extraction'}
def headers(data):
    assert 0<len(data)<=META
    text=data.decode('utf-8');out={};prev=None
    for line in text.splitlines():
        if not line:break
        if line.startswith((' ','\t')):
            assert prev is not None
            out[prev][-1]+='\n'+line
        else:
            k,sep,v=line.partition(':');assert sep and re.fullmatch('[A-Za-z0-9-]+',k)
            prev=k.lower();out.setdefault(prev,[]).append(v.strip())
    return out
def one(h,k):
    vals=h[k];assert len(vals)==1 and vals[0] and '\n' not in vals[0]
    return vals[0]
def notice_text(b):
    assert 0<len(b)<=META
    s=b.decode('utf-8')
    assert s.strip() and all(not c.isprintable() and c in '\t\r\n' or c.isprintable() for c in s)
def resolved_notice(fmt,meta,members,namespace,explicit):
    version=tuple(int(x) for x in one(meta,'metadata-version').split('.'));modern=version>=(2,4)
    declarations=meta.get('license-file',[])
    assert len(declarations)<=128 and len(set(declarations))==len(declarations)
    selected={}
    if declarations:
        for declaration in declarations:
            portable(declaration)
            if fmt=='sdist':candidates={namespace+'/'+declaration}
            else:
                candidates={namespace+'/licenses/'+declaration}
                if not modern:candidates|={namespace+'/'+declaration,namespace+'/'+declaration.rsplit('/',1)[-1]}
            found=candidates&set(members);assert len(found)==1,(declaration,sorted(found),sorted(candidates))
            key=next(iter(found));assert key not in selected
            selected[key]={'selection':'metadata_declared_modern' if modern else 'legacy_declared_unique','raw_declaration':declaration}
    else:
        # This list is explicitly selected by the test caller and pinned to exact known member/hash.
        # It is NOT a file-name heuristic or authority obtained from archive inventory.
        for key,digest in explicit:
            portable(key);assert key in members and key not in selected and H(members[key])==digest
            selected[key]={'selection':'legacy_explicit_original_member','raw_declaration':None}
    assert selected and len(selected)<=128
    for k,item in selected.items():
        b=members[k];notice_text(b);item.update({'size':len(b),'sha256':H(b)})
    return selected
archives={};reports={}
for name,(fmt,ver,file,sha,url,namespace,metapath,notice,notice_sha,notice_size) in specs.items():
    archive=download(url,sha)
    members,inventory=tar_read(archive) if fmt=='sdist' else wheel_read(archive)
    if fmt=='sdist':assert inventory['top_roots']==[namespace]
    assert metapath in members and notice in members
    meta=headers(members[metapath])
    assert re.sub(r'[-_.]+','-',one(meta,'name')).lower()==name and one(meta,'version')==ver
    selected=resolved_notice(fmt,meta,members,namespace,[(notice,notice_sha)])
    assert selected.get(notice,{}).get('sha256')==notice_sha and selected[notice]['size']==notice_size
    optional_metadata={k:meta[k] for k in ('license','license-expression','license-file') if k in meta}
    exported=None
    if fmt=='sdist':
        found=[k for k in members if '/'+name+'.egg-info/SOURCES.txt' in k]
        if len(found)==1:
            lines=members[found[0]].decode('utf-8').splitlines()
            exported={'record_path':found[0],'sha256':H(members[found[0]]),'rows':len(lines),'unique':len(lines)==len(set(lines)),'explicit_notice_listed':notice.removeprefix(namespace+'/') in lines,'not_authority':True}
    # Real source member candidates are based on original member paths and actual prior emitted logical paths,
    # not distribution-name guessing. Neither archive alone nor old empty compile SHA proves actual source bytes.
    relative={k.removeprefix(namespace+'/') if fmt=='sdist' else k:k for k in members if k.endswith('.py')}
    reports[name]={'format':fmt,'archive_name':file,'archive_sha256':sha,'actual_metadata_member':metapath,'metadata_sha256':H(members[metapath]),'metadata_version':one(meta,'metadata-version'),'actual_name':one(meta,'name'),'actual_version':one(meta,'version'),'license_headers':optional_metadata,'notice_members':selected,'inventory':inventory,'legacy_exported_inventory':exported,'regular_python_member_count':len(relative)}
    archives[name]={'members':members,'source_candidates':relative,'notice':selected}
    print('NOTICE_REFERENCE_ARCHIVE',json.dumps(reports[name],ensure_ascii=False,sort_keys=True),flush=True)
# Conservative reference policy controls, not actual compiler tests: modern no flattening,
# legacy unique exact location, duplicate declarations/ambiguous owner never grant authority.
def rejects(fn):
    try:fn()
    except (AssertionError,KeyError,ValueError):return True
    return False
text=b'actual text notice\n';meta={'metadata-version':['2.4'],'license-file':['a/LICENSE']}
assert 'x.dist-info/licenses/a/LICENSE' in resolved_notice('wheel',meta,{'x.dist-info/licenses/a/LICENSE':text},'x.dist-info',[])
assert rejects(lambda:resolved_notice('wheel',meta,{'x.dist-info/LICENSE':text},'x.dist-info',[]))
meta2={'metadata-version':['2.2'],'license-file':['a/LICENSE']}
assert 'x.dist-info/LICENSE' in resolved_notice('wheel',meta2,{'x.dist-info/LICENSE':text},'x.dist-info',[])
assert rejects(lambda:resolved_notice('wheel',meta2,{'x.dist-info/LICENSE':text,'x.dist-info/licenses/a/LICENSE':text},'x.dist-info',[]))
assert rejects(lambda:resolved_notice('wheel',{'metadata-version':['2.2'],'license-file':['a/LICENSE','b/LICENSE']},{'x.dist-info/LICENSE':text},'x.dist-info',[]))
assert rejects(lambda:resolved_notice('wheel',{'metadata-version':['2.1']},{'x.dist-info/LICENSE':text},'x.dist-info',[]))
def unique_owner(path,index):
    matches=[(k,v[path]) for k,v in index.items() if path in v]
    assert len(matches)<=1,(path,matches)
    return matches[0] if matches else None
assert rejects(lambda:unique_owner('pkg/__init__.py',{'a':{'pkg/__init__.py':'a/pkg/__init__.py'},'b':{'pkg/__init__.py':'b/pkg/__init__.py'}}))
print('NOTICE_REFERENCE_POLICY_CONTROLS_PASS no production proof',flush=True)
# Only old own exact manifests/notice inventory, from original physically verified product.
roots={'sortedcontainers':P.Path(sys.argv[1]),'pyfiglet':P.Path(sys.argv[2])}
labels={'sortedcontainers':['sortedcontainers-direct','sortedcontainers-onefile'],'pyfiglet':['figlet-direct','figlet-legacy-onefile']}
index={k:a['source_candidates'] for k,a in archives.items()}
for name,folder in roots.items():
    for label in labels[name]:
        rep=json.loads((folder/(label+'-final.json')).read_bytes())
        assert rep['semantic_pass'] and not rep['delivery_pass'] and rep['after_inventory_unchanged']
        m=rep['manifest'];assert m['target']['rid']=='osx-arm64' and m['toolchain']['sdk_version']=='10.0.404'
        byid={r['id']:r for r in m['modules']}
        assert len(byid)==len(m['modules'])
        sources=[];unassigned=[]
        for s in m['sources']:
            i=s['module_id'];assert i in byid and byid[i]['name']==s['module_name']
            logical=s['logical_source']
            if not logical.startswith('modules/'):unassigned.append({'id':i,'logical_source':logical,'module':s['module_name'],'reason':'entry or non-distribution logical namespace'});continue
            key=portable(logical.removeprefix('modules/'));owner=unique_owner(key,index)
            if owner is None:
                unassigned.append({'id':i,'logical_source':logical,'module':s['module_name'],'reason':'not claimed by either explicit original archive'});continue
            dist,member=owner;assert dist==name,(label,s,owner)
            b=archives[dist]['members'][member]
            compiled_sha=s['compiled_text_sha256']
            if compiled_sha:assert compiled_sha==H(b)
            sources.append({'id':i,'module':s['module_name'],'logical_source':logical,'actual_emitted_init':byid[i]['init'],'unique_candidate_original_distribution':dist,'archive_member':member,'original_member_sha256':H(b),'original_member_B':len(b),'prior_compiled_text_sha256':compiled_sha,'compiled_bytes_independently_bound':bool(compiled_sha)})
        assert sources and len(sources)+len(unassigned)==len(m['sources'])
        missing=rep['package_license_evidence'];assert missing and all(not x['present'] and not x['actual_dist_matching_files'] for x in missing.values())
        for item in missing.values():assert not any(x['sha256']==item['sha256'] and x['size']==item['size'] for x in rep['inventory'].values())
        item={'actual_old_product':'a17ec89c90b91d9bec7f236b732838fd93273b20','label':label,'actual_managed_inputs':rep['ilc']['actual_inputs'],'actual_emitted_sources':len(m['sources']),'source_member_candidates':sources,'unassigned':unassigned,'notice_missing_actual':missing,'archive_member_mapping_not_emitted_byte_ownership_proof':True,'no_application_execution':True}
        print('NOTICE_REFERENCE_PRIOR_EMITTED_MAPPING',json.dumps(item,ensure_ascii=False,sort_keys=True),flush=True)
print('NOTICE_REFERENCE_FINISHED no new production parser or deployment authority',flush=True)
