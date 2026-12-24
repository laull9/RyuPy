import graph
from other import Root as Independent
obj=Independent()
method=obj.defining
print('owner',method() is Independent,method.__self__ is obj)
