"""CP 双版本先行；实例 JIT 的非兼容项单列，不将探针作为项目验收。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TEMP = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
E = TEMP / 'ordered-evidence'
INPUT = TEMP / 'ordered-error-input'
EXPECTED = b"""owners True True True True
regex match
native match
after-switch miss
after-attr match
unrelated miss
actual match
no-name NameError True
no-field AttributeError True
lazy no-error
value-tuple match
invalid-tuple TypeError True
fake-class TypeError True
restored match
clean True
native-write True
"""
CASES = ('main.py', 'alternate.py', 'subject.py')


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    need(path.resolve(strict=True) == path and path.is_file() and path.stat().st_nlink == 1, path)
    return sha256(path.read_bytes()).hexdigest()


def source():
    reference = HERE / 'case'
    for root in (reference, INPUT):
        need(set(root.iterdir()) == {root / k for k in CASES}, root)
    files = {name: digest(reference / name) for name in CASES}
    need(files == {name: digest(INPUT / name) for name in CASES}, '输入变化')
    return files


def execute(cmd, label, env):
    cwd = TEMP / ('empty-late-' + label)
    cwd.mkdir()
    p = subprocess.run(cmd, env=env, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, timeout=45)
    (E / (label + '.stdout')).write_bytes(p.stdout)
    (E / (label + '.stderr')).write_bytes(p.stderr)
    print(label, p.returncode, p.stdout, p.stderr, flush=True)
    need(p.returncode == 0 and not p.stderr, label)
    return p.stdout


def controls():
    INPUT.mkdir()
    for name in CASES:
        shutil.copyfile(HERE / 'case' / name, INPUT / name)
    frozen = source()
    (E / 'input.json').write_text(json.dumps(frozen))
    for name, v in [('cp', '3.12.13'), ('older', '3.9.25')]:
        python = TEMP / name / 'bin/python'
        need(subprocess.check_output([python, '-IBS', '-c', 'import sys; print(sys.implementation.name, sys.version.split()[0])'])
             == ('cpython ' + v + '\n').encode(), v)
        got = execute([python, '-BES', INPUT / 'main.py'], v, {'LC_ALL': 'C.UTF-8'})
        need(got == EXPECTED and source() == frozen, 'CP 与手写真值不符')


def replay():
    report = json.loads((E / 'modules.json').read_bytes())
    need(not report['compiled_feature'] and report['session_policy'] == 'explicit-only', report)
    rows = report['modules']
    need([m['module'] for m in rows] == ['__main__', 'alternate', 'subject'], rows)
    for i, row in enumerate(rows):
        need(row['compiled'] and row['hard'] and not row['candidate'] and not row.get('provider_namespace')
             and row['execution'] == ('InstanceGlobals' if i else 'LegacySingleton'), row)
    need(json.loads((E / 'input.json').read_bytes()) == source(), '原输入变化')
    moved = TEMP / '晚绑定 搬迁'
    moved.mkdir()
    for name in ('LateError.dll', 'LateError.runtimeconfig.json'):
        shutil.copyfile(E / name, moved / name)
        need(digest(E / name) == digest(moved / name), name)
    runtime, = (TEMP / 'late-runtime/bin/RyuPy.Runtime.Tests').rglob('RyuPy.Runtime.dll')
    for dep in ['RyuPy.Runtime.dll', 'Microsoft.Data.Sqlite.dll', 'SQLitePCLRaw.batteries_v2.dll',
                'SQLitePCLRaw.core.dll', 'SQLitePCLRaw.provider.e_sqlite3.dll']:
        shutil.copyfile(runtime.with_name(dep), moved / dep)
    before = {p.name: digest(p) for p in moved.iterdir()}
    (E / 'images.json').write_text(json.dumps(before, sort_keys=True))
    shutil.rmtree(INPUT)
    need(not INPUT.exists(), '编译用输入未清除')
    dotnet = Path(shutil.which('dotnet')).resolve(strict=True)
    for n in range(2):
        label = 'actual' + str(n)
        env = dict(PATH='', LC_ALL='C.UTF-8', DOTNET_ROOT=str(dotnet.parent),
                   DOTNET_NOLOGO='1', DOTNET_CLI_TELEMETRY_OPTOUT='1', HOME=str(TEMP / ('empty-late-' + label)),
                   PYTHONHOME='/invalid', PYTHONPATH='/invalid')
        got = execute([dotnet, moved / 'LateError.dll'], label, env)
        need(got == EXPECTED.removesuffix(b'native-write True\n') + b'native-write refused\n',
             '普通模块和属性差分失败，原生 re.error 写保护为已知单独拒绝')
        need(before == {p.name: digest(p) for p in moved.iterdir()}, '运行改变产物')


if __name__ == '__main__':
    need(__debug__ and sys.version_info[:3] == (3, 12, 13), '解释器不符')
    {'controls': controls, 'replay': replay}[sys.argv[1]]()
