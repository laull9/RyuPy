# 版本差异负对照，不依赖宿主版本字段分流。
from importlib.util import spec_from_loader

events = []


class Memory:
    @property
    def _ORIGIN(self):
        events.append("origin")
        return "in-memory"

    @property
    def get_filename(self):
        events.append("filename")
        raise AttributeError("absent")


for token in (None, "pinned", ""):
    events.clear()
    s = spec_from_loader("example", Memory(), origin=token, is_package=False)
    print(repr(s.origin), events)
