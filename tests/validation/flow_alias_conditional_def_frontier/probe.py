"""普通别名条件def额外绑定的原样诊断：两个CP，实际JIT/ILC/搬迁。"""
import hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
from fixtures import CASES

def run(args,wd,env=None):
    p=subprocess.run(list(map(str,args)),cwd=wd,env=env,capture_output=True,timeout=600)
    return p.returncode,p.stdout,p.stderr

def receipt(pe,reader,w,name):
    status,out,err=run(['dotnet',reader,pe],w)
    assert status==0 and not err,(name,status,err)
    data=json.loads(out)
    calls=[]
    for method in data["Methods"]:
        il=method["IL"]
        for i,x in enumerate(il):
            arg=str(x["Arg"])
            if x["Op"] in ("stsfld","ldsfld") and "_key:" in arg:
                calls.append((method["Name"],x["Offset"],"ACTUAL_KEY_FIELD "+x["Op"]+" "+arg,[(q["Op"],q["Arg"]) for q in il[max(0,i-4):i]]))
            if x["Op"]!="call":continue
            if ("PyModules::Register" in arg or "PyModuleInstances::Register" in arg
                or "PyModules::ImportStar[" in arg or "FlowStar[" in arg
                or "PyModules::ImportAttr[" in arg or "PyModules::ReadLinkedPackageMember" in arg
                or "FrozenRelative" in arg or "HardNamed" in arg or "MakeFunction" in arg):
                tail=il[max(0,i-16):i]
                calls.append((method["Name"],x["Offset"],arg,[(q["Op"],q["Arg"]) for q in tail]))
    print('ACTUAL_PE',name,data["Sha256"],json.dumps(calls,ensure_ascii=False),flush=True)
    return calls

def case(name,files,cli,cp39,cp312,reader):
    with tempfile.TemporaryDirectory(prefix='ryu-flow-alias-conditional-') as td:
        w=Path(td);src=w/'src';src.mkdir()
        for f,script in files.items():
            p=src/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(script)
        if name in ('symlink_receiver','hardlink_receiver'):
            p=src/'p/__init__.py';real=src/'p/real.py';p.rename(real)
            if name=='symlink_receiver':p.symlink_to(real)
            else:os.link(real,p)
        entry=src/'entry.py'
        cp=[run([x,'-BS',entry],w) for x in (cp39,cp312)]
        assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],(name,cp)
        print('CP_RAW',name,cp[0],{f:hashlib.sha256((src/f).read_bytes()).hexdigest() for f in files},flush=True)
        native=run([cli,'--native','run',entry],w)
        print('JIT',name,native,'matches_cp',native==cp[0],flush=True)
        jitpe=src/'__pycache__/entry/internal/entry.dll'
        if jitpe.is_file():receipt(jitpe,reader,w,name+'-jit')
        out=w/'build';built=run([cli,'--native','build',entry,'--onefile','-o',out],w)
        print('BUILD',name,built[0],built[2].decode(errors='replace'),flush=True)
        if built[0]!=0:
            pes=list(out.rglob('entry.dll'));ilc=list(out.rglob('*.ilc.rsp'))
            if pes or ilc:
                print('OLD_AOT_FAILURE_AFTER_EMIT',name,[str(p.relative_to(out)) for p in pes],[str(p.relative_to(out)) for p in ilc],flush=True)
                for pe in pes:
                    if pe.parent.name.startswith('attempt-'):receipt(pe,reader,w,name+'-failed-ilc')
                return "aot_failure_after_emit"
            # 编译负证据确认为没有实际产物，不能当运行期守卫。
            print('OLD_COMPILER_REJECTION',name,'E0100',b'E0100' in built[2],'jit_pe',jitpe.is_file(),flush=True)
            return "compiler_rejection"
        assert list(out.rglob('*.ilc.rsp')),(name,built)
        pe,=[v for v in (out/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
        receipt(pe,reader,w,name+'-ilc')
        if name in ("conditional_after","conditional_before","conditional_untaken"):print("ALIAS_EXTRA_DEF_REACHED_REAL_EMIT",name,flush=True)
        print('DIST_PY_PAYLOAD',name,[str(p.relative_to(out/'entry.dist')) for p in (out/'entry.dist').rglob('*') if p.is_file() and p.suffix in ('.py','.pyc')],flush=True)
        folder=w/'搬迁';folder.mkdir();exe=folder/'app';shutil.move(out/'entry.onefile/entry',exe);shutil.rmtree(src);shutil.rmtree(out)
        empty=w/'empty';empty.mkdir();env=dict(PATH='',HOME=str(empty),TMPDIR=str(empty),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace'))
        moved=run([exe],empty,env)
        trace=[p.read_bytes().lower() for p in w.glob('trace.*')]
        assert sum(b'transferring control:' in p for p in trace)>=2 and not any(q in p for p in trace for q in (b'libpython',b'libcoreclr',b'libhostfxr',b'ryupy.cpython')) and not list(empty.iterdir())
        print('MOVED',name,moved,'matches_cp',moved==cp[0],hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)
        return "native_equal" if native==moved==cp[0] else "native_difference"

def main():
    cli,cp39,cp312,reader=map(lambda p:Path(p).resolve(),sys.argv[1:5])
    assert subprocess.check_output([cp39,'-V']).strip()==b'Python 3.9.25'
    assert subprocess.check_output([cp312,'-V']).strip()==b'Python 3.12.13'
    rows={}
    for name,files in CASES.items():rows[name]=case(name,files,cli,cp39,cp312,reader)
    print('CONDITIONAL_DEF_OBSERVATION_COMPLETE_NOT_PROMOTION',json.dumps(rows,sort_keys=True),flush=True)
if __name__=='__main__':main()
