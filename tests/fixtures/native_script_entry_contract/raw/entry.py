import sys
print(__name__, __package__ is None, __spec__ is None, __cached__ is None)
print(__loader__ is not None, type(__builtins__).__name__)
