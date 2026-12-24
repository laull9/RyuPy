from abc import ABCMeta
from collections.abc import Iterable
from collections import deque
class Candidate:
    pass
class Proxy:
    @property
    def __class__(self):
        print("class read")
        return ABCMeta
try:
    print("proxy",isinstance(Proxy(),ABCMeta))
except NotImplementedError:
    print("proxy refused")
try:
    print("native",isinstance(deque(),ABCMeta))
except NotImplementedError:
    print("native refused")
try:
    print("dict",type(ABCMeta.__dict__).__name__)
except NotImplementedError:
    print("dict refused")
try:
    ABCMeta.extra=42
except NotImplementedError:
    print("mutation refused")
else:
    print("mutation",ABCMeta.extra)
    del ABCMeta.extra
try:
    print("register",ABCMeta.register(Iterable,Candidate) is Candidate)
except NotImplementedError:
    print("register refused")
