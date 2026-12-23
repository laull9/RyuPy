# 包、函数、推导式和相对导入共用真实字典；替换 builtins 只影响后定义的函数。
import sys
import orbit
from outer import inner

g = orbit.snapshot
print(g is orbit.__dict__, g is orbit.live(), orbit.live() is orbit.live())
print(orbit.__name__, orbit.__package__, g['__package__'], orbit is sys.modules['orbit'])
print(orbit.token is orbit.child.token, orbit.child.__package__)
print(orbit.keys(), orbit.checked(), orbit.local(orbit.fake))
g['later'] = 9
print(orbit.later, orbit.keys())
del g['later']
print(hasattr(orbit, 'later'), orbit.keys())
print(orbit.original_sizes, orbit.before(), orbit.after())
print(orbit.custom(), orbit.custom_keys())
g['globals'] = orbit.fake
print(orbit.live(), orbit.custom(), orbit.keys())
del g['globals']
print(orbit.live() is g, orbit.custom(), orbit.keys())
print(inner.identity(), inner.__package__, inner is sys.modules['outer.inner'])
print(orbit.scoped(), orbit.after_delete, orbit.inherited() is g)
del g['__builtins__']
print(orbit.before(), orbit.after(), orbit.live() is g, orbit.custom_keys())
g['__builtins__'] = orbit.original
g['__package__'] = 42
try:
    orbit.relative()
except TypeError:
    print('invalid package')
g['__package__'] = 'orbit'
print(orbit.relative() is orbit.token)
