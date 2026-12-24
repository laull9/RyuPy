import builtins
events=[]
def tick(label,value):
    events.append(label)
    return value
n=builtins.int("123456789123456789123456789")
m=n.as_integer_ratio
old=n
n=10
print("saved",m.__self__ is old,m()[0] is old,m())
try:
    m(tick("arg",2),bad=tick("kw",3))
except TypeError:
    print("bound error",events)
events.clear()
try:
    builtins.int.as_integer_ratio(tick("receiver",1.5),tick("extra",1),bad=tick("kw",3))
except TypeError:
    print("root error",events)
