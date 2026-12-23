# 实际用户入口；类位于独立调用者中，外层 GET_ITER 只能调用容器一次，不可再调用返回游标的 __iter__。
import atoms
import atoms.inner
import sys
events = []

class Cursor:
    def __init__(self):
        self.n = 0
    def __iter__(self):
        events.append('cursor-iter')
        return self
    def __next__(self):
        self.n += 1
        events.append(self.n)
        if self.n > 2:
            raise StopIteration
        return self.n

class Source:
    def __iter__(self):
        events.append('source-iter')
        return Cursor()

g = atoms.live()
print(g is atoms.__dict__, atoms is sys.modules['atoms'], atoms.seed is atoms.child.seed)
print(atoms.inner.live() is atoms.inner.__dict__, atoms.inner.live() is g, atoms.inner.__package__)
print(atoms.collect(Source()), events)
print(atoms.filtered())
g['later'] = 31
print(atoms.later, atoms.filtered())
del g['later']
print(dir(atoms))
atoms.hooks.clear()
print(atoms.virtual, atoms.hooks)
try:
    atoms.missing_name()
except NameError:
    print('name-error', atoms.hooks)
g['virtual'] = 41
print(atoms.virtual, atoms.hooks)
del g['__dir__']
print('seed' in dir(atoms), 'later' in dir(atoms), '__dir__' in dir(atoms))
del g['__getattr__']
print(hasattr(atoms, 'absent'))
