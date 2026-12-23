import sys
try:
    from .version import stamp as version
except ImportError:
    version='missing'
calls=[]
def __getattr__(name):
    calls.append(name)
    raise AttributeError(name)
def namespace():
    return globals()
