
import os,pathlib,platform,shutil,subprocess as sp,sys,json,hashlib
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests/aot'))
from manifest_verify import image_header
win=os.name=='nt';rid='win-x64' if win else 'linux-x64'
assert platform.machine().lower() in ('amd64','x86_64')
top=P(os.environ['WORKROOT'])/'pathcase';top.mkdir()
src=top/'source';src.mkdir();cwd=top/'empty';cwd.mkdir();only=top/'only';only.mkdir()
body=(P(__file__).parent/'body.txt').read_text()
entry=src/'app.py';entry.write_text(('from pathlib import Path, WindowsPath as ConcretePath\n' if win else 'from pathlib import Path, PosixPath as ConcretePath\n')+body,encoding='utf-8')
pure=src/'pure.py';pure.write_text(('from pathlib import PureWindowsPath as Path, PureWindowsPath as ConcretePath\n' if win else 'from pathlib import PurePosixPath as Path, PurePosixPath as ConcretePath\n')+body,encoding='utf-8')
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','PYTHONPATH','PYTHONWARNINGS'))};env.update(PYTHONHASHSEED='0',PYTHONUTF8='1',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1')
clean={k:env[k] for k in ('SYSTEMROOT','SystemRoot','WINDIR','COMSPEC') if k in env};clean.update(PATH='',HOME=str(top),TMPDIR=str(top),TEMP=str(top),TMP=str(top),PYTHONUTF8='1',PYTHONHASHSEED='0')
cpbins={'3.12.13':sys.executable,'3.9.25':os.environ['CP39']}
for ver,cp in cpbins.items():
    r=sp.run([cp,'-IS','-c','import platform;print(platform.python_version())'],cwd=cwd,env=env,capture_output=True,timeout=30)
    assert r.returncode==0 and r.stdout.strip().decode()==ver and not r.stderr
def run(args,e=env,t=180):return sp.run(args,cwd=cwd,env=e,capture_output=True,timeout=t)
def eq(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
refs={}
for ver,cp in cpbins.items():
    r=run([cp,'-SB',entry]);p=run([cp,'-SB',pure]);assert r.returncode==0 and not r.stderr and eq(r,p)
    refs[ver]=r
    print('PATH_CP',rid,ver,repr(r.stdout),repr(r.stderr),flush=True)
oracle=refs['3.12.13']
common=lambda b:[l for l in b.splitlines() if not l.startswith(b'version-vithkuqi ')]
assert common(refs['3.9.25'].stdout)==common(oracle.stdout)
version=lambda r:[l for l in r.stdout.splitlines() if l.startswith(b'version-vithkuqi ')]
if win:assert version(refs['3.9.25'])!=version(oracle)
else:assert eq(*refs.values())
# Explicit expected lexical equality, without touching any real mentioned filename.
lines=oracle.stdout.decode('utf-8').splitlines();assert len(lines)==30
expected_windows={'dotted-i':True,'sigma':False,'ascii':True,'same':True,'sharp-s':False,'unicode-case':True,
                  'final-sigma':True,'mid-sigma':True,'ignorable-after':True,'ignorable-both':True,
                  'nfc-distinct':False,'deseret':True,'kelvin':True,'dotted-not-bare':False,'version-vithkuqi':True}
for line in lines:
    label=line.split(' ')[0]
    same=expected_windows[label] if win else label=='same'
    count=1 if same else 2
    tail=line.split(' ')[-8:]
    assert (tail[:4]==[str(same)]*4) if same else (tail[:3]==['False']*3)
    assert tail[4:6]==[str(count),str(count)] and tail[6:]==(['right','right'] if same else ['left','right']),line
cli=root/'target/release'/('ryupy.exe' if win else 'ryupy')
jit=run([cli,'--native','run',entry]);print('PATH_NATIVE_JIT',rid,eq(jit,oracle),jit.returncode,repr(jit.stdout),repr(jit.stderr),flush=True)
assert eq(jit,oracle),repr(jit.stderr)
assert common(jit.stdout)==common(refs['3.9.25'].stdout)
# Ordinary path ordering is a separate historical operation, not silently mapped to lower key.
order=src/'order.py';order.write_text("from pathlib import Path\na=Path('C:/x/A');b=Path('c:/X/b')\ntry:\n print(a<b,a<=b,a>b,a>=b)\nexcept TypeError:\n print('order-unsupported')\n")
o1=run([cpbins['3.9.25'],'-SB',order]);o2=run([cpbins['3.12.13'],'-SB',order]);assert eq(o1,o2) and o1.returncode==0
o=run([cli,'--native','run',order]);print('PATH_ORDER_SEPARATE',rid,repr(o1.stdout),o.returncode,repr(o.stdout),repr(o.stderr),flush=True)
if win:
    guard=src/'guard.py';guard.write_text("from pathlib import Path\nfor s in ['\\\\\\\\?\\\\C:\\\\path','\\\\\\\\.\\\\device','\\\\\\\\server']:\n try:\n  print(Path(s))\n except NotImplementedError:\n  print('unsupported')\n")
    g=run([cli,'--native','run',guard]);print('PATH_UNSUPPORTED_NAMESPACE',g.returncode,repr(g.stdout),repr(g.stderr),flush=True)
    assert g.returncode==0 and g.stdout.splitlines()==[b'unsupported']*3 and not g.stderr
out=src/'out';build=run([cli,'--native','build',entry,'--onefile','-o',out],t=900)
print('PATH_AOT_BUILD',rid,build.returncode,repr(build.stderr[-1400:]),flush=True)
assert build.returncode==0
exe='app.exe' if win else 'app';shell=out/'app.onefile'/exe;inner=out/'app.dist'/exe
image_header(shell,rid);image_header(inner,rid)
assert any(b'RyuPy.Runtime.dll' in p.read_bytes() for p in out.rglob('*.ilc.rsp'))
assert not any(p.name.lower().startswith(('libpython','ryupy.cpython')) for p in (out/'app.dist').rglob('*'))
target=only/exe;shutil.copy2(shell,target);assert shell.read_bytes()==target.read_bytes()
shutil.rmtree(src);assert not src.exists() and list(only.iterdir())==[target] and not list(cwd.iterdir())
native=run([target],e=clean,t=90);print('PATH_NATIVE_ONEFILE',rid,eq(native,oracle),native.returncode,repr(native.stdout),repr(native.stderr),flush=True)
print('PATH_CLASSIFICATION',rid,{'jit':eq(jit,oracle),'onefile':eq(native,oracle)},flush=True)
# Host CP agreement & product actually executed; compatibility status is reported, not conflated with harness outcome.
assert eq(native,oracle) and common(native.stdout)==common(refs['3.9.25'].stdout)
