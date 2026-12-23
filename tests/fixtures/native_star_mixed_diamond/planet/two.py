from .one import One as Alias, tag as earlier
from .leaf import *
from . import issued as held
class Two:
    def parts(self):
        return earlier,tag,held
__all__=['Alias','Two','Token']
