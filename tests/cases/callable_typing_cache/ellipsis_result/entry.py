# 只订阅真正的参数省略号；字符串是独立的 ForwardRef，不求值。
import typing as t
from collections import abc

C = t.Callable
alias = C[..., t.Any]
F = t.TypeVar("F", bound=alias)
assert F.__bound__ is alias
assert alias.__origin__ is abc.Callable
assert t.get_args(alias) is alias.__args__
assert t.get_args(alias) == (Ellipsis, t.Any)
assert C[[...], t.Any] == alias and C[[...], t.Any] is not alias
assert C[(...,), t.Any] is C[[...], t.Any]
assert hash(C[[...], t.Any]) == hash(alias)
assert repr(alias) == "typing.Callable[..., typing.Any]"
assert repr(C[..., "Node"]) == "typing.Callable[..., ForwardRef('Node')]"
assert repr(C[["Node"], None]) == "typing.Callable[[ForwardRef('Node')], NoneType]"
assert repr(C["...", int]) == "typing.Callable[[ForwardRef('...')], int]"
for text in ("'Node'", "...", "t.Callable[..., V]"):
    assert C[..., text].__args__[1].__forward_arg__ == text
assert C[..., None].__args__ == (Ellipsis, type(None))
assert C[..., t.List[F]].__parameters__ == (F,)
assert t.get_args(C[[], F]) == ([], F)
assert t.get_args(C[[int], F]) == ([int], F)
print("callable ellipsis bound and forward references: ok")
