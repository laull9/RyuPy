# 普通类定义成功后才写公开槽；表达式、导入方及函数观察同一实际绑定。
class Other:
    pass

def replace(original):
    print("received", original is saved, lookup() is original)
    return Other

def lookup():
    return Root

def fail(original):
    print("failing", original is saved)
    raise ValueError("not replaced")

Root = "before"
class Root:
    previous = Root
    n: int
    def current(self):
        return Root

print("previous", Root.previous)
saved = Root
instance = Root()
def default(previous=Root):
    return previous

try:
    Root = fail(Root)
except ValueError:
    print("kept", Root is saved)

Root = replace(Root)
print(Root is saved, Root is Other, type(Root()) is saved)
print(type(instance) is saved, instance.current() is Other, lookup() is Other)
print(default() is saved, type(default()()) is saved)
Root = 42
print(lookup(), instance.current())
try:
    Root()
except TypeError:
    print("not callable")

import fixtures.rebound_class_slot as source
from fixtures.rebound_class_slot import Before as alias
print(source.current() is source.After, alias is source.Before, source.old is alias)
source.Before = source.old
print(source.current() is source.old, alias is source.After)

class Base:
    marker = "old"

class Replacement:
    marker = "new"

class Early(Base):
    pass

Base = Replacement

class Late(Base):
    pass

print(Early().marker, isinstance(Early(), Replacement))
print(Late().marker, isinstance(Late(), Replacement))
