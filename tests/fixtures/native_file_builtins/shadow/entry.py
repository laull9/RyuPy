import sys
owner = sys.modules["__main__"]
original = __builtins__
__builtins__ = {"len": 71}
print("shadow", __builtins__["len"], owner.__builtins__ is __builtins__, len([8]))
del __builtins__
print("gone", hasattr(owner, "__builtins__"), len([4, 8]))
try:
    missing = __builtins__
except NameError:
    print("name missing")
__builtins__ = original
print("restored", owner.__builtins__ is sys.modules["builtins"])
