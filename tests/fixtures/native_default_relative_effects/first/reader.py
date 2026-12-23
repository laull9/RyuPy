def run(package,spec):
    global __package__,__spec__
    __package__=package
    __spec__=spec
    from .item import value
    return value
