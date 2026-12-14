import typing as t
s=t.Self
w=t.List[s]
del t.Self
print(s.__name__,t.List[s] is w,t.get_args(w)[0] is s)
try:
    t.TypeVar("T",bound=t.Any)
except NameError as e:
    print(type(e).__name__, str(e))
t.Self=s
print(t.TypeVar("Restored",bound=s).__bound__ is s)
