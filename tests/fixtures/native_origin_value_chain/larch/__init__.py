from .seed import payload as source, empty
first = second = source
blank = empty
from .overwrite import replacement as source
last = first = source
from .reader import *
