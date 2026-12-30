import operator
from itertools import cycle, starmap, count
class itemgetter:
    pass
real=operator.itemgetter(0)
fake=itemgetter()
print("item identity",type(real) is operator.itemgetter,real.__class__ is operator.itemgetter,type(fake) is itemgetter,type(fake) is not operator.itemgetter)
print("item nominal",isinstance(real,operator.itemgetter),isinstance(fake,operator.itemgetter),real(["x"]))
a=cycle([1,2])
b=starmap(operator.add,[(2,3),(4,5)])
c=count(2,3)
d=operator.attrgetter("x")
print("old identity",type(a) is cycle,type(b) is starmap,type(c) is count,type(d) is operator.attrgetter)
print("old behavior",next(a),next(a),next(a),next(b),next(b),next(c),next(c))
