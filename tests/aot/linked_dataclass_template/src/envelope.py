# 可变日志记录类体、继承回调和 slots=True 的第二次回调。
from dataclasses import dataclass

events = []
deny = []
escaped = []


def body():
    events.append("body")
    return "body-value"


@dataclass(init=False, eq=False, slots=True, kw_only=True, match_args=False)
class Envelope:
    def __init_subclass__(cls):
        events.append(("hook", cls.__name__, cls.kind))
        if deny:
            deny.pop()
            escaped.append(cls)
            raise ValueError("retry hook")

    def __new__(cls, **kwargs):
        replacement = dataclass(eq=False, slots=True, kw_only=True, match_args=False)(cls)
        result = object.__new__(replacement)
        result.__init__(**kwargs)
        return result
