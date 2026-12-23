import sys
def namespace():
    return globals()
ns = namespace()
print(ns["__name__"], ns["__package__"] is None, ns["__spec__"] is None, ns["__cached__"] is None)
print(ns["__file__"].endswith("entry.py"), "__path__" in ns)
print(ns["__loader__"] is not None, ns["__builtins__"] is sys.modules["builtins"])
print(ns is sys.modules["__main__"].__dict__)
