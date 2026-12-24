def run(spec):
    global __package__,__spec__
    __package__=None
    __spec__=spec
    from .. import child,value
    print(child.value, value)
