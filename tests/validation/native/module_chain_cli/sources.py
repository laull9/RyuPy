"""冻结的 sdist 原字节拼接片段；整包作为独立继续拒绝的对照。"""
from hashlib import sha256
from pathlib import Path

import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
ARCHIVE = "1e61c37477a1626458e36f7b1d82aa5c9b094fa4802892072e49de9c60c4c926"
MODULE = "4ce39f422ee71467ccac8bed76beb05f8c321c7f0ceda9279ae2dfa3670106b3"


def require(ok, details):
    if not ok:
        raise ValueError(details)


def source(archive):
    require(sha256(archive.read_bytes()).hexdigest() == ARCHIVE, "archive")
    with tarfile.open(archive) as tar:
        body = tar.extractfile("six-1.16.0/six.py").read()
    require(sha256(body).hexdigest() == MODULE, "module")
    lines = body.decode().split("\n")
    part = ("""# 从经核准的 sdist 剪取原字节区间，仅测试声明及调用合同，不冒充六整个包。
import sys, types, builtins
PY3 = sys.version_info[0] == 3

""" + "\n".join(lines[84:141]) + "\n\n" + "\n".join(lines[244:248]) + """

item = MovedModule("builtins", "__builtin__")
setattr(_MovedItems, item.name, item)
_MovedItems._moved_attributes = [item]
first = _MovedItems("first")
second = _MovedItems("second")
first_dict = first.__dict__
print("root", type(first) is _MovedItems, isinstance(first, _LazyModule), isinstance(first, types.ModuleType), issubclass(_MovedItems, types.ModuleType))
print("chain", _MovedItems.__base__ is _LazyModule, _MovedItems.__bases__ == (_LazyModule,), _MovedItems.__mro__ == (_MovedItems, _LazyModule, types.ModuleType, object))
print("init", first.__name__, second.__name__, first.__doc__, first.__path__, first.__dir__())
print("cold", "builtins" not in first_dict, "builtins" in _MovedItems.__dict__)
resolved = first.builtins
print("resolved", resolved is builtins, first.builtins is resolved, first_dict is first.__dict__, first_dict["builtins"] is resolved, "builtins" not in _MovedItems.__dict__, "builtins" not in second.__dict__)
try:
    second.builtins
except AttributeError:
    print("other", "missing")
setattr(_MovedItems, item.name, item)
second.__dict__["builtins"] = 17
print("shadow", second.builtins, "builtins" in _MovedItems.__dict__)
del second.builtins
print("uncached", second.builtins is builtins, "builtins" not in _MovedItems.__dict__)
""").encode()


    require(sha256(part).hexdigest() == "81e91d33ab2f358677a1922fd3588787bc4d02e4f3545db9f8b8f0c09ea3c984", "片段漂移")
    return body, part
