# 独立双 CP，原样 JIT、仅移出的单文件，同一源码与业务数据。
import hashlib,io,json,os,pathlib,shutil,subprocess as sp,sys,zipfile,urllib.request
from types import SimpleNamespace
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests'));from run_projects_onefile import audit_sources,load_inputs,source_dirs,verified_native
_,projects=load_inputs(root);h=P(__file__).resolve().parent;tmp=P(os.environ['RUNNER_TEMP'])/'decode-repro';tmp.mkdir();cli=root/'target/release/ryupy'
env={k:v for k,v in os.environ.items() if not k.startswith('RYUPY_')};H=lambda b:hashlib.sha256(b).hexdigest()
def run(cmd,cwd,e):
    r=sp.run(cmd,cwd=cwd,env=e,capture_output=True,timeout=600)
    assert r.returncode==0,(cmd,r.stdout[-1200:],r.stderr[-2400:])
    return r
for which in ['bare','actual-sample']:
    d=tmp/which;d.mkdir();src=d/'source';src.mkdir();entry=src/'entry.py';entry.write_bytes((h/('bare.py' if which=='bare' else 'sample.py')).read_bytes());cwd=d/'data';cwd.mkdir();incs=[]
    if which=='actual-sample':
        key='matplotlib-3.9.4-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl';t=json.load(urllib.request.urlopen('https://pypi.org/pypi/matplotlib/3.9.4/json'));rec,=[v for v in t['urls'] if v['filename']==key];raw=urllib.request.urlopen(rec['url']).read(9_000_000);assert H(raw)=='173ac3748acaac21afcc3fa1633924609ba1b87749006bc25051c52c422a5d00'
        with zipfile.ZipFile(io.BytesIO(raw)) as z:(cwd/'sample.bin').write_bytes(z.read('matplotlib/tests/test_afm.py')[:1024])
        row=next(v for v in projects if v['id']=='chardet');pkgs=root/'third_party/projects';locked=src/'locked';(locked/'_dist').mkdir(parents=True);pack=f"{row['pypi']}-{row['version']}";shutil.copytree(pkgs/pack,locked/pack);shutil.copy2(pkgs/'_dist'/(pack+'.tar.gz'),locked/'_dist'/(pack+'.tar.gz'));audit_sources(root,locked,[row]);incs=source_dirs([row],locked)
    cpenv=dict(env,PYTHONPATH=os.pathsep.join(incs));answers=[]
    for cp in [sys.executable,str(P(os.environ['RUNNER_TEMP'])/'cp39/bin/python')]:
        result=run([cp,'-BS',entry],cwd,cpenv); assert not result.stderr;answers.append(result.stdout)
    assert answers[0]==answers[1],answers;expected=answers[0]
    args=[a for inc in incs for a in ('-I',str(inc))];got=run([cli,'--native','run',entry,*args],cwd,env);assert not got.stderr
    output=src/'out';built=run([cli,'--native','build',entry,'--onefile','-o',output,*args],cwd,env)
    exe=verified_native(output,SimpleNamespace(name='entry'),built.stderr,mode='onefile');assert exe.relative_to(output)==P('entry.onefile/entry') and exe.read_bytes()[:4]==b'\x7fELF'
    assert any(b'entry.dll' in f.read_bytes() and b'RyuPy.Runtime.dll' in f.read_bytes() for f in output.rglob('*.ilc.rsp'))
    shell=d/'shell';shell.mkdir();moved=shell/'entry';shutil.copy2(exe,moved);shutil.rmtree(src);assert not src.exists() and list(shell.iterdir())==[moved]
    clean={'PATH':'','LC_ALL':'C.UTF-8','TMPDIR':str(cwd),'HOME':str(cwd)};one=run([moved],cwd,clean);assert not one.stderr and one.stdout==got.stdout
    print('DECODE_REPRO',which,'both-CP',repr(expected),'jit/relocated-onefile',repr(one.stdout),flush=True)
    if which=='bare':
        for obj in [b'bytes',b'bytearray']:
            assert obj+b' keyword ' in expected and obj+b' keyword-TypeError' not in expected
            assert obj+b' keyword-TypeError' in one.stdout and obj+b' pos A' in one.stdout and obj+b' bad-TypeError' in one.stdout
    else:
        assert expected!=one.stdout and b'pos-error' not in expected and b'kw-error' not in expected and b'kw-error TypeError' in one.stdout
