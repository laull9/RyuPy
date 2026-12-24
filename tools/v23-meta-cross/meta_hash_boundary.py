from abc import ABCMeta as Meta
from collections.abc import Hashable as Root,Mapping,Sequence
class Hashable:
    __hash__=None
class Candidate:
    __hash__=None
print("canonical",type(Sequence) is Meta,type(Hashable) is type,isinstance(Hashable,Meta),issubclass(Hashable,Meta))
try:
    print("root meta",type(Root) is Meta)
except NotImplementedError:
    print("root meta refused")
try:
    print("root instance",isinstance(Root,Meta))
except NotImplementedError:
    print("root instance refused")
print("root subclass",issubclass(Root,Meta))
try:
    print("root dict",type(Root.__dict__).__name__)
except NotImplementedError:
    print("root dict refused")
try:
    print("reverse meta",isinstance(Meta,Root))
except NotImplementedError:
    print("reverse meta refused")
try:
    print("reverse sequence",isinstance(Sequence,Root))
except NotImplementedError:
    print("reverse sequence refused")
def query(label):
    print(label,issubclass(Candidate,Root),isinstance(Candidate(),Root),type(Candidate) is type)
query("before")
def restored(self):return 17
Candidate.__hash__=restored
query("warm")
print("register",Mapping.register(Candidate) is Candidate,isinstance(Candidate,Meta),Mapping in Candidate.__mro__)
query("token")
print("still",issubclass(int,Root),isinstance(1,Root),isinstance(1,Hashable))
try:
    Meta.audit_marker=41
    print("meta set",Meta.audit_marker)
except NotImplementedError:
    print("meta set refused")
try:
    del Meta.audit_marker
    print("meta del",hasattr(Meta,"audit_marker"))
except NotImplementedError:
    print("meta del refused")
