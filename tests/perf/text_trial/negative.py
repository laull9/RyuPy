# 原生富比较两条 ABI 都应保留用户对象、异常时序与 Unicode 边界。
class Reverse:
    def __eq__(self, other):
        print("eq", other)
        return "rich"

    def __ne__(self, other):
        print("ne", other)
        raise ValueError("negative")


class Text(str):
    pass


def compare(a, b):
    eq = a == b
    ne = a != b
    print(eq is True, ne is False, a < b, a <= b, a > b, a >= b)
    if a == b:
        print("equal")
    if a != b:
        print("different")


for a in ["", "buy", "buy\0z", "一", "🐚", "\ud83d\udc1a", "\ud83d", "\udc1a", "e\u0301", "é"]:
    for b in ["buy", "🐚", "\ud83d\udc1a", "\ud83d", "é"]:
        compare(a, b)
compare(Text("buy"), "buy")
compare("x", Text("y"))
compare(1.0, 1)
compare(0, False)
compare(2.0, 3.0)
other = Reverse()
print("buy" == other)
print(other == "sell")
try:
    print("buy" != other)
except ValueError as exc:
    print(str(exc))
print("ok")
