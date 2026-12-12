# IO 是真实根类；Generic 子类只执行 _type_convert，不走普通别名的 _type_check。
import typing as t

a = t.IO[t.Any]
print(a, type(a).__name__, a.__module__, a.__name__, a.__qualname__)
print(a.__origin__ is t.IO, t.get_origin(a) is t.IO, t.get_args(a), a.__parameters__)
print(a is t.IO[t.Any], a == t.IO[t.Any,], a is t.IO[t.Any,], hash(a) == hash(t.IO[t.Any,]))
print(t.IO[str], t.IO[bytes], t.IO[None], t.IO["Text"], t.IO[t.ClassVar[int]])
print(t.IO.__parameters__, t.IO.__parameters__[0] is t.AnyStr, t.AnyStr.__constraints__)
print(t.IO[t.AnyStr], t.IO[t.AnyStr].__parameters__[0] is t.AnyStr)
print(t.Callable[[a, bool], bool], t.Optional[a], t.Tuple[a, bool])
for key in ((), (int, str)):
    try:
        t.IO[key]
    except TypeError as exc:
        print(str(exc))
for root in (t.BinaryIO, t.TextIO):
    try:
        root[str]
    except TypeError as exc:
        print(str(exc))
try:
    isinstance(1, a)
except TypeError as exc:
    print(str(exc))
try:
    issubclass(int, a)
except TypeError as exc:
    print(str(exc))
