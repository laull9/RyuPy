from abc import abstractmethod
try:
    print(abstractmethod(abstractmethod) is abstractmethod)
except NotImplementedError as e:
    print("held",str(e))
