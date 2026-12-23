# 旧共享 !a/新 ascii 的实际覆盖交叉：不修改主入口，分离raw对象、转换类型和内容。
class Text(str):
    pass

class Holder:
    def __init__(self, value):
        self.value = value
    def __repr__(self):
        return self.value

for label, raw in (
    ("split", "é字😀\ud800\udc00"),
    ("astral", "é字😀\U00010000"),
    ("single", "é字😀\ud800"),
):
    for subclass in (False, True):
        value = Text(raw) if subclass else raw
        holder = Holder(value)
        assert repr(holder) is value
        result = ascii(holder)
        formatted = "{0!a}".format(holder)
        print(label, subclass, len(value), [ord(ch) for ch in value],
              type(result) is str, result, formatted, result == formatted)
