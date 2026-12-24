"""新注解星号实际源、真实公开序、代际及旧保护验收；不把运行时拒绝计CP等价。"""
import hashlib,os,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
from fixtures import CASES,ORDERS
POSITIVE={"ordered","relay","retry","old_static"}
STATIC={"walrus","explicit_relay","facade_guard","symlink","hardlink"}
RUNTIME={
    "external_protocol": (b"changed annotation mapping\n",b"annotation flow module protocol changed"),
    "external_unbound": (b"external publication\n",b"flow publication count changed"),
    "reentry": (b"extra published\n",b"unverified flow source or owner"),
}
EXPECTED={
    "ordered": [("__main__","origin","events,held,first,only")],
    "relay": [("__main__","relay","Shape,selected,state,placeholder,mirror"),("relay","origin","Shape,selected,state,placeholder")],
    "retry": [("consumer","origin","journal,value,final")],
    "external_protocol": [("__main__","origin","value")],
    "external_unbound": [("__main__","origin","value")],
    "reentry": [("__main__","origin","value,mutate,other")],
}
def run(args,wd,env=None):
    p=subprocess.run(list(map(str,args)),cwd=wd,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr

def inspect(pe,inspector,w,name):
    got=run(['dotnet',inspector,pe],w)
    assert got[0]==0 and not got[2],(name,got)
    rows=[x.split() for x in got[1].decode().splitlines()]
    print('ACTUAL_PE_RECEIPTS',name,rows,flush=True)
    opens=[(r[1],r[2]) for r in rows if r[0]=='OPEN']
    imports=[(r[1],r[2],r[3],r[4]) for r in rows if r[0]=='IMPORT']
    records=[(r[1],r[2]) for r in rows if r[0]=='RECORD']
    if name=='old_static':
        assert not opens and not records and imports==[('static','__main__','origin','val')],rows
        return
    expected=EXPECTED[name]
    assert sorted(imports)==sorted(('annotation',*v) for v in expected),(name,rows)
    assert sorted(opens)==sorted(('annotation',source) for source in {v[1] for v in expected}),(name,rows)
    assert all(not key.startswith('_') for _,key in records),(name,rows)
    if name=='ordered':
        assert records.count(("origin","only"))==records.count(("origin","held"))==1 and ("origin","absent") not in records,rows
    if name=='relay':
        assert records.count(("origin","placeholder"))==1 and ("relay","spare") not in records and ("relay","mirror") in records,rows
    if name=='retry':
        assert ("origin","withheld") not in records and ("origin","value") in records,rows
    if name in RUNTIME:
        assert ("origin","missing") not in records,rows

def case(cli,cp39,cp312,inspector,name,file_map,repo):
    with tempfile.TemporaryDirectory(prefix='ryu-annotation-flow-') as td:
        w=Path(td);src=w/'src';src.mkdir()
        for f,text in file_map.items():
            p=src/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
            if name in POSITIVE:
                assert (repo/'tests/cases/annotation_star'/name/f).read_bytes()==p.read_bytes(),(name,f)
        if name in ('symlink','hardlink'):
            real=src/'real.py';(src/'origin.py').rename(real)
            if name=='symlink':(src/'origin.py').symlink_to(real)
            else:os.link(real,src/'origin.py')
        entry=src/'entry.py';cp=[run([x,'-BS',entry],w) for x in (cp39,cp312)]
        assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],(name,cp)
        print('CP_RAW',name,cp[0],{f:hashlib.sha256((src/f).read_bytes()).hexdigest() for f in file_map},flush=True)
        if name in ORDERS:
            tail='\nimport sys\n'+'\n'.join("print('ORDER',"+repr(n)+",[k for k in sys.modules["+repr(n)+"].__dict__ if not k.startswith('_')])" for n in ORDERS[name])
            side=src/'inspect_entry.py';side.write_text(entry.read_text()+tail+'\n')
            got=[run([x,'-BS',side],w) for x in (cp39,cp312)]
            order=b''.join(("ORDER "+n+" "+repr(keys)+"\n").encode() for n,keys in ORDERS[name].items())
            assert got[0]==got[1]==(0,cp[0][1]+order,b''),(name,got)
            print('CP_ACTUAL_ORDERS',name,order,flush=True);side.unlink()
        native=run([cli,'--native','run',entry],w)
        print('JIT',name,native,'matches_cp',native==cp[0],flush=True)
        out=w/'build';built=run([cli,'--native','build',entry,'--onefile','-o',out],w)
        print('BUILD',name,built[0],built[2].decode(errors='replace'),flush=True)
        if name in STATIC:
            assert native[0]!=0 and built[0]!=0 and b'E0100' in native[2] and b'E0100' in built[2] and not list(out.rglob('*.ilc.rsp')) and not list(out.rglob('entry.dll')),(name,native,built)
            print('STATIC_GUARD',name,flush=True)
            return
        def check(result):
            if name in POSITIVE:assert result==cp[0],(name,result,cp)
            else:
                prefix,reason=RUNTIME[name]
                assert result[0]!=0 and result[1]==prefix and b'NotImplementedError' in result[2] and reason in result[2],(name,result)
        check(native)
        assert built[0]==0 and list(out.rglob('*.ilc.rsp')),(name,built)
        if name in POSITIVE:
            inspect(src/'__pycache__/entry/internal/entry.dll',inspector,w,name)
        pe,=[v for v in (out/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
        inspect(pe,inspector,w,name)
        print('ACTUAL_ILC_PE',name,hashlib.sha256(pe.read_bytes()).hexdigest(),flush=True)
        assert not [v for v in (out/'entry.dist').rglob('*') if v.is_file() and (v.suffix in('.py','.pyc') or 'libpython' in v.name.lower())]
        folder=w/'搬迁';folder.mkdir();exe=folder/'app';shutil.move(out/'entry.onefile/entry',exe);shutil.rmtree(src);shutil.rmtree(out)
        empty=w/'empty';empty.mkdir();env=dict(PATH='',HOME=str(empty),TMPDIR=str(empty),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace'))
        moved=run([exe],empty,env);check(moved)
        trace=[p.read_bytes().lower() for p in w.glob('trace.*')]
        assert sum(b'transferring control:' in p for p in trace)>=2 and not any(q in p for p in trace for q in (b'libpython',b'libcoreclr',b'libhostfxr',b'ryupy.cpython')) and not list(empty.iterdir())
        print('MOVED',name,moved,'matches_cp',moved==cp[0],hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)

def main():
    cli,cp39,cp312,inspector=map(lambda p:Path(p).resolve(),sys.argv[1:5])
    selected=set(sys.argv[5:])
    assert subprocess.check_output([cp39,'-V']).strip()==b'Python 3.9.25'
    assert subprocess.check_output([cp312,'-V']).strip()==b'Python 3.12.13'
    failed=[]
    for name,files in CASES.items():
        if selected and name not in selected:continue
        try:case(cli,cp39,cp312,inspector,name,files,Path.cwd())
        except Exception:
            traceback.print_exc()
            failed.append(name)
    print('ANNOTATION_FLOW_FAILURES',failed,flush=True)
    assert not failed
if __name__=='__main__':main()
