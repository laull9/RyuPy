from .leaf import *
first = label
label = 19
class Port:
    def values(self):
        return first, label
__all__ = ('Token','Port','label')
