# 真实全程序既有整数装箱成本诊断；不作为优化收益、RSS 或时间。
import hashlib,json,os,pathlib,re,shutil,statistics,subprocess as sp,sys,tempfile,tomllib
from types import SimpleNamespace
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests'))
from run_projects_onefile import audit_sources,load_inputs,source_dirs,verified_native
_,projects=load_inputs(root);pkgs=root/'third_party/projects';scratch=P(os.environ['RUNNER_TEMP'])/'hot-object-holdout';scratch.mkdir()
cli=root/'target/release/ryupy'; harness=P(__file__).resolve().parent
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','DOTNET_EventPipe','DOTNET_EnableEventPipe'))}
def run(cmd,cwd= None,e=None,oracle=None,timeout=360):
    r=sp.run(cmd,cwd=cwd or root,env=e or env,capture_output=True,timeout=timeout)
    if oracle is None: assert r.returncode==0,(cmd,r.stdout[-1500:],r.stderr[-1900:])
    else: assert (r.returncode,r.stdout,r.stderr)==oracle,(cmd,r.returncode,len(r.stdout),r.stdout[:120],r.stderr[-1500:],len(oracle[1]),oracle[1][:120])
    return r
sha=lambda b:hashlib.sha256(b).hexdigest()
import io,urllib.request,zipfile
from urllib.parse import urlparse
file='matplotlib-3.9.4-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl';whash='173ac3748acaac21afcc3fa1633924609ba1b87749006bc25051c52c422a5d00'
with urllib.request.urlopen('https://pypi.org/pypi/matplotlib/3.9.4/json',timeout=35) as f:meta=json.load(f)
asset,=[r for r in meta['urls'] if r['filename']==file]; assert asset['digests']['sha256']==whash and 8_000_000<asset['size']<9_000_000 and urlparse(asset['url']).hostname=='files.pythonhosted.org'
with urllib.request.urlopen(asset['url'],timeout=55) as f:raw=f.read(asset['size']+1)
assert len(raw)==asset['size'] and sha(raw)==whash
case=scratch/'binary-corpus';case.mkdir();cwd=case/'input';cwd.mkdir();source=case/'source';source.mkdir()
from collections import Counter
items=[];ext=Counter();n=0
with zipfile.ZipFile(io.BytesIO(raw)) as zf:
    infos=sorted((x for x in zf.infolist() if not x.is_dir()),key=lambda q:q.filename)
    assert 300<len(infos)<3000 and len({x.filename for x in infos})==len(infos) and sum(x.file_size for x in infos)<100_000_000
    for i,it in enumerate(infos):
        name=it.filename;pp=pathlib.PurePosixPath(name);assert not pp.is_absolute() and '..' not in pp.parts and not any(c in name for c in ('\t','\n','\\','\0'))
        # 保留名称和扩展名语义，但打散包结构，关闭语料的模块导入可能；不安装、不执行 wheel。
        dest=cwd/'files'/str(i)/pp.name;dest.parent.mkdir(parents=True);d=zf.read(it);assert len(d)==it.file_size
        dest.write_bytes(d);ext[pp.suffix.lower()]+=1;n+=len(d);items.append((name,str(dest.relative_to(cwd))))
assert ext['.so']>=2 and ext['.ttf']>=2 and ext['.png']>=2 and ext['.py']>=100,ext
manifest=''.join(name+'\t'+loc+'\n' for name,loc in items).encode();(cwd/'files.tsv').write_bytes(manifest)
print('ENCODING_CORPUS_WHEEL',file,whash,'all-members',len(items),'logical',n,'manifest',sha(manifest),dict(ext.most_common(12)),flush=True)
assert len(items)==588 and n==20952015 and sha(manifest)=='286d19ad00b4a632c43a2490dfad3ba5385e440a84ca2d8b121b25eca96719db'
corpus=cwd
labels=["box","normalize","neg","abs","floordiv","mod","and","or","xor","invert","shl","shr","range","enumerate","bytesiter","bytearrayiter","bytesitem","bytearrayitem"]
for ident,fixture,expected_B in [('sortedcontainers','sorted_events.py',20164928),('chardet','encoding_fingerprints.py',483035056)]:
    case=scratch/ident;case.mkdir();src=case/'source';src.mkdir();entry=src/'entry.py'
    if ident=='chardet':cwd=corpus
    else:cwd=case/'empty';cwd.mkdir()
    row=next(r for r in projects if r['id']==ident)
    locked=src/'locked';(locked/'_dist').mkdir(parents=True);pack=f"{row['pypi']}-{row['version']}";archive=pack+'.tar.gz';shutil.copytree(pkgs/pack,locked/pack);shutil.copy2(pkgs/'_dist'/archive,locked/'_dist'/archive);audit_sources(root,locked,[row]);incs=source_dirs([row],locked);entry.write_bytes((harness/fixture).read_bytes())
    args=[v for inc in incs for v in ('-I',str(inc))];cp=run([sys.executable,'-BS',entry],cwd,dict(env,PYTHONPATH=os.pathsep.join(incs)));oracle=(0,cp.stdout,cp.stderr);assert cp.stdout and not cp.stderr
    if ident=='sortedcontainers':
        ref={i*131%4096:i for i in range(4096)}
        for t in range(1000,1010):del ref[t]
        times=sorted(ref);vals=sorted(ref.values());expect=(f'{len(ref)} {len(ref)} {len(ref)}\n{times[1990]} {times[1991]} {times[2990]}\n{vals[0]} {vals[-1]}\n{sum(vals)}\n').encode();assert cp.stdout==expect
    else:assert len(cp.stdout)==56519 and len(cp.stdout.splitlines())==588 and sha(cp.stdout).startswith('6f379d6561')
    print('BOX_ORACLE',ident,sha(entry.read_bytes()),sha(cp.stdout),len(cp.stdout),flush=True)
    targets={}
    for mode in ('jit','aot'):
        output=src/mode;cmd=[cli,'--native','build',entry,'-o',output,*args,*(['--aot'] if mode=='aot' else [])]
        build=sp.run(cmd,cwd=cwd,env=env,capture_output=True,timeout=420)
        assert build.returncode==0,(ident,mode,build.stderr[-4000:])
        dist=output/'entry.dist' if mode=='aot' else output;exe=verified_native(output,SimpleNamespace(name='entry'),build.stderr) if mode=='aot' else dist/'entry'
        assert exe.read_bytes()[:4]==b'\x7fELF' and not any(p.name=='cpython-provider.json' or p.name.startswith('libpython') for p in dist.rglob('*'))
        if mode=='aot':assert any(b'RyuPy.Runtime.dll' in f.read_bytes() and b'entry.dll' in f.read_bytes() for f in output.rglob('*.ilc.rsp'))
        moved=case/('moved-'+mode);shutil.copytree(dist,moved);targets[mode]=moved/exe.relative_to(dist)
    shutil.rmtree(src);assert not src.exists()
    for mode,target in targets.items():
        clean={'PATH':'','LC_ALL':'C.UTF-8','TMPDIR':str(cwd),'HOME':str(cwd)}
        if mode=='jit':clean['DOTNET_ROOT']=str(P(shutil.which('dotnet')).resolve().parent)
        full=[];sets=[]
        for i in range(3):
            stat=case/f'whole-{mode}-{i}';box=case/f'box-{mode}-{i}'
            run([target],cwd,dict(clean,RYUPY_STATS=str(stat),RYUPY_TEST_BOX_PROVENANCE=str(box)),oracle,timeout=420)
            d=json.loads(stat.read_bytes());assert d['alloc_bytes']>0 and (d['jit_methods']==0 if mode=='aot' else d['jit_methods']>0)
            v=list(map(int,box.read_text().split(',')));assert len(v)==74 and v[-1]==0 and all(x>=0 for x in v)
            assert all(v[i+1]==24*v[i] for i in range(1,73,2)),(ident,mode,v)
            full.append(d['alloc_bytes']);sets.append(v)
        assert sets[0]==sets[1]==sets[2],(ident,mode,sets)
        x=sets[0];info=dict(id=ident,mode=mode,app=sha(target.read_bytes()),cp=sha(cp.stdout),whole=full,cached=x[0],sites={name:x[1+j*4:5+j*4] for j,name in enumerate(labels)},stock_AOT_B=expected_B,comparable=(mode=='aot' and all(abs(val/expected_B-1)<.01 for val in full)))
        print('BOX_LIFETIME',json.dumps(info,sort_keys=True),flush=True)
