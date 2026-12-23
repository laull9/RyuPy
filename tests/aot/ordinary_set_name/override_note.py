# 内部真实失败备注不调用用户 add_note 覆写。
called=[]
class Custom(ValueError):
    def add_note(self,n):
        called.append(n)
marker=Custom("hook")
class Descriptor:
    def __set_name__(self,owner,name):
        raise marker
Name="old"
try:
    class Name:
        item=Descriptor()
except Exception as err:
    print(type(err).__name__,err is marker,err.__cause__ is marker,err.__context__ is marker)
    print("notes",getattr(err,"__notes__",None),called)
print(Name=="old")
