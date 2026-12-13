# 元组内的回调次序、非布尔相等结果、哈希异常、同一 NaN 的身份与等值键保留。
class Verdict:
    def __bool__(self):
        print("truth")
        return True


class Key:
    def __init__(self, label):
        self.label = label

    def __hash__(self):
        print("hash", self.label)
        if self.label == "error":
            raise ValueError("bad hash")
        return 17

    def __eq__(self, other):
        print("eq", self.label, other.label)
        return Verdict()


left = (Key("left"), "item")
right = (Key("right"), "item")
table = {}
table[left] = 1
table[right] = 2
for key in table:
    print(key is left)
print(table[left])
try:
    table[(Key("error"), Key("unseen"))] = 0
except ValueError:
    print("hash failed", len(table))
nan = float("nan")
values = {((nan, True),): 4}
print(values[((nan, 1.0),)], ((float("nan"), 1),) in values)
print((Key("prefix"),) == (Key("other"), "longer"))
print((1, Key("unseen")) == (2, Key("never")))
print(len({("\ud800\udc00",): 1, ("\U00010000",): 2}))
