from collections.abc import Iterable
from contextlib import AbstractContextManager
root=AbstractContextManager
print("root",root.__name__,root.__base__.__name__,root.__abstractmethods__)
print("meta",type(root).__name__,root.__class__ is type(root),type(root) is type(Iterable),type(root) is type)
print("base",type(root.__base__) is type(root),root.__base__.__module__,root.__base__.__name__)
