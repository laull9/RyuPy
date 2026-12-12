import builtins
saved = all


def early():
    return all


def cache(value=all):
    return value


print("before", early() is builtins.all, all([1, 2]), saved is builtins.all)
print(any is builtins.any, sum is builtins.sum, min is builtins.min, max is builtins.max)
from fixtures.star_builtin.tok import *


def after():
    return all


print("after", early() is all, after() is sub.all, all is sub.all, cache() is saved)
print("bound", any is False, min, max, sum is None)
print("builtin", builtins.all is saved, saved([1, 0]))
try:
    all([1, 2])
except TypeError:
    print("shadowed")
all = None
print(early() is None, after() is None)
from fixtures.star_builtin.tok import *
print(early() is sub.all, cache() is saved)
