from collections.abc import Hashable, Mapping
class Warm:pass
class Missing:
    __hash__=None
class Child(Missing):pass
print('warm',issubclass(Warm,Hashable),isinstance(Missing(),Hashable),issubclass(Child,Hashable))
Warm.__hash__=None
def restored(self):return 3
Missing.__hash__=restored
print('after',isinstance(Warm(),Hashable),issubclass(Missing,Hashable),isinstance(Child(),Hashable))
class Unrelated:pass
print('register',Mapping.register(Unrelated) is Unrelated)
print('token',issubclass(Warm,Hashable),issubclass(Missing,Hashable),isinstance(Child(),Hashable))
Missing.__hash__=None
print('positive',issubclass(Missing,Hashable),issubclass(Child,Hashable))
class Never:pass
print('unrelated',issubclass(Never,Hashable))
