"""只读实际旧注解/星号矩阵；拒绝项从不计为 CP 兼容。"""
import hashlib,json,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
from fixtures import CASES,ORDERS

def run(args,wd,env=None):
    p=subprocess.run(list(map(str,args)),cwd=wd,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr

def inspect(pe,inspector,w):
    r=run(['dotnet',inspector,pe],w)
    assert r[0]==0 and not r[2],r
    data=json.loads(r[1])
    direct=[]
    for m in data['Methods']:
        il=m['IL']
        for i,op in enumerate(il):
            if op['Op']!='call':continue
            arg=str(op['Arg'])
            assert not any(n in arg for n in ('PyModules::OpenFlowStar[','PyModules::OpenHiddenFlowStar[','PyModules::ImportFlowStar[','PyModules::ImportHiddenFlowStar[')),(m,op)
            if '[RyuPy.Runtime]RyuPy.Runtime.PyModules::ImportStar[' in arg:
                texts=[x['Arg'] for x in il[max(0,i-20):i] if x['Op']=='ldstr']
                assert 'origin' in texts and 'val' in texts,(m,texts)
                direct.append((op['Offset'],arg,texts))
    assert len(direct)==1,direct
    print('ACTUAL_OLD_STATIC_ABI',direct,flush=True)

def case(cli,cp39,cp312,inspector,name,file_map):
    with tempfile.TemporaryDirectory(prefix='ryu-annotation-star-frontier-') as td:
        w=Path(td);src=w/'src';src.mkdir()
        for f,text in file_map.items():(src/f).write_text(text)
        entry=src/'entry.py'
        cp=[run([x,'-BS',entry],w) for x in (cp39,cp312)]
        assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],(name,cp)
        print('CP_RAW',name,cp[0],{f:hashlib.sha256((src/f).read_bytes()).hexdigest() for f in file_map},flush=True)
        if name in ORDERS:
            # 二次独立CP仅追加实际字典观测；原样CP stdout仍保留，且证明instrumented前缀完全相同。
            tail='\nimport sys\n'+'\n'.join("print('ORDER',"+repr(n)+",[k for k in sys.modules["+repr(n)+"].__dict__ if not k.startswith('_')])" for n in ORDERS[name])
            side=src/'inspect_entry.py';side.write_text(entry.read_text()+tail+'\n')
            observed=[run([x,'-BS',side],w) for x in (cp39,cp312)]
            order=b''.join(("ORDER "+n+" "+repr(keys)+"\n").encode() for n,keys in ORDERS[name].items())
            assert observed[0]==observed[1]==(0,cp[0][1]+order,b''),(name,observed,cp)
            print('CP_ACTUAL_ORDERS',name,order,flush=True);side.unlink()
        native=run([cli,'--native','run',entry],w)
        print('OLD_JIT',name,native,'matches_cp',native==cp[0],flush=True)
        out=w/'build';built=run([cli,'--native','build',entry,'--onefile','-o',out],w)
        print('OLD_BUILD',name,built[0],built[2].decode(errors='replace'),flush=True)
        if name!='old_static':
            assert native[0]!=0 and built[0]!=0 and b'E0100' in native[2] and b'E0100' in built[2] and not list(out.rglob('*.ilc.rsp')) and not list(out.rglob('entry.dll')),(name,native,built)
            if name in ('ordered','relay','retry'):
                assert b'from ... import *' in native[2] and b'from ... import *' in built[2],(name,native,built)
            print('OLD_STATIC_REJECTION',name,'no actual ILC/PE, no CP equivalence',flush=True)
            return
        assert native==cp[0] and built[0]==0 and list(out.rglob('*.ilc.rsp')),(name,native,built)
        inspect(src/'__pycache__/entry/internal/entry.dll',inspector,w)
        pe,=[v for v in (out/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
        assert pe.read_bytes()[:2]==b'MZ'
        inspect(pe,inspector,w)
        print('ACTUAL_ILC_PE',name,hashlib.sha256(pe.read_bytes()).hexdigest(),flush=True)
        assert not [v for v in (out/'entry.dist').rglob('*') if v.is_file() and (v.suffix in('.py','.pyc') or 'libpython' in v.name.lower())]
        moved=w/'搬迁';moved.mkdir();exe=moved/'app';shutil.move(out/'entry.onefile/entry',exe);shutil.rmtree(src);shutil.rmtree(out)
        empty=w/'empty';empty.mkdir();env=dict(PATH='',HOME=str(empty),TMPDIR=str(empty),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace'))
        got=run([exe],empty,env);assert got==cp[0],(name,got,cp)
        trace=[p.read_bytes().lower() for p in w.glob('trace.*')]
        assert sum(b'transferring control:' in p for p in trace)>=2 and not any(q in p for p in trace for q in (b'libpython',b'libcoreclr',b'libhostfxr',b'ryupy.cpython')) and not list(empty.iterdir())
        print('OLD_MOVED',name,got,'matches_cp',True,hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)

def main():
    cli,cp39,cp312,inspector=map(lambda p:Path(p).resolve(),sys.argv[1:])
    assert subprocess.check_output([cp39,'-V']).strip()==b'Python 3.9.25'
    assert subprocess.check_output([cp312,'-V']).strip()==b'Python 3.12.13'
    failed=[]
    for name,files in CASES.items():
        try:case(cli,cp39,cp312,inspector,name,files)
        except Exception:
            traceback.print_exc()
            failed.append(name)
    print('FRONTIER_FAILURES',failed,flush=True)
    assert not failed
if __name__=='__main__':main()
