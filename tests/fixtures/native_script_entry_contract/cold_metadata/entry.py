import sys
print(__name__, __package__ is None, __spec__ is None, __cached__ is None, __loader__ is not None)
try:
    print(type(__builtins__).__name__)
except NameError:
    print("no entry builtin binding")
try:
    builtin_module = sys.modules["builtins"]
except KeyError:
    print("no cached builtins")
else:
    print(builtin_module.__name__)
