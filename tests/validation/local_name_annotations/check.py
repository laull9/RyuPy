"""显式普通实例局部注解。测试默认 JIT/显式 JIT/真实搬迁 OneFile，不含 provider。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

SUBJECT = """x = 'module'
events = []

def poison():
    events.append('annotation')
    raise RuntimeError('must not execute')

def evaluate(value):
    events.append('rhs')
    return value

def once(value):
    x: poison() = evaluate(value)
    x: Unknown
    y: int = x
    return y

def bare():
    x: Undefined
    return x

def conditional(flag):
    x: poison()
    if flag:
        x = 'local'
    return x

def earlier():
    return x
    x: poison() = evaluate('never')

def parameter(x):
    x: poison()
    return x

def failure():
    x: poison() = fail_value()
    return x

def fail_value():
    events.append('rhs-error')
    raise ValueError('expected')
"""
ENTRY = """import subject
import future_subject

def outcome(label, func):
    try:
        func()
        print(label, 'wrong')
    except Exception as exc:
        print(label, type(exc).__name__)

def report(m):
    token = ['dynamic']
    print(m.__name__, m.once(token) is token, m.parameter(token) is token)
    outcome('bare', m.bare)
    outcome('before', m.earlier)
    print('assigned', m.conditional(True))
    try:
        m.conditional(False)
    except Exception as exc:
        print('other', type(exc).__name__)
    outcome('failure', m.failure)
    print(m.x, m.events)

report(subject)
report(future_subject)
"""
BODY = """bare UnboundLocalError
before UnboundLocalError
assigned local
other UnboundLocalError
failure ValueError
module ['rhs', 'rhs-error']
"""
SUCCESS = ('subject True True\n' + BODY + 'future_subject True True\n' + BODY).encode()
CLOSURE = """x = 19
def outer(bind):
    x: unknown()
    def read():
        return x
    if bind:
        x = 12
    return read
"""
CLOSURE_MAIN = """import subject
print(subject.outer(True)())
try:
    subject.outer(False)()
except Exception as exc:
    print(type(exc).__name__)
"""
DELETE = """def remove(value):
    x: missing() = value
    del x
    x: absent()
    return x

def unbound():
    x: missing()
    del x
"""
DELETE_MAIN = """import subject
try:
    subject.remove(10)
except Exception as exc:
    print(type(exc).__name__)
try:
    subject.unbound()
except Exception as exc:
    print(type(exc).__name__)
"""
# 两版 CP 均允许这些形式。推导式海象在外层绑定，lambda 体是独立作用域。
# 当前实例准入保守拒绝两类；拒绝不表示 CPython 语法错误。
HIDDEN = {
    'generator': '((y := i) for i in (1,))',
    'nested': 'tuple(((y := j) for j in (i,)) for i in (1,))',
    'list': '[(y := i) for i in (1,)]',
    'set': '{(y := i) for i in (1,)}',
    'dict': '{i: (y := i) for i in (1,)}',
    'condition': '(i for i in (1,) if (y := i))',
    'lambda': '(lambda: (y := 1))',
}
HIDDEN_MAIN = """import subject
try:
    print(subject.f())
except UnboundLocalError:
    print('unbound')
print(subject.y)
"""
BAD = {
    'global': "def f():\n    global x\n    x: int = 1\n",
    'nonlocal': "def f(x):\n    def inner():\n        nonlocal x\n        x: int\n",
    'module': "x: int = 1\n",
    'class': "class C:\n    x: int = 1\n",
    'attr': "def f(a):\n    a.x: int = 1\n",
    'subscript': "def f(a):\n    a[0]: int = 1\n",
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    check(path.is_file() and path.resolve(strict=True) == path, path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def invoke(cmd, cwd, evidence, label, *, env=None):
    proc = subprocess.run(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=900)
    for name in ('stdout', 'stderr'):
        (evidence / (label + '.' + name)).write_bytes(getattr(proc, name))
    (evidence / (label + '.json')).write_text(json.dumps({'command': list(map(str, cmd)), 'code': proc.returncode}))
    print(label, proc.returncode, proc.stdout[:600], proc.stderr[-700:], flush=True)
    return proc


def same(proc, expected):
    check((proc.returncode, proc.stdout, proc.stderr) == (0, expected, b''), '输出不一致，查看原始三流')


def denied(proc, tag, line):
    # 不能借生成器/AOT 通用禁令、其它函数或其它模块的拒绝冒充注解守门。
    rows = proc.stderr.decode().splitlines()
    header = '[E0100] Error: 实例模块首切暂不支持注解与类型别名'
    sites = [rows[n + 1] for n, row in enumerate(rows[:-1]) if row == header]
    check(proc.returncode != 0 and not proc.stdout and len(sites) == 1
          and sites[0].endswith(f'subject.py:{line}:5 ]'), (tag, sites))


def run_case(root, options, tag, sources, expected, *, syntax_error=False, rejected=None, build=False, reject_line=None):
    folder = root / tag
    folder.mkdir()
    src = folder / 'source'
    src.mkdir()
    files = {}
    for name, text in sources.items():
        path = src / name
        path.write_bytes(text.encode())
        files[name] = digest(path)
    env = options.evidence
    (env / (tag + '-sources.json')).write_text(json.dumps(files, sort_keys=True))
    main = src / 'entry.py'
    for python, version in [(options.python, '3.12.13'), (options.older, '3.9.25')]:
        cp = invoke([python, '-BES', main], folder, env, tag + '-cp-' + version, env={'LC_ALL': 'C.UTF-8'})
        if syntax_error:
            check(cp.returncode == 1 and not cp.stdout and b'SyntaxError:' in cp.stderr
                  and b"annotated name 'x'" in cp.stderr and tag.encode() in cp.stderr.splitlines()[-1], tag)
        else:
            same(cp, expected)
    if not options.ryupy:
        return
    native = [options.ryupy, '--native']
    if tag in ('delete', 'regular'):
        same(invoke([*native, 'run', main], folder, env, tag + '-legacy'), expected)
    names = sorted(p.stem for p in src.glob('*.py') if p != main)
    explicit = [*native]
    for name in names:
        explicit.extend(['--instance-module', name])
    jit = invoke([*explicit, 'run', main], folder, env, tag + '-jit')
    if reject_line:
        denied(jit, tag, reject_line)
    elif rejected:
        error = jit.stderr.decode()
        check(jit.returncode != 0 and not jit.stdout and '[E0100]' in error and rejected in error, tag)
    else:
        same(jit, expected)
    check(files == {k: digest(src / k) for k in files}, '编译入口被改写')
    if not build and not reject_line:
        return
    resources = folder / 'resources.json'
    resources.write_text(json.dumps({'schema_version': 1, 'modules': [{'module': n, 'files': []} for n in names]}))
    dest = folder / 'package'
    p = invoke([*explicit, 'build', main, '--onefile', '--resources', resources, '-o', dest], folder, env, tag + '-build')
    if reject_line:
        denied(p, tag, reject_line)
        check(not (dest / 'entry.onefile').exists(), tag)
        check(files == {k: digest(src / k) for k in files}, tag)
        return
    check(p.returncode == 0, 'OneFile 构建失败')
    check(files == {k: digest(src / k) for k in files}, '发布期间输入变化')
    manifest, = (dest / 'entry.dist').rglob('ryupy-artifact.json')
    data = json.loads(manifest.read_bytes())
    check(data['kind'] == 'ryupy-native-aot-artifact' and data['target']['rid'] == 'linux-x64'
          and data['compiler']['options']['instance_modules'] == names, '实际编译计划不符')
    # 普通源码的历史清单不哈希，故测试自身在每臂前后读取同一份源码的真实摘要。
    expected_names = ['__main__', *names]
    check([(x['module_id'], x['module_name'], x['compiled_text_sha256']) for x in data['sources']]
          == [(i, name, '') for i, name in enumerate(expected_names)], '来源不符')
    check([(x['id'], x['name']) for x in data['modules']] == list(enumerate(expected_names)), '模块登记不符')
    check([m['name'] for m in data['modules'] if m['environment_reason'] == 'explicit-instance'] == names,
          '不是实际显式模块')
    shutil.copyfile(manifest, env / 'artifact.json')
    one, = (dest / 'entry.onefile').iterdir()
    check(one.name == 'entry' and os.access(one, os.X_OK) and one.read_bytes()[:4] == b'\x7fELF', one)
    digest0 = digest(one)
    elsewhere = root / '搬迁 只读'
    elsewhere.mkdir()
    moved = one.rename(elsewhere / one.name)
    moved.chmod(0o555)
    shutil.rmtree(folder)
    check(not folder.exists() and digest(moved) == digest0, '源与构建输入未移除')
    (env / 'onefile.sha256').write_text(digest0 + '\n')
    for n in range(2):
        cwd = root / ('empty' + str(n))
        cwd.mkdir()
        clean = {'PATH':'', 'LC_ALL':'C.UTF-8', 'HOME':str(cwd), 'PYTHONHOME':'/invalid',
                 'PYTHONPATH':'/invalid', 'DOTNET_ROOT':'/invalid', 'TMPDIR':str(cwd)}
        same(invoke([moved], cwd, env, 'relocated-' + str(n), env=clean), expected)
        check(digest(moved) == digest0 and list(elsewhere.iterdir()) == [moved], '运行改变发布内容')


def main():
    parser = argparse.ArgumentParser()
    for arg in ('python', 'older', 'evidence', 'ryupy'):
        parser.add_argument('--' + arg, type=Path, required=arg!='ryupy')
    opts = parser.parse_args()
    check(__debug__ and all(not p or p.is_absolute() for p in vars(opts).values()), '使用绝对路径且禁 -O')
    opts.evidence.mkdir()
    for binary, version in [(opts.python, '3.12.13'), (opts.older, '3.9.25')]:
        got = subprocess.check_output([binary, '-IBS', '-c', 'import sys; print(sys.implementation.name, sys.version.split()[0])'])
        check(got == ('cpython ' + version + '\n').encode(), version)
    with tempfile.TemporaryDirectory(prefix='local-annotations-') as tmp:
        root = Path(tmp).resolve()
        for name, case in BAD.items():
            run_case(root, opts, name, {'entry.py':'import subject\n', 'subject.py':case}, b'',
                     syntax_error=name in ('global','nonlocal'), rejected='注解与类型别名')
        run_case(root, opts, 'delete', {'entry.py':DELETE_MAIN, 'subject.py':DELETE},
                 b'UnboundLocalError\nUnboundLocalError\n', rejected='非模块/global裸名del目标')
        run_case(root, opts, 'capture', {'entry.py':CLOSURE_MAIN, 'subject.py':CLOSURE}, b'12\nNameError\n')
        for name, expression in HIDDEN.items():
            for future in (False, True):
                prefix = 'from __future__ import annotations\n' if future else ''
                body = prefix + 'y = 99\ndef f():\n    x: ' + expression + '\n    return y\n'
                tag = ('future-' if future else 'eager-') + name
                run_case(root, opts, tag, {'entry.py': HIDDEN_MAIN, 'subject.py': body},
                         b'99\n99\n' if name == 'lambda' else b'unbound\n99\n',
                         reject_line=4 if future else 3)
        run_case(root, opts, 'regular', {'entry.py':ENTRY, 'subject.py':SUBJECT,
                 'future_subject.py':'from __future__ import annotations\n' + SUBJECT}, SUCCESS, build=True)


if __name__ == '__main__':
    main()
