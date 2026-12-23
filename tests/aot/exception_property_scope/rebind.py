events=[]
class Choice(RuntimeError):
    pass
a=Choice("a")
b=Choice("b")
a.field="shadow a"
b.field="shadow b"
a.payload=11
b.payload=12
def read(self):
    events.append(("read",self is a))
    return self.payload
def write(self,value):
    events.append(("write",self is b))
    self.payload=value
def remove(self):
    events.append(("remove",self is a))
    self.payload=0
def read_again(self):
    events.append(("new",self is b))
    return self.payload+100
saved=property(read,write).deleter(remove)
Choice.field=saved
print(Choice.field is saved,a.field,b.field)
b.field=29
del a.field
print(a.field,b.field)
Choice.field=property(read_again,write).deleter(remove)
print(b.field,saved.fget(a))
del Choice.field
print(a.field,b.field,events)
