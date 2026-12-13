# 真实非文件 loader：两次查找可以返回不同对象；不得将发现与执行混合。
import sys
from importlib import machinery, util
from importlib.util import spec_from_loader


events = []


class Unavailable(ImportError):
    pass


class Loader:
    def __init__(self, mode):
        self.mode = mode
        self.reads = 0

    @property
    def _ORIGIN(self):
        events.append("origin")
        if self.mode == "origin-failure":
            raise ImportError("origin")
        if self.mode == "origin":
            return "memory"
        return None

    @property
    def get_filename(self):
        events.append("filename")
        if self.mode == "filename-failure":
            raise ImportError("filename")
        raise AttributeError("absent")

    @property
    def is_package(self):
        self.reads += 1
        events.append(self.reads)
        if self.reads == 1:
            if self.mode == "check-failure":
                raise ImportError("check")
            return None
        if self.mode == "lookup-failure":
            raise ImportError("second")
        if self.mode == "gone":
            raise AttributeError("gone")
        return self.answer

    def answer(self, name):
        events.append(name)
        if self.mode == "unknown":
            raise Unavailable("unknown")
        if self.mode == "failure":
            raise LookupError("sentinel")
        return self.mode != "leaf"

    def create_module(self, spec):
        raise AssertionError("creation during discovery")

    def exec_module(self, module):
        raise AssertionError("execution during discovery")


assert spec_from_loader is util.spec_from_loader
print(spec_from_loader.__name__, spec_from_loader.__module__)
for state in ("leaf", "package", "origin", "unknown", "failure", "origin-failure",
              "filename-failure", "check-failure", "lookup-failure", "gone"):
    events.clear()
    loader = Loader(state)
    try:
        spec = spec_from_loader(loader=loader, name="isolated.leaf")
    except (ImportError, LookupError, AttributeError) as error:
        print(state, type(error).__name__, str(error), events)
    else:
        print(state, type(spec) is machinery.ModuleSpec, spec.loader is loader, spec.name,
              spec.parent, spec.origin, spec.loader_state, spec.submodule_search_locations,
              spec.has_location, spec.cached, events)
    assert "isolated" not in sys.modules and "isolated.leaf" not in sys.modules

events.clear()
loader = Loader("origin-failure")
for token in ("memory", "", False, [], 0):
    events.clear()
    spec = spec_from_loader("root.leaf", loader, origin=token, is_package=False)
    print("explicit", spec.origin is token, spec.parent, spec.has_location, events)
events.clear()
for invoke in (lambda: spec_from_loader("root", loader, None),
               lambda: spec_from_loader("root", loader, None, bad=True),
               lambda: spec_from_loader("root", loader, None, loader=None),
               lambda: spec_from_loader("root", loader, None, origin="fixed")):
    try:
        invoke()
    except TypeError as error:
        print("bind", str(error), events)
    else:
        raise AssertionError("accepted invalid arguments")
a = spec_from_loader("root", None, is_package=True)
b = spec_from_loader("root", None, is_package=True)
print("fresh", a is not b, a.submodule_search_locations is not b.submodule_search_locations,
      spec_from_loader("leaf", None).parent == "")
