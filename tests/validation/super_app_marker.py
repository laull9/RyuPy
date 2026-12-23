# 独立标记版不进入性能对照；只在实际首次 super 表构造器执行时观察。
import os,pathlib,shutil,subprocess as sp,sys,tempfile
from types import SimpleNamespace
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests'))
from run_projects_onefile import load_inputs,source_dirs,audit_sources,verified_native
_,rows=load_inputs(root);row=next(r for r in rows if r['id']=='tomli')
external=root/'third_party/projects';base=P(os.environ['RUNNER_TEMP'])/'holder-receipts';base.mkdir();cli=root/'target/release/ryupy'
def run(cmd,cwd,env,oracle=None):
    r=sp.run(cmd,cwd=cwd,env=env,capture_output=True,timeout=360)
    assert r.returncode==0,(cmd,r.stderr[-2200:])
    if oracle is not None: assert (r.stdout,r.stderr)==oracle,(cmd,r.stdout[-500:],r.stderr[-800:],oracle)
    return r
env={k:v for k,v in os.environ.items() if not k.startswith('RYUPY_')}
for label in ('plain-tomli','real-super'):
    top=base/label;top.mkdir();work=top/'source';work.mkdir();entry=work/'entry.py';cwd=top/'cwd';cwd.mkdir();incs=[]
    if label=='plain-tomli':
        src=work/'locked';(src/'_dist').mkdir(parents=True);name='tomli-2.0.1';arc=name+'.tar.gz';shutil.copytree(external/name,src/name);shutil.copy2(external/'_dist'/arc,src/'_dist'/arc)
        audit_sources(root,src,[row]);incs=source_dirs([row],src);shutil.copy2(root/'tests/projects'/row['entry'],entry)
    else:shutil.copy2(root/'tests/e2e/phase2/m2_12_identity_sort_cache.py',entry)
    cp=run([sys.executable,'-BS',entry],cwd,dict(env,PYTHONPATH=os.pathsep.join(incs)));oracle=(cp.stdout,cp.stderr);assert cp.stdout and not cp.stderr
    for mode in ('jit','aot'):
        marker=top/('init-'+mode);args=[arg for inc in incs for arg in ('-I',inc)]
        if mode=='jit':cmd=[cli,'--native','run',entry,*args];e=dict(env,RYUPY_TEST_SUPER_INIT=str(marker))
        else:
            out=work/'out';built=run([cli,'--native','build',entry,'--aot','-o',out,*args],cwd,env)
            exe=verified_native(out,SimpleNamespace(name=entry.stem),built.stderr);dist=out/'entry.dist';rel=exe.relative_to(dist);moved=top/'moved';shutil.copytree(dist,moved)
            assert any(b'entry.dll' in p.read_bytes() and b'RyuPy.Runtime.dll' in p.read_bytes() for p in out.rglob('*.ilc.rsp'))
            shutil.rmtree(work);assert not work.exists();cmd=[moved/rel];e={'PATH':'','LC_ALL':'C.UTF-8','HOME':str(cwd),'TMPDIR':str(cwd),'RYUPY_TEST_SUPER_INIT':str(marker)}
        run(cmd,cwd,e,oracle);count=marker.read_text().splitlines() if marker.exists() else []
        print('SUPER_HOLDER_RECEIPT',label,mode,count,flush=True)
        assert count==(['super-table-initialized'] if label=='real-super' else []),(label,mode,count)
# 对应 PyPic.CallMethod0 的直接运行时覆盖 receiver 重用、祖先替换、删除、越界站点。
mark=base/'xunit-init';got=run(['dotnet','test','runtime/RyuPy.Runtime.Tests','-c','Release','--filter','FullyQualifiedName~DirectPicUsesCurrentSelfAndInvalidatesWholeAncestorChain'],root,dict(env,RYUPY_TEST_SUPER_INIT=str(mark)))
assert b'Passed:     3' in got.stdout and mark.read_text().splitlines()==['super-table-initialized'],(got.stdout[-1800:],mark.exists())
print('SUPER_HOLDER_ACCEPTED actual guarded use, invalidation, repetition and exception; no opt-in marker in product',flush=True)