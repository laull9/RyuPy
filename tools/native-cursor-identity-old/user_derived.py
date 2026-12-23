from collections.abc import Iterable, Iterator
class list_iterator: pass
class User:
    def __iter__(self):return self
    def __next__(self):return 9
class FooList(list):pass
class FooDict(dict):pass
class FooStr(str):pass
fake=list_iterator(); user=User()
root=type(iter([]))
print('fake',isinstance(fake,root),issubclass(list_iterator,root),isinstance(fake,Iterator),issubclass(list_iterator,Iterator))
print('user',iter(user) is user,type(user) is User,isinstance(user,Iterator),issubclass(User,Iterator),next(user))
for value in [FooList([1]),FooDict(x=2),FooStr('z')]:
    c=iter(value); actual=type(c)
    print('derived',type(value).__name__,actual.__name__,isinstance(value,Iterable),issubclass(type(value),Iterable),iter(c) is c,isinstance(c,Iterator),issubclass(actual,Iterator),next(c))
