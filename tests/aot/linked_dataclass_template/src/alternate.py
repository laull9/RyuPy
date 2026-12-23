# 独立模块的同名、同布局、真替换类仍不能担任另一个导出的凭证。
from dataclasses import dataclass
observed = []


@dataclass(init=False, eq=False, slots=True, kw_only=True, match_args=False)
class Envelope:
    def __init_subclass__(cls):
        observed.append(cls.__name__)

    def __new__(cls, **kwargs):
        return object.__new__(cls)
