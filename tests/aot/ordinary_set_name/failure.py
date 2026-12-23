# 普通根类失败时 preserve prior public slot；逃逸真实完成的 class 不得被替换。
events=[]
escaped=[]
marker=ValueError("hook failure")
Existing="old"
class Hook:
    def __set_name__(self, owner, name):
        escaped.append(owner)
        events.append((name,owner.tag,Existing))
        if name=="bad":
            raise marker
good=Hook()
bad=Hook()
late=Hook()
try:
    class Existing:
        tag="attached"
        good=good
        bad=bad
        late=late
        def get(self):
            return self.tag
except Exception as err:
    print("failure",type(err).__name__,err is marker,err.__cause__ is marker,err.__context__ is marker,err.__traceback__ is not None)
    print("notes",getattr(err,"__notes__",None))
print("binding",Existing=="old",events)
if escaped:
    print("escaped", len(escaped), escaped[0] is escaped[1], escaped[0].good is good, escaped[0]().get())
else:
    print("escaped",0)
