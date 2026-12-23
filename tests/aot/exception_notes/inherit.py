# 同一类列表别名/实例遮蔽、显式根绕过用户覆盖。
events = []
class SharedNotes(ValueError):
    __notes__ = ["seed"]
class Overridden(RuntimeError):
    def add_note(self, n):
        events.append(n)
        return "user"

a = SharedNotes("a")
b = SharedNotes("b")
a.add_note("first")
print("shared", a.__notes__ is b.__notes__, b.__notes__ is SharedNotes.__notes__, b.__notes__)
a.__notes__ = ["local"]
a.add_note("second")
print("shadow", a.__notes__, b.__notes__)
del a.__notes__
print("class again", a.__notes__ is b.__notes__)
try:
    del a.__notes__
except AttributeError as err:
    print("own only", str(err))
print("root", SharedNotes.add_note is BaseException.add_note)
o = Overridden("custom")
print("override", o.add_note("one"), events, hasattr(o, "__notes__"))
BaseException.add_note(o, "two")
print("bypass", o.__notes__, events)
o.add_note = 8
print("shadow function", o.add_note)
del o.add_note
print("restored", o.add_note("three"), events)
