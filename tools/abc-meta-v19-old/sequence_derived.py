from collections.abc import Sequence, Iterable
class Bag(Sequence):
    def __len__(self):
        return 1
    def __getitem__(self,index):
        if index==0:
            return 9
        raise IndexError
x=Bag()
print("body",len(x),x[0],isinstance(x,Sequence),issubclass(Bag,Iterable),Bag.__base__ is Sequence)
print("meta",type(Bag).__name__,type(Bag) is type(Sequence),Bag.__class__ is type(Bag),isinstance(Bag,type),type(x) is Bag)
