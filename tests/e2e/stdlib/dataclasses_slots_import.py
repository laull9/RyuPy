# 导入别名须走真实数据类工厂；内层装饰器保存原类，外层检查替换类身份。
from dataclasses import dataclass as record, field, fields, is_dataclass

saved = []

def keep(cls):
    saved.append(cls)
    return cls

@keep
@record(slots=True, kw_only=True, match_args=False)
@keep
class Label:
    level: int = 7
    title: str
    tags: list = field(default_factory=list)

raw = saved[0]
obj = Label(title="left")
other = Label(title="left")
print(raw is Label, saved[1] is Label, is_dataclass(raw), is_dataclass(Label))
print(isinstance(obj, raw), type(obj) is Label, issubclass(Label, raw))
print(Label.__slots__, hasattr(obj, "__dict__"), hasattr(Label, "__match_args__"))
print(Label.__init__ is raw.__init__, Label.title.__objclass__ is Label)
print(obj, obj == other, obj.tags is other.tags, fields(obj)[0].kw_only)
try:
    Label(1, "ignored")
except TypeError:
    print("keyword only")
try:
    obj.extra = 2
except AttributeError:
    print("slots")

@record(slots=True, frozen=True)
class Pair:
    code: int

p = Pair(8)
print(p, Pair.__match_args__, hasattr(p, "__dict__"))
try:
    p.code = 9
except AttributeError:
    print("frozen")

@record(init=False, eq=False, slots=True, kw_only=True, match_args=False)
class Zero:
    pass

print(Zero.__slots__, hasattr(Zero(), "__dict__"), "__init__" in Zero.__dict__)
