from collections.abc import Sized
class Pending(Sized):
    extra = Sized.__len__
    def __len__(self):
        return 2
class Complete(Pending):
    def extra(self):
        return 37
print(Pending.extra is Sized.__len__, Pending.__abstractmethods__ == frozenset(("extra",)))
print(Complete.__abstractmethods__ == frozenset(), Complete().extra())
