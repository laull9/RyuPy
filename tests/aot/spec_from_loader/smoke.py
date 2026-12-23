# 3.9 与 3.12 的非文件协议交集；每次都跑公开 Python 调用，不读取版本选择结果。
from importlib.util import spec_from_loader
from importlib.machinery import ModuleSpec
import sys

calls = []


class Memory:
    def is_package(self, name):
        calls.append(name)
        return True


loader = Memory()
s = spec_from_loader("demo.leaf", loader)
print(type(s) is ModuleSpec, s.loader is loader, s.name, s.parent,
      s.origin, s.submodule_search_locations, "demo.leaf" in sys.modules)
token = []
p = spec_from_loader(token, loader)
print(p.name is token, calls[1] is token, p.parent is token, calls)
q = spec_from_loader(token, None)
try:
    print(q.parent)
except AttributeError:
    print("late", q.name is token, q.loader, q.submodule_search_locations)
