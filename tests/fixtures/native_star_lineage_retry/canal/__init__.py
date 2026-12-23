import sys
if 'canal.marker' not in sys.modules:
    from . import marker
    raise ValueError('once')
def namespace():
    return globals()
