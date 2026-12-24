"""普通真实导入槽与 flow 星号覆盖的CP、实际CIL和搬迁验收。原静态及来源边界只计拒绝。"""
import hashlib,os,shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
from fixtures import CASES
from slot_pe import check_slot
POSITIVE={"conditional_only","nested_local","simple_flow","multi_live","module_alias","value_alias","ordinary_flow_alias","same_actual_module","retry_safe","old_static_sibling","relay_alias","later_import","old_hidden_alias"}
RUNTIME_NEGATIVE={"failure_retry"}
DEF_NEGATIVE={"conditional_after","conditional_before","conditional_untaken"}
STATIC=set(CASES)-POSITIVE-RUNTIME_NEGATIVE
EXPECTED={
 "conditional_only":[],
 "nested_local":[("annotation","__main__","origin","key")],
 "simple_flow":[("annotation","__main__","origin","key")],
 "multi_live":[("annotation","__main__","left","key"),("flow","__main__","right","key"),("annotation","__main__","left","key")],
 "module_alias":[("annotation","__main__","origin","provider")],
 "value_alias":[("annotation","__main__","origin","key")],
 "ordinary_flow_alias":[("flow","__main__","origin","key")],
 "same_actual_module":[("annotation","__main__","origin","provider")],
 "failure_retry":[("annotation","consumer","origin","journal,provider")],
 "retry_safe":[("annotation","consumer","origin","journal,provider")],
 "old_static_sibling":[("static","p.consumer","p.origin","value")],
 "relay_alias":[("annotation","__main__","relay","provider,before,after"),("annotation","relay","origin","provider")],
 "later_import":[("annotation","__main__","origin","provider")],
 "old_hidden_alias":[("hidden","__main__","origin","key")],
}
SLOTS={
 "nested_local":("__main__","key","initial",True,False),
 "simple_flow":("__main__","key","initial",True,False),
 "multi_live":("__main__","key","initial",True,True,None,3),
 "module_alias":("__main__","provider","initial",True,True),
 "value_alias":("__main__","key","initial",True,True),
 "ordinary_flow_alias":("__main__","key","initial",True,True),
 "same_actual_module":("__main__","provider","other",True,False),
 "failure_retry":("consumer","provider","initial",True,True,"RegisterCallableRetrySourceLocated"),
 "retry_safe":("consumer","provider","initial",True,False,"RegisterRetryAwareSourceLocated"),
 "relay_alias":("relay","provider","initial",True,False),
 "later_import":("__main__","provider","initial",False,False),
 "old_hidden_alias":("__main__","key","initial",True,False),
}
def run(args,wd,env=None):
    p=subprocess.run(list(map(str,args)),cwd=wd,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr

def inspect(pe,inspector,reader,w,name):
    got=run(['dotnet',inspector,pe],w)
    assert got[0]==0 and not got[2],(name,got)
    rows=[x.split() for x in got[1].decode().splitlines()]
    print('ACTUAL_RECEIPTS',name,rows,flush=True)
    expected=EXPECTED[name]
    imports=[tuple(r[1:5]) for r in rows if r[0]=='IMPORT']
    opens=[tuple(r[1:3]) for r in rows if r[0]=='OPEN']
    records=[tuple(r[1:3]) for r in rows if r[0]=='RECORD']
    assert sorted(imports)==sorted(expected),(name,rows)
    assert sorted(opens)==sorted(set((mode,source) for mode,_,source,_ in expected if mode!='static')),(name,rows)
    assert all(key!='absent' for _,key in records),(name,rows)
    if name=='relay_alias':
        assert records.count(('relay','provider'))==1 and ('relay','before') in records and ('relay','after') in records,rows
    if name=="multi_live":
        assert imports==expected and records.count(("left","key"))==1 and ("right","key") in records,rows
    if name in SLOTS:check_slot(pe,reader,*SLOTS[name])

def case(cli,cp39,cp312,inspector,reader,name,file_map,repo):
    with tempfile.TemporaryDirectory(prefix='ryu-flow-alias-') as td:
        w=Path(td);src=w/'src';src.mkdir()
        for f,script in file_map.items():
            p=src/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(script)
            if name in (POSITIVE|RUNTIME_NEGATIVE) and name not in {"conditional_only","simple_flow"}:assert (repo/'tests/cases/flow_alias'/name/f).read_bytes()==p.read_bytes(),(name,f)
        if name in ('symlink_receiver','hardlink_receiver'):
            real=src/'real.py';(src/'consumer.py').rename(real)
            if name=='symlink_receiver':(src/'consumer.py').symlink_to(real)
            else:os.link(real,src/'consumer.py')
        entry=src/'entry.py';cp=[run([x,'-BS',entry],w) for x in (cp39,cp312)]
        assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],(name,cp)
        print('CP_RAW',name,cp[0],{f:hashlib.sha256((src/f).read_bytes()).hexdigest() for f in file_map},flush=True)
        if name=='relay_alias':
            side=src/'inspect_entry.py';side.write_text(entry.read_text()+"\nimport sys\nprint([k for k in sys.modules['relay'].__dict__ if not k.startswith('_')])\n")
            order=[run([x,'-BS',side],w) for x in (cp39,cp312)]
            assert order[0]==order[1]==(0,cp[0][1]+b"['provider', 'before', 'after']\n",b''),order
            print('CP_RELAY_ACTUAL_ORDER',order[0],flush=True);side.unlink()
        if name=='multi_live':
            side=src/'inspect_entry.py';side.write_text(entry.read_text()+"\nimport sys\nprint([k for k in sys.modules['left'].__dict__ if not k.startswith('_')])\n")
            order=[run([x,'-BS',side],w) for x in (cp39,cp312)]
            assert order[0]==order[1]==(0,cp[0][1]+b"['key']\n",b''),order
            print('CP_LIVE_ACTUAL_ORDER',order[0],flush=True);side.unlink()
        native=run([cli,'--native','run',entry],w)
        print('JIT',name,native,'matches_cp',native==cp[0],flush=True)
        out=w/'build';built=run([cli,'--native','build',entry,'--onefile','-o',out],w)
        print('BUILD',name,built[0],built[2].decode(errors='replace'),flush=True)
        if name in STATIC:
            assert native[0]!=0 and built[0]!=0 and b'E0100' in native[2] and b'E0100' in built[2] and not list(out.rglob('*.ilc.rsp')) and not list(out.rglob('entry.dll')),(name,native,built)
            if name in DEF_NEGATIVE:
                assert '含额外写入'.encode() in native[2] and '含额外写入'.encode() in built[2],(name,native,built)
            print('STATIC_GUARD',name,flush=True)
            return
        if name in RUNTIME_NEGATIVE:
            assert native[0]==1 and native[1]==b"before initial\nfailed 1 False False\n" and native[2]==b"NotImplementedError: retry of a failed static module with unproven callable ownership requires independent execution state\n",(name,native)
            print("RUNTIME_GUARD",name,native,flush=True)
        else:assert native==cp[0],(name,native,cp)
        assert built[0]==0 and list(out.rglob('*.ilc.rsp')),(name,built)
        inspect(src/'__pycache__/entry/internal/entry.dll',inspector,reader,w,name)
        pe,=[v for v in (out/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
        inspect(pe,inspector,reader,w,name)
        print('ACTUAL_ILC_PE',name,hashlib.sha256(pe.read_bytes()).hexdigest(),flush=True)
        assert not [v for v in (out/'entry.dist').rglob('*') if v.is_file() and (v.suffix in('.py','.pyc') or 'libpython' in v.name.lower())]
        folder=w/'搬迁';folder.mkdir();exe=folder/'app';shutil.move(out/'entry.onefile/entry',exe);shutil.rmtree(src);shutil.rmtree(out)
        empty=w/'empty';empty.mkdir();env=dict(PATH='',HOME=str(empty),TMPDIR=str(empty),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace'))
        moved=run([exe],empty,env);assert moved==(native if name in RUNTIME_NEGATIVE else cp[0]),(name,moved,cp,native)
        trace=[p.read_bytes().lower() for p in w.glob('trace.*')]
        assert sum(b'transferring control:' in p for p in trace)>=2 and not any(q in p for p in trace for q in (b'libpython',b'libcoreclr',b'libhostfxr',b'ryupy.cpython')) and not list(empty.iterdir())
        print('MOVED',name,moved,'matches_cp',moved==cp[0],hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)

def main():
    cli,cp39,cp312,inspector,reader=map(lambda p:Path(p).resolve(),sys.argv[1:6])
    selected=set(sys.argv[6:])
    assert subprocess.check_output([cp39,'-V']).strip()==b'Python 3.9.25'
    assert subprocess.check_output([cp312,'-V']).strip()==b'Python 3.12.13'
    failed=[]
    for name,files in CASES.items():
        if selected and name not in selected:continue
        try:case(cli,cp39,cp312,inspector,reader,name,files,Path.cwd())
        except Exception:
            traceback.print_exc();failed.append(name)
    print('FLOW_ALIAS_FAILURES',failed,flush=True);assert not failed
if __name__=='__main__':main()
