marker=LookupError("same")
events=[]
class Report(ValueError):
    @property
    def field(self):
        events.append(("get",self is sample))
        raise marker
    @field.setter
    def field(self,value):
        events.append(("set",self is sample,value))
        raise marker
    @field.deleter
    def field(self):
        events.append(("del",self is sample))
        raise marker
sample=Report("original")
for operation in range(3):
    try:
        if operation==0:
            item=sample.field
        elif operation==1:
            sample.field=9
        else:
            del sample.field
    except LookupError as error:
        print(error is marker,str(error),sample.args)
print(events)
