"""观察完整硬源图的位置、公开模块元数据与目录/单文件载荷，不把虚拟 __file__ 当成已部署 Python 源。"""
import argparse,hashlib,importlib.util,json,shutil,tempfile
from pathlib import Path
spec=importlib.util.spec_from_file_location('native_source_qualification',Path(__file__).with_name('location_oracle.py'))
assert spec and spec.loader
helpers=importlib.util.module_from_spec(spec)
spec.loader.exec_module(helpers)
run,pinned=helpers.run,helpers.pinned

def metadata(positive):
    if positive:
        return b'entry True False False\nunrelated True False False\npackage False 1 True False\nnested False 1 True False\nlocated True\nabsent 11 sentinel False\n'
    return b'entry True False False\nunrelated True False False\npackage True 0 False False\nnested True 0 False False\nlocated False\nloaded 11 True\n'

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for n in ('cli','cp39','cp312'):ap.add_argument(n,type=Path)
    ap.add_argument('--candidate',action='store_true');ap.add_argument('--only',action='append')
    args=ap.parse_args();repo=Path(__file__).resolve().parents[3];cli=args.cli.resolve()
    refs=[p.resolve() for p in [args.cp39,args.cp312]]
    for case in ('path','metadata','mixed','registry','competition','explicit','instance_negative','sortedcontainers','tomli'):
        if args.only and case not in args.only:continue
        with tempfile.TemporaryDirectory(prefix='aot-location-domain-') as tmp:
            root=Path(tmp);src=root/'source';opt=[]
            if case in ('sortedcontainers','tomli'):src.mkdir();pinned(repo,case,src)
            else:
                fixture={'metadata':'native_default_hard_path_metadata','instance_negative':'native_default_hard_path_metadata','mixed':'native_default_hard_path_mixed_families','registry':'native_default_hard_path_registry'}.get(case,'native_default_fromlist_search_path')
                shutil.copytree(repo/'tests/fixtures'/fixture,src,ignore=shutil.ignore_patterns('__pycache__'))
            if case=='instance_negative':
                manifest=root/'instance.json';manifest.write_text(json.dumps({'schema_version':1,'modules':[{'module':'relay','files':[]}]}))
                output=root/'explicit-out';result=run([cli,'--native','build',src/'entry.py','--instance-module','relay','--resources',manifest,'--onefile','-o',output],root)
                assert result[0]!=0 and b'E0100' in result[2] and b'ExecutableRelative' in result[2] and b'gallery' in result[2] and not list(output.rglob('*.ilc.rsp')),(case,result)
                print('EXPLICIT_INSTANCE_NEGATIVE',case,'missing unrelated required closure anchor; no ILC',flush=True)
                continue
            if case=='competition':
                ambiguity=src/'haven/unit';ambiguity.mkdir();(ambiguity/'__init__.py').write_text('other=97\n')
            if case=='explicit':
                resource=root/'request.json';resource.write_text(json.dumps({'schema_version':1,'modules':[{'module':'haven','files':[]}]}))
                opt=['--resources',resource]
            entry=src/'entry.py';a,b=[run([p,'-BS',entry],root) for p in refs]
            assert a==b and a[0]==0 and a[1] and not a[2],(case,a,b)
            jit=run([cli,'run',entry],root);expected_jit=a
            if case in ('mixed','registry'):
                assert b'absent False\n' in a[1]
                expected_jit=(0,a[1].replace(b'absent False\n',b'registry-sibling True True\n'),b'')
            assert jit==expected_jit,(case,a,jit)
            build=root/'out';result=run([cli,'build',entry,'--onefile','-o',build,*opt],root)
            assert result[0]==0 and list(build.rglob('*.ilc.rsp')),(case,result)
            manifests=list((build/'entry.dist').rglob('ryupy-artifact.json'));assert len(manifests)==1,(case,manifests)
            data=json.loads(manifests[0].read_text());mode=data.get('default_source_plan',{}).get('mode')
            if case in ('path','metadata','mixed'):assert (mode=='closed_hard_package_families')==args.candidate,(case,mode)
            if case in ('competition','explicit','registry'):assert mode!='closed_hard_package_families',(case,mode)
            if mode=='closed_hard_package_families':
                assert not data['scope']['automatic_module_locations_complete'] and not data['scope']['resources_included'],(case,data['scope'])
                locations=data['module_locations'];names={x['module_name'] for x in locations}
                assert len(names)==len(locations) and '__main__' not in names and all(x['kind']=='executable_relative' and x['relative_file'].startswith('_internal/resources/v1/') for x in locations)
                if case=='metadata':assert names=={'gallery','gallery.room','gallery.room.panel'},names
                if case=='mixed':assert names=={'depot','depot.panel'},names
            assert not any(p.is_file() and (p.suffix in ('.py','.pyc') or 'libpython' in p.name.lower()) for p in (build/'entry.dist').rglob('*'))
            moved=root/'搬迁';moved.mkdir();app=moved/'app';shutil.move(build/'entry.onefile/entry',app)
            shutil.rmtree(build);shutil.rmtree(src)
            empty=root/'empty';empty.mkdir();env=dict(PATH='',HOME=str(empty),TMPDIR=str(empty),DOTNET_ROOT='/missing',PYTHONHOME='/missing',PYTHONPATH='/missing',LC_ALL='C.UTF-8',LD_DEBUG='files',LD_DEBUG_OUTPUT=str(root/'loader'))
            got=run([app],empty,env);expected=a
            if case=='registry':expected=expected_jit
            if case=='mixed':
                schema=b'external-metadata True True\n'
                local=b'package-initial False 1 3\nnot-found 13 unset False\n' if args.candidate else b'package-initial True 0 3\nloaded 13 True\n'
                expected=(0,b'source 19 hard True\nregistry-sibling True True\n'+schema+local,b'')
            if case=='metadata':expected=(0,metadata(args.candidate),b'')
            if case=='path' and not args.candidate or case in ('competition','explicit'):expected=(0,b'loaded 7 True\n',b'')
            print('HARD_AOT_OBSERVATION',case,mode,'CP',a,'JIT',jit,'ONEFILE',got,flush=True)
            assert got==expected,(case,mode,expected,got)
            logs=[p.read_bytes().lower() for p in root.glob('loader.*')]
            assert sum(b'transferring control:' in log for log in logs)>=2 and not any(k in log for log in logs for k in (b'libpython',b'ryupy.cpython',b'libhostfxr',b'libcoreclr'))
            assert not list(empty.iterdir())
            print('HARD_AOT_PATH',case,mode,'CP',a,'JIT',jit,'ONEFILE',got,'BINARY',hashlib.sha256(app.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':main()
