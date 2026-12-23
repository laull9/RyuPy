from enum import Enum
class Track(Enum):
    OPEN=3
    ALSO_OPEN=OPEN
    CLOSED=5
    def __lt__(self, other):
        return "slot"
a,b=Track.OPEN,Track.CLOSED
d={a:'first',b:'second'}
print("keys",d[Track.ALSO_OPEN],d[b],len({a,Track.ALSO_OPEN,b}),a==Track.ALSO_OPEN,a!=b,hash(a)==hash(Track.ALSO_OPEN))
old=a.__lt__
def own(other):
    return "instance"
a.__lt__=own
print("shadow",a.__lt__(b),a<b,old(b),Track.__lt__(a,b))
