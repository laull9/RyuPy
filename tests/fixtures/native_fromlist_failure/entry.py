import sys
import pending
import plain
import ledger
print('after cycle', pending.__spec__._initializing)
try:
    import fail
except ValueError:
    print('after rollback', 'fail' in sys.modules, ledger.saved[0]._initializing)
def check(label):
    try:
        from plain import absent
    except ImportError as exc:
        print(label, str(exc).replace(origin, 'ORIGIN'), exc.name, 'ORIGIN' if exc.path == origin else exc.path)
origin = plain.__file__
check('base')
plain.__file__ = 'changed.py'
check('file')
plain.__spec__.origin = 'other.py'
check('spec origin')
plain.__spec__._initializing = True
check('mark')
plain.__spec__ = None
check('no spec')
del plain.__file__
check('no file')
