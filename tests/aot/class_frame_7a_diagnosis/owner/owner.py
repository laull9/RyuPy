import collections
import typing
if True:
    class Factory:
        Plain=collections.namedtuple("Plain","x")
        Typed=typing.NamedTuple("Typed",[("value",int)])
        owner=__name__
