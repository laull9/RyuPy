import sys
import p
from p import a, b
print(a, b, p.events)
p.events.clear()
from p import a as first, a as second
print(first, second, p.events)
p.events.clear()
print(p.relative(), p.events)
p.events.clear()
from p import cache
print(cache, p.live()['cache'], p.events)
p.events.clear()
from p import nested
print(nested, p.events)
p.events.clear()
from p import child, b
print(child is sys.modules['p.child'], child.value, b, p.events)
del p.live()['child']
p.events.clear()
from p import child
print(child is sys.modules['p.child'], 'child' in p.live(), p.events)
p.events.clear()
def before():
    a = 'previous'
    try:
        from p import a, boom
    except ValueError as exc:
        print('before', a, str(exc), p.events)
before()
p.events.clear()
def body_error():
    a = 'previous'
    try:
        from p import a, broken
    except ValueError as exc:
        print('child failure', a, str(exc), 'p.broken' in sys.modules, p.events)
body_error()
p.events.clear()
def late():
    a = 'previous'
    try:
        from p import a, absent, b
    except ImportError as exc:
        print('after', a, exc.name, exc.path == p.__file__, str(exc) == "cannot import name 'absent' from 'p' (" + p.__file__ + ")", p.events)
late()
