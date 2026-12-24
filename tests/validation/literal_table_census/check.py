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
top=P(os.environ['WORKROOT'])/'repr';top.mkdir();cli=root/'target/release'/('ryupy.exe' if win else 'ryupy')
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


# Actual linked observer output is from the same CLI invocation and emitted bytes used by ILC.
receipts=top.parent/'receipts';receipts.mkdir(exist_ok=True);harness=P(__file__).resolve().parent
def dump(name,value):(receipts/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def build_reader():
    ts=top/'ReadIL';ts.mkdir()
    (ts/'Program.cs').write_bytes((harness/'ReadIL.cs').read_bytes())
    (ts/'ReadIL.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType><ImplicitUsings>enable</ImplicitUsings><Nullable>enable</Nullable></PropertyGroup></Project>')
    r=invoke(['dotnet','build','-c','Release','-o','bin-out'],ts,env,300)
    assert r.returncode==0,(receipt(r),r.stdout.decode('utf-8','replace')[-4000:])
    return ts/'bin-out/ReadIL'
reader=build_reader()
def locked_sdists(ids,src):
    selected=[next(row for row in rows if row['id']==ident) for ident in ids]
    expected={'wcwidth':('0.2.13','72ea0c06399eb286d978fdedb6923a9eb47e1c486ce63e9b4e64fc18303972b5'),'sortedcontainers':('2.4.0','25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88'),'binaryornot':('0.4.4','359501dfc9d40632edc9fac890e19542db1a287bbcfa58175b66658392018061'),'chardet':('5.2.0','1b3b6ff479a8c414bc3fa2c0852995695c4a026dcd6d0633b2dd092ca39c1cf7')}
    locked=src/'locked';(locked/'_dist').mkdir(parents=True)
    for row in selected:
        name,ver=row['pypi'],row['version'];filename,digest,url=lock[name,ver]
        assert (ver,digest)==expected[name] and filename.endswith('.tar.gz') and urlparse(url).hostname=='files.pythonhosted.org'
        print('ACTUAL_LOCKED_SOURCE',name,ver,digest,flush=True)
        archive=locked/'_dist'/filename;assert fetch_projects.download(url,archive)==digest
        fetch_projects.extract(archive,locked/f'{name}-{ver}')
    audit_sources(root,locked,selected)
    return source_dirs(selected,locked)

# Fixed actual data and original package inputs. No source hooks, repeated loops for load scaling,
# or changing the corpus based on a native outcome.
assert invoke(['git','rev-parse','HEAD'],root,env,30).stdout.strip().decode()=='72aa23da344f6bd08b9663d7e0ab9a41af8a050b'
assert invoke(['git','rev-parse','HEAD^{tree}'],root,env,30).stdout.strip().decode()=='63eae2d82557fdced51babdcb36d82a52eae8639'
tracked=invoke(['git','status','--porcelain','--untracked-files=no'],root,env,30).stdout.decode().splitlines()
assert tracked==[' M crates/ryupy-driver/src/lib.rs'],tracked
payload,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
decl,=[x for x in payload.read_text(encoding='utf-8').splitlines() if x.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
embedded_path=json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),'))
embedded=P(embedded_path)
assert embedded.resolve()==(payload.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve() and embedded.is_file()
runtime_sha=H(embedded.read_bytes())
stock_runtime='d2f9ad9938c6860e2b6fbf7b5f1cd068bf52e850d2b243bb682d92ffa003f6c7'
assert runtime_sha==stock_runtime,runtime_sha
print('ACTUAL_STOCK_RUNTIME_IDENTITY',runtime_sha,flush=True)

# Official exact own prior census artifact, read-only: no rerun or execution of BinaryOrNot.
prior_read_failure=None
if not os.environ.get('PREVIOUS_REPR_DIR'):
    prior_read_failure='OFFICIAL_OWN_ARTIFACT_READ_UNAVAILABLE'
    print('PRIOR_BINARYORNOT_READ_UNAVAILABLE',flush=True)
else:
    try:
        prior=P(os.environ['PREVIOUS_REPR_DIR'])/'binaryornot-full-wheel-classification-actual'
        original_observed=prior/'emitted-actual.dll'
        assert H(original_observed.read_bytes())=='078b806111e4281a270f14c98a51c1f25c49569f1a99dadfb066b0b453d04612'
        oldmeta=json.loads((prior/'actual-il-summary.json').read_bytes());assert oldmeta['assembly_sha256']==H(original_observed.read_bytes()) and H((prior/'actual-moved.out').read_bytes())=='7f408386a36b8c8924595c977ae2fdc777c63b6e7d87bc59f7a4160a1b3a766d'
        old_audit=top/'prior-read';old_audit.mkdir()
        r=invoke([reader,original_observed,old_audit/'actual-il.tsv',old_audit/'actual-il-summary.json'],top,env,300);assert r.returncode==0 and not r.stdout and not r.stderr,receipt(r)
        newmeta=json.loads((old_audit/'actual-il-summary.json').read_bytes())
        for k in oldmeta:assert oldmeta[k]==newmeta[k],k
        shutil.copy2(old_audit/'actual-il-summary.json',receipts/'binaryornot-read-only-actual-il-summary.json')
        pr=invoke([sys.executable,'-B',harness/'literal_tree.py',prior/'linked-mir.txt',old_audit/'actual-il-summary.json',receipts/'binaryornot-read-only-literal-tree.json'],top,env,300)
        print(pr.stdout.decode('utf-8','replace'),flush=True);assert pr.returncode==0,receipt(pr)
    except Exception as exc:
        import traceback;traceback.print_exc();prior_read_failure=str(exc);print('PRIOR_BINARYORNOT_READ_OR_PARSER_HOLD',prior_read_failure,flush=True)
# One separate unchanged real original wcwidth startup/public entry.
row,=[v for v in rows if v['id']=='wcwidth']
entry_path=root/'tests/projects'/row['entry']
assert invoke(['git','hash-object',entry_path],root,env,30).stdout.strip().decode()=='dc573c1c482e6e726caa03f7ee320fc507741530'
entries={'wcwidth-original-startup-api':entry_path.read_text(encoding='utf-8')}
results={};frontiers=[]
for ident,entrytext in entries.items():
    stage='prepare';case=top/ident;case.mkdir();src=case/'src';src.mkdir();cwd=case/'data';cwd.mkdir();neutral=case/'neutral';neutral.mkdir();clean=worker_env(neutral,False)
    audit=receipts/(ident+'-actual');audit.mkdir()
    try:
        assert ident=='wcwidth-original-startup-api'
        incs=locked_sdists(['wcwidth'],src)
        entry=src/'entry.py';entry.write_bytes(entrytext.encode())
        stage='dual CP original full oracle'
        refs={ver:invoke([p,'-SB',entry],cwd,dict(clean,PYTHONPATH=os.pathsep.join(map(str,incs))),900) for ver,p in cpbins.items()}
        print('ACTUAL_REPR_CP',ident,{v:receipt(r) for v,r in refs.items()},flush=True)
        for ver,r in refs.items():(audit/('CP-'+ver+'.out')).write_bytes(r.stdout);(audit/('CP-'+ver+'.err')).write_bytes(r.stderr)
        assert eq(*refs.values()) and all(r.returncode==0 and r.stdout and not r.stderr for r in refs.values())
        oracle=(0,refs['3.12.13'].stdout,b'')
        assert oracle[1]==b'3 4 2\n1\n'
        stage='actual NativeAOT CLI final linked MIR/IL capture'
        out=src/'aot'
        args=[cli,'--native','build',entry,'-o',out,*[x for p in incs for x in ('-I',p)],'--aot']
        built=invoke(args,src,dict(env,RYUPY_REPR_AUDIT_DIR=str(audit)),1200)
        print('ACTUAL_REPR_BUILD',ident,receipt(built),flush=True);assert built.returncode==0
        dist=out/'entry.dist';exe=dist/'entry';assert exe.is_file()
        image_header(exe,rid)
        assert not any(p.name=='cpython-provider.json' or p.name.lower().startswith(('libpython','ryupy.cpython')) or p.suffix in ('.py','.pyc','.pyd') for p in dist.rglob('*'))
        rsp,=out.rglob('*.ilc.rsp');runtime_paths=[];main_paths=[]
        for line in rsp.read_text(encoding='utf-8-sig').splitlines():
            raw=line.strip()
            value=raw[3:] if raw.startswith('-r:') else raw
            p=P(value.strip('"'))
            if p.name=='RyuPy.Runtime.dll' and raw.startswith('-r:'):runtime_paths.append(p)
            if p.name=='entry.dll' and p.is_file():main_paths.append(p)
        shutil.copy2(rsp,audit/'actual-input.ilc.rsp')
        runtime,=runtime_paths
        assert H(runtime.read_bytes())==runtime_sha
        observed=audit/'emitted-actual.dll'
        assert observed.is_file() and (audit/'linked-mir.txt').stat().st_size>0
        assert main_paths and all(p.read_bytes()==observed.read_bytes() for p in main_paths),{'resolved':[(str(p),H(p.read_bytes())) for p in main_paths],'actual':H(observed.read_bytes()),'rsp_lines':[q for q in rsp.read_text(encoding='utf-8-sig').splitlines() if 'entry.dll' in q]}
        move=case/'moved';shutil.copytree(dist,move);aot=move/'entry'
        physical_sha=H(exe.read_bytes());assert H(aot.read_bytes())==physical_sha
        dist_files={str(p.relative_to(move)):{'bytes':p.stat().st_size,'sha':H(p.read_bytes())} for p in sorted(move.rglob('*')) if p.is_file()}
        dump('wcwidth-actual-dist-inventory',dist_files)
        shutil.rmtree(src);assert not src.exists()
        stage='actual source removed relocation and loader proof'
        aot_env=dict(clean,PYTHONHOME='/absent',DOTNET_ROOT='/absent')
        r=invoke([aot],cwd,aot_env,900)
        assert (r.returncode,r.stdout,r.stderr)==oracle,receipt(r)
        (audit/'actual-moved.out').write_bytes(r.stdout);(audit/'actual-moved.err').write_bytes(r.stderr)
        l=invoke([aot],cwd,dict(aot_env,LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(case/'ld')),900)
        assert (l.returncode,l.stdout,l.stderr)==oracle
        ld=list(case.glob('ld.*'));assert ld and all(p.stat().st_size>0 for p in ld)
        assert not any(re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',p.read_bytes(),re.I) for p in ld)
        for i,p in enumerate(ld):shutil.copy2(p,audit/f'actual-loader-{i}.txt')
        stage='actual cumulative allocation on original source-free moved artifact'
        alloc=[]
        for i in range(3):
            st=audit/f'alloc-{i}.json';r=invoke([aot],cwd,dict(aot_env,RYUPY_STATS=str(st)),900)
            assert (r.returncode,r.stdout,r.stderr)==oracle and st.is_file(),receipt(r)
            d=json.loads(st.read_bytes());v=d['alloc_bytes'];assert type(v) in (int,float) and int(v)==v and 0<v<2**53 and d['jit_methods']==0
            alloc.append(int(v))
        stage='actual emitted CLR IL and MIR use census'
        parsed=invoke([reader,observed,audit/'actual-il.tsv',audit/'actual-il-summary.json'],top,env,300)
        assert parsed.returncode==0 and not parsed.stdout and not parsed.stderr,(receipt(parsed),parsed.stdout[-2000:])
        il=json.loads((audit/'actual-il-summary.json').read_bytes());assert il['assembly_sha256']==H(observed.read_bytes())
        mir=(audit/'linked-mir.txt').read_text()
        counts={}
        for line in mir.splitlines():
            if line.startswith('REP_COUNT '):
                k,v=line.removeprefix('REP_COUNT ').split('\t');assert k not in counts;counts[k]=int(v)
        assert counts
        functions={};candidate_rows=[]
        for line in mir.splitlines():
            if line.startswith('FN '):
                m=re.match(r'FN (\S+) owner=.*? codegen="([^"]+)" file=',line)
                if m:functions[m[1]]=m[2]
            elif line.startswith('REP_SITE ') and line.endswith(('strict-adjacent-box-unbox-shape','adjacent-literal-unpack-shape-only')):
                candidate_rows.append(line)
        matched=[]
        for line in candidate_rows:
            fid=line.split()[1];name=functions.get(fid)
            method=[m for m in il['methods'] if m['name']==name]
            matched.append({'actual_mir_site':line,'codegen_name':name,'matching_actual_il_methods':method,'physical_candidate_not_proven':True})
        res={'entry_sha':H(entrytext.encode()),'oracle_B':len(oracle[1]),'oracle_sha':H(oracle[1]),'source_removed':True,'loader_no_cpython_or_coreclr':True,
            'actual_native_sha':physical_sha,'runtime_sha':runtime_sha,'actual_ilc_assembly_sha':il['assembly_sha256'],
            'mir_counts':counts,'il_counts':{k:v for k,v in il.items() if k!='methods'},'candidate_shapes':matched,
            'static_sites_not_execution_or_allocation_bytes':True,'product_optimization':False}
        res['actual_native_exe_B']=aot.stat().st_size;res['actual_complete_dist_B']=sum(v['bytes'] for v in dist_files.values());res['actual_cumulative_managed_alloc_B']=alloc
        results[ident]=res;dump(ident,res)
        pr=invoke([sys.executable,'-B',harness/'literal_tree.py',audit/'linked-mir.txt',audit/'actual-il-summary.json',receipts/'wcwidth-actual-literal-tree.json'],top,env,300)
        print(pr.stdout.decode('utf-8','replace'),flush=True);assert pr.returncode==0,receipt(pr)
        print('ACTUAL_REPR_EVIDENCE',ident,json.dumps(res,sort_keys=True),flush=True)
    except Exception as exc:
        import traceback;traceback.print_exc();frontiers.append({'ident':ident,'stage':stage,'error':str(exc)});print('ACTUAL_REPR_FRONTIER',ident,stage,str(exc),flush=True)
dump('summary',{'prior_read_failure':prior_read_failure,'complete':sorted(results),'frontiers':frontiers,'product_optimization':False,'static_shapes_only':True,'no_timing_or_RSS':True})
assert len(results)==1 and not frontiers and prior_read_failure is None,(frontiers,prior_read_failure)
