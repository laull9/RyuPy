class CallableGetter:
    def __call__(self,descriptor,receiver,owner):
        return lambda:7
class Exotic:
    __get__=CallableGetter()
class Cursor:__next__=Exotic()
print(next(Cursor()))
