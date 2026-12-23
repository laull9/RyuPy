class Record:
    pass
class Hot:
    def __init__(self):
        self.value=8
    def read(self):
        return self.value
def inspect(obj):
    return obj.__dict__
def create():
    return Record()
obj=create()
hot=Hot()
obj.x=7
print("indirect",inspect(obj) is inspect(obj),inspect(obj)["x"],hot.read())
