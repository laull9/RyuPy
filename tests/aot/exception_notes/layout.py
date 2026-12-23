# 真实 list/str 子类承载值，既不重新装箱，也不调用用户覆写。
events = []
class Note(str):
    def __str__(self):
        events.append("str")
        return "wrong"
class Bucket(list):
    def append(self, value):
        events.append("append")
        raise RuntimeError("wrong")

e = OSError("resource")
b = Bucket(["zero"])
n = Note("payload")
e.__notes__ = b
e.add_note(n)
print(e.__notes__ is b, b[1] is n, len(b), b[0], events)
e.add_note("done")
print(e.__notes__ is b, b[2], events)
