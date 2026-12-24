from collections.abc import Mapping, Iterable
class Candidate:
    pass
class Child(Candidate):
    pass
print("before",issubclass(Candidate,Mapping),isinstance(Child(),Mapping),type(Candidate) is type)
print("register",Mapping.register(Candidate) is Candidate,Mapping.register(Candidate) is Candidate)
print("after",issubclass(Candidate,Mapping),isinstance(Child(),Mapping),issubclass(Child,Iterable),Mapping in Candidate.__mro__,Mapping in Child.__mro__)
print("meta",type(Mapping).__name__,type(Candidate).__name__,type(Child) is type,type(Candidate) is type(Mapping))
