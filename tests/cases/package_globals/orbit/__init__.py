# 包环境的 __builtins__ 重新绑定只能影响之后捕获的函数。
try:
    from .child import token
except ImportError:
    token = None

snapshot = globals()
original = __builtins__


def live():
    return globals()


def keys():
    return [x for x in globals() if x in ('later', 'token', 'shadow')]


def checked():
    return [globals() is snapshot for x in globals() if x == 'token']


def local(globals):
    return [x for x in globals()]


def fake():
    return {'shadow': 'module'}


def alternate():
    return {'shadow': 'builtin'}


def size(value):
    return 31


def before():
    return [len(word) for word in ['a', 'bb']]


__builtins__ = {'globals': alternate, 'len': size}
original_sizes = [len(word) for word in ['a', 'bb']]


def after():
    return [len(word) for word in ['a', 'bb']]


def custom():
    return globals()


def custom_keys():
    return [globals()['shadow'] for x in globals()]


__builtins__ = original


def scoped():
    item = ['outside']
    observed = [(item, globals() is snapshot) for item in item]
    try:
        failed = [1 // item for item in (1, 0)]
    except ZeroDivisionError:
        return observed, item, 'item' in globals()


def relative():
    from .child import token
    return token


del __builtins__
after_delete = [len(word) for word in ['a', 'bb']]


def inherited():
    return globals()


__builtins__ = original
