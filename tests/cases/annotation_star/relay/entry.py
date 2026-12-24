from relay import *
from origin import Shape as Original
import relay,origin
print(Shape is Original,mirror is selected,type(placeholder) is Shape,state,origin.state)
print(list(relay.__annotations__),relay.__annotations__['spare'] is Shape,hasattr(relay,'spare'))
print(hasattr(relay,'__hidden__'))
