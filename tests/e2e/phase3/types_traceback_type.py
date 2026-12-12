# types.TracebackType 必须是实际异常传播节点的同一类型，不能按用户类名或字段猜测。
import types
import typing as t
from types import TracebackType

class traceback:
    tb_next = None
    tb_lineno = 77

def nested(error):
    raise error

def caller(error):
    nested(error)

def annotation(tb: t.Optional[TracebackType]):
    return tb

print(TracebackType is types.TracebackType, TracebackType.__name__, TracebackType.__module__)
print(TracebackType.__qualname__, TracebackType.__base__ is object, callable(TracebackType))
print(TracebackType.__mro__[0] is TracebackType, TracebackType.__bases__[0] is object)
print(isinstance(traceback(), TracebackType), issubclass(traceback, TracebackType))
print(issubclass(TracebackType, object), issubclass(TracebackType, TracebackType))
problem = ValueError("boom")
print(problem.__traceback__ is None, isinstance(problem, TracebackType))
try:
    caller(problem)
except ValueError as caught:
    head = caught.__traceback__
    print(annotation(head) is head, type(head) is TracebackType, head.__class__ is TracebackType)
    first = head.tb_next
    last = first.tb_next
    print(type(first) is TracebackType, isinstance(last, TracebackType), last.tb_next is None)
    print(first.tb_frame.f_code.co_name, last.tb_frame.f_code.co_name, last.tb_lineno)
    print(isinstance(last.tb_frame, TracebackType), isinstance(last.tb_frame.f_code, TracebackType))
    try:
        raise
    except ValueError as same:
        print(same.__traceback__ is head)
    try:
        raise caught
    except ValueError as same:
        top = same.__traceback__
        print(top is head, top.tb_next is head, type(top) is TracebackType)
    try:
        last.tb_next = top
    except ValueError as loop:
        print(str(loop), last.tb_next is None)
    try:
        last.tb_next = 1
    except TypeError as bad:
        print(str(bad), last.tb_next is None)
    first.tb_next = None
    print(first.tb_next is None, type(last) is TracebackType)
    first.tb_next = last
    print(first.tb_next is last, head.tb_next is first)
    types.TracebackType = int
    print(type(top) is TracebackType, isinstance(top, types.TracebackType))
    types.TracebackType = TracebackType
