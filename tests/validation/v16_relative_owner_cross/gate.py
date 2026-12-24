"""待v16实际提交后的测试专用跨域实物。先证明原v15真实行为，后按实际新权限比较。"""
import argparse, hashlib, importlib.util, json, os, shutil, subprocess, tempfile, traceback
from pathlib import Path

CASES = ('class_namespace', 'class_from_guard', 'instance_auto', 'cold_c3',
         'cold_explicit', 'warm_module', 'warm_package', 'instance_explicit')

def run(args, wd, env=None):
    p = subprocess.run(list(map(str,args)), cwd=wd, env=env, capture_output=True, timeout=900)
    return p.returncode,p.stdout,p.stderr

def relative_files(with_class=False, from_guard=False):
    files = {
        'grove/__init__.py':'',
        'grove/side.py':"value='grove'\nother=3\n",
        'marsh/__init__.py':'',
        'marsh/side.py':"value='marsh'\nother=11\n",
        'grove/reader.py':"""def live():
    global __package__
    __package__='marsh'
    from .side import value, other
    print('relative',value,other)
""",
    }
    preface=''
    if with_class:
        preface="""local='module'
class Box:
    import math as local
    observed=local
    answer=int(local.sqrt(9))
def selected():
    import math
    return Box.observed is math
print('class',selected(),Box.answer,local)
"""
    if from_guard:
        preface="""class Box:
    from .side import value as item
print(Box.item)
"""
    files['grove/reader.py']=preface+files['grove/reader.py']
    return files, "import grove.reader as relative_reader\nimport marsh.side\nrelative_reader.live()\n"

def write_files(root,files):
    for name,content in files.items():
        p=root/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(content)

def configure(repo,src,case):
    if case in ('warm_module','warm_package','instance_explicit'):
        fixture='native_resolved_fromlist_retry' if case=='warm_module' else 'native_default_warm_package'
        shutil.copytree(repo/'tests/fixtures'/fixture,src,ignore=shutil.ignore_patterns('__pycache__'))
        entry=src/'entry.py'
        if case=='instance_explicit':
            p=src/'counter.py'
            p.write_bytes(p.read_bytes()+b'\ndef current():\n    return attempt\n')
    else:
        src.mkdir()
        entry=src/'entry.py'
        entry.write_text('')
    if case in ('cold_c3','cold_explicit'):
        path=repo/'tests/aot/ordinary_mi/package_member_controls.py'
        sp=importlib.util.spec_from_file_location('source_graph',path)
        module=importlib.util.module_from_spec(sp);sp.loader.exec_module(module)
        fixture=module.graph('plain' if case=='cold_c3' else 'no_location')
        write_files(src,fixture)
    elif case=='instance_auto':
        write_files(src,{'demand.py':"def label(): return globals()['__name__']\n"})
        entry.write_text('import demand\nprint("context",demand.label())\n')
    extra,invocation=relative_files(case=='class_namespace',case=='class_from_guard')
    write_files(src,extra)
    entry.write_text(entry.read_text()+'\n'+invocation)
    return entry

def inspect_pe(inspector,pe,w,case,mode,baseline):
    got=run(['dotnet',inspector,pe],w)
    assert got[0]==0 and not got[2],got
    rows=got[1].decode().splitlines()
    print('PHYSICAL',case,mode,rows,flush=True)
    actual=[x for x in rows if x.startswith('RELATIVE ') and ' grove.reader ' in x]
    qualified_case=case in ('class_namespace','warm_module','warm_package')
    assert bool(actual)==(qualified_case and not baseline),(case,mode,rows)
    instance=[x.split()[1] for x in rows if x.startswith('INSTANCE ')]
    want='demand' if case in ('instance_auto','cold_c3') else 'counter' if case=='instance_explicit' else None
    assert instance==([want] if want else []),(case,mode,instance)
    if case in ('instance_auto','cold_c3','cold_explicit','instance_explicit'):
        assert not any(x.startswith('RELATIVE ') for x in rows),(case,mode,rows)
    if case in ('cold_c3','cold_explicit') and mode=='OneFile':
        assert any(x.startswith('OP ReadLinkedPackageMember ') and x.endswith(' door Public') for x in rows),(case,rows)
    if case in ('warm_module','warm_package'):
        owner,key=('tundra','ice') if case=='warm_module' else ('cairn','node')
        assert any(x.startswith('VERIFIED '+owner+' ') and ' '+owner+'.'+key+' ' in x for x in rows),(case,rows)
    if case=='instance_explicit':
        assert not any(x.startswith('VERIFIED ') for x in rows),(case,rows)
    if case=='class_namespace':
        # 实际类前言直接import与class finish 在同一个初始化方法；不凭源码名字授予权限。
        finished={x.split()[1] for x in rows if x.startswith('CLASS_FINISH ')}
        assert any(x.startswith('IMPORT ') and x.endswith(' math') and x.split()[1] in finished for x in rows),(case,rows)

def main():
    p=argparse.ArgumentParser()
    for name in ('repo','cli','cp39','cp312','inspector'):p.add_argument(name,type=Path)
    p.add_argument('--baseline',action='store_true')
    p.add_argument('--case',choices=CASES,action='append')
    p.add_argument('--cp-only',action='store_true')
    a=p.parse_args()
    repo,cli,cp39,cp312,inspector=[getattr(a,k).resolve() for k in ('repo','cli','cp39','cp312','inspector')]
    if not a.cp_only:
        assert subprocess.check_output([cp39,'-V']).strip()==b'Python 3.9.25'
        assert subprocess.check_output([cp312,'-V']).strip()==b'Python 3.12.13'
    failed=[]
    for case in a.case or CASES:
        try:
            exercise(a,repo,cli,cp39,cp312,inspector,case)
        except Exception:
            traceback.print_exc()
            failed.append(case)
    print('CROSS_FAILURES',failed,flush=True)
    assert not failed

def exercise(a,repo,cli,cp39,cp312,inspector,case):
    with tempfile.TemporaryDirectory(prefix='ryu-v16-cross-') as temp:
        w=Path(temp);src=w/'src';entry=configure(repo,src,case)
        cp=[run([x,'-BS',entry],w) for x in (cp39,cp312)]
        assert cp[0]==cp[1] and cp[0][0]==0 and not cp[0][2],(case,cp)
        print('CP',case,cp[0],flush=True)
        if a.cp_only:return
        correct=case in ('class_namespace','warm_module','warm_package') and not a.baseline
        expected=cp[0]
        if not correct:
            expected=(0,expected[1].replace(b'relative marsh 11',b'relative grove 3'),b'')
        if case=='instance_explicit':
            expected=(0,expected[1].replace(b'2 True False',b'2 True True'),b'')
        jit_args=['--instance-module','counter'] if case=='instance_explicit' else []
        if case!='cold_explicit':
            jit=run([cli,'--native','run',entry,*jit_args],w)
            print('JIT',case,jit,'matches_cp',jit==cp[0],flush=True)
            if case=='class_from_guard':
                assert jit[0]!=0 and b'E0100' in jit[2],jit
            else:
                assert jit==expected,(case,expected,jit)
                inspect_pe(inspector,src/'__pycache__/entry/internal/entry.dll',w,case,'JIT',a.baseline)
        b=w/'build'
        args=[cli,'--native','build',entry,'--onefile','-o',b,*jit_args]
        if case in ('cold_explicit','instance_explicit'):
            modules=['door'] if case=='cold_explicit' else ['counter','cairn','cairn.node']
            manifest=w/'resources.json';manifest.write_text(json.dumps({'schema_version':1,'modules':[{'module':n,'files':[]} for n in modules]}))
            if case=='instance_explicit':
                # 旧真实红是后加的普通源码闭包缺实际资源锚。先保持完全相同manifest的负控，
                # 然后才明确列出同图所有真实硬源；不给未声明源或其它模式新的权限。
                bad=w/'bad'
                missing=run([cli,'--native','build',entry,'--onefile','-o',bad,*jit_args,'--resources',manifest],w)
                assert missing[0]!=0 and b'E0100' in missing[2] and b'grove' in missing[2] and b'ExecutableRelative' in missing[2] and not list(bad.rglob('*.ilc.rsp')) and not list(bad.rglob('entry.dll')),missing
                print('MISSING_ANCHOR_GUARD',missing[2].decode(errors='replace'),flush=True)
                modules+=['grove','grove.reader','grove.side','marsh','marsh.side']
                manifest.write_text(json.dumps({'schema_version':1,'modules':[{'module':n,'files':[]} for n in modules]}))
                shutil.rmtree(bad,ignore_errors=True)
            args+=['--resources',manifest]
        built=run(args,w)
        print('BUILD',case,built[0],built[2].decode(errors='replace'),flush=True)
        if case=='class_from_guard':
            assert built[0]!=0 and b'E0100' in built[2] and not list(b.rglob('*.ilc.rsp')),built
            return
        assert built[0]==0 and list(b.rglob('*.ilc.rsp')),built
        pe,=[v for v in (b/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
        inspect_pe(inspector,pe,w,case,'OneFile',a.baseline)
        assert not [v for v in (b/'entry.dist').rglob('*') if v.is_file() and (v.suffix in('.py','.pyc') or 'libpython' in v.name.lower())]
        folder=w/'搬迁';folder.mkdir();exe=folder/'app';shutil.move(b/'entry.onefile/entry',exe);shutil.rmtree(src);shutil.rmtree(b)
        if case in ('cold_explicit','instance_explicit'):manifest.unlink()
        empty=w/'empty';empty.mkdir()
        env=dict(PATH='',HOME=str(empty),TMPDIR=str(empty),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace'))
        actual=run([exe],empty,env)
        assert actual==expected,(case,expected,actual)
        traces=[v.read_bytes().lower() for v in w.glob('trace.*')]
        assert sum(b'transferring control:' in v for v in traces)>=2 and not any(k in t for t in traces for k in (b'libpython',b'ryupy.cpython',b'libcoreclr',b'libhostfxr')) and not list(empty.iterdir())
        print('MOVED',case,actual,'matches_cp',actual==cp[0],hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)

if __name__=='__main__':main()
