from collections.abc import Iterable
class Candidate:
    pass
print("before",issubclass(Candidate,Iterable))
print("register",Iterable.register(Candidate) is Candidate)
print("after",issubclass(Candidate,Iterable),Iterable in Candidate.__mro__,type(Candidate) is type)
