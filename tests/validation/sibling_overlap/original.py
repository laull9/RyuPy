"""未改写原始发行源码。只在独立 CP 对照中变更公开绑定、删除缓存、重新执行。"""
import typing
import re
from hashlib import sha256
import json
from pathlib import Path
import sys
import tarfile
import types

DIGEST = 'a1bac0ce561155ecc3ed78ca94d3c9378656ad4c94c1270de543f621420f94ad'


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def measure(dist):
    need(sys.implementation.name == 'cpython' and sys.version_info[:3] in [(3, 9, 25), (3, 12, 13)]
         and sys.gettrace() is None and 'pyparsing' not in sys.modules, '需要独立 CPython')
    need(sha256(dist.read_bytes()).hexdigest() == DIGEST, '归档')
    package = dist.parent.parent / 'pyparsing-3.1.2/pyparsing-3.1.2/pyparsing'
    originals = {}
    with tarfile.open(dist, 'r:gz') as z:
        for info in z.getmembers():
            if info.isfile() and info.name.startswith('pyparsing-3.1.2/pyparsing/') and info.name.endswith('.py'):
                path = package / info.name.split('/', 2)[2]
                need(path not in originals and path.resolve(strict=True) == path, '源文件路径')
                originals[path] = z.extractfile(info).read()
    def verify():
        need(set(originals) == set(package.rglob('*.py'))
             and all(p.read_bytes() == b for p, b in originals.items()), '源码变化')
    verify()
    sys.path.insert(0, str(package.parent))
    import pyparsing as original
    core, helpers, errors = original.core, original.helpers, original.exceptions
    need(core.re is re is helpers.re is errors.re and
         original.NamedTuple is helpers.NamedTuple is core.NamedTuple is typing.NamedTuple, '冷启动')
    for name in ('core', 'helpers', 'exceptions', 'actions', 'util'):
        m = sys.modules['pyparsing.' + name]
        need(Path(m.__file__) == package / (name + '.py'), '初始来源')
    need(core.replaced_by_pep8 is errors.replaced_by_pep8 is original.actions.replaced_by_pep8,
         '初始别名')
    events = []
    def observe(frame, event, arg):
        if frame.f_code.co_filename == str(package / 'core.py') and frame.f_code.co_name == '<module>':
            if event == 'line' and frame.f_lineno in (48, 49, 50):
                g = frame.f_globals
                need(g['re'] is (re if frame.f_lineno == 48 else swapped), '不是活的模块绑定')
                need(g['replaced_by_pep8'] is (alternate if frame.f_lineno == 49 else original.replaced_by_pep8),
                     '后一个星号必须重新写入')
                events.append(frame.f_lineno)
            return observe
        return None

    def root(previous, expected):
        need(sys.modules.pop('pyparsing') is previous, '缓存根')
        import pyparsing as current
        need(current is not previous and Path(current.__file__) == package / '__init__.py'
             and current.NamedTuple is expected and current.__version__ == '3.1.2'
             and current.Word('abc').parse_string('abc').as_list() == ['abc'], '重新执行包主体')
        return current

    first, second = object(), object()
    core.NamedTuple, helpers.NamedTuple = first, second
    one = root(original, second)
    del helpers.NamedTuple
    two = root(one, first)
    del core.NamedTuple
    three = root(two, typing.NamedTuple)
    need(one.NamedTuple is second and two.NamedTuple is first and original.NamedTuple is typing.NamedTuple,
         '旧包对象不应跟随新执行代')

    swapped = types.ModuleType('re')
    swapped.__dict__.update(vars(re))
    swapped.error = OSError
    alternate = object()
    errors.replaced_by_pep8 = alternate
    errors.re = swapped
    need(sys.modules.pop('pyparsing.core') is core, '缓存源')
    sys.settrace(observe)
    try:
        import pyparsing.core as current
    finally:
        sys.settrace(None)
    need(events == [48, 49, 50] and current is not core and current.re is swapped and core.re is re
         and current.re.compile is re.compile and swapped.__name__ == re.__name__ and swapped is not re
         and Path(current.__file__) == package / 'core.py' and three.core is current, '新核心来源')
    for owner, expected, context in ((current, re.error, type(None)), (core, ValueError, re.error)):
        need(owner.Regex.re.func.__globals__ is vars(owner), '描述符的真实模块')
        try:
            owner.Regex('[').re
        except Exception as exc:
            need(type(exc) is expected and type(exc.__context__) is context, '异常分派或链不符')
        else:
            raise AssertionError('非法正则漏报')
    verify()
    print(json.dumps({'root': ['helpers', 'core', 'typing'], 'core': events,
                      'old': ['ValueError', 're.error'], 'new': ['re.error', None],
                      'files': {p.name: sha256(originals[p]).hexdigest() for p in originals
                                if p.parent == package and p.name in ('core.py', 'exceptions.py', 'actions.py')}}))


if __name__ == '__main__':
    need(__debug__, '禁 -O')
    measure(Path(sys.argv[1]))
