import builtins
events=[]
def tick(label,value):
    events.append(label)
    return value
n=builtins.int("123456789123456789123456789")
method=n.as_integer_ratio
old=n
n=10
print("saved",method.__self__ is old,method()[0] is old,method())
try:
    method(tick("arg",2),bad=tick("kw",3))
except TypeError:
    print("bound error",events)
events.clear()
try:
    builtins.int.as_integer_ratio(tick("receiver",1.5),tick("extra",1),bad=tick("kw",3))
except TypeError:
    print("root error",events)
events.clear()
class int:
    def __int__(self):
        events.append("int")
        return 6
    def __index__(self):
        events.append("index")
        return 7
    def as_integer_ratio(self):
        events.append("user")
        return (8,9)
    real=12
class float:
    def __float__(self):
        events.append("float")
        return 1.0
    def conjugate(self):
        events.append("user float")
        return 42
fake=int()
other=float()
print("ordinary",fake.real,fake.as_integer_ratio(),other.conjugate(),events)
events.clear()
try:
    builtins.int.as_integer_ratio(fake)
except TypeError:
    print("exact int",events)
try:
    builtins.float.conjugate(other)
except TypeError:
    print("exact float",events)
print("class false",isinstance(fake,builtins.int),isinstance(other,builtins.float))
