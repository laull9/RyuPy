# 此包不按名字分配能力。全部观察都来自当前原生包实例。
events = []
def live():
    return globals()
def __getattr__(name):
    events.append(name)
    if name in ('a', 'b'):
        return len(events)
    if name == 'cache':
        globals()['cache'] = 61
        return 60
    if name == 'nested':
        from . import a, b
        return (a, b)
    if name == 'boom':
        raise ValueError('prepare stopped')
    raise AttributeError(name)
def relative():
    from . import a, b
    return a, b
