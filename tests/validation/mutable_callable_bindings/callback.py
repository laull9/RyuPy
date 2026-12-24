import callback_subject as m
from callback_subject import target as saved
from callback_subject import paired as saved_pair

def replacement(value):
    return ("new", value)

def different_pair(a, b):
    return ("new pair", a, b)

def swap():
    print("arg swap")
    m.target = replacement
    return 5

def restore():
    print("arg restore")
    m.target = saved
    return 6

def fail():
    print("arg fail")
    m.target = replacement
    raise ValueError("sentinel")

def first():
    print("first")
    return 1

def second():
    print("second")
    m.paired = different_pair
    return 2

print("initial", m.invoke(lambda: 3))
print("capture", m.invoke(swap), m.target is replacement)
print("restore capture", m.invoke_keyword(restore), m.target is saved)
try:
    m.invoke(fail)
except ValueError as e:
    print("failure", str(e), m.target is replacement)
print("next", m.invoke(lambda: 7), saved(7))
m.target = saved
print("pair capture", m.invoke_pair(first, second), m.paired is different_pair)
print("pair next", m.invoke_pair(first, second), saved_pair(1, 2))
print("unaffected", m.inside_stable(5), m.omitted(4))
g = m.paused()
print(next(g))
print(g.send(8))
