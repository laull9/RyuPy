# 直接使用定义包的字典；子导入仍以本实例作为父包。
from .child import seed
snapshot = globals()
tag = 17
hooks = []

def live():
    return globals()

def collect(source):
    return [(item, globals() is snapshot) for item in source]

def filtered():
    return [key for key in globals() if key in ('tag', 'later', 'seed')]

def __dir__():
    return ['tail', 'head', 'head']

def __getattr__(name):
    hooks.append(name)
    if name == 'virtual':
        return 23
    raise AttributeError(name)

def missing_name():
    return virtual
