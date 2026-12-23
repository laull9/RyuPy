def read():
    global __package__,__spec__
    __package__='sys'
    __spec__=None
    from .item import value
    return value
