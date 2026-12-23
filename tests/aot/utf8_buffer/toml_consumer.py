"""真正的第三方读写函数只拿到标准文本视图；不改其源码。"""
from io import BytesIO, TextIOWrapper
import toml

raw = BytesIO()
stream = TextIOWrapper(raw, encoding="utf-8", newline="\n")
source = {"label": "频率😀", "items": [1, 2, 3]}
toml.dump(source, stream)
print(stream.buffer is raw, raw.tell(), stream.tell(), raw.getvalue())
stream.seek(0)
# 直接 toml.load(stream) 在精确 main 仍会读当前缺失的 pathlib.PurePath，不改变或遮盖它。
loaded = toml.loads(stream.read())
print(loaded == source, stream.detach() is raw, raw.closed)
