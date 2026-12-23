"""Original leaf only, unmodified JIT candidate. AOT failures must fail both the summary and job."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from types import SimpleNamespace
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
FIX=HERE.parent/'async_resource_consumer'
A=runpy.run_path(str(HERE.parent/'native_async_context_aot/run.py'))
J=runpy.run_path(str(FIX/'run.py'))
run,save=J['run'],J['save']
check,sha,validate_tree,pin_worker,verify_pin,trace_exec=[A[k] for k in
    ('check','sha','validate_tree','pin_worker','verify_pin','trace_exec')]


def origins(modules, src, owner, baseline):
    check(set(modules)==set(baseline), 'graph keys changed')
    for key, row in modules.items():
        for field in ('provider','status','registration','dependencies','imports','missing_dependencies'):
            check(row.get(field)==baseline[key].get(field), 'graph drift: '+key+' '+field)
    for key,path in [('__main__',src),('_resources',owner)]:
        row=modules[key]
        check(row['provider']=='user_source' and row['registration']=='active'
              and Path(row['source']).resolve(strict=True)==path, 'wrong source owner')
    check(modules['_resources']['missing_dependencies']==['typing_extensions'] and
          modules['typing_extensions']['status']=='dependency_missing', 'conditional edge lost')


def verify_calls(raw):
    graph={}
    for line in raw.decode().splitlines():
        method,*calls=line.split()
        check(method not in graph,'ambiguous owner')
        graph[method]=[]
        for token in calls:
            offset,opcode,target=token.split(':')
            check(int(offset,16)>=0 and opcode=='call','indirect')
            graph[method].append(target)
    def calls(prefix):
        result,=[row for member,row in graph.items() if member.startswith(prefix)]
        return result
    root=calls('m1___module_main')
    check(root.count('PyOps.PrepareAbcRoot')==1 and root[-1]=='PyOps.FinalizeOrdinaryClass','missing ABC root')
    check('PyModules.ImportAttr' in calls('m0___module_main'),'missing import')
    check(calls('m1___aexit__$resume')==['PyOps.CoroutineAwaitStart'],'missing actual exit')
    check(calls('m0_aclose$resume')==['PyOps.CoroutineAwaitStart'],'missing subclass await')
    check(calls('m0_run$resume')==['PyOps.CoroutineEnterAwaitStart','PyOps.CoroutineExitAwaitStart',
                                  'PyOps.CoroutineExitAwaitStart'],'missing async-with paths')


def inspect_il(d,label,pe):
    p=run(d,label,[shutil.which('dotnet'),checker,pe])
    check(not p.returncode and not p.stderr,'IL checker failed')
    verify_calls(p.stdout)


def ilc(root, embedded, d, src, owner, baseline):
    project, = root.rglob('Host.csproj')
    host = project.parent
    xml = ET.parse(project)
    name = xml.findtext('./PropertyGroup/AssemblyName')
    check(name.startswith('RyuPyAotHost_') and xml.findtext('./PropertyGroup/PublishAot') == 'true',
          'unexpected publish host')
    refs = xml.findall('./ItemGroup/Reference/HintPath')
    targets = {Path(p.text).name: Path(p.text) for p in refs}
    check(len(refs) == 2 and set(targets) == {'minimal.dll', 'RyuPy.Runtime.dll'}, 'host refs')
    check(sha(targets['RyuPy.Runtime.dll']) == sha(embedded), 'runtime drift')
    rsp, = root.rglob('*.ilc.rsp')
    bindings = {}
    for line in rsp.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        ref = line.startswith('-r:')
        candidate = Path(line.removeprefix('-r:').strip('"'))
        key = candidate.name
        check(key.lower() != 'ryupy.cpython.dll' and 'libpython' not in key.lower(), 'unexpected provider in ILC')
        if key not in targets and key != name + '.dll':
            continue
        check(key not in bindings and ref == (key in targets), 'duplicate or misclassified ILC input')
        path = (host / candidate).resolve(strict=True)
        check(path.is_relative_to(root) and (not ref or sha(path) == sha(targets[key])), 'ILC input drift')
        bindings[key] = dict(path=str(path), sha256=sha(path))
    check(set(bindings) == {*targets, name + '.dll'}, 'incomplete ILC binding')
    check((host / 'sdk.version').read_text(encoding='utf-8-sig').strip() == '10.0.404', 'host SDK drift')
    check(sha(host.parent / 'publish' / name) == sha(root.parent / 'minimal.dist/minimal'), 'SDK worker drift')
    plan, = root.rglob('minimal.source-plan.json')
    modules = json.loads(plan.read_bytes())['modules']
    origins(modules, src, owner, baseline)
    pe = Path(bindings['minimal.dll']['path'])
    image = pe.read_bytes()
    check(image[:2] == b'MZ', 'no PE')
    inspect_il(d, 'il-aot', pe)
    shutil.copyfile(pe, d / 'ilc-input.dll')
    for file in (plan, project, rsp):
        shutil.copyfile(file, d / file.name)
    return dict(inputs=bindings, response=sha(rsp), host=name)



def run_app(d, launcher, oracle, expected, single):
    cwd, tmp, home = (d / name for name in ('clean cwd', 'tmp', 'home'))
    for p in (cwd, tmp, home):
        p.mkdir(mode=0o700)
    env = dict(PATH='/missing', PYTHONHOME='/missing', PYTHONPATH='/missing', DOTNET_ROOT='/missing',
               HOME=str(home), TMPDIR=str(tmp), LC_ALL='C.UTF-8')
    # First run is completely uninstrumented. The second is for file and exec evidence.
    for label in ('plain', 'traced'):
        trace = d / 'trace.txt'
        args = [str(launcher)]
        if label == 'traced':
            args = [shutil.which('strace'), '-f', '-s', '4096', '-e', 'trace=%file,execve,execveat',
                    '-o', str(trace), '--', *args]
        pin = None
        with (d / (label + '.stdout')).open('wb') as out, (d / (label + '.stderr')).open('wb') as err:
            with subprocess.Popen(args, cwd=cwd, env=env, stdout=out, stderr=err) as p:
                try:
                    end = time.monotonic() + 60
                    if single and label == 'traced':
                        while p.poll() is None and time.monotonic() < end:
                            pin = pin_worker(tmp)
                            if pin:
                                break
                            time.sleep(.0005)
                    code = p.wait(timeout=max(.1, end - time.monotonic()))
                except BaseException:
                    p.kill()
                    raise
        (d / (label + '.exit')).write_text(str(code))
        check(not list(tmp.glob('ryupy-onefile-*')), 'private launcher residue')
    child, observed = verify_pin(pin, expected) if single else (None, sha(launcher))
    return {'exec': trace_exec(trace.read_bytes(), launcher, child), 'observed_worker_sha256': observed}



def publish(result,target,mode):
    from benchlib.artifact import verified_native
    from manifest_verify import verify_manifest
    single=mode=='onefile'
    d=result/mode
    d.mkdir()
    tool=target/'target-diagnostic/debug/ryupy'
    embedded,=tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    check(json.loads((result/'tools.json').read_bytes())==dict(runtime=sha(embedded),compiler=sha(tool)),
          'toolchain changed')
    jit=result/'consumer'
    baseline=json.loads((jit/'plan.json').read_bytes())['modules']
    cp=(result/'3.12.13-consumer.stdout').read_bytes()
    oracle=A['digest'](cp)
    check(oracle=='afbffa861369c33190faafdbb18fb4b9a8ec2aaf4c7b1fd88a792c15462dc30a'
          and cp==(result/'3.13.3-consumer.stdout').read_bytes()
          and oracle==sha(jit/'plain.stdout')==sha(jit/'traced.stdout'),'oracle changed')
    inspect_il(d,'il-jit',jit/'moved 异地/internal/main.dll')
    with tempfile.TemporaryDirectory(dir=target) as temp:
        root=Path(temp)
        src,out,deps=root/'minimal.py',root/'out',root/'deps'
        deps.mkdir()
        owner=deps/'_resources.py'
        for path,original in [(src,FIX/'consumer.py'),(owner,target/'locked/anyio/abc/_resources.py')]:
            path.write_bytes(original.read_bytes())
            path.chmod(0o444)
        scope=json.loads((jit/'scope.json').read_bytes())
        check(scope==dict(entry=sha(src),dependencies={'_resources.py':sha(owner)})
              and sha(owner)==J['OWNER'],'not identical to JIT')
        args=[tool,'--native','build',src,'-I',deps,'--onefile' if single else '--aot','--diagnostic-stages','-o',out]
        r=run(d,'build',args,timeout=1200)
        check(sha(src)==scope['entry'] and sha(owner)==J['OWNER'],'source mutation')
        if r.returncode:
            for p in out.rglob('*'):
                if p.name.endswith(('.source-plan.json','.ilc.rsp','Host.csproj')):
                    shutil.copyfile(p,d/p.name)
            return 'BUILD_FAILURE'
        app = verified_native(out, SimpleNamespace(name='minimal'), r.stderr, mode=mode)
        dist = out / 'minimal.dist'
        worker = dist / 'minimal'
        expected = sha(worker)
        validate_tree(dist)
        manifest = verify_manifest(dist, worker, 'linux-x64', '10.0.404')
        (d / 'manifest.json').write_text(json.dumps(manifest, indent=2))
        info = ilc(out / 'minimal.build', embedded, d, src, owner, baseline)
        info.update(cp_sha256=A['digest'](cp), package_complete=False)
        if single:
            check(app == out / 'minimal.onefile/minimal' and list(app.parent.iterdir()) == [app], 'onefile layout')
            validate_tree(app.parent)
            check(sha(app) != expected, 'launcher not distinct')
        else:
            check(app == worker, 'directory entry')
        launcher = d / '原样 搬迁' / 'minimal'
        shutil.copytree(app.parent, launcher.parent)
        check(sha(launcher) == sha(app), 'relocation drift')
        info.update(compiler=sha(tool), source=sha(src), owner=sha(owner), oracle=oracle,
                     worker_sha256=expected, launcher_sha256=sha(app))
    check(not root.exists(), 'original source or publish survived')
    (d / 'inputs.json').write_text(json.dumps(info, indent=2))

    info.update(run_app(d,launcher,oracle,expected,single))
    check(sha(launcher)==info['launcher_sha256'],'launcher changed')
    save(d/'transport.json',info)
    for ext in ('stdout','stderr','exit'):
        check((d/('plain.'+ext)).read_bytes()==(d/('traced.'+ext)).read_bytes(),'trace changed output')
    if ((d/'plain.exit').read_text()!='0' or (d/'plain.stderr').stat().st_size or sha(d/'plain.stdout')!=oracle):
        return 'RUNTIME_FAILURE'
    save(d/'verified.json',info)
    return 'MOVED_MATCH'


if __name__=='__main__':
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    result,target,checker=[Path(p).resolve(strict=True) for p in sys.argv[1:]]
    sys.path.insert(0,str(Path.cwd()/'tests'))
    actual={}
    for mode in ('standalone','onefile'):
        try:
            actual[mode]=publish(result,target,mode)
        except Exception as error:
            actual[mode]='OBSERVER_NO_RESULT' if 'OBSERVER_NO_RESULT' in str(error) else 'UNVERIFIED'
            (result/(mode+'.failure.txt')).write_text(traceback.format_exc())
        print(mode,actual[mode],flush=True)
        save(result/'aot-results.json',actual)
    check(actual==dict(standalone='MOVED_MATCH',onefile='MOVED_MATCH'),'not qualified')
