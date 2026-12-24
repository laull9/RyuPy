events=[]
class Plain:pass
class Child(Plain):pass
class Eq(Plain):
    def __eq__(self,other):return True
class Disabled:
    __hash__=None
class Inherited(Disabled):pass
class Restore(Inherited):
    def __hash__(self):
        events.append('hash')
        return 41
class NonCallable:
    __hash__=7
class Raising:
    def __hash__(self):
        events.append('raise')
        raise ValueError('boom')
for label,value in [('plain',Plain()),('child',Child()),('eq',Eq()),('disabled',Disabled()),('inherited',Inherited()),('restore',Restore()),('noncallable',NonCallable()),('raising',Raising())]:
    print(label,type(value).__hash__ is None)
    try:
        hash(value)
        print('hash succeeds')
    except TypeError:print('hash typeerror')
    except ValueError:print('hash valueerror')
print('events',events)
Eq.__hash__=Restore.__hash__
print('rebound',hash(Eq()),events)
del Eq.__hash__
print('deleted',Eq.__hash__ is None)
