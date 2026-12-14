import typing as t
from typing import Self
from typing import Self as Alias
print(Alias is Self,Self is t.Self,Self is t.NoReturn,type(Self) is type(t.Union))
print(repr(Self),Self.__name__,Self.__qualname__,Self.__module__,t.get_origin(Self),t.get_args(Self))
print(Self.__reduce__(),Self.__call__.__self__ is Self)
