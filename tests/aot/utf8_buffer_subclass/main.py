"""两个直接子类的实际接收者、独立字典以及 detach/close 后的身份。"""
import io
from io import TextIOWrapper as Writer

class Journal(Writer):
    kind = "audit"
    def emit(self, line):
        self.last = line
        return self.write(line + "\n")

class Reading(io.TextIOWrapper):
    def sample(self):
        self.last = self.read(1)
        return self.last

a = io.BytesIO()
j = Journal(a, encoding="utf-8")
r = Reading(io.BytesIO("起点".encode()), encoding="utf-8")
print(type(j) is Journal, j.__class__ is Journal, type(r) is Reading, isinstance(r, Journal))
print(Journal.__base__ is Writer, Reading.__bases__[0] is Writer, issubclass(Journal, Writer))
print(isinstance(j, Writer), isinstance(j, io.TextIOBase), issubclass(Reading, io.IOBase))
print(j.emit.__self__ is j, r.sample.__self__ is r, j.emit.__func__ is Journal.emit)
print(j.kind, j.emit("甲😀"), j.last, j.buffer is a, a.tell())
print(r.sample(), r.last, r.read(), r.buffer is not a)
print(j.write.__self__ is j, r.read.__self__ is r, j.flush.__self__ is j)
j.note = "one"
j.kind = "local"
other = Journal(io.BytesIO(), encoding="utf-8")
print(j.kind, other.kind, getattr(other, "note", "absent"))
del j.kind
print(j.kind, j.detach() is a, a.getvalue(), a.closed)
print(type(j) is Journal, j.note, j.buffer is None)
try: j.write("no")
except ValueError as err: print(str(err))
raw = r.buffer
r.close()
print(raw.closed, r.closed, type(r) is Reading, r.last, r.close())
other.close()

# 名字恰好是字典及注册的字典子类，不能让流冒领内建字典的布局或协议。
from collections import Counter as Histogram
class Counter(Writer):
    pass
class dict(Writer):
    pass
keymap = type({})
for user_type in (Counter, dict):
    raw = io.BytesIO()
    item = user_type(raw, encoding="utf-8")
    print(type(item) is user_type, isinstance(item, keymap), issubclass(user_type, keymap),
          isinstance(item, Histogram), isinstance(item, Writer), item.detach() is raw)
