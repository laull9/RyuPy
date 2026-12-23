class Ordinary:
    @property
    def field(self):
        return self.payload
    @field.setter
    def field(self,value):
        self.payload=value
    @field.deleter
    def field(self):
        self.payload="deleted"
obj=Ordinary()
obj.payload=3
print(obj.field)
obj.field=7
print(obj.field)
del obj.field
print(obj.field)
class Report(ValueError):
    def describe(self):
        return self.args,self.extra
report=Report("original")
report.extra="value"
print(report.describe(),report.__class__ is Report)
