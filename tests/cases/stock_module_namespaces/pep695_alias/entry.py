"""模块级非泛型 type 的正式 CPython 对照；不得将整个用例委派冒充 CIL。"""
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Any, TypeAliasType, get_args

import basin
import estuary
from estuary import Token


assert Token is estuary.Token
assert type(Token) is type(basin.Token) is TypeAliasType
assert Token is not basin.Token
assert Token.__module__ == 'estuary' and basin.Token.__module__ == 'basin'
assert Token.__name__ == repr(Token) == 'Token'
assert Token.__type_params__ == () and Token.__parameters__ == ()
assert get_args(Token | None) == (Token, type(None))
assert basin.events == [] and estuary.events == []
print('metadata', Token.__module__, basin.Token.__module__, Token.__name__)

# 首次失败不得缓存。另一个模块已绑定的同名全局即使存在也不可见。
try:
    Token.__value__
except NameError as error:
    assert error.name == 'missing'
else:
    raise AssertionError('首次查询应在定义模块内失败')
assert estuary.events == ['resolve'] and basin.events == []
assert basin.Token.__value__ is bytes
estuary.missing = str
assert Token.__value__ is str
estuary.missing = float
basin.missing = int
assert Token.__value__ is str and basin.Token.__value__ is bytes
assert estuary.events == ['resolve', 'resolve'] and basin.events == ['resolve']
print('retry', len(estuary.events), len(basin.events))

# 声明时已有值，第一次读取前仍能重绑；第一次成功后缓存对象。
estuary.target = object()
assert estuary.Delayed.__value__ is estuary.target
old = estuary.target
estuary.target = object()
assert estuary.Delayed.__value__ is old
node = estuary.Node.__value__
assert node.__origin__ is list and node.__args__[0] is estuary.Node
assert node is estuary.Node.__value__
assert estuary.Forward.__value__ is estuary.Reverse
assert estuary.Reverse.__value__.__args__[0] is estuary.Forward
print('recursive', estuary.Node, estuary.Forward, estuary.Reverse)

# 类似 FBA 的 Callable/联合；Application 直到读取注解之后才绑定。
annotations = estuary.register.__annotations__
assert annotations['return'] is estuary.LifespanFunc
assert get_args(annotations['handler']) == (estuary.LifespanFunc, type(None))
estuary.Application = bytes
expected = Callable[[bytes], AbstractAsyncContextManager[dict[str, Any] | None]]
assert estuary.LifespanFunc.__value__ == expected
try:
    Token[int]
except TypeError:
    print('non-generic', estuary.LifespanFunc)
else:
    raise AssertionError('无参数别名不允许下标化')
