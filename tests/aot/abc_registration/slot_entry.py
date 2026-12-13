# 装饰器替代类保存原名，注册不应波及原类，之后生成的子类应能观察父关系。
import collections.abc
import dataclasses as dc

class Label:
    n: int

Original = Label
Replacement = dc.dataclass(slots=True)(Original)
mapping = collections.abc.Mapping
print(mapping.register(Replacement) is Replacement)
print(Original.__name__ == Replacement.__name__, Original is Replacement)
print(issubclass(Original, mapping), isinstance(Original(2), mapping))
print(issubclass(Replacement, mapping), isinstance(Replacement(3), mapping))

# 显式声明的 slots 根类经另一条已支持路径发布；表达式替代类作基类是独立的未支持项。
@dc.dataclass(slots=True)
class Declared:
    n: int

print(mapping.register(Declared) is Declared)
class Child(Declared):
    pass

item = Child(4)
print(isinstance(item, mapping), issubclass(Child, mapping), item.n)
print(item.__dict__, hasattr(item, "keys"))

@dc.dataclass(init=False, eq=False, slots=True, kw_only=True, match_args=False)
class Empty:
    pass
print(mapping.register(Empty) is Empty, isinstance(Empty(), mapping))
