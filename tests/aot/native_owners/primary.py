# 真实拥有者、原始描述符和绑定对象；不调用兼容解释器。
from datetime import date as A, datetime as B, timezone, tzinfo

d = A(2020, 1, 2)
t = B(2020, 1, 2, 3, 4)
print(A, B, A.__base__ is object, B.__base__ is A, B.__mro__ == (B, A, object), B.__bases__ is B.__bases__)
print(type(t) is B, type(d) is A, issubclass(B, A), issubclass(A, B), isinstance(t, A), isinstance(d, B))
print(A.year, B.year is A.year, B.year.__objclass__ is A, B.year.__get__(t, B), B.hour.__get__(t))
print(B.weekday, B.weekday is A.weekday, B.weekday.__get__(None, B) is A.weekday, B.weekday(t), t.weekday())
print(A.isoformat.__objclass__ is A, B.isoformat.__objclass__ is B, A.isoformat is B.isoformat)
print(A.isoformat(t), B.isoformat(t), t.isoformat(timespec="minutes"))
held = A.isoformat.__get__(t, B)
print(held.__self__ is t, held(), t.isoformat.__self__ is t, A.year.__get__(None, B) is B.year)
print(A.fromordinal.__self__ is A, B.fromordinal.__self__ is B, t.fromordinal.__self__ is B)
print(type(A.fromordinal(1)) is A, type(B.fromordinal(1)) is B, repr(B.fromordinal(1)), t.fromordinal(t.toordinal()))
print(issubclass(timezone, tzinfo), isinstance(timezone.utc, tzinfo), timezone.utc.utcoffset(None))
