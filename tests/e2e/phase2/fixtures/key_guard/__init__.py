# 先按语句位置观察，不能依据名字是否分配过静态槽或值是否为真来决定。
from .state import attempts
attempts.append(1)
if 'partial' in globals():
    print('leaked')
partial = 'wrote'
if len(attempts) == 1:
    raise ValueError('retry')

from .exports import *
fallback = []
if 'first' not in globals():
    first = fallback
if 'second' not in globals():
    second = fallback
if 'third' not in globals():
    third = fallback
print(first, second, third is fallback)

del first
if 'first' not in globals():
    print('deleted')
first = False
if 'first' in globals():
    print('bound', first)

def update():
    global first
    first = 7

update()
if 'first' in globals():
    print('changed', first)
try:
    from .exports import present, missing
except ImportError:
    if 'present' in globals():
        print('prefix', present)
    if 'missing' not in globals():
        print('absent')
