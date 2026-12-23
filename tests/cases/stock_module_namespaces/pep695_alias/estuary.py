"""模块 A：类型别名不应在声明、读取元数据或构造联合时求值。"""
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Any

events = []
target = bytes


def resolve():
    events.append('resolve')
    return missing


type Token = resolve()
type Delayed = target
type Node = list[Node]
type Forward = Reverse
type Reverse = tuple[Forward, ...]
type LifespanFunc = Callable[[Application], AbstractAsyncContextManager[dict[str, Any] | None]]


def register(handler: LifespanFunc | None = None) -> LifespanFunc:
    return handler
