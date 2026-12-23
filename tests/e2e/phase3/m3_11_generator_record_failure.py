# 装饰器在发布前可观察旧值；失败不得覆盖绑定或替换原异常。
from dataclasses import dataclass

error = RuntimeError("decorate")
def make():
    Item = 10
    def read():
        return Item
    def fail(cls):
        print("during", read(), cls.__qualname__)
        raise error
    yield read
    try:
        @fail
        class Item:
            x: ...
    except RuntimeError as exc:
        yield exc is error, read()
    @dataclass
    class Item:
        x: ...
    yield Item

g = make()
read = next(g)
print("before", read())
print(next(g), read())
A = next(g)
print(read() is A, A(3).x, next(g, None), read() is A)
