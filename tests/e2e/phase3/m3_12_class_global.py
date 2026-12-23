# 模块中没有给 Root 赋值的语句；仅 swap 改写同一个公开名字。
def read():
    return Root

class Root:
    marker = "old"
    def current(self):
        return Root

class Alternate:
    marker = "new"

saved = Root
old_instance = Root()

def default(previous=Root):
    return previous

def swap(factory):
    global Root
    Root = factory(Root)

def fail(old):
    print("failing", old is saved, old is read())
    raise ValueError("stop")

def replace(old):
    print("replacing", old is saved, old is read())
    return Alternate

class Early(Root):
    pass

try:
    swap(fail)
except ValueError:
    print("kept", Root is saved, read() is saved, old_instance.current() is saved)

swap(replace)
class Late(Root):
    pass

print("live", Root is Alternate, type(Root()) is Alternate, read() is Alternate)
print("alias", type(old_instance) is saved, old_instance.current() is Alternate, default() is saved)
print("bases", Early().marker, Late().marker, isinstance(Early(), saved), isinstance(Late(), Alternate))

import fixtures.global_class_slot as source
from fixtures.global_class_slot import Public as first
print(first is source.Public, first is source.read())
source.set_public(Alternate)
from fixtures.global_class_slot import Public as second
print(first is source.original, second is Alternate, source.Public is second, source.read() is second)
source.set_public(42)
print(source.Public, source.read())
try:
    source.Public()
except TypeError:
    print("not callable")
source.set_public(first)
print(source.read() is first, type(source.Public()) is first)
