"""逃逸的绑定持有真实函数和接收者，不受字符串伪装或后来的类/实例改绑污染。"""
class Reader:
    def __init__(self, n): self.n=n
    def get(self): return self.n
    @classmethod
    def origin(cls): return cls
    @staticmethod
    def plain(): return 79
class Child(Reader): pass
class method:
    def __init__(self): self.__self__="fake"; self.__func__="user"
item=Child(41)
saved=item.get
other=Child(53).get
original=Reader.get
print("initial", saved.__self__ is item, saved.__func__ is original, other.__self__ is not item)
original.__self__="function-field"
original.__func__="function-target"
original.note="visible"
print("shadow",saved.__self__ is item,saved.__func__ is original,saved.note,original.__self__,original.__func__)
cl=Child.origin
print("class",cl.__self__ is Child,item.origin.__self__ is Child,Reader.origin.__self__ is Reader,cl() is Child)
print("class-fn",cl.__func__ is Reader.__dict__["origin"].__func__)
static=Child.plain
print("static",static is item.plain,hasattr(static,"__self__"))
static.__self__="static-field"
print("static-user",item.plain.__self__)
fake=method()
print("fake",fake.__self__,fake.__func__)
def replace(self): return -self.n
Reader.get=replace
item.get="instance-field"
print("escape",saved.__self__ is item,saved.__func__ is original,item.get,saved(),other(),Child(2).get())
for key in ("__self__", "__func__"):
    for op in (setattr,delattr):
        try:
            if op is setattr: op(saved,key,42)
            else: op(saved,key)
        except AttributeError as e: print(key,str(e))
print("still",saved.__self__ is item,saved.__func__ is original, original.__self__, original.__func__)
