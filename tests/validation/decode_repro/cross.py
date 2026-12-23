# 无需 Python 运行时的完整双平台真实 OneFile：先生成两个 CP 参考，再消除源工作树。
import hashlib,json,os,pathlib,re,shutil,statistics,subprocess as sp,sys,tempfile,tomllib
from types import SimpleNamespace
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
import fetch_projects
sys.path.insert(0,str(root/'tests/aot'));from manifest_verify import image_header
import platform
_,projects=load_inputs(root);pkgs=root/'third_party/projects';scratch=P(os.environ['WORKROOT'])/'p';scratch.mkdir()
win=os.name=='nt';rid='win-x64' if win else 'osx-arm64';assert (win and platform.machine().lower() in ('amd64','x86_64')) or (sys.platform=='darwin' and platform.machine()=='arm64');suffix='.exe' if win else '';cli=root/'target/release'/('ryupy'+suffix); harness=P(__file__).resolve().parent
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
        dest.write_bytes(d);ext[pp.suffix.lower()]+=1;n+=len(d);items.append((name,dest.relative_to(cwd).as_posix()))
assert ext['.so']>=2 and ext['.ttf']>=2 and ext['.png']>=2 and ext['.py']>=100,ext
manifest=''.join(name+'\t'+loc+'\n' for name,loc in items).encode();(cwd/'files.tsv').write_bytes(manifest)
print('CORPUS_WHEEL',file,whash,'all-members',len(items),'logical',n,'manifest',sha(manifest),dict(ext.most_common(12)),flush=True)
assert len(items)==588 and n==20_952_015 and sha(manifest)=='286d19ad00b4a632c43a2490dfad3ba5385e440a84ca2d8b121b25eca96719db'
row=next(v for v in projects if v['id']=='binaryornot');dep=next(v for v in projects if v['id']=='chardet');locked=source/'locked';(locked/'_dist').mkdir(parents=True)
for r in [row,dep]:
    name=r['pypi'];ver=r['version'];pack=f"{name}-{ver}"
    record,=[line.split('\t') for line in (root/'tests/projects/lock.tsv').read_text().splitlines() if line.startswith(name+'\t'+ver+'\t')]
    _,_,archive,digest,url=record;assert archive==pack+'.tar.gz' and urlparse(url).hostname=='files.pythonhosted.org'
    local=locked/'_dist'/archive;assert fetch_projects.download(url,local)==digest
    fetch_projects.extract(local,locked/pack)
audit_sources(root,locked,[row,dep]);incs=source_dirs([row,dep],locked);args=[a for inc in incs for a in ('-I',str(inc))]
entry=source/'entry.py';entry.write_bytes((harness/'binary_driver.py').read_bytes())
answers=[]
for cpbin,ver in [(sys.executable,'3.12.13'),(os.environ['CP39'],'3.9.25')]:
    assert run([cpbin,'-IS','-c','import platform;print(platform.python_version())'],cwd).stdout.strip().decode()==ver
    r=run([cpbin,'-BS',entry],cwd,dict(env,PYTHONPATH=os.pathsep.join(incs)));assert not r.stderr;answers.append(r.stdout)
assert answers[0]==answers[1];oracle=(0,answers[0],b'')
class CPResult: stdout=answers[0]
cp=CPResult
members=cp.stdout.decode().splitlines();assert len(members)==len(items);truth=Counter()
for (name,_),r in zip(items,members):
    label=r.removeprefix(name+' '); assert label in ('True','False'),(name,r);truth[label]+=1
assert truth=={'True':88,'False':500},truth
print('CORPUS_ORACLE',sha(entry.read_bytes()),sha(cp.stdout),len(cp.stdout),dict(truth),flush=True)
assert cp.stdout.replace(b'\r\n',b'\n').count(b'\n')==588
assert sha(cp.stdout.replace(b'\r\n',b'\n'))=='7f408386a36b8c8924595c977ae2fdc777c63b6e7d87bc59f7a4160a1b3a766d'
# 只为跨宿主身份登记 LF 摘要；本机 native 对本机两份 oracle 一律按原始字节严格比较。
out=source/'o';native_name='entry'+suffix
assert not root.joinpath('target/release').is_symlink()
assert not out.exists()
built=run([cli,'--native','build',entry,'--onefile','-o',out,*args],cwd,timeout=1000)
shell=out/'entry.onefile'/native_name;inner=out/'entry.dist'/native_name;dist=inner.parent
assert shell.is_file() and not shell.is_symlink() and list(shell.parent.iterdir())==[shell]
assert len({p.resolve() for p in [shell,inner]})==2 and inner.is_file()
for path in [shell,inner]: image_header(path,rid)
manifests=list(dist.rglob('ryupy-artifact.json'));assert len(manifests)==1
mf=json.loads(manifests[0].read_bytes())
native_entries=[x for x in mf['artifacts'] if x['role']=='native_executable'];assert len(native_entries)==1 and pathlib.PurePosixPath(native_entries[0]['relative_path']).name==native_name

responses=[p for p in out.rglob('*.ilc.rsp') if b'entry.dll' in p.read_bytes() and b'RyuPy.Runtime.dll' in p.read_bytes()]
assert responses and not any('libpython' in x.name.lower() or x.name=='cpython-provider.json' or x.suffix.lower() in ('.py','.pyc','.pyd') for x in dist.rglob('*'))
deliver=case/'moved single';deliver.mkdir();target=deliver/native_name;shutil.copy2(shell,target)
assert sha(target.read_bytes())==sha(shell.read_bytes())
moved_dist=case/'standalone';shutil.copytree(dist,moved_dist);control=moved_dist/native_name
print('CROSS_IMAGES',rid,'shell',sha(shell.read_bytes()),'inner',sha(inner.read_bytes()),'ilc',len(responses),'oracle_raw',sha(cp.stdout),'rows',len(members),flush=True)
if not win:
    for path in [target,control]:run(['/usr/bin/codesign','--verify',path],cwd)
shutil.rmtree(source);assert not source.exists() and list(deliver.iterdir())==[target]
clean_cwd=case/'empty temp';clean_cwd.mkdir()
clean={'PATH':'','HOME':str(clean_cwd),'TMPDIR':str(clean_cwd),'TEMP':str(clean_cwd),'TMP':str(clean_cwd),'LC_ALL':'C.UTF-8'}
if win:
    for name in ('SystemRoot','WINDIR','COMSPEC'):
        if name in os.environ:clean[name]=os.environ[name]
    clean['USERPROFILE']=str(clean_cwd);clean['LOCALAPPDATA']=str(clean_cwd)
fail=[]
for mode,exe in [('directory',control),('onefile',target)]:
    x=sp.run([exe],cwd=cwd,env=clean,capture_output=True,timeout=420)
    good=(x.returncode,x.stdout,x.stderr)==oracle
    match=next((i for i,(a,c) in enumerate(zip(cp.stdout,x.stdout)) if a!=c),min(len(cp.stdout),len(x.stdout)))
    print('CROSS_OUTCOME',json.dumps(dict(rid=rid,mode=mode,exact=good,exit=x.returncode,bytes=len(x.stdout),sha=sha(x.stdout),common_byte_prefix=match,expected_window=cp.stdout[match:match+16].hex(),actual_window=x.stdout[match:match+16].hex(),lines=len(x.stdout.splitlines()),stderr_tail=x.stderr[-1200:].decode(errors='replace')),sort_keys=True),flush=True)
    if not good:fail.append(mode)
assert list(deliver.iterdir())==[target] and not fail,fail
