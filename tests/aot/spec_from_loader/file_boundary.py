# 文件协议只有 CPython 进入；原生候选须在首次存在性检查后明确拒绝，不能假造路径。
from importlib.util import spec_from_loader


events = []


class FileLoader:
    @property
    def get_filename(self):
        events.append("check")
        return self.locate

    def locate(self, name):
        events.append("locate")
        return "/virtual/specimen.py"


try:
    spec = spec_from_loader("specimen", FileLoader(), is_package=False)
except NotImplementedError as error:
    assert "spec_from_loader" in str(error)
    assert events == ["check"]
    print("refusal", events)
else:
    assert spec.has_location and spec.origin == "/virtual/specimen.py"
    print("file", events)
