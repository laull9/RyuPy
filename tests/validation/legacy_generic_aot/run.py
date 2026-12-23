"""Linux-only; verify the actual released worker and the exact OneFile execution graph."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import traceback
from types import SimpleNamespace
import xml.etree.ElementTree as ET


HERE = Path(__file__).resolve().parent
FIX = HERE.parent / 'legacy_generic'
LEGACY = HERE.parent / 'legacy_super'
GATE = HERE.parent / 'native_async_context_aot/run.py'
A = runpy.run_path(str(GATE))
check, sha, validate_tree, run_app = [A[k] for k in ('check','sha','validate_tree','run_app')]
J = runpy.run_path(str(FIX / 'run.py'))
run, save = J['run'], J['save']
GOOD, HELD, REJECT = J['POS'], J['HELD'], J['REJECT']
FRAME = ('plain','mixed','publish')
GUARDED = ('mixed','publish','impostor','ordinary')


def origins(modules, src, pause, case):
    names = {'__main__': src}
    if case in FRAME:
        names['pause'] = pause
    expected = set(names)
    if case != 'plain':
        expected.add('typing')
    check(set(modules) == expected, 'unexpected graph')
    if 'typing' in expected:
        check(modules['typing']['provider']=='csharp_runtime', 'typing provider')
    for key, path in names.items():
        row = modules[key]
        check(row['provider'] == 'user_source' and Path(row['source']).resolve(strict=True) == path,
              'source origin mismatch: ' + key)


def verify_calls(raw, case):
    guards, frames = [], []
    for line in raw.decode().splitlines():
        method,*calls=line.split()
        names=[]
        for token in calls:
            offset, opcode, target = token.split(':')
            check(int(offset,16)>=0 and opcode=='call','not a direct call')
            names.append(target)
            if target=='PyOps.CallZeroWithFrame':
                frames.append(method)
        alias = 'PyRuntimeBases.ValidateLegacyAlias'
        if alias in names:
            chain=['PyRuntimeBases.Validate',alias,'PyOps.PrepareRuntimeDerivedClass','PyOps.CellNew',
                   'PyOps.FinalizeOrdinaryClass','PyModuleInstances.ClassCellGuard','PyOps.CellSet']
            start=names.index(alias)-1
            check(names.count(alias)==1 and method.endswith('___module_main')
                  and names[start:start+len(chain)]==chain,'wrong alias path')
            guards.append(method)
    check(len(guards)==int(case in GUARDED),'unexpected alias calls')
    if case in FRAME:
        check(len(frames)==3 and sum(m.endswith('_sync') for m in frames)==1
              and sum('_run$resume' in m for m in frames)==2, 'missing sync or resume transport')


def inspect_il(d, label, pe, case):
    p = run(d,label, [shutil.which('dotnet'), checker, pe])
    check(p.returncode == 0 and not p.stderr,'IL checker failed')
    verify_calls(p.stdout, case)


def ilc(root, embedded, d, src, pause, case):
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
    origins(modules, src, pause, case)
    pe = Path(bindings['minimal.dll']['path'])
    image = pe.read_bytes()
    check(image[:2] == b'MZ', 'no PE')
    inspect_il(d, 'il-aot', pe, case)
    shutil.copyfile(pe, d / 'ilc-input.dll')
    for file in (plan, project, rsp):
        shutil.copyfile(file, d / file.name)
    return dict(inputs=bindings, response=sha(rsp), host=name)


def publish(result, target, arm, mode, case):
    from benchlib.artifact import verified_native
    from manifest_verify import verify_manifest
    single = mode == 'onefile'
    d = result / (arm + '-' + mode + '-' + case)
    d.mkdir()
    tool = target / 'debug/ryupy'
    embedded, = tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    tools = json.loads((result / (arm+'-generic-tools.json')).read_bytes())
    check(tools == dict(runtime=sha(embedded), compiler=sha(tool)), 'not the same JIT toolchain')
    negative = case in REJECT or (arm=='stock' and case=='mixed')
    hold = J['OLD'] if arm=='stock' else HELD.get(case)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        root = Path(temp)
        # Keep the same launcher basename as the audited pin_worker protocol.
        src, out = root / 'minimal.py', root / 'out'
        deps = root / 'deps'
        deps.mkdir()
        pause = deps / 'pause.py'
        fixture = FIX / (case+'.py')
        for path, original in [(src, fixture), (pause, LEGACY / 'pause.py')]:
            path.write_bytes(original.read_bytes())
            path.chmod(0o444)
        jit = result / (arm + '-generic-' + case)
        scope = json.loads((jit / 'scope.json').read_bytes())
        check(scope['entry'] == sha(src) and scope['files'] == {'pause.py':sha(pause)}
              and scope['flags'] == [], 'different than JIT inputs')
        args = [tool, '--native', 'build', src, '-I', deps,
                '--onefile' if single else '--aot', '--diagnostic-stages', '-o', out]
        r = run(d, 'build', args, timeout=1200)
        check(sha(src) == sha(fixture) and sha(pause) == sha(LEGACY/'pause.py'), 'source mutation')
        if negative:
            reason = '生成器内零参 super'.encode()
            check(r.returncode == 1 and b'[E0100]' in r.stderr and reason in r.stderr, 'wrong refusal')
            check(not list(out.rglob('*.ilc.rsp')) and not list(out.rglob('minimal')), 'unexpected publish')
            return 'BUILD_HELD'
        check(r.returncode == 0, 'native publication failed: ' + repr(r.stderr[-900:]))
        cp = (result / (case + '-3.12.13.stdout')).read_bytes()
        check(cp and cp == (result / (case + '-3.9.25.stdout')).read_bytes(), 'CP drift')
        check(hold is None or hold != cp, 'expected explicit divergence, not a match')
        oracle = A['digest'](hold or cp)
        check(oracle == sha(jit / 'plain.stdout') == sha(jit / 'traced.stdout'), 'JIT drift')
        inspect_il(d,'il-jit',jit / 'moved 异地/internal/main.dll',case)
        check(sha(embedded) == sha(jit / 'moved 异地/internal/RyuPy.Runtime.dll'), 'JIT runtime drift')
        app = verified_native(out, SimpleNamespace(name='minimal'), r.stderr, mode=mode)
        dist = out / 'minimal.dist'
        worker = dist / 'minimal'
        expected = sha(worker)
        validate_tree(dist)
        manifest = verify_manifest(dist, worker, 'linux-x64', '10.0.404')
        (d / 'manifest.json').write_text(json.dumps(manifest, indent=2))
        info = ilc(out / 'minimal.build', embedded, d, src, pause, case)
        info.update(cp_sha256=A['digest'](cp), compatibility=hold is None)
        if single:
            check(app == out / 'minimal.onefile/minimal' and list(app.parent.iterdir()) == [app], 'onefile layout')
            validate_tree(app.parent)
            check(sha(app) != expected, 'launcher not distinct')
        else:
            check(app == worker, 'directory entry')
        launcher = d / '原样 搬迁' / 'minimal'
        shutil.copytree(app.parent, launcher.parent)
        check(sha(launcher) == sha(app), 'relocation drift')
        info.update(compiler=sha(tool), source=sha(src), pause=sha(pause), oracle=oracle,
                     worker_sha256=expected, launcher_sha256=sha(app))
    check(not root.exists(), 'original source or publish survived')
    (d / 'inputs.json').write_text(json.dumps(info, indent=2))
    info.update(run_app(d, launcher, oracle, expected, single))
    check(sha(launcher) == info['launcher_sha256'], 'launcher changed')
    (d / 'verified.json').write_text(json.dumps(info, indent=2))
    print(mode, case, info, flush=True)
    return 'MOVED_MATCH' if hold is None else 'RUNTIME_HELD'


def selftest():
    import copy
    src, pause = HERE/'run.py', LEGACY/'pause.py'
    modules = {k:dict(provider='user_source',source=str(v)) for k,v in [('__main__',src), ('pause',pause)]}
    modules['typing'] = dict(provider='csharp_runtime')
    origins(modules, src, pause, 'mixed')
    for edit in range(4):
        bad = copy.deepcopy(modules)
        if edit == 0:
            bad['pause']['source'] = str(src)
        elif edit == 1:
            bad['pause']['provider'] = 'csharp_runtime'
        elif edit == 2:
            del bad['pause']
        else:
            bad['proxy'] = bad['pause']
        try:
            origins(bad,src,pause,'mixed')
        except RuntimeError:
            continue
        raise AssertionError('origin impostor accepted')
    valid = b'm0_sync 1:call:PyOps.CallZeroWithFrame\nm0_run$resume1 1:call:PyOps.CallZeroWithFrame 2:call:PyOps.CallZeroWithFrame\n'
    verify_calls(valid,'plain')
    for wrong,case in [(valid,'mixed'),(b'','mixed'),(valid.replace(b'call:', b'callvirt:'),'plain')]:
        try:
            verify_calls(wrong,case)
        except RuntimeError:
            continue
        raise AssertionError('IL guard did not reject')
    print('source and IL guard controls OK')


if __name__ == '__main__':
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    if sys.argv[1:] == ['--selftest']:
        selftest()
        sys.exit()
    result, target, checker = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
    sys.path.insert(0, str(Path.cwd() / 'tests'))
    actual = {}
    expected = {}
    for arm in ('stock', 'trial'):
        cases = ('mixed','smoke') if arm == 'stock' else REJECT + GOOD + tuple(HELD)
        for case in cases:
            for mode in ('standalone','onefile'):
                key = f'{arm}-{mode}-{case}'
                negative = case in REJECT or (arm=='stock' and case=='mixed')
                expected[key] = 'BUILD_HELD' if negative else (
                    'RUNTIME_HELD' if arm=='stock' or case in HELD else 'MOVED_MATCH')
                try:
                    actual[key] = publish(result, target / ('target-'+arm), arm, mode, case)
                except Exception:
                    actual[key] = 'FAIL'
                    (result / (key+'.failure.txt')).write_text(traceback.format_exc())
                print(key,actual[key],flush=True)
                save(result / 'aot-results.json', actual)
    if len(expected) != 26 or actual != expected or 'FAIL' in actual.values():
        raise RuntimeError(('unqualified', actual))
