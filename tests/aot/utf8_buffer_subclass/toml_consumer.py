"""第三方 TOML 函数消费不同名称的、真正的文本流子类；不会切换专用适配器。"""
from io import BytesIO, TextIOWrapper
import toml

class Archive(TextIOWrapper):
    def current_bytes(self):
        self.flush()
        return self.buffer.getvalue()

raw = BytesIO()
stream = Archive(raw, encoding="utf-8", newline="\n")
source = {"label": "计量😀", "samples": [1, 3, 5]}
toml.dump(source, stream)
print(type(stream) is Archive, raw.tell(), stream.current_bytes())
stream.seek(0)
print(toml.loads(stream.read()) == source, stream.detach() is raw, raw.closed)
