# 负控制：旧布局已有字段和热写站点；不能静默接受新协议后继续直接写旧数组。
class Record:
    pass

class Redirect:
    def __set__(self, obj, value):
        obj.__dict__["redirected"] = value

def write(obj, value):
    obj.field = value

item = Record()
write(item, 1)
write(item, 2)
Record.field = Redirect()
write(item, 3)
print(item.field, item.redirected)
