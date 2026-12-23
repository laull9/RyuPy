def live():
    return globals()
def unknown():
    try:
        from . import anchor, absent
    except ImportError as exc:
        return anchor, exc.name, exc.path == __file__
def occupied():
    from . import ambiguous
anchor = 81
