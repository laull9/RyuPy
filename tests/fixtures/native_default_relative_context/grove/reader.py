def live(pkg):
    global __package__
    __package__=pkg
    try:
        from .side import value,other
    except (TypeError,ImportError) as e:
        print(type(e).__name__)
    else:
        print(value, other)
def spec(spec):
    global __package__, __spec__
    __package__=None
    __spec__=spec
    try:
        from .side import value,other
    except (TypeError,ImportError,AttributeError) as e:
        print(type(e).__name__)
    else:
        print(value, other)
def onlyname():
    global __name__,__package__,__spec__
    __package__=None
    __spec__=None
    __name__='marsh.reader'
    from .side import value,other
    print(value,other)
