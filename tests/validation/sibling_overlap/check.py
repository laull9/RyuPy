"""真实 CP 上游证据与 JIT/单文件独立合同，二者不合并计分。"""
import argparse
from hashlib import sha256
import os
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[2]
COMMON = runpy.run_path(str(HERE.parent / 'local_name_annotations/check.py'))
check, invoke, same, digest = [COMMON[k] for k in ('check', 'invoke', 'same', 'digest')]
DIGEST = 'a1bac0ce561155ecc3ed78ca94d3c9378656ad4c94c1270de543f621420f94ad'
EXPECTED = b"""modules True True
aliases True True True
imports ['start', 'leaf', 'middle', 'other', 'end'] match miss
different miss
inside match
tuple match
bad TypeError True
copy True True
after miss
failure repeat True True
retry True ['again']
"""
FILES = {
    'entry.py': """import re
import sys
import p.alt as alt
import p.util as util
import p.subject as subject
import p.leaf as leaf

print('modules', subject is sys.modules['p.subject'], leaf is sys.modules['p.leaf'])
print('aliases', subject.initial is re, subject.seen is leaf.shared, subject.shared is util.shared)
print('imports', util.events, subject.early, subject.late)
original = re.error('native')


def unchanged():
    raise original


def swap():
    subject.re = re
    raise original


def outcome(label, fn):
    try:
        value = subject.probe(fn)
    except Exception as exc:
        print(label, type(exc).__name__, exc.__context__ is original)
    else:
        print(label, value)


outcome('different', unchanged)
outcome('inside', swap)
subject.re = alt
alt.error = (ValueError, re.error)
outcome('tuple', unchanged)
alt.error = (re.error, 2)
outcome('bad', unchanged)
alt.error = ValueError
leaf.re = re
print('copy', subject.re is alt, leaf.re is re)
outcome('after', unchanged)

try:
    import p.zretry
except KeyError as err:
    print('failure', err.args[0], 'p.zretry' not in sys.modules, 'p.first' not in sys.modules)
import p.zretry as retry
print('retry', retry.re is alt, util.failed)
""",
    'p/__init__.py': """
""",
    'p/util.py': """shared = ['initial']
events = []

failed = []


def once():
    if not failed:
        failed.append('again')
        raise KeyError('repeat')
""",
    'p/alt.py': """error = ValueError
""",
    'p/leaf.py': """import re
from .util import shared, events as _events
import p.alt as _alt

_events.append('leaf')
re = _alt
shared = ['second']
""",
    'p/other.py': """from .util import shared, events as _events

_events.append('other')
""",
    'p/subject.py': """import re
from .util import shared, events as _events

initial = re


def raise_native():
    raise initial.error('native')


def probe(action):
    try:
        action()
    except re.error:
        return 'match'
    except BaseException:
        return 'miss'
    return 'no-error'


early = probe(raise_native)
_events.append('start')
from .leaf import *
seen = shared
_events.append('middle')
from .other import *
late = probe(raise_native)
_events.append('end')
""",
    'p/first.py': """import re
import p.alt as _alt
from .util import once as _once

re = _alt
_once()
""",
    'p/zretry.py': """import re
from .first import *
""",
}
REJECT = {
    'alias': ('import re as re', 'import re', '.leaf'),
    'absolute': ('import re', 'import re', 'p.leaf'),
    'layout': ('import re', 'import re', '.leaf'),
    'decorator': ('import re', 'import re', '.leaf'),
    'conditional': ('import re', "import re\nif True: __all__ = ['re']", '.leaf'),
    'exec': ('import re', 'import re', '.leaf'),
    'explicit': ('import re', "import re\n__all__=['re']", '.leaf'),
    'other': ('from .util import shared', 'from .alt import shared', '.leaf'),
}


# 两项已知平台差异必须单独观察，不能把拒绝替换导入钩子或缺少 reload 计作 CP 一致。
HOOK = {
    'entry.py': """import p.alt as alt
import p.leaf as leaf
import p.subject as subject
import builtins
import importlib
import re

calls = []
old = builtins.__import__


def replacement(name, current=None, local=None, fromlist=(), level=0):
    if name == 'leaf' and level == 1 and fromlist == ('*',):
        calls.append(name)
        return alt
    return old(name, current, local, fromlist, level)


try:
    builtins.__import__ = replacement
except NotImplementedError as error:
    print('hook-refused', str(error))
else:
    try:
        import p.another as another
    finally:
        builtins.__import__ = old
    print('hook', calls, another.re is alt.re, another.re is not leaf.re)

leaf.re = re
try:
    reload_module = importlib.reload
except AttributeError:
    print('no-reload', subject.re is alt)
else:
    print('reload', reload_module(subject) is subject, subject.re is re)
""",
    'p/__init__.py': """
""",
    'p/alt.py': """re = ['hook']
""",
    'p/leaf.py': """import re
import p.alt as _alt
re = _alt
""",
    'p/subject.py': """import re
from .leaf import *
""",
    'p/another.py': """import re
from .leaf import *
""",
}


def hooks(opts, root):
    (root / 'p').mkdir()
    for name, code in HOOK.items():
        (root / name).write_text(code)
    entry = root / 'entry.py'
    for exe, version in [(opts.python, '3.12.13'), (opts.older, '3.9.25')]:
        same(invoke([exe, '-BES', entry], root, opts.evidence, 'hooks-' + version,
                    env={'LC_ALL': 'C.UTF-8'}), b"hook ['leaf'] True True\nreload True True\n")
    if opts.ryupy:
        same(invoke([opts.ryupy, '--native', 'run', entry], root, opts.evidence, 'hooks-native'),
             b'hook-refused rebinding the builtins module is not supported\nno-reload True\n')


def original(opts, temp):
    dist = opts.archive
    if not dist:
        sys.path.insert(0, str(BASE / 'tests'))
        import fetch_projects
        dist = temp / '_dist/pyparsing-3.1.2.tar.gz'
        row, = [s.split('\t') for s in (BASE / 'tests/projects/lock.tsv').read_text().splitlines()
                if s.startswith('pyparsing\t')]
        check(row[:4] == ['pyparsing', '3.1.2', dist.name, DIGEST] and
              row[4].startswith('https://files.pythonhosted.org/packages/'), row)
        dist.parent.mkdir()
        check(fetch_projects.download(row[4], dist) == DIGEST and
              sha256(dist.read_bytes()).hexdigest() == DIGEST, '归档')
        fetch_projects.extract(dist, temp / 'pyparsing-3.1.2')
    results = []
    for exe, version in [(opts.python, '3.12.13'), (opts.older, '3.9.25')]:
        check(subprocess.check_output([exe, '-IBS', '-c', 'import sys;print(sys.version.split()[0])']).strip()
              == version.encode(), version)
        p = invoke([exe, '-IBS', HERE / 'original.py', dist], temp, opts.evidence, 'original-' + version)
        check(p.returncode == 0 and not p.stderr, p.stderr)
        results.append(json.loads(p.stdout))
    check(results[0] == results[1], results)


def rejected(proc, line):
    rows = proc.stderr.decode().splitlines()
    text = '[E0100] Error: 暂不支持 ' + chr(96) + 'from ... import *' + chr(96)
    if line == 3:
        text = '[E0100] Error: 内建名称 `exec` 尚未实现'
    sites = [rows[n+1] for n, s in enumerate(rows[:-1]) if s == text]
    check(proc.returncode != 0 and not proc.stdout and
          any('/p/subject.py:' + str(line) + ':' in site for site in sites), sites)


def exercise(opts, root, tag, files, line=None):
    source = root / 'src'
    source.mkdir()
    (source / 'p').mkdir()
    for name, code in files.items():
        (source / name).write_text(code)
    def inputs():
        return {k: digest(source / k) for k in files}

    original_files = inputs()
    ev = opts.evidence
    (ev / (tag + '-source.json')).write_text(json.dumps(original_files, sort_keys=True))
    entry = source / 'entry.py'
    if tag == 'native':
        for exe, version in [(opts.python, '3.12.13'), (opts.older, '3.9.25')]:
            same(invoke([exe, '-BES', entry], root, ev, 'cp-' + version,
                        env={'LC_ALL': 'C.UTF-8'}), EXPECTED)
    if not opts.ryupy:
        return
    native = [opts.ryupy, '--native']
    jit = invoke([*native, 'run', entry], root, ev, tag + '-jit')
    check(inputs() == original_files, 'JIT 修改输入')
    if line:
        rejected(jit, line)
    else:
        same(jit, EXPECTED)
    dest = root / 'package'
    build = invoke([*native, 'build', entry, '--onefile', '-o', dest], root, ev, tag + '-build')
    check(inputs() == original_files, '构建修改输入')
    if line:
        rejected(build, line)
        check(not (dest / 'entry.onefile').exists(), tag)
        return
    check(build.returncode == 0, 'OneFile 构建失败')
    manifest, = (dest / 'entry.dist').rglob('ryupy-artifact.json')
    data = json.loads(manifest.read_bytes())
    check(data['kind'] == 'ryupy-native-aot-artifact' and data['target']['rid'] == 'linux-x64'
          and data['compiler']['options']['instance_modules'] == [], '不是普通 AOT')
    names = {'__main__', 'p'} | {'p.' + Path(n).stem for n in files if n.startswith('p/') and n != 'p/__init__.py'}
    modules = data['modules']
    check(len(names) == len(modules) and {m['name'] for m in modules} == names
          and all(m['environment_reason'] == 'policy-disabled' for m in modules), modules)
    shutil.copyfile(manifest, ev / 'artifact.json')
    one, = (dest / 'entry.onefile').iterdir()
    check(one.name == 'entry' and os.access(one, os.X_OK) and one.read_bytes()[:4] == b'\x7fELF', one)
    before = digest(one)
    moved = root / '单文件 搬迁'
    moved.mkdir()
    exe = one.rename(moved / 'entry')
    exe.chmod(0o555)
    shutil.rmtree(source)
    shutil.rmtree(dest)
    check(not source.exists() and not dest.exists() and digest(exe) == before, '未移除输入')
    (ev / 'onefile.sha256').write_text(before + '\n')
    for cycle in range(2):
        cwd = root / ('empty-' + str(cycle))
        cwd.mkdir()
        clean = dict(PATH='', HOME=str(cwd), TMPDIR=str(cwd), LC_ALL='C.UTF-8',
                     PYTHONHOME='/invalid', PYTHONPATH='/invalid', DOTNET_ROOT='/invalid')
        same(invoke([exe], cwd, ev, 'moved-' + str(cycle), env=clean), EXPECTED)
        check(digest(exe) == before and list(moved.iterdir()) == [exe], '运行改变发布内容')


def main():
    parser = argparse.ArgumentParser()
    for arg in ('python', 'older', 'evidence', 'sources', 'ryupy', 'archive'):
        parser.add_argument('--' + arg, required=arg not in ('ryupy', 'archive'), type=Path)
    opts = parser.parse_args()
    check(__debug__ and all(v.is_absolute() for v in vars(opts).values() if isinstance(v, Path)), '绝对路径且禁 -O')
    opts.evidence.mkdir()
    opts.sources.mkdir()
    original(opts, opts.sources)
    with tempfile.TemporaryDirectory() as root:
        exercise(opts, Path(root), 'native', FILES)
    for tag, (prior, source, target) in REJECT.items():
        body = prior + '\nfrom ' + target + ' import *\n'
        if tag == 'layout':
            body += 'class Bad(re.Base): pass\n'
        if tag == 'decorator':
            body += '@re.wrap\ndef f(): pass\n'
        if tag == 'exec':
            body += "exec('re = None')\n"
        files = {'entry.py': 'import p.subject\n', 'p/__init__.py': '', 'p/util.py': 'shared=1\n',
                 'p/alt.py': 'shared=2\n', 'p/leaf.py': source + '\n', 'p/subject.py': body}
        with tempfile.TemporaryDirectory() as root:
            exercise(opts, Path(root), tag, files, 3 if tag == 'exec' else 2)
    with tempfile.TemporaryDirectory() as root:
        hooks(opts, Path(root))


if __name__ == '__main__':
    main()
