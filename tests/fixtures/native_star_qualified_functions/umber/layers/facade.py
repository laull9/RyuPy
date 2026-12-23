from .. import base as inherited
from .deep.producer import *
def combined(items):
    return score(items)+inherited
__all__=('Counter','combined')
