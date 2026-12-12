# typing.Type 的类型元数据和检查；不能替换成裸内建 type。
import typing as t

a = t.Type[t.Any]
print(t.Type, t.Type.__origin__ is type, t.get_origin(t.Type) is type)
print(a, a.__origin__ is type, t.get_origin(a) is type, t.get_args(a), a.__parameters__)
print(a is t.Type[t.Any], a is t.Type[t.Any,], a == t.Type[t.Any,])
print(t.ClassVar[t.Type[t.Any]], t.Tuple[t.Type["Command"], bool])
print(isinstance(int, t.Type), isinstance(1, t.Type), issubclass(type, t.Type), issubclass(int, t.Type))
for alias in (t.Type, a):
    try:
        alias()
    except TypeError as exc:
        print(str(exc))
for key in ((), (int, str)):
    try:
        t.Type[key]
    except TypeError as exc:
        print(str(exc))
try:
    isinstance(1, a)
except TypeError as exc:
    print(str(exc))
