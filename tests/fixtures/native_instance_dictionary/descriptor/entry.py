class Record:
    def __init__(self):
        self.value=4
    @property
    def p(self):
        return self.value
obj=Record()
d=obj.__dict__
d["p"]=99
print("property",obj.p,d["p"])
try:
    obj.p=100
except AttributeError:
    print("readonly",obj.p,d["p"])
try:
    del obj.p
except AttributeError:
    print("nodelete",obj.p,d["p"])
d["value"]=7
print("updated",obj.p)
