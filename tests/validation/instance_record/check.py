"""真实包前缀与无关包的显式实例词法记录。CP 两版作预言；完整包必须保留原拒绝。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile

BASE = Path(__file__).resolve().parents[3]
PREFIX = runpy.run_path(str(BASE / 'tests/validation/namedtuple_prefix/check.py'))
assert __debug__ and len(sys.argv) in (2, 3, 4)
BASELINE = len(sys.argv) == 3
assert sys.version_info[:3] in ((3, 9, 25), (3, 12, 13))
ENV = {k: v for k, v in os.environ.items() if not k.startswith(('PYTHON', 'RYUPY_'))}
ARCHIVE = Path(sys.argv[1]).resolve(strict=True)
assert sha256(ARCHIVE.read_bytes()).hexdigest() == PREFIX['PREV']['DIGEST']
with tarfile.open(ARCHIVE) as tf:
    SOURCE = tf.extractfile('pyparsing-3.1.2/pyparsing/__init__.py').read()
assert sha256(SOURCE).hexdigest() == PREFIX['RAW']
CLI = Path(sys.argv[2]).resolve(strict=True) if len(sys.argv) >= 3 else None
PE = Path(sys.argv[3]).resolve(strict=True) if CLI and not BASELINE else None
IMPORT = 'from typing import NamedTuple as Factory\n'
CLASS = 'class Pair(Factory):\n z: str\n a: int\n'
SMOKE = IMPORT + CLASS + 'view = globals()\n'
ENTRY = """import records as p
cls = p.Pair
print(p.view is p.__dict__, cls('x', 2).a, cls._fields, cls.__annotations__['z'] is str)
p.Factory = int
print(cls is p.Pair, p.Pair('y', 3).z)
"""
METADATA = """print(cls.__module__, cls.__qualname__, list(cls.__annotations__), cls.__annotations__ is cls.__new__.__annotations__)
print('__annotations__' in p.__dict__)
"""


def run(cmd, cwd, env=ENV):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=90)


def audit(cwd, exe, fields):
    pe = exe.parent / 'internal' / (exe.name + '.dll')
    result = run(['dotnet', PE, pe], cwd)
    assert result.returncode == 0 and not result.stderr, result.stderr
    doc = json.loads(result.stdout)
    assert sha256(pe.read_bytes()).hexdigest() == doc['Sha256'].lower()
    rt = '[RyuPy.Runtime]RyuPy.Runtime.'
    owner, factory = rt + 'PyModuleInstances::', rt + 'PyLexicalClassFactory::'
    prepare = factory + 'PrepareNamedTuple[0;0;4](String,String,Object,Object)->Object'
    load = owner + 'LoadName[0;0;2](Object,String)->Object'
    store = owner + 'StoreName[0;0;3](Object,String,Object)->Void'
    expected = [owner + 'ImportGuard[0;0;1](Object)->Void',
                rt + 'PyModules::ImportAttr[0;0;2](String,String)->Object', store,
                owner + 'ClassGuard[0;0;1](Object)->Void',
                owner + 'CaptureDefinitionContext[0;0;1](Object)->Object', load, prepare]
    expected += [load, factory + 'NamespaceGet[0;0;2](Object,String)->Object',
                 rt + 'PyOps::SetItem[0;0;3](Object,Object,Object)->Void'] * fields
    expected += [factory + 'Finish[0;0;1](Object)->Object', store]
    (method, start), = [(m, i) for m in doc['Methods'] for i, op in enumerate(m['IL'])
                        if op['Op'] == 'call' and op['Arg'] == prepare]
    # 只报告真实 IL call。0x28 + little-endian 0x0Axxxxxx，非 MethodDef 或文本线索。
    edges = [i for i in method['IL'] if i['Op'] == 'call' and i['Arg'] in expected]
    site = edges.index(method['IL'][start]) - 6
    edges = edges[site:site + len(expected)]
    assert [i['Arg'] for i in edges] == expected, [i['Arg'] for i in method['IL'] if i['Op'] == 'call']
    for i in edges:
        assert i['Raw'].startswith('28') and i['Raw'].endswith('0A') and len(i['Raw']) == 10
    print('PE', doc['Sha256'], method['Name'], [(i['Offset'], i['Raw'], i['Arg']) for i in edges])


def build(tag, root, entry, package, refusal=None, options=(), search=()):
    dest = root / 'out'
    args = [CLI, '--native', '--experimental-package-globals', '--instance-module', package, *options]
    r = run([*args, 'build', entry, '-o', dest, *search], root)
    exe = dest / entry.stem
    print('build', tag, r.returncode, r.stderr.decode().replace(str(root), '<work>')[:1700], flush=True)
    if refusal:
        assert r.returncode == 1 and not exe.exists() and refusal in r.stderr, r.stderr
        return
    assert r.returncode == 0 and exe.is_file(), r.stderr
    return exe


def exercise(root, limit):
    src = root / 'src'
    if limit:
        name = 'pyparsing'
        entry, expected = PREFIX['specimen'](src, SOURCE, limit)
        if limit == 105:
            entry.write_text(PREFIX['ENTRY'] + METADATA)
    else:
        name = 'records'
        (src / name).mkdir(parents=True)
        (src / name / '__init__.py').write_text(SMOKE)
        entry = src / 'entry.py'
        entry.write_text(ENTRY + METADATA)
        expected = b"True 2 ('z', 'a') True\nTrue y\n"
    subject = src / name / '__init__.py'
    lock = sha256(subject.read_bytes()).hexdigest()
    ref = run([sys.executable, '-EBS', entry], root)
    assert ref.returncode == 0 and not ref.stderr and ref.stdout.startswith(expected), ref
    print('CP', sys.version.split()[0], name, limit, lock, ref.stdout.decode(), flush=True)
    if not CLI:
        return
    if limit == 105:
        # 旧 Legacy 以原入口独立跑，不借用试验入口、更不把其成功记到实例模式。
        legacy = src / 'legacy.py'
        legacy.write_text(PREFIX['ENTRY'])
        row = run([CLI, '--native', 'run', legacy], root)
        print('legacy', limit, row.returncode, row.stdout, row.stderr, flush=True)
        assert (row.returncode, row.stdout, row.stderr) == (0, expected, b'')
    if BASELINE and limit <= 105:
        build(limit, root, entry, name, '实例模块首切暂不支持注解与类型别名'.encode())
        assert sha256(subject.read_bytes()).hexdigest() == lock
        return
    if limit > 105:
        build(limit, root, entry, name, '直接globals能力域的生成器表达式'.encode())
        assert sha256(subject.read_bytes()).hexdigest() == lock
        return
    exe = build(limit, root, entry, name)
    assert sha256(subject.read_bytes()).hexdigest() == lock
    moved = exe.parent.rename(root / '搬迁 记录') / exe.name
    shutil.rmtree(src)
    assert not any('libpython' in p.name.lower() or p.name == 'ryupy-cpython.json'
                   for p in moved.parent.rglob('*'))
    audit(root, moved, 5 if limit else 2)
    clean = dict(ENV, PATH='', PYTHONPATH='/missing', PYTHONHOME='/missing')
    got = run([moved], root, clean)
    print('moved', limit, got.returncode, got.stdout, got.stderr, flush=True)
    assert (got.returncode, got.stdout, got.stderr) == (0, ref.stdout, b'')


def negative(tag, source):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / 'records').mkdir()
        (root / 'records/__init__.py').write_text(source)
        entry = root / 'entry.py'
        entry.write_text("import records\nprint('unexpected success')\n")
        if tag in ('shadow', 'overlay'):
            src = root if tag == 'shadow' else root / 'other'
            src.mkdir(exist_ok=True)
            (src / 'typing.py').write_text("NamedTuple = int\n")
            build(tag, root, entry, 'records', '实例模块首切暂不支持注解与类型别名'.encode(),
                  search=() if tag == 'shadow' else ('-I', src))
        elif tag == 'replaced':
            exe = build(tag, root, entry, 'records')
            p = run([exe], root)
            print('replaced', p.returncode, p.stderr)
            assert p.returncode == 1 and not p.stdout and b'instance record requires native typing.NamedTuple' in p.stderr
        else:
            build(tag, root, entry, 'records', b'E0100')


for size in (0, 105, 122, 128):
    with tempfile.TemporaryDirectory() as directory:
        exercise(Path(directory), size)
if CLI and not BASELINE:
    for label, code in {
        'shadow': IMPORT + CLASS,
        'overlay': IMPORT + CLASS,
        'replaced': 'import typing\ntyping.NamedTuple = int\n' + IMPORT + CLASS,
        'foreign': 'from collections import namedtuple as Factory\n' + CLASS,
        'call': IMPORT + CLASS.replace('Pair(Factory)', 'Pair(Factory())'),
        'reflection': IMPORT + CLASS.replace('Pair(Factory)', "Pair(globals()['Factory'])"),
        'rebind': IMPORT + 'Factory = int\n' + CLASS,
        'default': IMPORT + CLASS.replace('a: int', 'a: int = 0'),
        'forward': IMPORT + CLASS.replace('a: int', "a: 'int'"),
        'global': IMPORT + CLASS + 'at_module: int\n',
        'future': 'from __future__ import annotations\n' + IMPORT + CLASS,
    }.items():
        negative(label, code)
if CLI and sys.version_info[:2] == (3, 12):
    sys.path.insert(0, str(BASE / 'tests'))
    import fetch_projects
    sample = BASE / 'tests/projects/entries/pyparsing_sample.py'
    assert sha256(sample.read_bytes()).hexdigest() == 'a8a097e28016d41efe5aca02b8a62615dee5da648b3f7a06119363c9ea121584'
    with tempfile.TemporaryDirectory() as td:
        package = fetch_projects.extract(ARCHIVE, Path(td) / 'src') / 'pyparsing'
        before = {p: sha256(p.read_bytes()).digest() for p in package.rglob('*.py')}
        legacy = run([CLI, '--native', 'run', sample, '-I', package.parent], Path(td))
        print('real-legacy', legacy.returncode, legacy.stderr.decode().replace(td, '<work>')[:1100], flush=True)
        assert legacy.returncode == 1 and not legacy.stdout
        assert all(s in legacy.stderr for s in (b'__init__.py:134:19', b'__init__.py:136:22', b'from ... import *'))
        for label, plan in [('plain', ()), ('ordered', ('--experimental-instance-star-plan', 'pyparsing.results,pyparsing.core'))]:
            case = Path(td) / label
            case.mkdir()
            build('real-' + label, case, sample, 'pyparsing',
                  b'E0100' if plan else '直接globals能力域的生成器表达式'.encode(),
                  options=plan, search=('-I', package.parent))
            assert before == {p: sha256(p.read_bytes()).digest() for p in package.rglob('*.py')}
