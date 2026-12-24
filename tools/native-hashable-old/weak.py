from collections.abc import Hashable
import weakref
import gc
def transient():
    class A:pass
    class B:
        __hash__=None
    print('warm',issubclass(A,Hashable),issubclass(B,Hashable))
    return weakref.ref(A),weakref.ref(B)
a,b=transient()
gc.collect()
print('gone',a() is None,b() is None)
