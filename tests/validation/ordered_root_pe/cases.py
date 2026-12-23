"""根连续两次星号覆盖。Python 和发射器消费同一批未改字节；不是上游完整包。"""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

CASES = ('rootImplicit', 'rootOmit', 'rootRepeat', 'rootPrefix', 'rootHook')
START = 'left\ncore\nlast\n'
OK = 'start True True True\n'
EXPECTED = {
    'rootImplicit': START + OK + 'end True False 2\n',
    'rootOmit': START + OK + 'end False True 1\n',
    'rootRepeat': START + OK + 'end True False 1\n',
    'rootPrefix': START + "missing module 'pkg.last' has no attribute 'missing'\n"
                  + 'prefix True True True True 1\nretry True True True True True True\n',
    'rootHook': START + "hook TypeError 'int' object is not callable True True\n",
}
# 非普通源仍明确拒绝。不能把未执行的动态属性钩子算作差分通过。
DENIED = START + 'hook NotImplementedError ordered sibling requires a plain native instance import True True\n'
PREFIX = """import sys
try:
    import pkg
except AttributeError as exc:
    print('missing', str(exc))
    core = sys.modules['pkg.core']
    left = sys.modules['pkg.left']
    last = sys.modules['pkg.last']
    old = last._owner
    print('prefix', 'pkg' not in sys.modules, old.mid is sys, old.re is core, old.last is last, old.tail)
    last.__all__ = []
    import pkg as fresh
    print('retry', fresh is not old, fresh.after is sys, old.re is core,
          core is sys.modules['pkg.core'], left is sys.modules['pkg.left'], last is sys.modules['pkg.last'])
"""
SUCCESS = """import sys
import re
import pkg
print('start', pkg.initial is re, pkg.original_error is re.error, pkg.mid is sys)
print('end', pkg.after is sys.modules['pkg.core'], pkg.after is sys, pkg.tail)
"""
HOOK = """import sys
try:
    import pkg
except Exception as exc:
    old = sys.modules['pkg.last']._owner
    print('hook', type(exc).__name__, str(exc), 'pkg' not in sys.modules, old.re is sys)
"""
ROOT = """import re
initial = re
original_error = re.error
from .core import *
mid = re
enabled = {enabled}
from .last import *
after = re
"""
LAST = """import pkg as _owner
re = _owner.core
tail = 2
print('last')
"""
CONDITIONAL = """if _owner.enabled:
    __all__ = ('re', 're')
else:
    __all__ = []
"""


def sources(name):
    extra = {'rootImplicit': '', 'rootPrefix': "__all__ = ['re', 'missing', 'tail']\n",
             'rootHook': '__getattr__ = 7\n'}.get(name, CONDITIONAL)
    return {
        'main.py': {'rootPrefix': PREFIX, 'rootHook': HOOK}.get(name, SUCCESS),
        'pkg/__init__.py': ROOT.format(enabled=name != 'rootOmit'),
        'pkg/core.py': "from .left import *\nprint('core')\n",
        'pkg/left.py': "import sys as re\ntail = 1\nprint('left')\n",
        'pkg/last.py': LAST + extra,
    }


def need(flag, detail):
    if not flag:
        raise ValueError(detail)


def audit(directory, name, create=False):
    files = sources(name)
    if create:
        directory.mkdir()
        (directory / 'pkg').mkdir()
        for key, code in files.items():
            (directory / key).write_bytes(code.encode())
    need(directory.resolve() == directory and
         {str(p.relative_to(directory)) for p in directory.rglob('*')} == set(files) | {'pkg'}, name)
    for key, code in files.items():
        file = directory / key
        need(file.resolve() == file and file.stat().st_nlink == 1 and file.read_bytes() == code.encode(), file)
        if create:
            print(name, key, sha256(code.encode()).hexdigest())


def exact(args, cwd, env, output):
    p = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=30)
    print(Path(args[-1]).name, p.returncode, repr(p.stdout), repr(p.stderr), flush=True)
    need(p.returncode == 0 and p.stdout == output.encode() and not p.stderr, (args, output))


def oracle(base, version):
    need(__debug__ and sys.implementation.name == 'cpython' and sys.version.split()[0] == version
         and version in ('3.12.13', '3.9.25'), version)
    for name in CASES:
        path = base / name
        audit(path, name, create=version == '3.12.13')
        exact([sys.executable, '-EBS', 'main.py'], path, {'LC_ALL': 'C.UTF-8'}, EXPECTED[name])
        audit(path, name)
    # 用当前干净的 CP 进程，观察原始异常传播；不改变发射或直接执行的入口字节。
    folder = base / 'rootPrefix'
    need('pkg' not in sys.modules and sys.gettrace() is None, '初始环境')
    sys.path.insert(0, str(folder))
    try:
        import pkg
    except AttributeError as exc:
        tb = exc.__traceback__
        while tb is not None and tb.tb_frame.f_code.co_filename != str(folder / 'pkg/__init__.py'):
            tb = tb.tb_next
        old = sys.modules['pkg.last']._owner
        need(tb and tb.tb_lineno == 7 and tb.tb_frame.f_globals is vars(old)
             and 'pkg' not in sys.modules and old.mid is sys and old.re is sys.modules['pkg.core']
             and old.tail == 1 and 'after' not in vars(old) and sys.modules['pkg.left'].re is sys, '回溯前缀')
        print('CP traceback: pkg/__init__.py:7 写入 re，未写 tail，旧根移除，三个子模块保留')
    else:
        raise AssertionError('缺项没有抛出')
    audit(folder, 'rootPrefix')


if __name__ == '__main__':
    oracle(Path(sys.argv[1]), sys.argv[2])
