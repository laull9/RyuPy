# 通过两级导入验证真实包来源。
from ..sibling import name


def identity():
    return {key: globals()[key] for key in globals() if key in ('__package__', 'name')}
