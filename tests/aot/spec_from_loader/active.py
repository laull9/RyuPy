# 真实 property 检查当前异常。裸 raise 不应被已忽略的 ImportError 或 AttributeError 替换。
from importlib.util import spec_from_loader

events = []
outer = ValueError("active")


def seen():
    try:
        raise
    except ValueError as current:
        assert current is outer
        return True


class Memory:
    @property
    def get_filename(self):
        events.append(("filename", seen()))
        raise AttributeError("absent")

    @property
    def is_package(self):
        events.append(("package", seen()))
        self.n += 1
        if self.n == 1:
            return None
        if self.mode == "read":
            raise ImportError("during read")
        return self.identify

    def identify(self, name):
        events.append((name, seen()))
        if self.mode == "other":
            raise LookupError("other")
        raise ImportError("during call")


for mode in ("read", "call", "other"):
    loader = Memory()
    loader.mode = mode
    loader.n = 0
    events.clear()
    try:
        raise outer
    except ValueError:
        try:
            spec = spec_from_loader("test.leaf", loader)
        except LookupError as err:
            print(mode, err.__context__ is outer)
        else:
            print(mode, spec.parent)
        print(events, seen())
try:
    raise
except RuntimeError:
    print("clear")
