"""未改 TOML 0.10.2 的 dump / loads 接受有自定义构造器的真实文本流。"""
import io
import toml
class Meter(io.TextIOWrapper):
    def __init__(self, title, sink, **settings):
        self.title = title
        super().__init__(sink, encoding="utf-8", **settings)
raw = io.BytesIO()
out = Meter("现场", raw, newline="\n")
data={"标签": "采样😀", "v": [1,2]}
toml.dump(data,out)
out.seek(0)
print(out.title, type(out) is Meter, toml.loads(out.read()) == data, out.detach() is raw, raw.getvalue())
