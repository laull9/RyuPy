from . import issued as origin
from .leaf import *
tag=33
class One:
    def pair(self):
        return origin,tag
__all__=['One','tag']
