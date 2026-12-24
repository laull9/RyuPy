from collections.abc import Hashable
class A:pass
class B:
    __hash__=None
print('hook',Hashable.__subclasshook__(A),Hashable.__subclasshook__(B))
print('warm',issubclass(A,Hashable),issubclass(B,Hashable))
A.__hash__=None
def method(self):return 2
B.__hash__=method
print('after hook',Hashable.__subclasshook__(A),Hashable.__subclasshook__(B))
Hashable._abc_caches_clear()
print('clear',issubclass(A,Hashable),issubclass(B,Hashable))
