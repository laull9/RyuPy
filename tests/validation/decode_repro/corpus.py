# 真实数据执行期分配：GC tick 类型是采样线索，绝不作为精确字节、寿命或速度。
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
print('CORPUS_WHEEL',file,whash,'all-members',len(items),'logical',n,'manifest',sha(manifest),dict(ext.most_common(12)),flush=True)
row=next(v for v in projects if v['id']=='binaryornot');dep=next(v for v in projects if v['id']=='chardet');locked=source/'locked';(locked/'_dist').mkdir(parents=True)
for r in [row,dep]:
    pack=f"{r['pypi']}-{r['version']}";archive=pack+'.tar.gz';shutil.copytree(pkgs/pack,locked/pack);shutil.copy2(pkgs/'_dist'/archive,locked/'_dist'/archive)
audit_sources(root,locked,[row,dep]);incs=source_dirs([row,dep],locked);args=[a for inc in incs for a in ('-I',str(inc))]
entry=source/'entry.py';entry.write_bytes((harness/'binary_driver.py').read_bytes())
answers=[]
for cpbin in [sys.executable,str(P(os.environ['RUNNER_TEMP'])/'cp39/bin/python')]:
    r=run([cpbin,'-BS',entry],cwd,dict(env,PYTHONPATH=os.pathsep.join(incs)));assert not r.stderr;answers.append(r.stdout)
assert answers[0]==answers[1];oracle=(0,answers[0],b'')
class CPResult: stdout=answers[0]
cp=CPResult
members=cp.stdout.decode().splitlines();assert len(members)==len(items);truth=Counter()
for (name,_),r in zip(items,members):
    label=r.removeprefix(name+' '); assert label in ('True','False'),(name,r);truth[label]+=1
assert truth['True']>=10 and truth['False']>=100,truth
print('CORPUS_ORACLE',sha(entry.read_bytes()),sha(cp.stdout),len(cp.stdout),dict(truth),flush=True)
targets={};digests={}
for mode in ('jit','onefile'):
    out=source/mode;built=run([cli,'--native','build',entry,'-o',out,*args,*(['--onefile'] if mode=='onefile' else [])],cwd)
    if mode=='jit':
        moved=case/'moved-jit';shutil.copytree(out,moved);targets['jit']=moved/'entry';digests['rt_jit']=sha((moved/'internal/RyuPy.Runtime.dll').read_bytes())
    else:
        shell=verified_native(out,SimpleNamespace(name='entry'),built.stderr,mode='onefile');assert shell.relative_to(out)==P('entry.onefile/entry')
        native=verified_native(out,SimpleNamespace(name='entry'),built.stderr);dist=out/'entry.dist';assert not any(p.name=='cpython-provider.json' or p.name.startswith('libpython') for p in dist.rglob('*'))
        assert any(b'RyuPy.Runtime.dll' in f.read_bytes() and b'entry.dll' in f.read_bytes() for f in out.rglob('*.ilc.rsp'))
        moved=case/'moved-aot';shutil.copytree(dist,moved);targets['aot']=moved/native.relative_to(dist)
        shellonly=case/'only-onefile';shellonly.mkdir();targets['onefile']=shellonly/'entry';shutil.copy2(shell,targets['onefile']);assert list(shellonly.iterdir())==[targets['onefile']]
shutil.rmtree(source);assert not source.exists()
reds=[]
for mode,target in targets.items():
    clean={'PATH':'','HOME':str(cwd),'TMPDIR':str(cwd),'LC_ALL':'C.UTF-8'}
    if mode=='jit':clean['DOTNET_ROOT']=str(P(shutil.which('dotnet')).resolve().parent)
    assert target.read_bytes()[:4]==b'\x7fELF';digests[mode]=sha(target.read_bytes())
    x=sp.run([target],cwd=cwd,env=clean,capture_output=True,timeout=420)
    if (x.returncode,x.stdout,x.stderr)==oracle:print('CORPUS_ALL_ACCEPTED',mode,len(members),sha(cp.stdout),len(cp.stdout),dict(truth),flush=True);continue
    actual=x.stdout.decode(errors='replace').splitlines();idx=next((i for i,(a,b) in enumerate(zip(members,actual)) if a!=b),min(len(members),len(actual)))
    reds.append(mode);print('CORPUS_NEXT_FRONTIER',mode,x.returncode,'matched-prefix',idx,'total',len(members),'next-expected',members[idx:idx+1],'next-actual',actual[idx:idx+1],'stderr',repr(x.stderr[-3200:]),flush=True)
print('COPIED_PRODUCT_DIGESTS',digests,flush=True)
assert not reds,reds
