from contextlib import AbstractContextManager
class Managed(AbstractContextManager):
    def __exit__(self,kind,value,tb):
        return False
x=Managed()
print("body",x.__enter__() is x,x.__exit__(None,None,None),isinstance(x,AbstractContextManager))
print("meta",type(Managed).__name__,type(Managed) is type(AbstractContextManager),Managed.__class__ is type(Managed),type(x) is Managed)
