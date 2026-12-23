events=[]
class Descriptor:
    def __set_name__(self,owner,name):
        events.append(name)
        try:
            owner().original=1
        except AttributeError as error:
            events.append(str(error))
class Owner:
    named=Descriptor()
    @property
    def original(self):
        return 9
    alias=original
print("during",events)
try:
    Owner().original=2
except AttributeError as error:
    print("after",str(error))
