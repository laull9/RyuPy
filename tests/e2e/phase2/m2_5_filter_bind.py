# 模块已有同名槽不应提前遮蔽；构造错误不得提前获取迭代器。
def read():
    return filter

alias = read()
print(alias is filter)
filter = "old"
print(read())
del filter
print(read() is alias)

class Source:
    def __iter__(self):
        print("iter")
        return iter([1, 2])

try:
    filter(None, Source(), 3)
except TypeError as exc:
    print(str(exc))
try:
    alias(None, Source(), key=None)
except TypeError as exc:
    print(str(exc))
try:
    alias(None)
except TypeError as exc:
    print(str(exc))
try:
    filter(None, 2)
except TypeError as exc:
    print(str(exc))
print(list(alias(None, Source())))
