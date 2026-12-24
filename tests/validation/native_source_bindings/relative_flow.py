"""实际定义域的完整 CLI 与搬迁验证；版本警告不同及保守拒绝分别列出。"""
from pathlib import Path
import argparse,hashlib,importlib.util,os,shutil,tempfile
spec=importlib.util.spec_from_file_location('location',Path(__file__).with_name('location_oracle.py'))
h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)
def main():
    p=argparse.ArgumentParser()
    for k in ('cli','cp39','cp312','inspector'):p.add_argument(k,type=Path)
    p.add_argument('--old',action='store_true');p.add_argument('--onefile',action='store_true');p.add_argument('--only',action='append')
    a=p.parse_args();root=Path(__file__).resolve().parents[3];cli=a.cli.resolve()
    def pe(case,path,work):
        result=h.run(['dotnet',a.inspector.resolve(),path],work);assert result[0]==0 and not result[2],(case,result)
        lines=result[1].decode().splitlines()
        uses=[line for line in lines if line.startswith('RELATIVE ')]
        if a.old:assert not uses,(case,uses)
        else:assert uses,(case,lines)
        return uses
    cases=('context','transaction','branches','effects','unproved','colorama','wcwidth','sortedcontainers','tomli')
    for case in cases:
        if a.only and case not in a.only:continue
        with tempfile.TemporaryDirectory(prefix='ryu-relative-flow-') as raw:
            w=Path(raw);s=w/'src';locked=case in cases[5:]
            if locked:s.mkdir();h.pinned(root,case,s)
            else:shutil.copytree(root/'tests/fixtures'/('native_default_relative_'+case),s,ignore=shutil.ignore_patterns('__pycache__'))
            entry=s/'entry.py';cp39,cp312=[h.run([x.resolve(),'-BS',entry],w) for x in (a.cp39,a.cp312)]
            assert cp39[0]==cp312[0]==0 and not cp39[2] and not cp312[2],(case,cp39,cp312)
            if case in ('transaction','effects'):
                assert b'DeprecationWarning' in cp312[1] and cp39[1]==cp312[1].replace(b'DeprecationWarning',b'ImportWarning'),(case,cp39,cp312)
            else:assert cp39==cp312,(case,cp39,cp312)
            expected=cp312
            if a.old and not locked:
                expected=(0,{'context':b'grove 3\n'*8,'transaction':b'bound grove 1\n0 False\nbound grove 1\n0 False\nbound grove 1\n0\n','branches':b'forest None\n'*2,'effects':b'loaded first\n'*3,'unproved':b'local unexpected\n'}[case],b'')
            elif case=='unproved':assert cp312[1]==b'ModuleNotFoundError\n';expected=(0,b'NotImplementedError\n',b'')
            result=h.run([cli,'run',entry],w);assert expected==result,(case,cp39,cp312,expected,result)
            calls=pe(case,s/'__pycache__/entry/internal/entry.dll',w)
            print('RELATIVE_JIT',case,cp39,cp312,result,calls,flush=True)
            if not a.onefile:continue
            build=w/'build'
            b=h.run([cli,'build',entry,'--onefile','-o',build],w)
            assert b[0]==0 and list(build.rglob('*.ilc.rsp')),(case,b)
            dll,=[v for v in (build/'entry.build').rglob('entry.dll') if v.parent.name.startswith('attempt-')]
            calls=pe(case,dll,w)
            assert not [v for v in (build/'entry.dist').rglob('*') if v.is_file() and (v.suffix in ('.py','.pyc') or 'libpython' in v.name.lower())]
            moved=w/'异地';moved.mkdir();app=moved/'app';shutil.move(build/'entry.onefile/entry',app);shutil.rmtree(build);shutil.rmtree(s)
            empty=w/'empty';empty.mkdir();env=dict(PATH='',HOME=str(empty),TMPDIR=str(empty),PYTHONHOME='/missing',PYTHONPATH='/missing',DOTNET_ROOT='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(w/'trace'))
            got=h.run([app],empty,env);assert got==expected,(case,expected,got)
            traces=[v.read_bytes().lower() for v in w.glob('trace.*')]
            assert sum(b'transferring control:' in v for v in traces)>=2 and not any(s in v for v in traces for s in (b'libpython',b'libcoreclr',b'libhostfxr',b'ryupy.cpython'))
            assert not list(empty.iterdir())
            print('RELATIVE_ONEFILE',case,got,calls,'SHA256',hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':main()
