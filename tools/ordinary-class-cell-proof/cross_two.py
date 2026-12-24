import first
import second
from first import Root as Left
from second import Root as Right
a=Left()
b=Right()
lm=a.defining
rm=b.defining
lf=Left.defining
rf=Right.defining
print("identity",Left is not Right,type(a) is Left,type(b) is Right,lm.__self__ is a,rm.__self__ is b,lm.__func__ is lf,rm.__func__ is rf,lf is not rf)
print("defaults",a.default_value(),lm.__defaults__)
print("defining",lm() is Left,rm() is Right,lm() is not Right,rm() is not Left)
first.Root=Right
second.Root=Left
print("binding",first.Root is Right,second.Root is Left,lm() is Left,rm() is Right,lf(a) is Left,rf(b) is Right)
print("shadow",first.Impostor().defining("ordinary"))
