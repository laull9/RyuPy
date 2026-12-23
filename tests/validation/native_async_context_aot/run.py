"""Linux-only; verify the actual released worker and the exact OneFile execution graph."""
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import xml.etree.ElementTree as ET

FORBIDDEN = re.compile(rb'libpython|ryupy\.cpython|cpython-provider\.json|\.py[coz]?(?:"|$)|'
                       rb'libcoreclr|libhostfxr|libhostpolicy|libclrjit|/dotnet(?:"|$)', re.I)


def check(condition, name):
    if not condition:
        raise RuntimeError(name)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def evidence(d, name, result):
    (d / (name + '.stdout')).write_bytes(result.stdout)
    (d / (name + '.stderr')).write_bytes(result.stderr)
    (d / (name + '.exit')).write_text(str(result.returncode))


def trace_exec(raw, launcher, child=None):
    """Reject every additional exec attempt, even failed ones. Allow split strace lines."""
    check(not FORBIDDEN.search(raw), 'forbidden Python/CoreCLR lookup')
    calls, pending = [], set()
    for line in raw.splitlines():
        event = re.match(rb'^(\d+)\s+execve\("([^"]+)",', line)
        resume = re.match(rb'^(\d+)\s+<\.\.\. execve resumed>', line)
        if event:
            pid, path = event.groups()
            check(pid not in pending, 'duplicate exec start')
            calls.append((pid, os.fsdecode(ast.literal_eval(bstr(path)))))
            if line.endswith(b'<unfinished ...>'):
                pending.add(pid)
            else:
                check(re.search(rb'=\s*0$', line), 'failed exec')
        elif resume:
            check(resume[1] in pending and re.search(rb'=\s*0$', line), 'failed resumed exec')
            pending.remove(resume[1])
        else:
            check(b'execve' not in line, 'unknown exec including execveat')
    expected = [str(launcher)] + ([str(child)] if child else [])
    check(not pending and [path for _, path in calls] == expected, 'unexpected execution graph')
    check(len({pid for pid, _ in calls}) == len(calls), 'expected a separate worker')
    return [(int(pid), path) for pid, path in calls]


def bstr(raw):
    # strace's default quoting uses octal escapes for non-ASCII path bytes.
    return 'b"' + raw.decode('ascii') + '"'


def pin_worker(tmp):
    """Hold a read-only fd until after private extraction cleanup, even if found mid-write."""
    roots = list(tmp.glob('ryupy-onefile-*'))
    check(len(roots) <= 1, 'multiple extraction roots')
    if not roots:
        return None
    root, = roots
    check(not root.is_symlink() and root.parent == tmp, 'unsafe extraction root')
    path = root / 'minimal'
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    handle = os.fdopen(fd, 'rb')
    check(stat.S_ISREG(os.fstat(fd).st_mode), 'not a regular extracted worker')
    return path, handle


def verify_pin(pin, expected):
    check(pin is not None, 'OBSERVER_NO_RESULT: worker fd missed, not a Python semantics failure')
    path, handle = pin
    with handle:
        meta = os.fstat(handle.fileno())
        check(meta.st_nlink == 0 and not path.parent.exists(), 'private extraction was not cleaned')
        actual = hashlib.file_digest(handle, 'sha256').hexdigest()
        check(actual == expected, 'extracted worker differs from this publication')
        return path, actual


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
        check(code == 0 and not (d / (label + '.stderr')).stat().st_size and
              sha(d / (label + '.stdout')) == oracle, label + ' process failed or output drift')
        check(not list(tmp.glob('ryupy-onefile-*')), 'private launcher residue')
    child, observed = verify_pin(pin, expected) if single else (None, sha(launcher))
    return {'exec': trace_exec(trace.read_bytes(), launcher, child), 'observed_worker_sha256': observed}


def ilc(root, embedded, d):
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
    check(modules['__main__']['provider'] == 'user_source' and
          modules['contextlib']['provider'] == 'csharp_runtime', 'source ownership')
    for file in (plan, project, rsp):
        shutil.copyfile(file, d / file.name)
    return dict(inputs=bindings, response=sha(rsp), host=name)


def validate_tree(root):
    for path in root.rglob('*'):
        check(not path.is_symlink() and not FORBIDDEN.search(os.fsencode(path.name)), 'unsafe file ' + str(path))
        if path.is_file() and path.read_bytes()[:4] == b'\x7fELF':
            r = subprocess.run(['readelf', '-d', path], check=True, capture_output=True)
            check(not FORBIDDEN.search(r.stdout), 'forbidden ELF dependency')


def publish(target, result, fixture, single):
    # Import existing validators from the clean, pinned product tree, never the workflow checkout.
    sys.path.insert(0, str(Path.cwd() / 'tests'))
    from benchlib.artifact import verified_native
    from manifest_verify import verify_manifest
    mode = 'onefile' if single else 'standalone'
    d = result / mode
    d.mkdir()
    tool = target / 'debug/ryupy'
    embedded, = tool.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
    jit, = (result / 'trial').rglob('RyuPy.Runtime.dll')
    check(sha(embedded) == sha(jit), 'different runtime than JIT')
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        root = Path(temp)
        src, out = root / 'minimal.py', root / 'out'
        src.write_bytes(fixture['cases']['minimal'].encode())
        r = subprocess.run([tool, '--native', 'build', src, '--onefile' if single else '--aot', '-o', out],
                           capture_output=True, timeout=1200)
        evidence(d, 'build', r)
        check(r.returncode == 0, 'native publication failed: ' + repr(r.stderr[-900:]))
        app = verified_native(out, SimpleNamespace(name='minimal'), r.stderr, mode=mode)
        dist = out / 'minimal.dist'
        worker = dist / 'minimal'
        expected = sha(worker)
        validate_tree(dist)
        manifest = verify_manifest(dist, worker, 'linux-x64', '10.0.404')
        (d / 'manifest.json').write_text(json.dumps(manifest, indent=2))
        info = ilc(out / 'minimal.build', embedded, d)
        if single:
            check(app == out / 'minimal.onefile/minimal' and list(app.parent.iterdir()) == [app], 'onefile layout')
            validate_tree(app.parent)
            check(sha(app) != expected, 'launcher not distinct')
        else:
            check(app == worker, 'directory entry')
        launcher = d / '原样 搬迁' / 'minimal'
        shutil.copytree(app.parent, launcher.parent)
        check(sha(launcher) == sha(app), 'relocation drift')
        info.update(compiler=sha(tool), source=sha(src), worker_sha256=expected, launcher_sha256=sha(app))
    check(not root.exists(), 'original source or publish survived')
    (d / 'inputs.json').write_text(json.dumps(info, indent=2))
    info.update(run_app(d, launcher, fixture['expected']['minimal'], expected, single))
    check(sha(launcher) == info['launcher_sha256'], 'launcher changed')
    (d / 'verified.json').write_text(json.dumps(info, indent=2))
    print(mode, info, flush=True)


def diagnostics(target, result, fixture):
    """Independent, unscored JIT frontier only. Never count a refusal as acceptance."""
    report = {}
    for name in ('direct', 'semantics', 'cause', 'reentry'):
        d = result / ('diagnostic-' + name)
        d.mkdir()
        with tempfile.TemporaryDirectory(dir=target.parent) as td:
            src = Path(td) / (name + '.py')
            src.write_bytes(fixture['cases'][name].encode())
            item = report[name] = {'source_sha256': sha(src), 'oracle': fixture['expected'][name]}
            out = Path(td) / 'out'
            r = subprocess.run([target / 'debug/ryupy', '--native', 'build', src, '-o', out],
                               timeout=120, capture_output=True)
            evidence(d, 'build', r)
            if r.returncode:
                item.update(stage='build-refusal', code=r.returncode, diagnostic=r.stderr[-1200:].decode(errors='replace'))
                continue
            app, = out.rglob(name + '.dll')
            moved = d / 'relocated'
            entry = moved / app.relative_to(out)
            shutil.move(out, moved)
        dotnet = Path(shutil.which('dotnet')).resolve(strict=True)
        env = dict(PATH='/missing', HOME=str(d), DOTNET_ROOT=str(dotnet.parent),
                   LC_ALL='C.UTF-8', PYTHONHOME='/missing', PYTHONPATH='/missing')
        try:
            r = subprocess.run([dotnet, entry], cwd=d, env=env, capture_output=True, timeout=15)
        except subprocess.TimeoutExpired:
            item.update(stage='timeout')
            continue
        evidence(d, 'run', r)
        match = not r.returncode and not r.stderr and digest(r.stdout) == item['oracle']
        item.update(stage='unscored-output-match' if match else 'run-drift',
                    code=r.returncode, output=digest(r.stdout), diagnostic=r.stderr[-1200:].decode(errors='replace'))
    (result / 'unscored-jit.json').write_text(json.dumps(report, indent=2))
    for name, item in report.items():
        print('unscored JIT diagnostic', name, item['stage'], flush=True)


def selftest():
    def reject(fn, *args):
        try:
            fn(*args)
        except RuntimeError:
            return
        raise AssertionError('negative guard accepted: ' + repr(args))
    exe = Path('/原 样/minimal')
    first = b'51  execve("\\345\\216\\237", [], 0x1) = 0\n'.replace(
        b'\\345\\216\\237', b'/\\345\\216\\237 \\346\\240\\267/minimal')
    child = Path('/tmp/ryupy-onefile-x/minimal')
    second = b'52  execve("/tmp/ryupy-onefile-x/minimal", [], 0x1 <unfinished ...>\n52  <... execve resumed>) = 0\n'
    trace_exec(first, exe)
    trace_exec(first + second, exe, child)
    for wrong in [first, first + second * 2, first + second.replace(b'52 ', b'51 '),
                  first + second.replace(b'= 0', b'= -1'), first + second.replace(b'x/', b'y/'),
                  first + second + b'53  execveat(...)\n', first + second + b'53  execve("other",[],0) = 0\n',
                  first + second + b'53  open("libpython3.13.so", 0)\n', first + second + b'53  access("x.py", 0)\n',
                  first + second + b'53  open("libcoreclr.so", 0)\n']:
        reject(trace_exec, wrong, exe, child)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        reject(verify_pin, pin_worker(tmp), 'irrelevant')
        for same in (True, False):
            path = tmp / 'ryupy-onefile-test' / 'minimal'
            path.parent.mkdir()
            with path.open('wb') as out:
                pin = pin_worker(tmp)
                out.write(b'inner')
            path.unlink()
            path.parent.rmdir()
            if same:
                verify_pin(pin, digest(b'inner'))
            else:
                reject(verify_pin, pin, digest(b'wrong'))
        root = tmp / 'minimal.build'
        host = root / 'host'
        host.mkdir(parents=True)
        pub = root / 'publish'
        pub.mkdir()
        dist = tmp / 'minimal.dist'
        dist.mkdir()
        (pub / 'RyuPyAotHost_1').write_bytes(b'worker')
        (dist / 'minimal').write_bytes(b'worker')
        (host / 'sdk.version').write_text('10.0.404')
        (host / 'RyuPyAotHost_1.dll').write_bytes(b'host')
        refs = [root / 'minimal.dll', root / 'RyuPy.Runtime.dll']
        for p in refs:
            p.write_text(p.name)
        (host / 'Host.csproj').write_text(
            '<Project><PropertyGroup><AssemblyName>RyuPyAotHost_1</AssemblyName><PublishAot>true</PublishAot>'
            '</PropertyGroup><ItemGroup>' + ''.join(f'<Reference><HintPath>{p}</HintPath></Reference>'
            for p in refs) + '</ItemGroup></Project>')
        (root / 'minimal.source-plan.json').write_text(json.dumps({'modules': {
            '__main__': {'provider': 'user_source'}, 'contextlib': {'provider': 'csharp_runtime'}}}))
        rsp = host / 'test.ilc.rsp'
        rows = 'RyuPyAotHost_1.dll\n-r:../minimal.dll\n-r:../RyuPy.Runtime.dll\n'
        rsp.write_text(rows)
        ilc(root, refs[1], tmp)
        for bad in (rows + '-r:../minimal.dll', rows + '-r:RyuPy.CPython.dll',
                    rows.replace('-r:../minimal.dll', '../minimal.dll')):
            rsp.write_text(bad)
            reject(ilc, root, refs[1], tmp)
        rsp.write_text(rows)
        (dist / 'minimal').write_bytes(b'wrong')
        reject(ilc, root, refs[1], tmp)
    print('exec, post-cleanup fd and ILC guards OK')


if __name__ == '__main__':
    if sys.argv[1:] == ['--selftest']:
        selftest()
    else:
        reference, target, result, mode = sys.argv[1:]
        check('RYUPY_RUNTIME_DIR' not in os.environ and mode in ('diagnostics', 'standalone', 'onefile'),
              'unsupported mode or runtime override')
        args = (Path(target).resolve(strict=True), Path(result).resolve(strict=True), runpy.run_path(reference))
        if mode == 'diagnostics':
            diagnostics(*args)
        else:
            publish(*args, mode == 'onefile')
