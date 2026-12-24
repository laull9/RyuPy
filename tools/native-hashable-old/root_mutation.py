from collections.abc import Hashable
class A:pass
print('warm',issubclass(A,Hashable))
Hashable.__subclasshook__=classmethod(lambda cls,child:False)
class B:pass
print('mutated',issubclass(A,Hashable),issubclass(B,Hashable))
