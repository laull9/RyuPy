class Root:
    @classmethod
    def receiver(cls):
        return __class__,cls
    @staticmethod
    def defining():
        return __class__
class Child(Root):
    pass
obj=Child()
m=Child.receiver
n=obj.receiver
s=obj.defining
print("bound",m.__self__ is Child,n.__self__ is Child,m.__func__ is n.__func__,s is Root.defining)
print("class",m()[0] is Root,m()[1] is Child,n()[0] is Root,n()[1] is Child,Root.receiver()[1] is Root)
print("static",s() is Root,Child.defining() is Root)
