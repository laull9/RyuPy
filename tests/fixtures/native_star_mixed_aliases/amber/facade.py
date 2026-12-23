from . import origin as base, published as number
from .source import Token as Incoming
from .source import *
first=number
class View:
    def values(self):
        return base, first
__all__=['View','Incoming','first']
