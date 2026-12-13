"""CP 独立运行原样入口；不向待构建的源码插入探针。"""
import json
from pathlib import Path
import runpy
import sys

entry, out = map(Path, sys.argv[1:])
module = str(entry.parent / 'pyparsing/__init__.py')
names = {'__version__': 106, '__str__': 116, '__repr__': 119}
calls = []


def profile(frame, event, arg):
    code = frame.f_code
    if event == 'call' and code.co_filename == module and code.co_name in names:
        assert code.co_firstlineno == names[code.co_name]
        cls = frame.f_globals['version_info']
        fn = vars(cls)[code.co_name]
        if code.co_name == '__version__':
            assert type(fn) is property and fn.fset is fn.fdel is None
            fn = fn.fget
        assert fn.__code__ is code and fn.__globals__ is frame.f_globals
        assert type(frame.f_locals['self']) is cls
        calls.append(fn.__qualname__)


sys.path.insert(0, str(entry.parent))
sys.setprofile(profile)
try:
    scope = runpy.run_path(str(entry), run_name='__main__')
finally:
    sys.setprofile(None)
p = scope['p']
if len(Path(module).read_bytes().splitlines()) == 128:
    assert type(p.__version__) is str and p.__version__ == '3.1.2'
    assert type(p.version_info.__version__) is property
    assert type(p.__version_info__) is p.version_info
    assert p.__version_time__ == 'changed' and p.NamedTuple is int
out.write_text(json.dumps(calls))
