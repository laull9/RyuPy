"""普通无模块注解脚本和真正导入文件；旧入口metadata边界不得当CP等价。"""
from pathlib import Path
import hashlib,shutil,subprocess,sys,tempfile
body="""def read():
    value: int=5
    return value+2
try:
    print(__annotations__)
except NameError:
    print("no module annotation")
print(read())
"""
def run(args,wd,env=None):
    r=subprocess.run(list(map(str,args)),cwd=wd,env=env,capture_output=True,timeout=600)
    return r.returncode,r.stdout,r.stderr
def main():
    cli,cp39,cp312=map(lambda v:Path(v).resolve(),sys.argv[1:4])
    arm=sys.argv[4]
    assert subprocess.check_output([cp39,'-V']).strip()==b'Python 3.9.25'
    assert subprocess.check_output([cp312,'-V']).strip()==b'Python 3.12.13'
    for name,files in {'script':{'entry.py':body},'module':{'entry.py':'import probe\n','probe.py':body}}.items():
        with tempfile.TemporaryDirectory(prefix='ryu-no-module-') as td:
            w=Path(td);src=w/'src';src.mkdir()
            for n,v in files.items():(src/n).write_text(v)
            e=src/'entry.py';cp=[run([x,'-BS',e],src) for x in (cp39,cp312)]
            assert cp[0]==cp[1]==(0,b'{}\n7\n' if name=='script' else b'no module annotation\n7\n',b''),(name,cp)
            expected=(0,b'no module annotation\n7\n',b'')
            print('CP',arm,name,cp[0], 'source', {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in src.iterdir()},flush=True)
            got=run([cli,'--native','run',e],src)
            assert got==expected,(arm,name,got,expected)
            print('JIT',arm,name,got,'equal',got==cp[0],flush=True)
            b=w/'build';built=run([cli,'--native','build',e,'--onefile','-o',b],src)
            assert built[0]==0 and list(b.rglob('*.ilc.rsp')),(arm,name,built)
            pe,=[v for v in (b/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
            assert pe.read_bytes()[:2]==b'MZ'
            print('PE',arm,name,hashlib.sha256(pe.read_bytes()).hexdigest(),flush=True)
            assert not [v for v in (b/'entry.dist').rglob('*') if v.is_file() and (v.suffix in('.py','.pyc') or 'libpython' in v.name.lower())]
            folder=w/'搬迁';folder.mkdir();exe=folder/'app';shutil.move(b/'entry.onefile/entry',exe);shutil.rmtree(b);shutil.rmtree(src)
            assert exe.read_bytes()[:4]==b'\x7fELF'
            empty=w/'empty';empty.mkdir()
            env=dict(PATH='',HOME=str(empty),TMPDIR=str(empty),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace'))
            moved=run([exe],empty,env);assert moved==expected,(arm,name,moved,expected)
            trace=[p.read_bytes().lower() for p in w.glob('trace.*')]
            assert sum(b'transferring control:' in p for p in trace)>=2 and not any(x in p for p in trace for x in (b'libpython',b'libcoreclr',b'libhostfxr',b'ryupy.cpython')) and not list(empty.iterdir())
            print('MOVED',arm,name,moved,'equal',moved==cp[0],'ELF',hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':main()
