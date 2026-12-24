from shapes import Left,Right,LR,RL
x=LR()
y=RL()
print("identity",Left.value is not Right.value,LR.value is Left.value,RL.value is Right.value)
print("order", x.value, y.value, x.value is x.value, y.value is y.value, x.value is not y.value)
print("dict", x.__dict__["value"] is x.value, y.__dict__["value"] is y.value)
del x.value
print("recompute",x.value,y.value)
