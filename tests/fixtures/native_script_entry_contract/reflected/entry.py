import sys
owner = sys.modules["__main__"]
try:
    ns = owner.__dict__
except (AttributeError, NotImplementedError):
    print("no module dictionary")
else:
    print("entry metadata", ns.get("__package__") is None, ns.get("__loader__") is not None, type(ns.get("__builtins__")).__name__)
