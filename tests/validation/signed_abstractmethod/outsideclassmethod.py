from abc import abstractmethod
class Wrapper:
    @classmethod
    def extra(self):
        return 7
try:
    abstractmethod(Wrapper.__dict__["extra"])
except AttributeError:
    print("not writable")
except NotImplementedError as e:
    print("held",str(e))
