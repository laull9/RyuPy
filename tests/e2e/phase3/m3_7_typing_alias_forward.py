# 不提前求值或全局驻留；Optional 的原始键与内部 Union 的引用键独立。
import typing as t

a = t.Optional["Parameter"]
b = t.Union["Parameter", None]
r = t.get_args(a)[0]
s = t.get_args(b)[0]
print(a, a == b, a is b, a is t.Optional["Parameter"])
print(r, r is s, r == s, hash(r) == hash(s), type(r).__name__, type(r).__module__)
print(a is t.Union[r, type(None)], a is t.Union[s, type(None)])
print(r.__forward_arg__, r.__forward_module__, r.__forward_is_argument__, r.__forward_is_class__)
print(r.__forward_evaluated__, r.__forward_value__, t.get_origin(r), t.get_args(r))
print(t.Union["Context", "Context"], t.Union["Context", "Context"] is t.Union["Context", "Context"])
print(t.ClassVar["Context"], t.List["CompletionItem"], t.Tuple[str, "Command"])
print(t.Dict["Context", t.Optional["Parameter"]])
v = t.Callable[["Context", "Context"], "Context"]
args, result = t.get_args(v)
print(v, args[0] == result, args[0] is result, args[0] is args[1])
print(t.Callable["Context", "Context"], t.List["p.T[int] | None"])
print(t.List[r] == t.List["Parameter"], t.List[r] is t.List["Parameter"])
print(t.List[r] is t.List[s], t.get_args(t.List[r])[0] is r)
Parameter = 3
print(r.__forward_evaluated__, r.__forward_value__, a is t.Optional["Parameter"])
