# v10 combines note storage with the existing explicit subscription hook refusal.
events=[]
marker=RuntimeError("marker")
HAS=hasattr(BaseException,"add_note")
print("notes-api",HAS)
class NeedsName:
    def __set_name__(self,owner,name):
        events.append("named")
    def __get__(self,receiver,owner):
        events.append("getter")
        if HAS:
            marker.add_note("getter")
        return self.read
    def read(self,key):
        events.append(("read",key))
        return key+1
class Table:
    __getitem__=NeedsName()
try:
    print("value",Table()[3])
except NotImplementedError as err:
    print("guard",str(err))
print("effects",events,hasattr(marker,"__notes__"))
