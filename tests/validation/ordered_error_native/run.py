"""独立诊断：已授权试验 Session 走原 build_onefile。不是默认产品，不是完整描述符或项目。"""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[2]
PREV = HERE.parent / 'ordered_error'
TEMP = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
E = TEMP / 'ordered-evidence'
CLI = Path(os.environ['CARGO_TARGET_DIR']) / 'debug/ryupy'
prior = runpy.run_path(str(PREV / 'run.py'))
need, digest, execute = [prior[k] for k in ('need', 'digest', 'execute')]
BODY = b"""owners True True True True
compile ab
ready True
invalid invalid pattern ('[') passed to Regex True
unrelated True
swapped True
restored True
"""
CP = {'probe': prior['EXPECTED'], 'body': BODY}
INPUT = {'probe': prior['INPUT'], 'body': TEMP / 'ordered-error-body'}
REF = {'probe': PREV / 'case', 'body': HERE / 'case'}


def inventory(label):
    directory = INPUT[label]
    for root in (directory, REF[label]):
        need(set(root.iterdir()) == {root / k for k in prior['CASES']}, root)
    real = {k: digest(directory / k) for k in prior['CASES']}
    need(real == {k: digest(REF[label] / k) for k in prior['CASES']}, label)
    need(real['alternate.py'] == '016a6de1de12331b99fbefba1638785b286d84b3c01bb994492ab37ada0dbf1b', 'alternate 必须保持原样')
    if label == 'probe':
        need(real['main.py'] == 'ed76b83664ea417d794871ed526a10e328cfef8a84b78fae0ab52fa750e56313'
             and real['subject.py'] == 'ab9a103451f9a73fac60d8c30cc4fc90be6e2ba319c29c9634057a9601bb6901',
             '原始三文件探针发生变化')
    return real


def original():
    # 只在临时目录加载锁定原包。原装描述符、7行方法体摘录、原有 16 行探针三份证据分开。
    sys.path.insert(0, str(BASE / 'tests'))
    import fetch_projects
    dist_hash = runpy.run_path(str(HERE / 'source.py'))['DIST']
    rows = (BASE / 'tests/projects/lock.tsv').read_text().splitlines()
    row, = [s.split('\t') for s in rows if s.startswith('pyparsing\t')]
    with tempfile.TemporaryDirectory(dir=TEMP) as temp:
        store = Path(temp)
        dist = store / '_dist/pyparsing-3.1.2.tar.gz'
        need(row[:4] == ['pyparsing', '3.1.2', dist.name, dist_hash]
             and row[4].startswith('https://files.pythonhosted.org/packages/'), row)
        dist.parent.mkdir()
        need(fetch_projects.download(row[4], dist) == dist_hash and digest(dist) == dist_hash, '归档')
        fetch_projects.extract(dist, store / 'pyparsing-3.1.2')
        records = []
        for name in ('cp', 'older'):
            python = TEMP / name / 'bin/python'
            records.append(execute([python, '-IBS', HERE / 'source.py', dist], name + '-descriptor',
                                   {'LC_ALL': 'C.UTF-8'}))
            need(execute([python, '-BES', INPUT['body'] / 'main.py'], name + '-body',
                         {'LC_ALL': 'C.UTF-8'}) == BODY, name)
        need(records[0] == records[1], '原始描述符触发位置不同')


def cli(root, args, tag):
    p = subprocess.run([CLI, '--native', *args], cwd=root, capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=180)
    for key in ('stdout', 'stderr'):
        (E / (tag + '.' + key)).write_bytes(getattr(p, key))
    (E / (tag + '.json')).write_text(json.dumps({'exit': p.returncode, 'args': list(map(str, args))}))
    print(tag, p.returncode, p.stdout, p.stderr, flush=True)
    return p


def roles():
    # 不用替身模块：实际 alternate.py 没有普通函数，AOT 不能显式选入。先实测旧槽删除边界。
    with tempfile.TemporaryDirectory(dir=TEMP) as temp:
        root = Path(temp)
        shutil.copyfile(PREV / 'case/alternate.py', root / 'alternate.py')
        main = root / 'main.py'
        main.write_text("""import alternate
alternate.error = TypeError
before = alternate.error
print('write', before is TypeError)
try:
    del alternate.error
except NotImplementedError as exc:
    print(str(exc), before is alternate.error)
else:
    print('removed', not hasattr(alternate, 'error'))
""")
        for role, args, answer in [
            ('legacy', [], b'write True\nmodule attribute deletion requires global-slot synchronization True\n'),
            ('instance', ['--instance-module', 'alternate'], b'write True\nremoved True\n'),
        ]:
            p = cli(root, [*args, 'run', main], role + '-delete')
            need((p.returncode, p.stdout, p.stderr) == (0, answer, b''), role)


def ordinary(label, resource):
    preview = (E / label)
    preview.mkdir()
    (preview / 'inputs.json').write_text(json.dumps(inventory(label), sort_keys=True))
    with tempfile.TemporaryDirectory(dir=TEMP) as temp:
        root = Path(temp)
        source = root / 'source'
        shutil.copytree(INPUT[label], source)
        p = cli(root, ['--instance-module', 'subject', 'run', source / 'main.py'], label + '-default-jit')
        need(p.returncode != 0 and not p.stdout and '[E0100]' in p.stderr.decode()
             and '实例模块首切暂不支持非Name/bare except目标' in p.stderr.decode(), label)
        for both in (False, True):
            args = (['--instance-module', 'alternate'] if both else []) + ['--instance-module', 'subject']
            dest = root / ('both' if both else 'single')
            p = cli(root, [*args, 'build', source / 'main.py', '--onefile', '--resources', resource,
                           '-o', dest], label + '-default-' + dest.name)
            text = p.stderr.decode()
            need(p.returncode != 0 and not p.stdout and not (dest / 'main.onefile').exists()
                 and '[E0100]' in text and '实例模块首切暂不支持非Name/bare except目标' in text
                 and ('NoFunction：至少需要一个普通动态 def' in text) == both, text)


def prepare():
    prior['controls']()
    shutil.copytree(REF['body'], INPUT['body'])
    original()
    roles()
    for label in INPUT:
        resource = TEMP / (label + '-resources.json')
        resource.write_text(json.dumps({'schema_version': 1, 'modules': [
            {'module': k, 'files': []} for k in ('alternate', 'subject')]}))
        ordinary(label, resource)


def replay(label):
    preview = E / label
    need(inventory(label) == json.loads((preview / 'inputs.json').read_bytes()), '源码漂移')
    report = json.loads((preview / 'modules.json').read_bytes())
    need(report['session_policy'] == 'explicit-only' and not report['compiled_feature'], report)
    roles = [('__main__', 'LegacySingleton'), ('alternate', 'LegacySingleton'), ('subject', 'InstanceGlobals')]
    need([(m['module'], m['execution']) for m in report['modules']] == roles, report)
    need(all(m['compiled'] and not m['candidate'] and m['hard'] and not m.get('provider_namespace')
             for m in report['modules']), report)
    root = TEMP / (label + '-package')
    manifest, = (root / 'main.dist').rglob('ryupy-artifact.json')
    need(digest(manifest) == digest(preview / 'artifact.json'), '内包清单不符')
    data = json.loads(manifest.read_bytes())
    need(data['kind'] == 'ryupy-native-aot-artifact' and data['target']['rid'] == 'linux-x64'
         and data['compiler']['options']['instance_modules'] == ['subject'], '不是选定的原生 AOT 计划')
    need([(m['id'], m['name'], m['environment_reason']) for m in data['modules']] ==
         [(0, '__main__', 'policy-disabled'), (1, 'alternate', 'policy-disabled'),
          (2, 'subject', 'explicit-instance')], '来源/模块计划不符')
    one, = (root / 'main.onefile').iterdir()
    need(one.name == 'main' and os.access(one, os.X_OK) and one.read_bytes()[:4] == b'\x7fELF', one)
    before = digest(one)
    moved = TEMP / ('搬迁 单文件 ' + label)
    moved.mkdir()
    exe = one.rename(moved / one.name)
    exe.chmod(0o555)
    resource = TEMP / (label + '-resources.json')
    resource.unlink()
    shutil.rmtree(root)
    shutil.rmtree(INPUT[label])
    need(not resource.exists() and not INPUT[label].exists() and not root.exists(), '未清源或构建目录')
    (preview / 'onefile.sha256').write_text(before + '\n')
    expected = CP[label]
    if label == 'probe':
        # 混合臂存在第二个真实不一致：Legacy alternate 不能 del .error。
        expected = expected.replace(b'no-field AttributeError True\n', b'no-field miss\n')
        expected = expected.removesuffix(b'native-write True\n') + b'native-write refused\n'
    for cycle in range(2):
        marker = label + '-onefile-' + str(cycle)
        cwd = TEMP / ('empty-late-' + marker)
        env = dict(PATH='', LC_ALL='C.UTF-8', PYTHONHOME='/invalid', PYTHONPATH='/invalid',
                   DOTNET_ROOT='/invalid', HOME=str(cwd), TMPDIR=str(cwd))
        got = execute([exe], marker, env)
        need(got == expected and list(moved.iterdir()) == [exe] and digest(exe) == before, marker)
    changes = [{'line': n, 'cp': c, 'native': r}
               for n, (c, r) in enumerate(zip(CP[label].decode().splitlines(), got.decode().splitlines()), 1)
               if c != r]
    need([x['line'] for x in changes] == ([9, 16] if label == 'probe' else []), changes)
    print(label, '不是完整项目；CP 差异', changes)
    (preview / 'differences.json').write_text(json.dumps(changes))


if __name__ == '__main__':
    need(__debug__ and sys.version_info[:3] == (3, 12, 13), '解释器不符')
    if sys.argv[1] == 'prepare':
        prepare()
    else:
        replay(sys.argv[1])
