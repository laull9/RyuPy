# 成员检查必须观察实际模块字典，而不是槽、静态星号候选或内建字典。
from .exports import *
from .child import value as renamed
def namespace():
    return globals()
state = namespace()
print('kept' in state, 'kept_nonempty' in state, 'added' in state, 'child' in state, 'len' in state)
if 'kept' not in state:
    kept = 97
if 'kept_nonempty' not in state:
    kept_nonempty = 99
if 'added' not in state:
    added = 23
assert len([0, 1]) == 2
